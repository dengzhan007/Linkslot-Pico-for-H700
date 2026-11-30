#!/usr/bin/env python3
"""Byte-exact, host-only capsule delta reporter.

This tool does not infer which changed bytes are safe. It emits every changed
offset and contiguous range so a separately reviewed policy can classify them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def changed_ranges(reference: bytes, candidate: bytes) -> list[dict[str, Any]]:
    if len(reference) != len(candidate):
        raise ValueError(
            f"capsule length mismatch: reference={len(reference)} candidate={len(candidate)}"
        )
    offsets = [i for i, (a, b) in enumerate(zip(reference, candidate)) if a != b]
    ranges: list[dict[str, Any]] = []
    for offset in offsets:
        if not ranges or offset != ranges[-1]["end"]:
            ranges.append({"start": offset, "end": offset + 1, "count": 1})
        else:
            ranges[-1]["end"] = offset + 1
            ranges[-1]["count"] += 1
    for item in ranges:
        start, end = item["start"], item["end"]
        item["reference_hex"] = reference[start:end].hex()
        item["candidate_hex"] = candidate[start:end].hex()
    return ranges


def build_report(reference: bytes, candidate: bytes) -> dict[str, Any]:
    ranges = changed_ranges(reference, candidate)
    return {
        "format": "linkslot-capsule-delta-v1",
        "reference_bytes": len(reference),
        "candidate_bytes": len(candidate),
        "reference_sha256": sha256(reference),
        "candidate_sha256": sha256(candidate),
        "byte_exact_match": reference == candidate,
        "different_byte_count": sum(item["count"] for item in ranges),
        "different_range_count": len(ranges),
        "changed_ranges": ranges,
        "classification": "UNCLASSIFIED",
        "acceptance": "NOT_EVALUATED",
        "hardware_qualified": False,
        "installable": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    reference = args.reference.read_bytes()
    candidate = args.candidate.read_bytes()
    report = build_report(reference, candidate)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\\n")
    print(json.dumps({k: v for k, v in report.items() if k != "changed_ranges"}, indent=2))
    for item in report["changed_ranges"]:
        print(
            f"0x{item['start']:08x}-0x{item['end'] - 1:08x} "
            f"({item['count']} B): {item['reference_hex']} -> {item['candidate_hex']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
