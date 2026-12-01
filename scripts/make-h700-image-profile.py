#!/usr/bin/env python3
"""Derive the RG34XX test-image profile from one pinned build generation.

The profile is the single place where a candidate or control image learns which
generation, loader, firmware, SPL and capsule it must contain.  Hard-coding
those hashes in the assembler caused the candidate/control tooling to drift
behind the pipeline; this script derives them from the manifests that the
pinned builder itself emitted.

Modes
  candidate  BL33 loader slot carries the Linkslot LK raw override.
  control    BL33 loader slot keeps the vendor u-boot rebuilt from BaseOS
             source; capsule and firmware come from the same reproduced
             generation.  Control and candidate images therefore differ only in
             the 32 KiB BL33 loader extent.

A BaseOS-built card image is not a valid carrier for the reproduced chain on
its own: BaseOS writes the native release committed in its repository, so the
stock firmware (`dc9dc3ae...`) stays pair-bound to the stock capsule
(`bf886995...`).  Both modes replace capsule and firmware; the mode only decides
whether the loader inside that firmware is the vendor rebuild or the LK raw.

This tool is host-only: it never opens a block device and never writes media.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import struct
import sys

SECTOR = 512
CAPSULE_BYTES = 131072
FIRMWARE_BYTES = 287232
LOADER_EXTENT_BYTES = 32768
DEFAULT_BOOT_PARTITION_LBA = 303104
DEFAULT_BOOT_PARTITION_SECTORS = 131072
MODES = ("candidate", "control")


def sha_bytes(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def sha_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fnv1a(blob: bytes) -> int:
    value = 2166136261
    for byte in blob:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def egon_valid(blob: bytes, expected_size: int) -> bool:
    if len(blob) != expected_size or len(blob) < 0x20 or blob[4:12] != b"eGON.BT0":
        return False
    if struct.unpack_from("<I", blob, 0x10)[0] != expected_size:
        return False
    words = list(struct.unpack(f"<{len(blob) // 4}I", blob))
    stored = words[3]
    words[3] = 0x5F0A6C39
    return (sum(words) & 0xFFFFFFFF) == stored


def load_json(path: pathlib.Path) -> dict:
    return json.loads(path.read_text())


def spl_generation(manifest: dict) -> str | None:
    return manifest.get("generation") or manifest.get("native_loader", {}).get("generation")


def build_profile(mode: str, native: dict, spl: dict, cap: dict,
                  lk_raw: pathlib.Path | None, capsule: pathlib.Path,
                  firmware: pathlib.Path) -> dict:
    if mode not in MODES:
        raise ValueError(f"unsupported mode {mode!r}")
    if native.get("target") != "rg34xx":
        raise ValueError("native manifest target is not rg34xx")

    generation = native.get("generation")
    if not generation:
        raise ValueError("native manifest has no generation")

    capsule_bytes = capsule.read_bytes()
    firmware_bytes = firmware.read_bytes()
    if len(capsule_bytes) != CAPSULE_BYTES:
        raise ValueError(f"capsule is {len(capsule_bytes)} bytes, expected {CAPSULE_BYTES}")
    if len(firmware_bytes) != FIRMWARE_BYTES:
        raise ValueError(f"firmware is {len(firmware_bytes)} bytes, expected {FIRMWARE_BYTES}")
    if not egon_valid(capsule_bytes, CAPSULE_BYTES):
        raise ValueError("capsule is not a valid 128 KiB eGON image")
    if sha_file(capsule) != cap.get("raw_image_sha256"):
        raise ValueError("capsule bytes do not match the capsule manifest")
    if sha_file(firmware) != native.get("firmware_sha256"):
        raise ValueError("firmware bytes do not match the native manifest")
    if spl.get("spl_sha256") and spl.get("spl_sha256") != (cap.get("native_sha256") or ""):
        raise ValueError("SPL manifest hash does not match the capsule inner hash")

    override = native.get("lk_bl33_override")
    if mode == "candidate":
        if not override:
            raise ValueError("candidate profile requires an lk_bl33_override in the native manifest")
        if lk_raw is None:
            raise ValueError("candidate profile requires --lk-raw")
        raw_bytes = lk_raw.read_bytes()
        if sha_file(lk_raw) != override.get("raw_sha256"):
            raise ValueError("LK raw does not match the native override hash")
        lk_section = {"bytes": len(raw_bytes), "sha256": sha_file(lk_raw)}
    else:
        if override:
            raise ValueError(
                "control profile must not carry an lk_bl33_override; rebuild without the LK patch"
            )
        lk_section = None

    regions = native.get("firmware_regions")
    if not isinstance(regions, list) or len(regions) != 4:
        raise ValueError("native firmware extent table missing")
    loader = next((item for item in regions if item.get("name") == "loader"), None)
    if not loader or loader.get("destination") != 0x4A000000 or loader.get("bytes") != LOADER_EXTENT_BYTES:
        raise ValueError("firmware does not carry the exact 32 KiB BL33 loader at 0x4a000000")

    return {
        "target": "rg34xx",
        "mode": mode,
        "generation": generation,
        "stock_boot0_sha256": native.get("source_boot0_sha256"),
        "loader": {"bytes": native.get("loader_bytes"), "sha256": native.get("loader_sha256")},
        "lk_override": lk_section,
        "firmware": {
            "bytes": len(firmware_bytes),
            "sha256": sha_file(firmware),
            "fnv": fnv1a(firmware_bytes),
        },
        "spl": {"bytes": spl.get("spl_bytes"), "sha256": spl.get("spl_sha256")},
        "capsule": {"bytes": len(capsule_bytes), "sha256": sha_file(capsule)},
        "bol4": {"bytes": native.get("image_bytes"), "sha256": native.get("image_sha256")},
        "boot_partition": {
            "lba": native.get("boot_partition_lba", DEFAULT_BOOT_PARTITION_LBA),
            "sectors": DEFAULT_BOOT_PARTITION_SECTORS,
        },
        "hardware_qualified": False,
        "bootable": False,
        "installable": False,
        "device_io_performed": False,
        "payload_execution_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--native-manifest", type=pathlib.Path, required=True)
    parser.add_argument("--spl-manifest", type=pathlib.Path, required=True)
    parser.add_argument("--capsule-manifest", type=pathlib.Path, required=True)
    parser.add_argument("--capsule", type=pathlib.Path, required=True)
    parser.add_argument("--firmware", type=pathlib.Path, required=True)
    parser.add_argument("--lk-raw", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()

    profile = build_profile(
        args.mode,
        load_json(args.native_manifest),
        load_json(args.spl_manifest),
        load_json(args.capsule_manifest),
        args.lk_raw,
        args.capsule,
        args.firmware,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(profile, indent=2) + "\n")
    print(json.dumps(profile, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
