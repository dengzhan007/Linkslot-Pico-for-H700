#![no_std]
extern crate alloc;

mod controls;
mod store;
pub use store::{
    load_controls, save_controls, ControlsConfigIo, ControlsConfigReader, ControlsConfigWriter,
    ControlsLoadResult, ControlsLoadStatus,
    ControlsReadError, CONTROLS_CONFIG_PATH, DEFAULT_CONTROLS_BUFFER_CAPACITY,
};
pub use controls::{
    Binding, Controls, Device, GameButton, Modifier, CONTROL_SLOTS, PLATFORM_MAPS,
};

use slot_input::{Btn, RawEvent};

/// The complete Linkslot controls Device vocabulary fits in this fixed table.
pub const MAX_TRACKED_BUTTONS: usize = 14;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum ButtonLayout {
    #[default]
    Off,
    SwapShoulders,
    XyShoulders,
    Both,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Held {
    physical: Btn,
    logical: Option<Btn>,
}

/// Fixed-capacity, allocation-free Linkslot controls remapper.
///
/// Pass a standalone map (normally `controls.effective(platform)`) so
/// per-platform configuration is resolved once when a game starts, not for
/// every input edge. Mapping priority mirrors Linkslot 1.1.15:
/// modifier chords, customised plain bindings, then stock plain bindings.
#[derive(Clone)]
pub struct Remap {
    held: [Option<Held>; MAX_TRACKED_BUTTONS],
}

impl Default for Remap {
    fn default() -> Self {
        Self { held: [None; MAX_TRACKED_BUTTONS] }
    }
}

impl Remap {
    pub const fn new() -> Self {
        Self { held: [None; MAX_TRACKED_BUTTONS] }
    }

    pub fn held_count(&self) -> usize {
        self.held.iter().filter(|entry| entry.is_some()).count()
    }

    /// Clear held-key bookkeeping when the owning input session is torn down.
    pub fn reset(&mut self) {
        self.held = [None; MAX_TRACKED_BUTTONS];
    }

    /// Apply the legacy layout with Linkslot's stock controls.
    pub fn feed(&mut self, event: RawEvent, layout: ButtonLayout) -> Option<RawEvent> {
        self.feed_with_cached_active(event, layout, &Controls::default(), false)
    }

    /// Resolve whether controls are customized once, then use this method for
    /// each event. The runtime caches that flag when controls are loaded/replaced.
    pub fn feed_with(
        &mut self,
        event: RawEvent,
        layout: ButtonLayout,
        controls: &Controls,
    ) -> Option<RawEvent> {
        self.feed_with_cached_active(event, layout, controls, !controls.is_default())
    }

    /// Hot-path variant for a caller that cached Controls::is_default().
    /// The mapping and held-key table remain fixed-capacity and allocation-free.
    pub fn feed_with_cached_active(
        &mut self,
        event: RawEvent,
        layout: ButtonLayout,
        controls: &Controls,
        controls_active: bool,
    ) -> Option<RawEvent> {
        let physical = match event {
            RawEvent::Down(button) | RawEvent::Up(button) => button,
        };

        // Release the exact logical button selected by the corresponding Down.
        if let RawEvent::Up(_) = event {
            if let Some(index) = self.held.iter().position(|entry| {
                entry.is_some_and(|held| held.physical == physical)
            }) {
                let held = self.held[index].take().expect("located held button");
                let Some(logical) = held.logical else {
                    // A NONE button may be tracked only as a chord modifier.
                    return None;
                };
                let still_held = self.held.iter().flatten()
                    .any(|other| other.logical == Some(logical));
                return (!still_held).then_some(RawEvent::Up(logical));
            }
        }

        let mapping_active = controls_active || controls.is_h700_effective();
        let mapped = if mapping_active {
            Self::controls_map(controls, physical, &self.held)
        } else {
            None
        };

        // An explicit NONE removes that logical row's stock physical key.
        // Another configured row may still own the same key; controls_map
        // wins first in that case. Preserve passthrough for non-device events.
        if mapped.is_none() && mapping_active
            && Self::explicitly_unbound(controls, physical)
        {
            // NONE suppresses the logical button, but a key referenced as a
            // Button/Select modifier must remain physically tracked for chords.
            if Self::is_modifier_key(controls, physical) {
                if let RawEvent::Down(_) = event {
                    if !self.held.iter().flatten().any(|held| held.physical == physical) {
                        let Some(slot) = self.held.iter_mut().find(|entry| entry.is_none()) else {
                            return None;
                        };
                        *slot = Some(Held { physical, logical: None });
                    }
                }
            }
            return None;
        }

        // Preserve the identity fast path for ordinary keys, while hardware-only
        // Menu/volume/power/lid events remain outside the remappable Device set.
        if mapped.is_none() && !Self::layout_key(physical) {
            return Some(event);
        }

        match event {
            RawEvent::Down(physical) => {
                if self.held.iter().flatten().any(|held| held.physical == physical) {
                    return None;
                }
                let logical = mapped.unwrap_or_else(|| Self::layout_button(layout, physical));
                let already_held = self.held.iter().flatten()
                    .any(|held| held.logical == Some(logical));
                let Some(slot) = self.held.iter_mut().find(|entry| entry.is_none()) else {
                    // The fourteen slots cover every remappable Device button.
                    // Fail closed rather than emit an unmatched Down.
                    return None;
                };
                *slot = Some(Held { physical, logical: Some(logical) });
                (!already_held).then_some(RawEvent::Down(logical))
            }
            RawEvent::Up(_) => None,
        }
    }

    fn explicitly_unbound(controls: &Controls, physical: Btn) -> bool {
        GameButton::CONFIGURED.iter().copied().any(|game_button| {
            controls.game(game_button).is_none()
                && game_button.default_device().to_button() == physical
        })
    }

    fn is_modifier_key(controls: &Controls, physical: Btn) -> bool {
        GameButton::CONFIGURED.iter().copied().any(|game_button| {
            let Some(binding) = controls.game(game_button) else {
                return false;
            };
            match binding.modifier {
                Some(Modifier::Button(button)) => button.to_button() == physical,
                Some(Modifier::Select) => physical == Btn::Select,
                Some(Modifier::Menu) | None => false,
            }
        })
    }

    fn controls_map(
        controls: &Controls,
        physical: Btn,
        held: &[Option<Held>; MAX_TRACKED_BUTTONS],
    ) -> Option<Btn> {
        // Chords take precedence over every plain binding that shares a key.
        GameButton::CONFIGURED.iter().copied().find_map(|game_button| {
            let binding = controls.game(game_button)?;
            if binding.button.to_button() != physical {
                return None;
            }
            let modifier_held = match binding.modifier? {
                Modifier::Button(modifier) => {
                    let modifier = modifier.to_button();
                    modifier != physical
                        && held.iter().flatten().any(|key| key.physical == modifier)
                }
                Modifier::Select => {
                    physical != Btn::Select
                        && held.iter().flatten().any(|key| key.physical == Btn::Select)
                }
                // Linkslot's current remapper does not arm Menu chords.
                Modifier::Menu => false,
            };
            modifier_held.then(|| Self::game_button(game_button))
        })
        .or_else(|| {
            // A user-edited binding wins over a stock binding collision.
            GameButton::CONFIGURED.iter().copied().find_map(|game_button| {
                let binding = controls.game(game_button)?;
                if binding.modifier.is_some()
                    || binding.button.to_button() != physical
                    || binding == Binding::plain(game_button.default_device())
                {
                    return None;
                }
                Some(Self::game_button(game_button))
            })
        })
        .or_else(|| {
            // Keep the upstream CONFIGURED order for stock aliases (X/Y/turbo).
            GameButton::CONFIGURED.iter().copied().find_map(|game_button| {
                let binding = controls.game(game_button)?;
                if binding.modifier.is_some() || binding.button.to_button() != physical {
                    return None;
                }
                Some(Self::game_button(game_button))
            })
        })
    }
    const fn game_button(button: GameButton) -> Btn {
        match button {
            GameButton::Up => Btn::Up,
            GameButton::Down => Btn::Down,
            GameButton::Left => Btn::Left,
            GameButton::Right => Btn::Right,
            GameButton::A => Btn::A,
            GameButton::B => Btn::B,
            GameButton::Select => Btn::Select,
            GameButton::Start => Btn::Start,
            GameButton::L => Btn::L1,
            GameButton::R => Btn::R1,
            GameButton::X | GameButton::TurboA => Btn::X,
            GameButton::Y | GameButton::TurboB => Btn::Y,
        }
    }

    const fn layout_key(button: Btn) -> bool {
        matches!(button, Btn::X | Btn::Y | Btn::L1 | Btn::R1 | Btn::L2 | Btn::R2)
    }

    const fn layout_button(layout: ButtonLayout, physical: Btn) -> Btn {
        match (layout, physical) {
            (ButtonLayout::SwapShoulders | ButtonLayout::Both, Btn::L1) => Btn::L2,
            (ButtonLayout::SwapShoulders | ButtonLayout::Both, Btn::R1) => Btn::R2,
            (ButtonLayout::SwapShoulders | ButtonLayout::Both, Btn::L2) => Btn::L1,
            (ButtonLayout::SwapShoulders | ButtonLayout::Both, Btn::R2) => Btn::R1,
            (ButtonLayout::XyShoulders | ButtonLayout::Both, Btn::X) => Btn::L1,
            (ButtonLayout::XyShoulders | ButtonLayout::Both, Btn::Y) => Btn::R1,
            _ => physical,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use slot_input::Btn::*;

    fn controls_with_a_on_b() -> Controls {
        let mut controls = Controls::default();
        controls.set_game(GameButton::A, Some(Binding::plain(Device::B)));
        controls
    }

    #[test]
    fn ordinary_buttons_pass_through_when_controls_are_default() {
        let mut remap = Remap::new();
        assert_eq!(remap.feed(RawEvent::Down(A), ButtonLayout::Off), Some(RawEvent::Down(A)));
        assert_eq!(remap.feed(RawEvent::Up(A), ButtonLayout::Off), Some(RawEvent::Up(A)));
        assert_eq!(remap.held_count(), 0);
    }

    #[test]
    fn legacy_shoulder_layouts_are_preserved() {
        let mut remap = Remap::new();
        assert_eq!(remap.feed(RawEvent::Down(L1), ButtonLayout::SwapShoulders), Some(RawEvent::Down(L2)));
        assert_eq!(remap.feed(RawEvent::Up(L1), ButtonLayout::SwapShoulders), Some(RawEvent::Up(L2)));
        assert_eq!(remap.feed(RawEvent::Down(X), ButtonLayout::XyShoulders), Some(RawEvent::Down(L1)));
        assert_eq!(remap.feed(RawEvent::Up(X), ButtonLayout::XyShoulders), Some(RawEvent::Up(L1)));
        assert_eq!(remap.feed(RawEvent::Down(Y), ButtonLayout::Both), Some(RawEvent::Down(R1)));
        assert_eq!(remap.feed(RawEvent::Up(Y), ButtonLayout::Both), Some(RawEvent::Up(R1)));
    }

    #[test]
    fn hidden_legacy_x_row_cannot_override_h700_gba_a() {
        let mut source = Controls::default();
        // This is a dormant legacy SFC/MD row, not a GBA control.
        source.set_game(GameButton::X, Some(Binding::plain(Device::A)));
        let gba = source.effective_h700(slot_model::Platform::Gba).unwrap();
        assert!(gba.is_default());

        let mut remap = Remap::new();
        assert_eq!(
            remap.feed_with(RawEvent::Down(A), ButtonLayout::Off, &gba),
            Some(RawEvent::Down(A))
        );
        assert_eq!(
            remap.feed_with(RawEvent::Up(A), ButtonLayout::Off, &gba),
            Some(RawEvent::Up(A))
        );
    }

    #[test]
    fn h700_game_boy_scope_suppresses_hidden_l_r_rows() {
        let controls = Controls::default()
            .effective_h700(slot_model::Platform::Gb)
            .unwrap();
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(L1), ButtonLayout::Off, &controls), None);
        assert_eq!(remap.feed_with(RawEvent::Up(L1), ButtonLayout::Off, &controls), None);
    }

    #[test]
    fn a_custom_binding_maps_both_edges_to_the_logical_button() {
        let controls = controls_with_a_on_b();
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(B), ButtonLayout::Off, &controls), Some(RawEvent::Down(A)));
        assert_eq!(remap.feed_with(RawEvent::Up(B), ButtonLayout::Off, &controls), Some(RawEvent::Up(A)));
    }

    #[test]
    fn customised_binding_wins_over_a_stock_alias() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::TurboA, Some(Binding::plain(Device::Y)));
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(Y), ButtonLayout::Off, &controls), Some(RawEvent::Down(X)));
        assert_eq!(remap.feed_with(RawEvent::Up(Y), ButtonLayout::Off, &controls), Some(RawEvent::Up(X)));
    }

    #[test]
    fn held_button_chord_precedes_plain_binding_and_releases_cleanly() {
        let mut controls = Controls::default();
        controls.set_game(
            GameButton::Start,
            Some(Binding::with(Modifier::Button(Device::A), Device::B)),
        );
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(A), ButtonLayout::Off, &controls), Some(RawEvent::Down(A)));
        assert_eq!(remap.feed_with(RawEvent::Down(B), ButtonLayout::Off, &controls), Some(RawEvent::Down(Start)));
        assert_eq!(remap.feed_with(RawEvent::Up(B), ButtonLayout::Off, &controls), Some(RawEvent::Up(Start)));
        assert_eq!(remap.feed_with(RawEvent::Up(A), ButtonLayout::Off, &controls), Some(RawEvent::Up(A)));
    }

    #[test]
    fn select_modifier_is_resolved_from_the_held_select_key() {
        let mut controls = Controls::default();
        controls.set_game(
            GameButton::Start,
            Some(Binding::with(Modifier::Select, Device::X)),
        );
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(Select), ButtonLayout::Off, &controls), Some(RawEvent::Down(Select)));
        assert_eq!(remap.feed_with(RawEvent::Down(X), ButtonLayout::Off, &controls), Some(RawEvent::Down(Start)));
        assert_eq!(remap.feed_with(RawEvent::Up(X), ButtonLayout::Off, &controls), Some(RawEvent::Up(Start)));
        assert_eq!(remap.feed_with(RawEvent::Up(Select), ButtonLayout::Off, &controls), Some(RawEvent::Up(Select)));
    }

    #[test]
    fn menu_modifier_is_not_armed_by_the_current_linkslot_remapper() {
        let mut controls = Controls::default();
        controls.set_game(
            GameButton::Start,
            Some(Binding::with(Modifier::Menu, Device::B)),
        );
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(Menu), ButtonLayout::Off, &controls), Some(RawEvent::Down(Menu)));
        assert_eq!(remap.feed_with(RawEvent::Down(B), ButtonLayout::Off, &controls), Some(RawEvent::Down(B)));
    }

    #[test]
    fn platform_effective_maps_are_isolated() {
        let mut controls = Controls::default();
        controls.seed_platform(slot_model::Platform::Gba);
        controls.set_game_for(Some(slot_model::Platform::Gba), GameButton::A, Some(Binding::plain(Device::Y)));
        let gba = controls.effective(slot_model::Platform::Gba);
        let gb = controls.effective(slot_model::Platform::Gb);
        let mut gba_remap = Remap::new();
        let mut gb_remap = Remap::new();
        assert_eq!(gba_remap.feed_with(RawEvent::Down(Y), ButtonLayout::Off, &gba), Some(RawEvent::Down(A)));
        assert_eq!(gb_remap.feed_with(RawEvent::Down(Y), ButtonLayout::Off, &gb), Some(RawEvent::Down(Y)));
    }

    #[test]
    fn held_key_releases_using_the_mapping_selected_at_press_time() {
        let first = controls_with_a_on_b();
        let second = Controls::default();
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(B), ButtonLayout::Off, &first), Some(RawEvent::Down(A)));
        assert_eq!(remap.feed_with(RawEvent::Up(B), ButtonLayout::Off, &second), Some(RawEvent::Up(A)));
    }

    #[test]
    fn multiple_physical_keys_can_share_one_logical_hold() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::TurboA, Some(Binding::plain(Device::A)));
        controls.set_game(GameButton::X, Some(Binding::plain(Device::B)));
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(A), ButtonLayout::Off, &controls), Some(RawEvent::Down(X)));
        assert_eq!(remap.feed_with(RawEvent::Down(B), ButtonLayout::Off, &controls), None);
        assert_eq!(remap.feed_with(RawEvent::Up(A), ButtonLayout::Off, &controls), None);
        assert_eq!(remap.feed_with(RawEvent::Up(B), ButtonLayout::Off, &controls), Some(RawEvent::Up(X)));
    }

    #[test]
    fn explicit_controls_take_precedence_over_legacy_shoulder_layout() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::A, Some(Binding::plain(Device::L1)));
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(L1), ButtonLayout::SwapShoulders, &controls), Some(RawEvent::Down(A)));
        assert_eq!(remap.feed_with(RawEvent::Up(L1), ButtonLayout::SwapShoulders, &controls), Some(RawEvent::Up(A)));
    }

    #[test]
    fn duplicate_physical_down_is_ignored() {
        let mut remap = Remap::new();
        assert_eq!(remap.feed(RawEvent::Down(L1), ButtonLayout::SwapShoulders), Some(RawEvent::Down(L2)));
        assert_eq!(remap.feed(RawEvent::Down(L1), ButtonLayout::Off), None);
        assert_eq!(remap.held_count(), 1);
    }

    #[test]
    fn all_fourteen_device_buttons_fit_in_the_fixed_held_table() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::A, Some(Binding::plain(Device::B)));
        controls.set_game(GameButton::B, Some(Binding::plain(Device::A)));
        let mut remap = Remap::new();
        let buttons = [Up, Down, Left, Right, A, B, X, Y, L1, R1, L2, R2, Select, Start];
        for button in buttons {
            let _ = remap.feed_with(RawEvent::Down(button), ButtonLayout::Off, &controls);
        }
        assert_eq!(remap.held_count(), MAX_TRACKED_BUTTONS);
        for button in buttons {
            let _ = remap.feed_with(RawEvent::Up(button), ButtonLayout::Off, &controls);
        }
        assert_eq!(remap.held_count(), 0);
    }

    #[test]
    fn explicit_none_unbinds_its_default_physical_key() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::A, None);
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(A), ButtonLayout::Off, &controls), None);
        assert_eq!(remap.feed_with(RawEvent::Up(A), ButtonLayout::Off, &controls), None);
    }

    #[test]
    fn another_binding_may_still_claim_a_key_whose_default_row_is_none() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::A, None);
        controls.set_game(GameButton::B, Some(Binding::plain(Device::A)));
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(A), ButtonLayout::Off, &controls), Some(RawEvent::Down(B)));
        assert_eq!(remap.feed_with(RawEvent::Up(A), ButtonLayout::Off, &controls), Some(RawEvent::Up(B)));
    }

    #[test]
    fn a_none_button_can_still_arm_a_modifier_chord_silently() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::A, None);
        controls.set_game(
            GameButton::Start,
            Some(Binding::with(Modifier::Button(Device::A), Device::B)),
        );
        let mut remap = Remap::new();

        assert_eq!(remap.feed_with(RawEvent::Down(A), ButtonLayout::Off, &controls), None);
        assert_eq!(remap.held_count(), 1);
        assert_eq!(remap.feed_with(RawEvent::Down(B), ButtonLayout::Off, &controls), Some(RawEvent::Down(Start)));
        assert_eq!(remap.feed_with(RawEvent::Up(B), ButtonLayout::Off, &controls), Some(RawEvent::Up(Start)));
        assert_eq!(remap.feed_with(RawEvent::Up(A), ButtonLayout::Off, &controls), None);
        assert_eq!(remap.held_count(), 0);
    }

    #[test]
    fn an_unrelated_device_button_is_not_swallowed_by_another_rows_none() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::A, None);
        let mut remap = Remap::new();
        assert_eq!(remap.feed_with(RawEvent::Down(B), ButtonLayout::Off, &controls), Some(RawEvent::Down(B)));
        assert_eq!(remap.feed_with(RawEvent::Up(B), ButtonLayout::Off, &controls), Some(RawEvent::Up(B)));
    }
    #[test]
    fn reset_clears_held_physical_keys() {
        let mut remap = Remap::new();
        let _ = remap.feed(RawEvent::Down(L1), ButtonLayout::SwapShoulders);
        remap.reset();
        assert_eq!(remap.held_count(), 0);
        assert_eq!(remap.feed(RawEvent::Up(L1), ButtonLayout::Off), None);
    }
}
