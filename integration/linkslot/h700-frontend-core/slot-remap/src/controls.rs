use alloc::string::String;
use slot_input::Btn;
use slot_model::Platform;

pub const CONTROL_SLOTS: usize = 14;
pub const PLATFORM_MAPS: usize = 6;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Device {
    Up,
    Down,
    Left,
    Right,
    A,
    B,
    X,
    Y,
    L1,
    R1,
    L2,
    R2,
    Select,
    Start,
}

impl Device {
    pub const ALL: [Device; 14] = [
        Device::Up, Device::Down, Device::Left, Device::Right,
        Device::A, Device::B, Device::X, Device::Y,
        Device::L1, Device::R1, Device::L2, Device::R2,
        Device::Select, Device::Start,
    ];

    pub const fn key(self) -> &'static str {
        match self {
            Device::Up => "up",
            Device::Down => "down",
            Device::Left => "left",
            Device::Right => "right",
            Device::A => "a",
            Device::B => "b",
            Device::X => "x",
            Device::Y => "y",
            Device::L1 => "l1",
            Device::R1 => "r1",
            Device::L2 => "l2",
            Device::R2 => "r2",
            Device::Select => "select",
            Device::Start => "start",
        }
    }

    pub const fn label(self) -> &'static str {
        match self {
            Device::Up => "UP",
            Device::Down => "DOWN",
            Device::Left => "LEFT",
            Device::Right => "RIGHT",
            Device::A => "A",
            Device::B => "B",
            Device::X => "X",
            Device::Y => "Y",
            Device::L1 => "L1",
            Device::R1 => "R1",
            Device::L2 => "L2",
            Device::R2 => "R2",
            Device::Select => "SELECT",
            Device::Start => "START",
        }
    }

    pub const fn to_button(self) -> Btn {
        match self {
            Device::Up => Btn::Up,
            Device::Down => Btn::Down,
            Device::Left => Btn::Left,
            Device::Right => Btn::Right,
            Device::A => Btn::A,
            Device::B => Btn::B,
            Device::X => Btn::X,
            Device::Y => Btn::Y,
            Device::L1 => Btn::L1,
            Device::R1 => Btn::R1,
            Device::L2 => Btn::L2,
            Device::R2 => Btn::R2,
            Device::Select => Btn::Select,
            Device::Start => Btn::Start,
        }
    }

    pub fn from_button(button: Btn) -> Option<Device> {
        Some(match button {
            Btn::Up => Device::Up,
            Btn::Down => Device::Down,
            Btn::Left => Device::Left,
            Btn::Right => Device::Right,
            Btn::A => Device::A,
            Btn::B => Device::B,
            Btn::X => Device::X,
            Btn::Y => Device::Y,
            Btn::L1 => Device::L1,
            Btn::R1 => Device::R1,
            Btn::L2 => Device::L2,
            Btn::R2 => Device::R2,
            Btn::Select => Device::Select,
            Btn::Start => Device::Start,
            Btn::Menu | Btn::VolUp | Btn::VolDown | Btn::Power | Btn::Lid => return None,
        })
    }

    fn parse(key: &str) -> Option<Device> {
        Self::ALL
            .into_iter()
            .find(|device| device.key().eq_ignore_ascii_case(key.trim()))
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Modifier {
    Select,
    Menu,
    Button(Device),
}

impl Modifier {
    const fn key(self) -> &'static str {
        match self {
            Modifier::Select => "select",
            Modifier::Menu => "menu",
            Modifier::Button(device) => device.key(),
        }
    }

    const fn label(self) -> &'static str {
        match self {
            Modifier::Select => "SEL",
            Modifier::Menu => "MENU",
            Modifier::Button(device) => device.label(),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Binding {
    pub modifier: Option<Modifier>,
    pub button: Device,
}

impl Binding {
    pub const fn plain(button: Device) -> Binding {
        Binding { modifier: None, button }
    }

    pub const fn with(modifier: Modifier, button: Device) -> Binding {
        Binding { modifier: Some(modifier), button }
    }

    pub fn pair(first: Device, second: Device) -> Binding {
        match (first, second) {
            _ if first == second => Binding::plain(first),
            (Device::Select, other) | (other, Device::Select) => {
                Binding::with(Modifier::Select, other)
            }
            (Device::Start, other) | (other, Device::Start) => {
                Binding::with(Modifier::Button(Device::Start), other)
            }
            _ if (first as usize) < (second as usize) => {
                Binding::with(Modifier::Button(first), second)
            }
            _ => Binding::with(Modifier::Button(second), first),
        }
    }

    pub fn label(binding: Option<Binding>) -> String {
        match binding {
            None => String::from("NONE"),
            Some(Binding { modifier: None, button }) => String::from(button.label()),
            Some(Binding { modifier: Some(modifier), button }) => {
                alloc::format!("{}+{}", modifier.label(), button.label())
            }
        }
    }

    fn key(binding: Option<Binding>) -> String {
        match binding {
            None => String::from("none"),
            Some(Binding { modifier: None, button }) => String::from(button.key()),
            Some(Binding { modifier: Some(modifier), button }) => {
                alloc::format!("{}+{}", modifier.key(), button.key())
            }
        }
    }

    fn parse(value: &str) -> Option<Option<Binding>> {
        let value = value.trim();
        if value.eq_ignore_ascii_case("none") {
            return Some(None);
        }
        let Some((modifier, button)) = value.split_once('+') else {
            return Some(Some(Binding::plain(Device::parse(value)?)));
        };
        let button = Device::parse(button)?;
        if modifier.trim().eq_ignore_ascii_case(Modifier::Menu.key()) {
            return Some(Some(Binding::with(Modifier::Menu, button)));
        }
        Some(Some(Binding::pair(Device::parse(modifier)?, button)))
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GameButton {
    Up,
    Down,
    Left,
    Right,
    A,
    B,
    Select,
    Start,
    L,
    R,
    X,
    Y,
    TurboA,
    TurboB,
}

impl GameButton {
    pub const ALL: [GameButton; 12] = [
        GameButton::Up, GameButton::Down, GameButton::Left, GameButton::Right,
        GameButton::A, GameButton::B, GameButton::Select, GameButton::Start,
        GameButton::L, GameButton::R, GameButton::TurboA, GameButton::TurboB,
    ];

    pub const CONFIGURED: [GameButton; 14] = [
        GameButton::Up, GameButton::Down, GameButton::Left, GameButton::Right,
        GameButton::A, GameButton::B, GameButton::Select, GameButton::Start,
        GameButton::L, GameButton::R, GameButton::X, GameButton::Y,
        GameButton::TurboA, GameButton::TurboB,
    ];

    const GAME_BOY: [GameButton; 10] = [
        GameButton::Up, GameButton::Down, GameButton::Left, GameButton::Right,
        GameButton::A, GameButton::B, GameButton::Select, GameButton::Start,
        GameButton::TurboA, GameButton::TurboB,
    ];

    const SFC: [GameButton; 12] = [
        GameButton::Up, GameButton::Down, GameButton::Left, GameButton::Right,
        GameButton::A, GameButton::B, GameButton::X, GameButton::Y,
        GameButton::L, GameButton::R, GameButton::Start, GameButton::Select,
    ];

    pub fn for_platform(platform: Platform) -> &'static [GameButton] {
        match platform {
            Platform::Gba => &Self::ALL,
            Platform::Gb | Platform::Gbc | Platform::Fc => &Self::GAME_BOY,
            Platform::Sfc | Platform::Md => &Self::SFC,
            // Hidden upstream vocabulary; never a visible H700 row.
            Platform::Arcade | Platform::Neogeo => &Self::SFC,
        }
    }

    /// The only mapping rows that may be presented by the H700 product UI.
    pub fn h700_rows(platform: Platform) -> Option<&'static [GameButton]> {
        platform.is_h700_visible().then(|| Self::for_platform(platform))
    }

    pub const fn key(self) -> &'static str {
        match self {
            GameButton::Up => "up",
            GameButton::Down => "down",
            GameButton::Left => "left",
            GameButton::Right => "right",
            GameButton::A => "a",
            GameButton::B => "b",
            GameButton::Select => "select",
            GameButton::Start => "start",
            GameButton::L => "l",
            GameButton::R => "r",
            GameButton::X => "x",
            GameButton::Y => "y",
            GameButton::TurboA => "turbo_a",
            GameButton::TurboB => "turbo_b",
        }
    }

    pub const fn label(self) -> &'static str {
        match self {
            GameButton::Up => "Up",
            GameButton::Down => "Down",
            GameButton::Left => "Left",
            GameButton::Right => "Right",
            GameButton::A => "A Button",
            GameButton::B => "B Button",
            GameButton::Select => "Select",
            GameButton::Start => "Start",
            GameButton::L => "L Button",
            GameButton::R => "R Button",
            GameButton::X => "X Button",
            GameButton::Y => "Y Button",
            GameButton::TurboA => "Turbo A",
            GameButton::TurboB => "Turbo B",
        }
    }

    pub const fn default_device(self) -> Device {
        match self {
            GameButton::Up => Device::Up,
            GameButton::Down => Device::Down,
            GameButton::Left => Device::Left,
            GameButton::Right => Device::Right,
            GameButton::A => Device::A,
            GameButton::B => Device::B,
            GameButton::Select => Device::Select,
            GameButton::Start => Device::Start,
            GameButton::L => Device::L1,
            GameButton::R => Device::R1,
            GameButton::X => Device::X,
            GameButton::Y => Device::Y,
            GameButton::TurboA => Device::X,
            GameButton::TurboB => Device::Y,
        }
    }

    const fn index(self) -> usize {
        self as usize
    }
}

