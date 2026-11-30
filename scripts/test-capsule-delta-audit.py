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


def make_semantic_capsule(generation: bytes, firmware_fnv: int):
    import struct

    cookie = semantics.fnv1a32(generation)
    stock = bytes((i * 13 + 7) & 0xFF for i in range(semantics.STOCK_BYTES))
    spl = bytearray(semantics.NATIVE_BYTES)
    spl[4:12] = b"eGON.BT0"
    spl[semantics.GENERATION_OFFSET - semantics.NATIVE_OFFSET:
        semantics.GENERATION_OFFSET - semantics.NATIVE_OFFSET + semantics.GENERATION_BYTES] = generation

    def mov_pair(value: int) -> tuple[int, int]:
        movz = 0x52800000 | ((value & 0xFFFF) << 5) | 4
        movk = 0x72800000 | (1 << 21) | (((value >> 16) & 0xFFFF) << 5) | 4
        return movz, movk

    for movz_offset, movk_offset, value in (
        (semantics.COOKIE_MOVZ_OFFSET, semantics.COOKIE_MOVK_OFFSET, cookie),
        (semantics.FIRMWARE_FNV_MOVZ_OFFSET, semantics.FIRMWARE_FNV_MOVK_OFFSET, firmware_fnv),
    ):
        movz, movk = mov_pair(value)
        struct.pack_into("<I", spl, movz_offset - semantics.NATIVE_OFFSET, movz)
        struct.pack_into("<I", spl, movk_offset - semantics.NATIVE_OFFSET, movk)

    struct.pack_into("<I", spl, 12, semantics.EGON_CHECKSUM_SEED)
    inner_sum = sum(struct.unpack("<" + "I" * (len(spl) // 4), spl)) & 0xFFFFFFFF
    struct.pack_into("<I", spl, 12, inner_sum)

    blob = bytearray(semantics.CAPSULE_BYTES)
    blob[4:12] = b"eGON.BT0"
    blob[semantics.STOCK_OFFSET:semantics.STOCK_OFFSET + semantics.STOCK_BYTES] = stock
    blob[semantics.NATIVE_OFFSET:semantics.NATIVE_OFFSET + semantics.NATIVE_BYTES] = spl
    native_fnv = semantics.fnv1a32(bytes(spl))
    stock_fnv = semantics.fnv1a32(stock)
    struct.pack_into("<I", blob, semantics.NATIVE_FNV_OFFSET, native_fnv)
    struct.pack_into("<I", blob, semantics.COOKIE_OFFSET, cookie)
    struct.pack_into("<I", blob, semantics.STOCK_FNV_OFFSET, stock_fnv)
    struct.pack_into("<I", blob, 12, semantics.EGON_CHECKSUM_SEED)
    outer_sum = sum(struct.unpack("<" + "I" * (len(blob) // 4), blob)) & 0xFFFFFFFF
    struct.pack_into("<I", blob, 12, outer_sum)

    capsule_manifest = {
        "raw_image_bytes": semantics.CAPSULE_BYTES,
        "generation": generation.hex(),
        "generation_cookie": cookie,
        "native_fnv": native_fnv,
        "stock_fnv": stock_fnv,
    }
    native_manifest = {"generation": generation.hex(), "firmware_fnv": firmware_fnv}
    return bytes(blob), capsule_manifest, native_manifest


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

    ref_gen = bytes(range(32))
    cand_gen = bytes((255 - i) for i in range(32))
    ref_blob, ref_cap, ref_native = make_semantic_capsule(ref_gen, 0x12345678)
    cand_blob, cand_cap, cand_native = make_semantic_capsule(cand_gen, 0x89ABCDEF)
    semantic_report = semantics.classify_pair(
        ref_blob, cand_blob, ref_cap, cand_cap, ref_native, cand_native
    )
    assert semantic_report["different_byte_count"] > 0
    assert semantic_report["different_range_count"] > 0
    assert semantic_report["stock_payload_byte_exact"] is True
    assert semantic_report["acceptance"] == "HOST_SEMANTIC_AUDIT_PASS"
    unexpected = bytearray(cand_blob)
    unexpected[0x1800] ^= 1  # deliberately alter a stock-payload byte
    changed_stock = bytes(
        unexpected[semantics.STOCK_OFFSET:semantics.STOCK_OFFSET + semantics.STOCK_BYTES]
    )
    changed_stock_fnv = semantics.fnv1a32(changed_stock)
    struct.pack_into("<I", unexpected, semantics.STOCK_FNV_OFFSET, changed_stock_fnv)
    struct.pack_into("<I", unexpected, 12, semantics.EGON_CHECKSUM_SEED)
    outer_sum = sum(struct.unpack("<" + "I" * (len(unexpected) // 4), unexpected)) & 0xFFFFFFFF
    struct.pack_into("<I", unexpected, 12, outer_sum)
    changed_cap = dict(cand_cap, stock_fnv=changed_stock_fnv)
    try:
        semantics.classify_pair(
            ref_blob, bytes(unexpected), ref_cap, changed_cap, ref_native, cand_native
        )
    except ValueError as exc:
        assert "stock payload changed" in str(exc)
    else:
        raise AssertionError("stock payload mutation must fail closed")

    egon = bytearray(64)
    egon[4:12] = b"eGON.BT0"
    struct.pack_into("<I", egon, 12, semantics.EGON_CHECKSUM_SEED)
    checksum = sum(struct.unpack("<16I", egon)) & 0xFFFFFFFF
    struct.pack_into("<I", egon, 12, checksum)
    assert semantics.egon_checksum_valid(bytes(egon))[0]
    print("capsule delta audit: all tests passed")


if __name__ == "__main__":
    main()
