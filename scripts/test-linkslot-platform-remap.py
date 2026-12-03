#!/usr/bin/env python3
"""Guard the pinned Linkslot Session's platform-scoped remap integration."""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

SNAPSHOT_PIN_FILE = Path(__file__).resolve().parents[1] / "integration/linkslot/upstream-snapshot.sha"
PINNED_SNAPSHOT = SNAPSHOT_PIN_FILE.read_text(encoding="ascii").strip()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")


def git(source: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(source), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return result.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args()
    source = args.source
    require(source.is_dir(), "pinned source directory missing")
    require(
        git(source, "rev-parse", "HEAD") == PINNED_SNAPSHOT,
        "source is not the centralized immutable Linkslot 1.0.49 snapshot",
    )

    remap_path = source / "crates/slot/src/input/remap.rs"
    session_path = source / "crates/slot/src/session.rs"
    require(remap_path.is_file(), "Linkslot remap.rs missing")
    require(session_path.is_file(), "Linkslot session.rs missing")
    remap = remap_path.read_text(encoding="utf-8")
    session = session_path.read_text(encoding="utf-8")

    require("use slot_model::Platform;" in remap, "platform type import missing")
    require("pub const MAX_TRACKED_BUTTONS: usize = 14;" in remap,
            "fixed Device key capacity is missing")
    require("held: [Option<(Btn, Btn)>; MAX_TRACKED_BUTTONS]" in remap,
            "Remap held state must use a fixed 14-slot array")
    remap_core = remap.split("#[cfg(test)]", 1)[0]
    require("Vec<" not in remap_core and ".push((" not in remap_core and ".remove(" not in remap_core,
            "Remap hot path must not grow or remove from a heap Vec")
    require("pub fn held_count(&self) -> usize" in remap_core,
            "fixed held-slot inspection helper missing")
    require("fn h700_controls_map(" in remap_core,
            "overlay controls map is not arity-independent")
    require("fn controls_map(" not in remap_core,
            "upstream controls_map must be replaced, not left beside the overlay")

    require("feed_actions: Vec<Action>" in session,
            "Session reusable action buffer field missing")
    require("feed_actions: Vec::with_capacity(64)" in session,
            "Session action buffer must be preallocated")
    require(session.count("Vec::with_capacity(20)") >= 2,
            "pressed/custom-held tracking buffers must be preallocated")
    feed_start = session.find("pub fn feed(")
    feed_end = session.find("fn sync_pad", feed_start)
    require(feed_start >= 0 and feed_end > feed_start, "cannot isolate Session::feed")
    feed_body = session[feed_start:feed_end]
    require("core::mem::take(&mut self.feed_actions)" in feed_body,
            "Session feed does not reuse its action buffer")
    require("self.gestures.feed_into(ev, now, &mut actions)" in feed_body,
            "Session still materializes a temporary Vec per gesture feed")
    require("self.gestures.tick_into(now, &mut actions)" in feed_body,
            "Session still materializes a temporary Vec for gesture tick")
    require("for action in actions.drain(..)" in feed_body and "self.feed_actions = actions;" in feed_body,
            "Session does not return the reusable action buffer after dispatch")
    require("self.gestures.feed(ev, now)" not in feed_body and "self.gestures.tick(now)" not in feed_body,
            "allocating Gesture wrappers remain in Session::feed")
    require("pub fn feed_with_platform(" in remap, "platform-aware Remap API missing")
    require("GameButton::of(platform)" in remap, "Remap does not use the platform row allowlist")
    require(
        "self.feed_with_buttons(event, layout, controls, &GameButton::CONFIGURED)"
        in remap,
        "legacy all-platform feed_with API changed",
    )
    normalized_remap = "".join(remap.split())
    require(
        "buttons.iter()" in normalized_remap,
        "platform-aware mapping does not iterate selected rows",
    )
    require("mod h700_platform_remap_tests" in remap, "H700 remap regressions missing")

    feed_start = session.find("pub fn feed(")
    feed_end = session.find("fn sync_pad", feed_start)
    require(feed_start >= 0 and feed_end > feed_start, "cannot isolate Session::feed")
    feed = session[feed_start:feed_end]
    platform_at = feed.find("let platform = self.app.platform();")
    loop_at = feed.find("for ev in events")
    remap_at = feed.find("self.remap.feed_with_platform(ev, layout, &self.controls, platform)")
    require(platform_at >= 0 and loop_at > platform_at,
            "Session must snapshot platform once before processing this batch")
    require(remap_at > loop_at, "Session does not route raw events through platform-aware Remap")
    require("self.remap.feed_with(ev, layout, &self.controls)" not in feed,
            "old unscoped remapper call remains in Session")
    require("matches!(platform, Platform::Md | Platform::Sfc)" in feed,
            "existing display chord platform handling no longer shares the cached platform")

    print("PASS: pinned Linkslot Session snapshots its active platform once per input batch")
    print("PASS: Session uses GameButton::of(platform) before the existing Gestures pipeline")
    print("PASS: generic Remap::feed_with keeps full CONFIGURED-row compatibility")


if __name__ == "__main__":
    main()