/// Fallback plus per-platform overrides. Hidden legacy platform sections are
/// parsed and re-emitted for config preservation, but H700 UI rows are gated
/// by GameButton::h700_rows().
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Controls {
    fallback: [Option<Binding>; CONTROL_SLOTS],
    platform: [[Option<Binding>; CONTROL_SLOTS]; PLATFORM_MAPS],
    custom: [bool; PLATFORM_MAPS],
    /// Runtime-only row scope. None preserves the complete legacy metadata map.
    /// Some(platform) exposes only that platform's actual game buttons.
    h700_platform: Option<Platform>,
}

impl Default for Controls {
    fn default() -> Self {
        let mut fallback = [None; CONTROL_SLOTS];
        for button in GameButton::CONFIGURED {
            fallback[button.index()] = Some(Binding::plain(button.default_device()));
        }
        Self {
            fallback,
            platform: [[None; CONTROL_SLOTS]; PLATFORM_MAPS],
            custom: [false; PLATFORM_MAPS],
            h700_platform: None,
        }
    }
}

impl Controls {
    pub fn game(&self, button: GameButton) -> Option<Binding> {
        if let Some(platform) = self.h700_platform {
            if !GameButton::for_platform(platform).contains(&button) {
                return None;
            }
        }
        self.fallback[button.index()]
    }

