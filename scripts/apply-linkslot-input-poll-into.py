#!/usr/bin/env python3
"""Wire bounded raw InputSource batches into the pinned Linkslot Frontend."""
from __future__ import annotations

import argparse
import os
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


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected one patch anchor, found {count}")
    return text.replace(old, new, 1)


def patch_frontend(source: Path) -> None:
    path = source / "crates/slot/src/frontend.rs"
    text = path.read_text(encoding="utf-8")

    import_anchor = "use slot_input::{InputSource, Millis};\n"
    text = replace_once(
        text,
        import_anchor,
        "use slot_input::{InputSource, Millis, RawEvent};\n",
        "Frontend RawEvent import",
    )
    field_anchor = "    session: Session,\n"
    text = replace_once(
        text,
        field_anchor,
        field_anchor + "    input_events: Vec<RawEvent>,\n",
        "Frontend reusable input buffer field",
    )
    init_anchor = "            session,\n            start: now,\n"
    text = replace_once(
        text,
        init_anchor,
        "            session,\n"
        "            input_events: Vec::with_capacity(64),\n"
        "            start: now,\n",
        "Frontend reusable input buffer initializer",
    )

    advance_old = """    pub fn advance(&mut self, input: &mut dyn InputSource) {
        let now = self.now();
        let events = input.poll(now);
        if self.rebuild.is_some() {
            return;
        }
        self.session.feed(events, now);
        let dt = self.last.elapsed().as_secs_f32().min(0.05);
        self.last = Instant::now();
        self.session.update(dt);
    }"""
    advance_new = """    pub fn advance(&mut self, input: &mut dyn InputSource) {
        let now = self.now();
        self.input_events.clear();
        input.poll_into(now, &mut self.input_events);
        if self.rebuild.is_some() {
            return;
        }
        self.session.feed(self.input_events.drain(..), now);
        let dt = self.last.elapsed().as_secs_f32().min(0.05);
        self.last = Instant::now();
        self.session.update(dt);
    }"""
    text = replace_once(text, advance_old, advance_new, "Frontend::advance poll_into")

    advance_at_old = """    pub fn advance_at(&mut self, input: &mut dyn InputSource, now: Millis, dt: f32) {
        let events = input.poll(now);
        self.session.feed(events, now);
        self.session.update(dt.clamp(0.0, 0.05));
    }"""
    advance_at_new = """    pub fn advance_at(&mut self, input: &mut dyn InputSource, now: Millis, dt: f32) {
        self.input_events.clear();
        input.poll_into(now, &mut self.input_events);
        self.session.feed(self.input_events.drain(..), now);
        self.session.update(dt.clamp(0.0, 0.05));
    }"""
    text = replace_once(text, advance_at_old, advance_at_new, "Frontend::advance_at poll_into")
    path.write_text(text, encoding="utf-8")


def patch_device_input(source: Path) -> None:
    path = source / "crates/slot/src/input/device.rs"
    text = path.read_text(encoding="utf-8")
    old = """impl InputSource for DeviceInput {
    fn poll(&mut self, now: Millis) -> Vec<RawEvent> {
        let mut out = std::mem::take(&mut *self.pending.lock().unwrap_or_else(|e| e.into_inner()));
        if self.hall.is_some() && now >= self.next_lid_poll {
            self.next_lid_poll = now + LID_POLL_MS;
            if let Some(shut) = self.read_lid() {
                if self.lid_shut != Some(shut) {
                    self.lid_shut = Some(shut);
                    out.push(if shut {
                        RawEvent::Down(Btn::Lid)
                    } else {
                        RawEvent::Up(Btn::Lid)
                    });
                }
            }
        }
        out
    }
}"""
    new = """impl InputSource for DeviceInput {
    fn poll(&mut self, now: Millis) -> Vec<RawEvent> {
        let mut out = Vec::with_capacity(32);
        self.poll_into(now, &mut out);
        out
    }

    fn poll_into(&mut self, now: Millis, output: &mut Vec<RawEvent>) {
        {
            let mut pending = self.pending.lock().unwrap_or_else(|e| e.into_inner());
            // Move events while keeping the producer queue's allocation alive.
            output.append(&mut *pending);
        }
        if self.hall.is_some() && now >= self.next_lid_poll {
            self.next_lid_poll = now + LID_POLL_MS;
            if let Some(shut) = self.read_lid() {
                if self.lid_shut != Some(shut) {
                    self.lid_shut = Some(shut);
                    output.push(if shut {
                        RawEvent::Down(Btn::Lid)
                    } else {
                        RawEvent::Up(Btn::Lid)
                    });
                }
            }
        }
    }
}"""
    text = replace_once(text, old, new, "DeviceInput poll_into")
    path.write_text(text, encoding="utf-8")


def apply(source: Path) -> None:
    if not source.is_dir():
        raise RuntimeError("source must be a directory")
    snapshot = run_git(source, "rev-parse", "HEAD")
    if snapshot != PINNED_SNAPSHOT:
        if os.environ.get("H700_LINKSLOT_ALLOW_UNPINNED") != "1":
            raise RuntimeError(
                f"refusing source drift: expected {PINNED_SNAPSHOT}, got {snapshot}"
            )
        print(f"WARNING: unpinned snapshot {snapshot} (probe mode)")
    patch_frontend(source)
    patch_device_input(source)
    paths = ["crates/slot/src/frontend.rs", "crates/slot/src/input/device.rs"]
    changed = run_git(source, "status", "--short", "--", *paths)
    if not changed:
        raise RuntimeError("input poll_into overlay produced no source changes")
    run_git(source, "diff", "--check", "--", *paths)
    print("Applied reusable InputSource batches to the pinned Linkslot Frontend:")
    print(changed)
    print("Raw events still enter the single Session::feed Remap -> Gestures -> Action pipeline.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args()
    apply(args.source)


if __name__ == "__main__":
    main()
