#!/usr/bin/env python3
"""Decode the pinned RG34XX TOC1 DTB and report vendor LED properties.

Host-only parser. It never accesses a device or writes target media.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

EXPECTED_SHA256 = "c28c87380ffab00148bf4dc457e70b8c6c576470dcfbc53df64addddf89603a1"
PROPERTIES = ("work_led", "low_pwr_led")

def parse_cells(value: str) -> list[int]:
    return [int(token.rstrip(","), 0) for token in value.split() if token.rstrip(",")]

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dtb", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expected-sha256", default=EXPECTED_SHA256)
    args = parser.parse_args()
    raw = args.dtb.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if args.expected_sha256 and actual_sha != args.expected_sha256:
        raise SystemExit(f"DTB SHA-256 mismatch: {actual_sha}")
    decoded = subprocess.run(
        ["dtc", "-I", "dtb", "-O", "dts", str(args.dtb)],
        check=True, capture_output=True, text=True,
    ).stdout
    found = {}
    for prop in PROPERTIES:
        matches = re.findall(r"(?m)^\s*" + re.escape(prop) + r"\s*=\s*<([^>]+)>;", decoded)
        found[prop] = [parse_cells(match) for match in matches]
    result = {
        "format": "rg34xx-target-dtb-led-audit-v1",
        "dtb_sha256": actual_sha,
        "dtb_size": len(raw),
        "properties": found,
        "interpretation": {
            "work_led": "present" if found["work_led"] else "not-declared-in-decoded-dtb",
            "low_pwr_led": "present" if found["low_pwr_led"] else "not-declared-in-decoded-dtb",
        },
        "limitations": [
            "A missing vendor property does not disprove a GPIO consumer configured by another boot stage or kernel code.",
            "A present vendor property identifies a pin tuple, not optical identity, polarity, electrical routing, or BL33 access permission.",
            "This is offline decoding of the pinned inventory artifact, not a live device read.",
        ],
    }
    rendered = json.dumps(result, indent=2) + "\n"
    print(rendered, end="")
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