    /// True when this is a runtime-only H700-scoped map. Hidden legacy rows are
    /// retained in the source Controls object and on-disk config, but do not
    /// participate in the device remapper.
    pub const fn is_h700_effective(&self) -> bool {
        self.h700_platform.is_some()
    }

    pub fn set_game(&mut self, button: GameButton, binding: Option<Binding>) {
        self.fallback[button.index()] = binding;
    }

    pub fn game_for(&self, platform: Platform, button: GameButton) -> Option<Binding> {
        if let Some(active) = self.h700_platform {
            return (active == platform).then(|| self.game(button)).flatten();
        }
        let at = platform.index();
        if self.custom[at] {
            self.platform[at][button.index()]
        } else {
            self.fallback[button.index()]
        }
    }

    pub fn set_game_for(
        &mut self,
        platform: Option<Platform>,
        button: GameButton,
        binding: Option<Binding>,
    ) {
        match platform {
            Some(platform) => {
                let at = platform.index();
                self.platform[at][button.index()] = binding;
                self.custom[at] = true;
            }
            None => self.set_game(button, binding),
        }
    }

    pub fn seed_platform(&mut self, platform: Platform) {
        let at = platform.index();
        if !self.custom[at] {
            self.platform[at] = self.fallback;
            self.custom[at] = true;
        }
    }

