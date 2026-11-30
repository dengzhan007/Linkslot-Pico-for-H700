#!/usr/bin/env python3
"""Deterministic tests for scripts/audit-capsule-delta.py."""
import importlib.util
import tempfile
from pathlib import Path

MODULE = Path(__file__).with_name("audit-capsule-delta.py")
spec = importlib.util.spec_from_file_location("capsule_delta", MODULE)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)


def main() -> None:
    reference = bytes(range(32))
    candidate = bytearray(reference)
    candidate[2] ^= 0xFF
    candidate[3] ^= 0xFF
    candidate[9] ^= 0x01
    candidate[31] ^= 0x80
    report = module.build_report(reference, bytes(candidate))
    assert report["different_byte_count"] == 4
    assert report["different_range_count"] == 3
    assert report["changed_ranges"] == [
        {
            "start": 2, "end": 4, "count": 2,
            "reference_hex": "0203", "candidate_hex": "fdfc",
        },
        {
            "start": 9, "end": 10, "count": 1,
            "reference_hex": "09", "candidate_hex": "08",
        },
        {
            "start": 31, "end": 32, "count": 1,
            "reference_hex": "1f", "candidate_hex": "9f",
        },
    ]
    assert report["classification"] == "UNCLASSIFIED"
    assert report["acceptance"] == "NOT_EVALUATED"
    try:
        module.changed_ranges(b"short", b"longer")
    except ValueError as exc:
        assert "length mismatch" in str(exc)
    else:
        raise AssertionError("length mismatch must fail closed")
    print("capsule delta audit: all tests passed")


if __name__ == "__main__":
    main()
