#!/usr/bin/env python3
"""Guard the no-intermediate-Vec H700 InputSource path into Linkslot Session."""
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

    paths = {
        "raw": source / "crates/slot-input/src/raw.rs",
        "h700": source / "crates/slot-input/src/h700.rs",
        "frontend": source / "crates/slot/src/frontend.rs",
        "device": source / "crates/slot/src/input/device.rs",
    }
    for name, path in paths.items():
        require(path.is_file(), f"missing overlaid {name} source: {path}")
    raw = paths["raw"].read_text(encoding="utf-8")
    h700 = paths["h700"].read_text(encoding="utf-8")
    frontend = paths["frontend"].read_text(encoding="utf-8")
    device = paths["device"].read_text(encoding="utf-8")

    require("fn poll_into(&mut self, now: Millis, output: &mut Vec<RawEvent>)" in raw,
            "InputSource caller-buffer method missing")
    require("output.extend(self.poll(now));" in raw,
            "InputSource backwards-compatible default implementation missing")

    h700_start = h700.find("impl InputSource for H700InputSource")
    h700_end = h700.find("\n}\n\n/// Complete C-input", h700_start)
    require(h700_start >= 0 and h700_end > h700_start,
            "cannot isolate H700InputSource InputSource impl")
    h700_impl = h700[h700_start:h700_end]
    poll_into_at = h700_impl.find("fn poll_into(")
    require(poll_into_at >= 0, "H700InputSource poll_into override missing")
    h700_poll_into = h700_impl[poll_into_at:]
    require("self.drain_into(&mut events)" in h700_poll_into
            and "output.extend_from_slice(&events[..count])" in h700_poll_into,
            "H700 poll_into must use fixed stack storage and drain_into")
    require(".to_vec()" not in h700_poll_into,
            "H700 poll_into must not materialize an intermediate Vec")

    require("input_events: Vec<RawEvent>" in frontend,
            "Frontend reusable raw-event buffer field missing")
    require("input_events: Vec::with_capacity(64)" in frontend,
            "Frontend raw-event buffer must be preallocated")
    advance_start = frontend.find("pub fn advance(")
    advance_end = frontend.find("pub fn app(", advance_start)
    require(advance_start >= 0 and advance_end > advance_start,
            "cannot isolate Frontend::advance")
    advance = frontend[advance_start:advance_end]
    require("self.input_events.clear()" in advance
            and "input.poll_into(now, &mut self.input_events)" in advance
            and "self.session.feed(self.input_events.drain(..), now)" in advance,
            "Frontend::advance does not reuse/passthrough caller-owned raw events")
    at_start = frontend.find("pub fn advance_at(")
    at_end = frontend.find("fn now(", at_start)
    require(at_start >= 0 and at_end > at_start, "cannot isolate Frontend::advance_at")
    advance_at = frontend[at_start:at_end]
    require("input.poll_into(now, &mut self.input_events)" in advance_at
            and "self.session.feed(self.input_events.drain(..), now)" in advance_at,
            "Frontend::advance_at does not use poll_into")

    device_start = device.find("impl InputSource for DeviceInput")
    device_end = device.find("\n}\n\nfn find_hall", device_start)
    require(device_start >= 0 and device_end > device_start,
            "cannot isolate DeviceInput InputSource impl")
    device_impl = device[device_start:device_end]
    require("fn poll_into(&mut self, now: Millis, output: &mut Vec<RawEvent>)" in device_impl
            and "output.append(&mut *pending)" in device_impl,
            "host DeviceInput must retain its producer Vec allocation")

    require("H700GestureInput" not in frontend,
            "Frontend must not insert the standalone H700 gesture pipeline")
    require("self.session.feed(self.input_events.drain(..), now)" in advance,
            "raw events no longer reach the existing Session::feed pipeline")

    print("PASS: H700 C input edges append into the Frontend-owned reusable raw-event Vec")
    print("PASS: H700 path uses fixed stack storage and does not call to_vec()")
    print("PASS: Frontend still sends raw edges into the single Session::feed pipeline")
    print("PASS: host DeviceInput retains its producer Vec allocation")


if __name__ == "__main__":
    main()