    pub fn clear_platform(&mut self, platform: Platform) {
        let at = platform.index();
        self.custom[at] = false;
        self.platform[at] = [None; CONTROL_SLOTS];
    }

    pub fn platform_custom(&self, platform: Platform) -> bool {
        self.custom[platform.index()]
    }

    /// Resolve one platform to a standalone map and remove all overrides.
    pub fn effective(&self, platform: Platform) -> Controls {
        let at = platform.index();
        let fallback = if self.custom[at] {
            self.platform[at]
        } else {
            self.fallback
        };
        Controls {
            fallback,
            platform: [[None; CONTROL_SLOTS]; PLATFORM_MAPS],
            custom: [false; PLATFORM_MAPS],
            h700_platform: None,
        }
    }

    /// Resolve an H700-visible platform and scope runtime lookups to only its
    /// supported buttons. This prevents dormant SFC/MD X/Y or shoulder rows
    /// from overriding active GBA/GB/GBC mappings, while retaining those rows
    /// in the original Controls object and its serialized file.
    ///
    /// Returns None for FC/SFC/MD and any other platform outside the H700 UI
    /// allowlist. Use this result for the H700 runtime; use `effective()` for
    /// generic compatibility paths.
    pub fn effective_h700(&self, platform: Platform) -> Option<Controls> {
        if !platform.is_h700_visible() {
            return None;
        }
        let mut resolved = self.effective(platform);
        resolved.h700_platform = Some(platform);
        Some(resolved)
    }

    /// Return the global/menu map. Game-specific overrides cannot leak into
    /// the frontend controls used while no game is running.
    pub fn fallback_only(&self) -> Controls {
        Controls {
            fallback: self.fallback,
            platform: [[None; CONTROL_SLOTS]; PLATFORM_MAPS],
            custom: [false; PLATFORM_MAPS],
            h700_platform: None,
        }
    }

    /// Whether this standalone map is exactly the stock identity map.
    /// Call when loading/replacing controls and cache the result in the runtime;
    /// do not recompute it for every input edge.
    pub fn is_default(&self) -> bool {
        if self.custom.iter().any(|custom| *custom)
            || self.platform.iter().any(|map| map.iter().any(Option::is_some))
        {
            return false;
        }
        let rows: &[GameButton] = match self.h700_platform {
            Some(platform) => GameButton::for_platform(platform),
            None => &GameButton::CONFIGURED,
        };
        rows.iter().copied().all(|button| {
            self.fallback[button.index()] == Some(Binding::plain(button.default_device()))
        })
    }
    pub fn parse_config(text: &str) -> Controls {
        enum Section {
            Fallback,
            Platform(Platform),
            Unknown,
        }

        let mut controls = Controls::default();
        let mut section = Section::Fallback;
        for line in text.lines() {
            let line = line.trim();
            if line.is_empty() || line.starts_with('#') {
                continue;
            }
            if let Some(name) = line.strip_prefix('[').and_then(|value| value.strip_suffix(']')) {
                section = match Platform::ALL
                    .iter()
                    .copied()
                    .find(|platform| platform.dir_name().eq_ignore_ascii_case(name.trim()))
                {
                    Some(platform) => {
                        controls.seed_platform(platform);
                        Section::Platform(platform)
                    }
                    None => Section::Unknown,
                };
                continue;
            }
            let Some((key, value)) = line.split_once('=') else {
                continue;
            };
            let game_button = GameButton::CONFIGURED
                .into_iter()
                .find(|button| button.key().eq_ignore_ascii_case(key.trim()));
            let (Some(game_button), Some(binding)) = (game_button, Binding::parse(value)) else {
                continue;
            };
            match section {
                Section::Fallback => controls.set_game(game_button, binding),
                Section::Platform(platform) => {
                    controls.set_game_for(Some(platform), game_button, binding)
                }
                Section::Unknown => {}
            }
        }
        controls
    }

