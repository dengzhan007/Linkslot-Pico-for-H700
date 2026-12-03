#!/usr/bin/env python3
"""Scope the pinned Linkslot 1.0.49 input remapper to the active console."""
from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

SNAPSHOT_PIN_FILE = Path(__file__).resolve().parents[1] / "integration/linkslot/upstream-snapshot.sha"
PINNED_SNAPSHOT = SNAPSHOT_PIN_FILE.read_text(encoding="ascii").strip()


def run_git(source: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(source), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return result.stdout.strip()


def tree_has(source: Path, needle: str) -> bool:
    """True when any crate source contains the needle (API presence check)."""
    for path in (source / "crates").rglob("*.rs"):
        try:
            if needle in path.read_text(encoding="utf-8", errors="ignore"):
                return True
        except OSError:
            continue
    return False


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected one patch anchor, found {count}")
    return text.replace(old, new, 1)


def patch_remapper(source: Path) -> None:
    path = source / "crates/slot/src/input/remap.rs"
    text = path.read_text(encoding="utf-8")

    # The import line differs between snapshots: 1.1.15 adds Modifier. Keep the
    # four symbols this overlay needs and preserve anything else the file had.
    import_match = re.search(r"^use slot_store::\{([^}]*)\};\n", text, re.MULTILINE)
    if import_match is None:
        raise RuntimeError("platform remap import: no slot_store import found")
    symbols = [s.strip() for s in import_match.group(1).split(",") if s.strip()]
    required = ["ButtonLayout", "Controls", "Device", "GameButton"]
    missing = [name for name in required if name not in symbols]
    if missing:
        raise RuntimeError(
            "platform remap import: missing " + ", ".join(missing)
        )
    extras = [name for name in symbols if name not in required]
    import_anchor = (
        "use slot_store::{" + ", ".join(required + extras) + "};\n"
    )
    text = (
        text[: import_match.start()]
        + import_anchor
        + "use slot_model::Platform;\n"
        + text[import_match.end() :]
    )


    remap_struct_old = """/// Remember the binding selected on press, so a menu or setting change cannot
/// strand a held shoulder. Multiple physical keys may share a logical button.
#[derive(Default)]
pub struct Remap {
    held: Vec<(Btn, Btn)>,
}"""
    remap_struct_new = """/// Maximum number of physical controls represented by Linkslot Device.
pub const MAX_TRACKED_BUTTONS: usize = 14;

/// Remember the binding selected on press until the matching release.
/// Fixed storage keeps input-edge remapping allocation-free.
pub struct Remap {
    held: [Option<(Btn, Btn)>; MAX_TRACKED_BUTTONS],
}

impl Default for Remap {
    fn default() -> Self {
        Self { held: [None; MAX_TRACKED_BUTTONS] }
    }
}"""
    text = replace_once(
        text,
        remap_struct_old,
        remap_struct_new,
        "fixed-capacity Remap storage",
    )

    upstream_map = re.search(r"^fn controls_map\(([^)]*)\)", text, re.MULTILINE)
    has_held = upstream_map is not None and "held:" in upstream_map.group(1)

    controls_start = text.find("fn controls_map(")
    controls_end = text.find("\n\nimpl Remap", controls_start)
    if controls_start < 0 or controls_end < 0:
        raise RuntimeError("cannot isolate pinned controls_map implementation")
    old_controls = text[controls_start:controls_end]
    new_controls = r"""fn h700_controls_map(
    controls: &Controls,
    physical: Btn,
    buttons: &[GameButton],
) -> Option<Btn> {
    let default = Controls::default();
    let matches = |button: GameButton, custom_only: bool| {
        let binding = controls.game(button)?;
        if binding.modifier.is_some() || device_btn(binding.button) != physical {
            return None;
        }
        if custom_only && Some(binding) == default.game(button) {
            return None;
        }
        Some(game_btn(button))
    };
    buttons
        .iter()
        .copied()
        .find_map(|button| matches(button, true))
        .or_else(|| {
            buttons
                .iter()
                .copied()
                .find_map(|button| matches(button, false))
        })
}"""
    if has_held:
        # 1.1.15 adds a chord rule: a held modifier wins over the plain rows.
        # Keep the upstream ordering (chord -> custom -> default) and the same
        # Modifier arms; the overlay only scopes the rows to the console.
        new_controls = new_controls.replace(
            "    physical: Btn,\n    buttons: &[GameButton],",
            "    physical: Btn,\n    held: &[Btn],\n    buttons: &[GameButton],",
        )
        chord = (
            "    let chord = |button: GameButton| {\n"
            "        let binding = controls.game(button)?;\n"
            "        if device_btn(binding.button) != physical {\n"
            "            return None;\n"
            "        }\n"
            "        let armed = match binding.modifier? {\n"
            "            Modifier::Button(first) => {\n"
            "                let first = device_btn(first);\n"
            "                first != physical && held.contains(&first)\n"
            "            }\n"
            "            Modifier::Select => {\n"
            "                physical != Btn::Select && held.contains(&Btn::Select)\n"
            "            }\n"
            "            Modifier::Menu => false,\n"
            "        };\n"
            "        armed.then(|| game_btn(button))\n"
            "    };\n"
        )
        new_controls = new_controls.replace(
            "    buttons\n        .iter()\n        .copied()\n        .find_map(|button| matches(button, true))",
            chord
            + "    buttons\n        .iter()\n        .copied()\n        .find_map(chord)\n"
            "        .or_else(|| {\n"
            "            buttons\n"
            "                .iter()\n"
            "                .copied()\n"
            "                .find_map(|button| matches(button, true))\n"
            "        })",
        )

    text = text[:controls_start] + new_controls + text[controls_end:]

    method_start = text.find("    pub fn feed_with(")
    impl_end = text.find("\n}\n\n#[cfg(test)]", method_start)
    if method_start < 0 or impl_end < 0:
        raise RuntimeError("cannot isolate pinned Remap::feed_with implementation")
    new_methods = r"""    pub fn held_count(&self) -> usize {
        self.held.iter().flatten().count()
    }

    /// Clear held-key bookkeeping when the owning input session is torn down.
    pub fn reset(&mut self) {
        self.held = [None; MAX_TRACKED_BUTTONS];
    }

    /// Preserve the full cross-platform controls map for legacy callers.
    pub fn feed_with(
        &mut self,
        event: RawEvent,
        layout: ButtonLayout,
        controls: &Controls,
    ) -> Option<RawEvent> {
        self.feed_with_buttons(event, layout, controls, &GameButton::CONFIGURED)
    }

    /// Use only the game-button rows supported by the active console.
    ///
    /// Session caches the platform once per input batch, then uses this method
    /// so dormant SFC/MD X/Y rows cannot capture GBA/GB/GBC physical buttons.
    pub fn feed_with_platform(
        &mut self,
        event: RawEvent,
        layout: ButtonLayout,
        controls: &Controls,
        platform: Platform,
    ) -> Option<RawEvent> {
        self.feed_with_buttons(event, layout, controls, GameButton::of(platform))
    }

    fn feed_with_buttons(
        &mut self,
        event: RawEvent,
        layout: ButtonLayout,
        controls: &Controls,
        buttons: &[GameButton],
    ) -> Option<RawEvent> {
        let (RawEvent::Down(key) | RawEvent::Up(key)) = event;
        let custom = if controls == &Controls::default() {
            None
        } else {
            h700_controls_map(controls, key, buttons)
        };
        if custom.is_none()
            && !matches!(key, Btn::X | Btn::Y | Btn::L1 | Btn::R1 | Btn::L2 | Btn::R2)
        {
            return Some(event);
        }
        match event {
            RawEvent::Down(physical) => {
                if self.held.iter().flatten().any(|(p, _)| *p == physical) {
                    return None;
                }
                let logical = custom.unwrap_or(match (layout, physical) {
                    (ButtonLayout::SwapShoulders | ButtonLayout::Both, Btn::L1) => Btn::L2,
                    (ButtonLayout::SwapShoulders | ButtonLayout::Both, Btn::R1) => Btn::R2,
                    (ButtonLayout::SwapShoulders | ButtonLayout::Both, Btn::L2) => Btn::L1,
                    (ButtonLayout::SwapShoulders | ButtonLayout::Both, Btn::R2) => Btn::R1,
                    (ButtonLayout::XyShoulders | ButtonLayout::Both, Btn::X) => Btn::L1,
                    (ButtonLayout::XyShoulders | ButtonLayout::Both, Btn::Y) => Btn::R1,
                    _ => physical,
                });
                let already = self.held.iter().flatten().any(|(_, l)| *l == logical);
                let Some(slot) = self.held.iter_mut().find(|slot| slot.is_none()) else {
                    // Fail closed rather than emit an unmatched Down.
                    return None;
                };
                *slot = Some((physical, logical));
                (!already).then_some(RawEvent::Down(logical))
            }
            RawEvent::Up(physical) => {
                let index = self.held.iter().position(
                    |entry| matches!(entry, Some((key, _)) if *key == physical)
                )?;
                let (_, logical) = self.held[index].take()?;
                (!self.held.iter().flatten().any(|(_, l)| *l == logical))
                    .then_some(RawEvent::Up(logical))
            }
        }
    }"""
    if has_held:
        # Pass the currently held physical keys so the chord rule can arm.
        new_methods = new_methods.replace(
            "        let custom = if controls == &Controls::default() {\n"
            "            None\n"
            "        } else {\n"
            "            h700_controls_map(controls, key, buttons)\n"
            "        };",
            "        let mut held_keys = [Btn::A; MAX_TRACKED_BUTTONS];\n"
            "        let mut held_len = 0usize;\n"
            "        for entry in self.held.iter().flatten() {\n"
            "            held_keys[held_len] = entry.0;\n"
            "            held_len += 1;\n"
            "        }\n"
            "        let custom = if controls == &Controls::default() {\n"
            "            None\n"
            "        } else {\n"
            "            h700_controls_map(controls, key, &held_keys[..held_len], buttons)\n"
            "        };",
        )

    text = text[:method_start] + new_methods + text[impl_end:]

    tests = r"""

#[cfg(test)]
mod h700_platform_remap_tests {
    use super::{Remap, MAX_TRACKED_BUTTONS};
    use slot_input::{Btn, RawEvent};
    use slot_model::Platform;
    use slot_store::{Binding, ButtonLayout, Controls, Device, GameButton};

    #[test]
    fn h700_gba_ignores_legacy_sfc_xy_rows() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::X, Binding::plain(Device::A));
        controls.set_game(GameButton::Y, Binding::plain(Device::B));

        let mut h700 = Remap::default();
        assert_eq!(
            h700.feed_with_platform(
                RawEvent::Down(Btn::A),
                ButtonLayout::Off,
                &controls,
                Platform::Gba,
            ),
            Some(RawEvent::Down(Btn::A)),
        );
        assert_eq!(
            h700.feed_with_platform(
                RawEvent::Up(Btn::A),
                ButtonLayout::Off,
                &controls,
                Platform::Gba,
            ),
            Some(RawEvent::Up(Btn::A)),
        );
        assert_eq!(
            h700.feed_with_platform(
                RawEvent::Down(Btn::B),
                ButtonLayout::Off,
                &controls,
                Platform::Gba,
            ),
            Some(RawEvent::Down(Btn::B)),
        );

        // Keep the legacy all-row API stable for non-session callers.
        let mut legacy = Remap::default();
        assert_eq!(
            legacy.feed_with(RawEvent::Down(Btn::A), ButtonLayout::Off, &controls),
            Some(RawEvent::Down(Btn::X)),
        );
    }

    #[test]
    fn fixed_storage_tracks_all_fourteen_device_keys_and_pairs_releases() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::A, Binding::plain(Device::B));
        controls.set_game(GameButton::B, Binding::plain(Device::A));
        let mut remap = Remap::default();
        let keys = [
            Btn::Up, Btn::Down, Btn::Left, Btn::Right,
            Btn::A, Btn::B, Btn::X, Btn::Y,
            Btn::L1, Btn::R1, Btn::L2, Btn::R2,
            Btn::Select, Btn::Start,
        ];

        for key in keys {
            let logical = match key {
                Btn::A => Btn::B,
                Btn::B => Btn::A,
                other => other,
            };
            assert_eq!(
                remap.feed_with_platform(
                    RawEvent::Down(key),
                    ButtonLayout::Off,
                    &controls,
                    Platform::Gba,
                ),
                Some(RawEvent::Down(logical)),
            );
        }
        assert_eq!(remap.held_count(), MAX_TRACKED_BUTTONS);
        assert_eq!(
            remap.feed_with_platform(
                RawEvent::Down(Btn::A),
                ButtonLayout::Off,
                &controls,
                Platform::Gba,
            ),
            None,
            "duplicate physical Down must not consume another slot",
        );
        assert_eq!(remap.held_count(), MAX_TRACKED_BUTTONS);

        for key in keys {
            let logical = match key {
                Btn::A => Btn::B,
                Btn::B => Btn::A,
                other => other,
            };
            assert_eq!(
                remap.feed_with_platform(
                    RawEvent::Up(key),
                    ButtonLayout::Off,
                    &controls,
                    Platform::Gba,
                ),
                Some(RawEvent::Up(logical)),
            );
        }
        assert_eq!(remap.held_count(), 0);
        assert_eq!(
            remap.feed_with_platform(
                RawEvent::Up(Btn::A),
                ButtonLayout::Off,
                &controls,
                Platform::Gba,
            ),
            None,
            "unmatched release must not synthesize an Up",
        );
        remap.reset();
        assert_eq!(remap.held_count(), 0);
    }

    #[test]
    fn h700_game_boy_ignores_legacy_x_and_shoulder_rows() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::X, Binding::plain(Device::A));
        controls.set_game(GameButton::L, Binding::plain(Device::B));

        let mut remap = Remap::default();
        assert_eq!(
            remap.feed_with_platform(
                RawEvent::Down(Btn::A),
                ButtonLayout::Off,
                &controls,
                Platform::Gbc,
            ),
            Some(RawEvent::Down(Btn::A)),
        );
        assert_eq!(
            remap.feed_with_platform(
                RawEvent::Up(Btn::A),
                ButtonLayout::Off,
                &controls,
                Platform::Gbc,
            ),
            Some(RawEvent::Up(Btn::A)),
        );
        assert_eq!(
            remap.feed_with_platform(
                RawEvent::Down(Btn::B),
                ButtonLayout::Off,
                &controls,
                Platform::Gbc,
            ),
            Some(RawEvent::Down(Btn::B)),
        );
        assert_eq!(
            remap.feed_with_platform(
                RawEvent::Up(Btn::B),
                ButtonLayout::Off,
                &controls,
                Platform::Gbc,
            ),
            Some(RawEvent::Up(Btn::B)),
        );
        assert_eq!(
            remap.feed_with_platform(
                RawEvent::Down(Btn::L1),
                ButtonLayout::Off,
                &controls,
                Platform::Gbc,
            ),
            Some(RawEvent::Down(Btn::L1)),
        );
        assert_eq!(
            remap.feed_with_platform(
                RawEvent::Up(Btn::L1),
                ButtonLayout::Off,
                &controls,
                Platform::Gbc,
            ),
            Some(RawEvent::Up(Btn::L1)),
        );
    }
}
"""
    if has_held:
        # Chord behaviour only exists on snapshots whose controls_map takes a
        # held slice, so the case is injected with the same shape gate.
        tests += r"""

#[cfg(test)]
mod h700_chord_tests {
    use super::Remap;
    use slot_input::{Btn, RawEvent};
    use slot_store::{Binding, ButtonLayout, Controls, Device, GameButton, Modifier};

    #[test]
    fn h700_chord_wins_over_the_plain_row() {
        let mut controls = Controls::default();
        controls.set_game(
            GameButton::A,
            Binding::with(Modifier::Button(Device::L1), Device::B),
        );

        let mut chord = Remap::default();
        assert_eq!(
            chord.feed_with(RawEvent::Down(Btn::L1), ButtonLayout::Off, &controls),
            Some(RawEvent::Down(Btn::L1)),
        );
        assert_eq!(
            chord.feed_with(RawEvent::Down(Btn::B), ButtonLayout::Off, &controls),
            Some(RawEvent::Down(Btn::A)),
            "holding L1 must arm the chord binding",
        );
        assert_eq!(
            chord.feed_with(RawEvent::Up(Btn::B), ButtonLayout::Off, &controls),
            Some(RawEvent::Up(Btn::A)),
        );
        assert_eq!(
            chord.feed_with(RawEvent::Up(Btn::L1), ButtonLayout::Off, &controls),
            Some(RawEvent::Up(Btn::L1)),
        );

        let mut plain = Remap::default();
        assert_eq!(
            plain.feed_with(RawEvent::Down(Btn::B), ButtonLayout::Off, &controls),
            Some(RawEvent::Down(Btn::B)),
            "the chord must stay dormant while its modifier is not held",
        );
    }
}
"""
    if "mod h700_platform_remap_tests" in text:
        raise RuntimeError("H700 platform remap tests already injected")
    text += tests
    path.write_text(text, encoding="utf-8")


def patch_session(source: Path) -> None:
    path = source / "crates/slot/src/session.rs"
    text = path.read_text(encoding="utf-8")

    # Reuse bounded-at-startup buffers for the normal 17-key device workload.
    field_anchor = "    gestures: Gestures,\n"
    text = replace_once(
        text,
        field_anchor,
        field_anchor + "    feed_actions: Vec<Action>,\n",
        "reusable Session action buffer field",
    )
    init_anchor = "            gestures: Gestures::new(),\n"
    text = replace_once(
        text,
        init_anchor,
        init_anchor + "            feed_actions: Vec::with_capacity(64),\n",
        "reusable Session action buffer initializer",
    )
    text = replace_once(
        text,
        "            pressed: Vec::new(),\n",
        "            pressed: Vec::with_capacity(20),\n",
        "Session pressed-key reserve",
    )
    text = replace_once(
        text,
        "            custom_held: Vec::new(),\n",
        "            custom_held: Vec::with_capacity(20),\n",
        "Session custom-shortcut reserve",
    )

    feed_start = text.find("    pub fn feed(")
    feed_end = text.find("    fn sync_pad", feed_start)
    if feed_start < 0 or feed_end < 0:
        raise RuntimeError("cannot isolate pinned Session::feed")
    feed = text[feed_start:feed_end]

    feed = replace_once(
        feed,
        "        let mut actions = Vec::new();\n",
        "        let mut actions = core::mem::take(&mut self.feed_actions);\n"
        "        actions.clear();\n"
        "        // The app phase cannot change until queued actions are applied below.\n"
        "        let platform = self.app.platform();\n",
        "Session reusable action buffer and platform snapshot",
    )
    feed = replace_once(
        feed,
        "matches!(self.app.platform(), Platform::Md | Platform::Sfc)",
        "matches!(platform, Platform::Md | Platform::Sfc)",
        "Session display chord platform",
    )
    # 1.0.49 passes &self.controls; 1.1.15 passes a local &controls chosen by
    # fallback_only(). Capture whatever expression is there and add the
    # platform argument.
    call = re.search(r"self\.remap\.feed_with\(ev, layout, &([A-Za-z0-9_.]+)\)", feed)
    if call is None:
        raise RuntimeError("cannot isolate Session remapper call")
    feed = (
        feed[: call.start()]
        + "self.remap.feed_with_platform(ev, layout, &"
        + call.group(1)
        + ", platform)"
        + feed[call.end() :]
    )
    # Gestures::feed_into/tick_into are this project's zero-allocation additions
    # to the pinned snapshot. A snapshot without them keeps the upstream
    # Vec-extending calls, and the action buffer is still reused below.
    if tree_has(source, "fn feed_into"):
        feed = replace_once(
            feed,
            "actions.extend(self.gestures.feed(ev, now));",
            "self.gestures.feed_into(ev, now, &mut actions);",
            "Session allocation-reusing gesture feed",
        )
        feed = replace_once(
            feed,
            "actions.extend(self.gestures.tick(now));",
            "self.gestures.tick_into(now, &mut actions);",
            "Session allocation-reusing gesture tick",
        )
    else:
        print("NOTE: Gestures::feed_into/tick_into absent; keeping upstream calls")
    feed = replace_once(
        feed,
        "        for action in actions {\n            self.act(action);\n        }",
        "        for action in actions.drain(..) {\n            self.act(action);\n        }\n"
        "        self.feed_actions = actions;",
        "Session action buffer reuse",
    )
    text = text[:feed_start] + feed + text[feed_end:]
    path.write_text(text, encoding="utf-8")

def report_shape(source: Path) -> int:
    """Read-only: say which anchors the patcher would use, change nothing."""
    if not source.is_dir():
        raise RuntimeError("source must be a directory")
    snapshot = run_git(source, "rev-parse", "HEAD")
    path = source / "crates/slot/src/input/remap.rs"
    if not path.is_file():
        raise RuntimeError("remap.rs missing")
    text = path.read_text(encoding="utf-8")

    problems = []
    import_match = re.search(r"^use slot_store::\{([^}]*)\};\n", text, re.MULTILINE)
    if import_match is None:
        problems.append("no slot_store import")
        symbols = []
        extras = []
    else:
        symbols = [s.strip() for s in import_match.group(1).split(",") if s.strip()]
        extras = [s for s in symbols if s not in
                  ("ButtonLayout", "Controls", "Device", "GameButton")]
    upstream = re.search(r"^fn controls_map\(([^)]*)\)", text, re.MULTILINE)
    if upstream is None:
        problems.append("no upstream controls_map")
        signature = "<none>"
    else:
        signature = upstream.group(1)
    if text.find("\n\nimpl Remap") < 0:
        problems.append("no impl Remap boundary")
    if text.find("    pub fn feed_with(") < 0:
        problems.append("no Remap::feed_with")

    print(f"snapshot           : {snapshot}")
    print(f"pinned baseline    : {'yes' if snapshot == PINNED_SNAPSHOT else 'no'}")
    print(f"import symbols     : {', '.join(symbols) if symbols else '<none>'}")
    print(f"import extras kept : {', '.join(extras) if extras else '<none>'}")
    print(f"upstream signature : fn controls_map({signature})")
    print("injected name      : h700_controls_map (arity-independent)")
    if problems:
        for item in problems:
            print(f"MISSING: {item}")
        return 3
    print("SHAPE OK: the patcher can apply to this snapshot")
    return 0


def apply(source: Path, allow_unpinned: bool = False) -> None:
    if not source.is_dir():
        raise RuntimeError("source must be a directory")
    snapshot = run_git(source, "rev-parse", "HEAD")
    if snapshot != PINNED_SNAPSHOT:
        if not allow_unpinned:
            raise RuntimeError(
                f"refusing source drift: expected {PINNED_SNAPSHOT}, got {snapshot}"
            )
        print(
            f"WARNING: applying to unpinned snapshot {snapshot} "
            f"(pinned baseline is {PINNED_SNAPSHOT})"
        )

    patch_remapper(source)
    patch_session(source)
    changed = run_git(
        source,
        "status",
        "--short",
        "--",
        "crates/slot/src/input/remap.rs",
        "crates/slot/src/session.rs",
    )
    if not changed:
        raise RuntimeError("platform remap overlay produced no changes")
    run_git(
        source,
        "diff",
        "--check",
        "--",
        "crates/slot/src/input/remap.rs",
        "crates/slot/src/session.rs",
    )
    print("Applied platform-scoped remapping to the isolated Linkslot 1.0.49 Session:")
    print(changed)
    print("Session retains its single Remap -> Gestures -> Action pipeline.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument(
        "--report-shape",
        action="store_true",
        help="print the detected anchors and exit without modifying the source",
    )
    parser.add_argument(
        "--allow-unpinned",
        action="store_true",
        help="patch a snapshot other than the pinned baseline (check lane only)",
    )
    args = parser.parse_args()
    if args.report_shape:
        raise SystemExit(report_shape(args.source))
    apply(args.source, allow_unpinned=args.allow_unpinned)


if __name__ == "__main__":
    main()
