#!/usr/bin/env python3
"""Deterministic tests for scripts/audit-capsule-delta.py."""
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

MODULE = Path(__file__).with_name("audit-capsule-delta.py")
SEMANTICS_MODULE = Path(__file__).with_name("audit-capsule-delta-semantics.py")
semantics_spec = importlib.util.spec_from_file_location("capsule_delta_semantics", SEMANTICS_MODULE)
semantics = importlib.util.module_from_spec(semantics_spec)
assert semantics_spec and semantics_spec.loader
semantics_spec.loader.exec_module(semantics)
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
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        reference_path = root / "reference.bin"
        candidate_path = root / "candidate.bin"
        output_path = root / "delta.json"
        reference_path.write_bytes(reference)
        candidate_path.write_bytes(bytes(candidate))
        subprocess.run(
            [
                sys.executable, str(MODULE),
                "--reference", str(reference_path),
                "--candidate", str(candidate_path),
                "--output", str(output_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        raw = output_path.read_bytes()
        assert raw.endswith(b"\n")
        persisted = json.loads(raw)
        assert persisted["different_byte_count"] == 4
        assert persisted["different_range_count"] == 3
        assert persisted["classification"] == "UNCLASSIFIED"
    assert semantics.fnv1a32(b"") == 2166136261
    generation = bytes(range(32))
    cookie = semantics.fnv1a32(generation)
    movz = 0x52800000 | ((cookie & 0xFFFF) << 5) | 4
    movk = 0x72800000 | (1 << 21) | (((cookie >> 16) & 0xFFFF) << 5) | 4
    instruction_pair = bytearray(8)
    import struct
    struct.pack_into("<II", instruction_pair, 0, movz, movk)
    assert semantics.decode_aarch64_movz_movk32(bytes(instruction_pair), 0, 4) == cookie

    egon = bytearray(64)
    egon[4:12] = b"eGON.BT0"
    struct.pack_into("<I", egon, 12, semantics.EGON_CHECKSUM_SEED)
    checksum = sum(struct.unpack("<16I", egon)) & 0xFFFFFFFF
    struct.pack_into("<I", egon, 12, checksum)
    assert semantics.egon_checksum_valid(bytes(egon))[0]
    print("capsule delta audit: all tests passed")


if __name__ == "__main__":
    main()