    pub fn to_config_string(&self) -> String {
        let mut output = String::new();
        for button in GameButton::CONFIGURED {
            output.push_str(button.key());
            output.push('=');
            output.push_str(&Binding::key(self.fallback[button.index()]));
            output.push('\n');
        }
        for platform in Platform::ALL {
            let at = platform.index();
            if !self.custom[at] {
                continue;
            }
            output.push_str("\n[");
            output.push_str(platform.dir_name());
            output.push_str("]\n");
            for button in GameButton::CONFIGURED {
                output.push_str(button.key());
                output.push('=');
                output.push_str(&Binding::key(self.platform[at][button.index()]));
                output.push('\n');
            }
        }
        output
    }
}

#[cfg(test)]
mod controls_tests {
    use super::*;
    use slot_model::Platform;

    #[test]
    fn legacy_unsectioned_controls_remain_the_fallback_map() {
        let controls = Controls::parse_config("a=b\nup=down\n");
        assert_eq!(controls.game(GameButton::A), Some(Binding::plain(Device::B)));
        assert_eq!(controls.game(GameButton::Up), Some(Binding::plain(Device::Down)));
        assert!(!controls.platform_custom(Platform::Gba));
        assert_eq!(controls.game_for(Platform::Gbc, GameButton::A), controls.game(GameButton::A));
    }

    #[test]
    fn platform_override_isolated_from_other_platforms() {
        let mut controls = Controls::default();
        controls.seed_platform(Platform::Gba);
        controls.set_game_for(Some(Platform::Gba), GameButton::A, Some(Binding::plain(Device::Y)));
        assert_eq!(controls.game_for(Platform::Gba, GameButton::A), Some(Binding::plain(Device::Y)));
        assert_eq!(controls.game_for(Platform::Gb, GameButton::A), Some(Binding::plain(Device::A)));
        assert_eq!(controls.game_for(Platform::Gbc, GameButton::A), Some(Binding::plain(Device::A)));
    }

