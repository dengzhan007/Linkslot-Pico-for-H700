#!/usr/bin/env python3
"""Classify known generation-bound fields in an H700 128 KiB raw capsule pair.

This is a host-only semantic audit. It does not establish bootability,
installability, physical qualification, or permission to apply an image.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path
from typing import Any

CAPSULE_BYTES = 0x20000
STOCK_OFFSET, STOCK_BYTES = 0x1000, 0x10000
NATIVE_OFFSET, NATIVE_BYTES = 0x11000, 0xC000
GENERATION_OFFSET, GENERATION_BYTES = 0x1BB65, 32
NATIVE_FNV_OFFSET = 0x728
COOKIE_OFFSET = 0x730
STOCK_FNV_OFFSET = 0x724
SPL_CHECKSUM_OFFSET = NATIVE_OFFSET + 0x0C
COOKIE_MOVZ_OFFSET = 0x14364
COOKIE_MOVK_OFFSET = 0x1437C
FIRMWARE_FNV_MOVZ_OFFSET = 0x15488
FIRMWARE_FNV_MOVK_OFFSET = 0x1548C
EGON_CHECKSUM_SEED = 0x5F0A6C39


def fnv1a32(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def egon_checksum_valid(data: bytes, checksum_offset: int = 12) -> tuple[bool, int, int]:
    if len(data) % 4:
        raise ValueError("eGON image length must be word aligned")
    stored = struct.unpack_from("<I", data, checksum_offset)[0]
    scratch = bytearray(data)
    struct.pack_into("<I", scratch, checksum_offset, EGON_CHECKSUM_SEED)
    calculated = sum(struct.unpack("<" + "I" * (len(scratch) // 4), scratch)) & 0xFFFFFFFF
    return stored == calculated, stored, calculated


def decode_aarch64_movz_movk32(data: bytes, movz_offset: int, movk_offset: int) -> int:
    movz = struct.unpack_from("<I", data, movz_offset)[0]
    movk = struct.unpack_from("<I", data, movk_offset)[0]
    if (movz & 0x7F800000) != 0x52800000:
        raise ValueError("first instruction is not AArch64 MOVZ W")
    if (movk & 0x7F800000) != 0x72800000:
        raise ValueError("second instruction is not AArch64 MOVK W")
    rd0, rd1 = movz & 31, movk & 31
    hw0, hw1 = (movz >> 21) & 3, (movk >> 21) & 3
    if rd0 != rd1 or hw0 != 0 or hw1 != 1:
        raise ValueError("MOVZ/MOVK register or halfword placement mismatch")
    low = (movz >> 5) & 0xFFFF
    high = (movk >> 5) & 0xFFFF
    return low | (high << 16)


def changed_offsets(reference: bytes, candidate: bytes) -> list[int]:
    if len(reference) != len(candidate):
        raise ValueError("capsule length mismatch")
    return [i for i, (a, b) in enumerate(zip(reference, candidate)) if a != b]


def classify_pair(
    reference: bytes,
    candidate: bytes,
    reference_capsule: dict[str, Any],
    candidate_capsule: dict[str, Any],
    reference_native: dict[str, Any],
    candidate_native: dict[str, Any],
) -> dict[str, Any]:
    if len(reference) != CAPSULE_BYTES or len(candidate) != CAPSULE_BYTES:
        raise ValueError("both capsules must be exactly 131072 bytes")

    for label, blob, cap, native in (
        ("reference", reference, reference_capsule, reference_native),
        ("candidate", candidate, candidate_capsule, candidate_native),
    ):
        if cap.get("raw_image_bytes") != CAPSULE_BYTES:
            raise ValueError(label + ": capsule manifest size mismatch")
        if cap.get("generation") != native.get("generation"):
            raise ValueError(label + ": capsule/native generation mismatch")

        generation = bytes.fromhex(cap["generation"])
        if len(generation) != GENERATION_BYTES:
            raise ValueError(label + ": generation must be 32 bytes")
        generation_cookie = fnv1a32(generation)
        if generation_cookie != cap.get("generation_cookie"):
            raise ValueError(label + ": generation cookie does not match generation")
        if blob[GENERATION_OFFSET:GENERATION_OFFSET + GENERATION_BYTES] != generation:
            raise ValueError(label + ": embedded baseos_generation bytes mismatch")
        if struct.unpack_from("<I", blob, COOKIE_OFFSET)[0] != generation_cookie:
            raise ValueError(label + ": capsule A32 generation-cookie literal mismatch")
        if decode_aarch64_movz_movk32(blob, COOKIE_MOVZ_OFFSET, COOKIE_MOVK_OFFSET) != generation_cookie:
            raise ValueError(label + ": SPL baseos_raw_adopt cookie literal mismatch")

        spl = blob[NATIVE_OFFSET:NATIVE_OFFSET + NATIVE_BYTES]
        if fnv1a32(spl) != cap.get("native_fnv"):
            raise ValueError(label + ": capsule native_fnv does not match embedded SPL")
        if struct.unpack_from("<I", blob, NATIVE_FNV_OFFSET)[0] != cap.get("native_fnv"):
            raise ValueError(label + ": capsule A32 native FNV literal mismatch")
        stock = blob[STOCK_OFFSET:STOCK_OFFSET + STOCK_BYTES]
        if fnv1a32(stock) != cap.get("stock_fnv"):
            raise ValueError(label + ": capsule stock_fnv does not match embedded stock image")
        if struct.unpack_from("<I", blob, STOCK_FNV_OFFSET)[0] != cap.get("stock_fnv"):
            raise ValueError(label + ": capsule A32 stock FNV literal mismatch")

        if decode_aarch64_movz_movk32(blob, FIRMWARE_FNV_MOVZ_OFFSET, FIRMWARE_FNV_MOVK_OFFSET) != native.get("firmware_fnv"):
            raise ValueError(label + ": SPL baseos_vendor_handoff firmware FNV literal mismatch")

        outer_ok, outer_stored, outer_calculated = egon_checksum_valid(blob, 12)
        inner_ok, inner_stored, inner_calculated = egon_checksum_valid(spl, 12)
        if not outer_ok:
            raise ValueError(label + ": outer capsule eGON checksum invalid")
        if not inner_ok:
            raise ValueError(label + ": embedded SPL eGON checksum invalid")

    if reference[STOCK_OFFSET:STOCK_OFFSET + STOCK_BYTES] != candidate[STOCK_OFFSET:STOCK_OFFSET + STOCK_BYTES]:
        raise ValueError("invariant stock payload changed between reference and candidate")

    differences = changed_offsets(reference, candidate)
    semantic_fields = [
        {"name": "outer_eGON_checksum", "offset": 0x00C, "bytes": 4, "class": "derived_checksum"},
        {"name": "capsule_native_FNV", "offset": NATIVE_FNV_OFFSET, "bytes": 4, "class": "derived_payload_integrity"},
        {"name": "capsule_generation_cookie", "offset": COOKIE_OFFSET, "bytes": 4, "class": "generation_derived"},
        {"name": "inner_SPL_eGON_checksum", "offset": SPL_CHECKSUM_OFFSET, "bytes": 4, "class": "derived_checksum"},
        {"name": "SPL_raw_adopt_cookie_MOVZ", "offset": COOKIE_MOVZ_OFFSET, "bytes": 4, "class": "generation_derived_instruction"},
        {"name": "SPL_raw_adopt_cookie_MOVK", "offset": COOKIE_MOVK_OFFSET, "bytes": 4, "class": "generation_derived_instruction"},
        {"name": "SPL_vendor_handoff_firmware_FNV_MOVZ", "offset": FIRMWARE_FNV_MOVZ_OFFSET, "bytes": 4, "class": "derived_payload_integrity_instruction"},
        {"name": "SPL_vendor_handoff_firmware_FNV_MOVK", "offset": FIRMWARE_FNV_MOVK_OFFSET, "bytes": 4, "class": "derived_payload_integrity_instruction"},
        {"name": "embedded_baseos_generation", "offset": GENERATION_OFFSET, "bytes": GENERATION_BYTES, "class": "generation_identity"},
    ]
    allowed = set()
    for field in semantic_fields:
        allowed.update(range(field["offset"], field["offset"] + field["bytes"]))
    unexpected = sorted(set(differences) - allowed)
    if unexpected:
        raise ValueError("unexpected changed capsule offsets: " + ", ".join(hex(x) for x in unexpected))

    for field in semantic_fields:
        start = field["offset"]
        end = start + field["bytes"]
        field["reference_hex"] = reference[start:end].hex()
        field["candidate_hex"] = candidate[start:end].hex()
        field["changed_byte_count"] = sum(reference[i] != candidate[i] for i in range(start, end))
    range_count = 0
    previous = None
    for offset in differences:
        if previous is None or offset != previous + 1:
            range_count += 1
        previous = offset
    if not differences:
        raise ValueError("candidate capsule is byte-identical despite different generation-bound inputs")

    changed_fields = [field["name"] for field in semantic_fields if field["changed_byte_count"]]
    if not changed_fields:
        raise ValueError("no reviewed semantic field accounts for the observed delta")

    return {
        "format": "linkslot-h700-capsule-semantic-audit-v1",
        "reference_sha256": hashlib.sha256(reference).hexdigest(),
        "candidate_sha256": hashlib.sha256(candidate).hexdigest(),
        "capsule_bytes": CAPSULE_BYTES,
        "different_byte_count": len(differences),
        "different_range_count": range_count,
        "changed_semantic_field_count": len(changed_fields),
        "changed_semantic_fields": changed_fields,
        "stock_payload_byte_exact": True,
        "reference_generation": reference_capsule["generation"],
        "candidate_generation": candidate_capsule["generation"],
        "reference_generation_cookie": reference_capsule["generation_cookie"],
        "candidate_generation_cookie": candidate_capsule["generation_cookie"],
        "reference_firmware_fnv": reference_native["firmware_fnv"],
        "candidate_firmware_fnv": candidate_native["firmware_fnv"],
        "classification": "ALL_CHANGES_MAPPED_TO_DERIVED_OR_GENERATION_BOUND_FIELDS",
        "acceptance": "HOST_SEMANTIC_AUDIT_PASS",
        "hardware_qualified": False,
        "installable": False,
        "bootable": False,
        "fields": semantic_fields,
        "changed_offsets": differences,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--reference-capsule-manifest", type=Path, required=True)
    parser.add_argument("--candidate-capsule-manifest", type=Path, required=True)
    parser.add_argument("--reference-native-manifest", type=Path, required=True)
    parser.add_argument("--candidate-native-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = classify_pair(
        args.reference.read_bytes(),
        args.candidate.read_bytes(),
        json.loads(args.reference_capsule_manifest.read_text()),
        json.loads(args.candidate_capsule_manifest.read_text()),
        json.loads(args.reference_native_manifest.read_text()),
        json.loads(args.candidate_native_manifest.read_text()),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k not in ("fields", "changed_offsets")}, indent=2))
    for field in report["fields"]:
        print(
            "0x%05x %-42s %2d changed byte(s) [%s]" % (
                field["offset"], field["name"], field["changed_byte_count"], field["class"]
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
