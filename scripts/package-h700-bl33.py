#!/usr/bin/env python3
"""Wrap a raw GammaOS LK BL33 image in the verified RG34XX native-loader header."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

IMAGE_BASE = 0x4A000000
HEADER_START = 4
HEADER_END = 0x640
HEADER_BYTES = HEADER_END - HEADER_START
VECTOR_OFFSET = 0x1000
ACTIVE_LOADER_EXTENT_BYTES = 0x8000
REFERENCE_LOADER_BYTES = ACTIVE_LOADER_EXTENT_BYTES
REFERENCE_LOADER_SHA256 = "48b2a837ac5d8daad8f524c976f2b3911d26a838f8b68fa695e3283412dd8590"
REFERENCE_HEADER_SHA256 = "35144ff52b277e81a67998fe148ab8be018ed8f2ee0cfbece4a97220319904c7"
REFERENCE_TOC1_SHA256 = "e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604"
REFERENCE_UBOOT_ITEM_SHA256 = "4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127"
HEADER_MAGIC = b"uboot"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decode_a32_branch(word: int, pc: int) -> int:
    if (word & 0x0F000000) != 0x0A000000 or (word & 0x01000000):
        raise ValueError(f"expected A32 B (not BL) at {pc:#010x}, got {word:#010x}")
    imm = word & 0x00FFFFFF
    if imm & 0x00800000:
        imm -= 1 << 24
    return pc + 8 + (imm << 2)


def package_image(
    lk_raw: bytes,
    reference_loader: bytes | None = None,
    *,
    reference_header: bytes | None = None,
    require_pinned_reference: bool = True,
) -> tuple[bytes, dict]:
    """Copy only the tested vendor header; preserve LK entry and vectors byte-for-byte."""
    if (reference_loader is None) == (reference_header is None):
        raise ValueError("supply exactly one of reference_loader or reference_header")

    reference_loader_sha = None
    if reference_loader is not None:
        if len(reference_loader) != REFERENCE_LOADER_BYTES:
            raise ValueError(f"reference loader must be exactly {REFERENCE_LOADER_BYTES:#x} bytes")
        reference_loader_sha = sha256(reference_loader)
        if require_pinned_reference and reference_loader_sha != REFERENCE_LOADER_SHA256:
            raise ValueError(
                "reference loader SHA-256 is not the audited active RG34XX loader: "
                f"{reference_loader_sha}"
            )
        header = reference_loader[HEADER_START:HEADER_END]
        reference_source = "p4+40 MiB native firmware loader"
    else:
        assert reference_header is not None
        if len(reference_header) != HEADER_BYTES:
            raise ValueError(f"reference header must be exactly {HEADER_BYTES:#x} bytes")
        header_sha = sha256(reference_header)
        if require_pinned_reference and header_sha != REFERENCE_HEADER_SHA256:
            raise ValueError(
                "reference header SHA-256 is not the audited RG34XX TOC1 header: "
                f"{header_sha}"
            )
        header = reference_header
        reference_source = "pinned TOC1 u-boot item header slice"

    if header[:5] != HEADER_MAGIC:
        raise ValueError("reference header does not contain the expected 'uboot' magic")

    if len(lk_raw) < VECTOR_OFFSET + 8 * 4:
        raise ValueError("raw LK image is too small to contain the fixed A32 vector table")
    if len(lk_raw) > ACTIVE_LOADER_EXTENT_BYTES:
        raise ValueError(
            f"raw LK image exceeds the active native loader extent {ACTIVE_LOADER_EXTENT_BYTES:#x}"
        )
    if any(lk_raw[HEADER_START:HEADER_END]):
        raise ValueError(
            "raw LK image is not the unwrapped H700 build: bytes [+4,+0x640) must be reserved/zero"
        )

    entry_target = decode_a32_branch(struct.unpack_from("<I", lk_raw, 0)[0], IMAGE_BASE)
    if not (IMAGE_BASE + HEADER_END <= entry_target < IMAGE_BASE + len(lk_raw)):
        raise ValueError(f"BL33 entry branch target is outside the LK code image: {entry_target:#x}")

    vector_targets = []
    for index in range(8):
        pc = IMAGE_BASE + VECTOR_OFFSET + index * 4
        word = struct.unpack_from("<I", lk_raw, VECTOR_OFFSET + index * 4)[0]
        target = decode_a32_branch(word, pc)
        if not (IMAGE_BASE + HEADER_END <= target < IMAGE_BASE + len(lk_raw)):
            raise ValueError(f"A32 vector {index} branches outside LK code image: {target:#x}")
        vector_targets.append(target)

    output = bytearray(lk_raw)
    output[HEADER_START:HEADER_END] = header
    output.extend(bytes(-len(output) % 512))
    if len(output) > ACTIVE_LOADER_EXTENT_BYTES:
        raise ValueError(
            f"512-byte padded BL33 image exceeds the active native loader extent {ACTIVE_LOADER_EXTENT_BYTES:#x}"
        )
    if bytes(output[:4]) != lk_raw[:4]:
        raise AssertionError("packaging changed the LK entry branch")
    if bytes(output[HEADER_START:HEADER_END]) != header:
        raise AssertionError("vendor header template was not copied byte-for-byte")
    if bytes(output[VECTOR_OFFSET:VECTOR_OFFSET + 32]) != lk_raw[VECTOR_OFFSET:VECTOR_OFFSET + 32]:
        raise AssertionError("packaging changed the A32 vector table")

    header_sha = sha256(header)
    report = {
        "format": "RG34XX native A32 BL33 image wrapping",
        "host_only": True,
        "device_io_performed": False,
        "not_installable": True,
        "not_hardware_validated": True,
        "base_image_address": hex(IMAGE_BASE),
        "raw_lk_bytes": len(lk_raw),
        "raw_lk_sha256": sha256(lk_raw),
        "entry_branch_target": hex(entry_target),
        "vector_table_offset": hex(VECTOR_OFFSET),
        "vector_branch_targets": [hex(item) for item in vector_targets],
        "reference_source": reference_source,
        "reference_loader_bytes": len(reference_loader) if reference_loader is not None else None,
        "reference_loader_sha256": reference_loader_sha,
        "reference_header_bytes": len(header),
        "reference_header_sha256": header_sha,
        "active_loader_extent_bytes": ACTIVE_LOADER_EXTENT_BYTES,
        "fits_active_loader_extent": len(output) <= ACTIVE_LOADER_EXTENT_BYTES,
        "copied_header_range": ["0x4", hex(HEADER_END)],
        "header_magic": HEADER_MAGIC.decode("ascii"),
        "output_bytes": len(output),
        "output_padding_bytes": len(output) - len(lk_raw),
        "output_sha256": sha256(bytes(output)),
        "runtime_spl_patch_offsets": {
            "dram_parameters": ["0x30", "0xb0"],
            "boot_mode_word": "0xe4",
            "board_bytes": ["0x4e8", "0x4eb"],
            "ram_size_mib": "0x4f8",
            "ram_base_size_word": "0x4f4"
        },
        "pairing_note": (
            "The optional TOC1 header path uses the exact SHA-pinned RG34XX TOC1 "
            "package and u-boot item, extracting package bytes [0x804,0xe40) "
            "for loader offsets [+4,+0x640). BaseOS native builder source confirms "
            "this copy contract. This does not independently authenticate the "
            "paired p4+40 MiB firmware package or qualify a hardware handoff."
        )
    }
    return bytes(output), report


def validate_header_manifest(header: bytes, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source = manifest.get("source", {})
    if manifest.get("format") != "RG34XX H700 BL33 vendor header template":
        raise ValueError("reference header manifest has an unexpected format")
    if manifest.get("host_only") is not True or manifest.get("device_io_performed") is not False:
        raise ValueError("reference header manifest is not a host-only extraction record")
    if manifest.get("installable") is not False:
        raise ValueError("reference header manifest must remain non-installable")
    if manifest.get("header_sha256") != sha256(header) or manifest.get("header_sha256") != REFERENCE_HEADER_SHA256:
        raise ValueError("reference header bytes do not match the pinned extraction manifest")
    if source.get("toc1_sha256") != REFERENCE_TOC1_SHA256:
        raise ValueError("reference header manifest TOC1 SHA-256 mismatch")
    if source.get("item") != "u-boot" or source.get("item_sha256") != REFERENCE_UBOOT_ITEM_SHA256:
        raise ValueError("reference header manifest U-Boot item identity mismatch")
    if source.get("package_slice_start") != "0x804" or source.get("package_slice_end") != "0xe40":
        raise ValueError("reference header manifest source slice mismatch")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lk-raw", type=Path, required=True,
                        help="raw lk-no-mtk-header.bin produced by the H700 GammaOS LK build")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--reference-loader", type=Path,
                        help="audited 32 KiB loader.bin extracted from RG34XX p4+40 MiB firmware")
    source.add_argument("--reference-header", type=Path,
                        help="1596-byte header template extracted from the pinned RG34XX TOC1 U-Boot item")
    parser.add_argument("--reference-header-manifest", type=Path,
                        help="required provenance manifest paired with --reference-header")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.output.exists():
        parser.error(f"refusing to overwrite existing output: {args.output}")
    try:
        lk_raw = args.lk_raw.read_bytes()
        if args.reference_loader is not None:
            if args.reference_header_manifest is not None:
                raise ValueError("--reference-header-manifest cannot be used with --reference-loader")
            image, report = package_image(
                lk_raw, args.reference_loader.read_bytes(), require_pinned_reference=True
            )
        else:
            if args.reference_header_manifest is None:
                raise ValueError("--reference-header-manifest is required with --reference-header")
            header = args.reference_header.read_bytes()
            validate_header_manifest(header, args.reference_header_manifest)
            image, report = package_image(
                lk_raw, reference_header=header, require_pinned_reference=True
            )
            report["reference_header_manifest_sha256"] = sha256(args.reference_header_manifest.read_bytes())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(image)
        manifest_path = args.output.with_suffix(args.output.suffix + ".manifest.json")
        manifest_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        print(f"BL33 image: {args.output}")
        print(f"Manifest: {manifest_path}")
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