    #[test]
    fn first_edit_seeds_the_unmodified_buttons_from_fallback() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::B, Some(Binding::plain(Device::X)));
        controls.seed_platform(Platform::Gb);
        controls.set_game_for(Some(Platform::Gb), GameButton::A, Some(Binding::plain(Device::Y)));
        assert_eq!(controls.game_for(Platform::Gb, GameButton::B), Some(Binding::plain(Device::X)));
        assert_eq!(controls.game_for(Platform::Gba, GameButton::B), Some(Binding::plain(Device::X)));
    }

    #[test]
    fn clearing_override_restores_fallback() {
        let mut controls = Controls::default();
        controls.seed_platform(Platform::Gbc);
        controls.set_game_for(Some(Platform::Gbc), GameButton::A, Some(Binding::plain(Device::X)));
        controls.clear_platform(Platform::Gbc);
        assert!(!controls.platform_custom(Platform::Gbc));
        assert_eq!(controls.game_for(Platform::Gbc, GameButton::A), Some(Binding::plain(Device::A)));
    }

    #[test]
    fn controls_file_round_trips_platform_sections_and_modifier_pairs() {
        let mut controls = Controls::default();
        controls.seed_platform(Platform::Gba);
        controls.set_game_for(
            Some(Platform::Gba),
            GameButton::A,
            Some(Binding::with(Modifier::Button(Device::Start), Device::Y)),
        );
        controls.seed_platform(Platform::Gb);
        controls.set_game_for(
            Some(Platform::Gb),
            GameButton::TurboA,
            Some(Binding::with(Modifier::Menu, Device::X)),
        );
        let text = controls.to_config_string();
        assert!(text.contains("[GBA]"));
        assert!(text.contains("a=start+y"));
        assert!(text.contains("[GB]"));
        assert!(text.contains("turbo_a=menu+x"));
        assert_eq!(Controls::parse_config(&text), controls);
    }

    #[test]
    fn unknown_sections_do_not_leak_into_fallback_controls() {
        let controls = Controls::parse_config("a=b\n[future-platform]\nup=right\n");
        assert_eq!(controls.game(GameButton::A), Some(Binding::plain(Device::B)));
        assert_eq!(controls.game(GameButton::Up), Some(Binding::plain(Device::Up)));
    }

    #[test]
    fn hidden_legacy_sections_are_preserved_but_not_exposed_to_h700_ui() {
        let controls = Controls::parse_config("[SFC]\nx=l1\n");
        assert!(controls.platform_custom(Platform::Sfc));
        assert_eq!(controls.game_for(Platform::Sfc, GameButton::X), Some(Binding::plain(Device::L1)));
        assert!(GameButton::h700_rows(Platform::Gba).is_some());
        assert!(GameButton::h700_rows(Platform::Gb).is_some());
        assert!(GameButton::h700_rows(Platform::Gbc).is_some());
        assert!(GameButton::h700_rows(Platform::Fc).is_none());
        assert!(GameButton::h700_rows(Platform::Sfc).is_none());
        assert!(GameButton::h700_rows(Platform::Md).is_none());
    }

    #[test]
    fn h700_button_rows_only_contain_gba_or_game_boy_controls() {
        assert_eq!(GameButton::h700_rows(Platform::Gba).unwrap().len(), 12);
        assert_eq!(GameButton::h700_rows(Platform::Gb).unwrap().len(), 10);
        assert_eq!(GameButton::h700_rows(Platform::Gbc).unwrap().len(), 10);
    }

    #[test]
    fn none_and_select_modifier_keep_upstream_config_syntax() {
        let controls = Controls::parse_config("a=none\nb=select+x\n");
        assert_eq!(controls.game(GameButton::A), None);
        assert_eq!(controls.game(GameButton::B), Some(Binding::with(Modifier::Select, Device::X)));
        assert_eq!(Binding::label(controls.game(GameButton::B)), String::from("SEL+X"));
    }

    #[test]
    fn start_and_select_pairs_are_canonicalized_like_upstream() {
        assert_eq!(
            Binding::pair(Device::Y, Device::Start),
            Binding::with(Modifier::Button(Device::Start), Device::Y)
        );
        assert_eq!(
            Binding::pair(Device::X, Device::Select),
            Binding::with(Modifier::Select, Device::X)
        );
        assert_eq!(Binding::pair(Device::A, Device::A), Binding::plain(Device::A));
    }

    #[test]
    fn controls_menu_map_does_not_retain_game_specific_overrides() {
        let mut controls = Controls::default();
        controls.seed_platform(Platform::Gba);
        controls.set_game_for(Some(Platform::Gba), GameButton::A, Some(Binding::plain(Device::Y)));
        let menu = controls.fallback_only();
        assert_eq!(menu.game(GameButton::A), Some(Binding::plain(Device::A)));
        assert!(!menu.platform_custom(Platform::Gba));
        assert_eq!(menu, Controls::default());
    }

    #[test]
    fn effective_map_resolves_one_platform_and_discards_other_overrides() {
        let mut controls = Controls::default();
        controls.seed_platform(Platform::Gba);
        controls.set_game_for(Some(Platform::Gba), GameButton::A, Some(Binding::plain(Device::Y)));
        controls.seed_platform(Platform::Gb);
        controls.set_game_for(Some(Platform::Gb), GameButton::A, Some(Binding::plain(Device::X)));
        let effective = controls.effective(Platform::Gb);
        assert_eq!(effective.game(GameButton::A), Some(Binding::plain(Device::X)));
        assert!(!effective.platform_custom(Platform::Gba));
        assert!(!effective.platform_custom(Platform::Gb));
    }

    #[test]
    fn h700_effective_map_filters_legacy_rows_without_mutating_source_config() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::X, Some(Binding::plain(Device::A)));
        controls.set_game(GameButton::L, Some(Binding::plain(Device::B)));

        let default_gba = Controls::default().effective_h700(Platform::Gba).unwrap();
        assert!(default_gba.is_default());

        let gba = controls.effective_h700(Platform::Gba).unwrap();
        assert!(gba.is_h700_effective());
        assert!(!gba.is_default(), "visible GBA L row was intentionally customized");
        assert_eq!(gba.game(GameButton::X), None);
        assert_eq!(gba.game(GameButton::A), Some(Binding::plain(Device::A)));
        assert_eq!(gba.game(GameButton::L), Some(Binding::plain(Device::B)));
        assert_eq!(gba.game(GameButton::TurboA), Some(Binding::plain(Device::X)));

        let gbc = controls.effective_h700(Platform::Gbc).unwrap();
        assert_eq!(gbc.game(GameButton::X), None);
        assert_eq!(gbc.game(GameButton::Y), None);
        assert_eq!(gbc.game(GameButton::L), None);
        assert_eq!(gbc.game(GameButton::R), None);
        assert_eq!(gbc.game(GameButton::TurboA), Some(Binding::plain(Device::X)));

        assert_eq!(controls.game(GameButton::X), Some(Binding::plain(Device::A)));
        assert_eq!(controls.game(GameButton::L), Some(Binding::plain(Device::B)));
        assert!(controls.effective_h700(Platform::Fc).is_none());
        assert!(controls.effective_h700(Platform::Sfc).is_none());
        assert!(controls.effective_h700(Platform::Md).is_none());
    }

    #[test]
    fn non_game_hardware_buttons_are_not_valid_control_devices() {
        assert_eq!(Device::from_button(Btn::Menu), None);
        assert_eq!(Device::from_button(Btn::VolUp), None);
        assert_eq!(Device::from_button(Btn::Power), None);
        assert_eq!(Device::from_button(Btn::Lid), None);
        assert_eq!(Device::from_button(Btn::L1), Some(Device::L1));
    }
    #[test]
    fn button_sets_never_name_a_button_the_store_cannot_persist() {
        // Every layout a platform can show must be a subset of CONFIGURED,
        // otherwise a mapping row could be displayed but never written back.
        for platform in Platform::ALL {
            let rows = GameButton::for_platform(platform);
            for button in rows.iter() {
                assert!(
                    GameButton::CONFIGURED.contains(button),
                    "{platform:?} row {button:?} is not persistable"
                );
            }
            for (index, first) in rows.iter().enumerate() {
                for second in rows.iter().skip(index + 1) {
                    assert_ne!(
                        first.key(),
                        second.key(),
                        "{platform:?} repeats the row {}",
                        first.key()
                    );
                }
            }
        }

        // ALL is CONFIGURED without the SFC/MD-only X/Y rows, and every key is
        // distinct so two rows cannot share one config entry.
        assert_eq!(GameButton::ALL.len(), 12);
        assert_eq!(GameButton::CONFIGURED.len(), GameButton::ALL.len() + 2);
        assert!(!GameButton::ALL.contains(&GameButton::X));
        assert!(!GameButton::ALL.contains(&GameButton::Y));

        for (index, first) in GameButton::CONFIGURED.iter().enumerate() {
            for second in GameButton::CONFIGURED.iter().skip(index + 1) {
                assert_ne!(
                    first.key(),
                    second.key(),
                    "two buttons share the config key {}",
                    first.key()
                );
            }
        }
    }
}
