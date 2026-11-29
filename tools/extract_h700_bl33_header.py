#!/usr/bin/env python3
"""Extract the exact RG34XX BL33 vendor-header template from the pinned TOC1 U-Boot item.

This is a host-only source extraction. It does not create a BL33 image or access a device.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from parse_h700_toc1 import parse_toc1, Toc1Error

TOC1_SHA256 = "e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604"
UBOOT_ITEM_SHA256 = "4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127"
UBOOT_ITEM_OFFSET = 0x800
HEADER_START = 0x4
HEADER_END = 0x640
HEADER_BYTES = HEADER_END - HEADER_START


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract_header_from_uboot_payload(uboot_payload: bytes) -> bytes:
    if len(uboot_payload) < HEADER_END:
        raise Toc1Error("TOC1 u-boot item is shorter than the vendor-header source range")
    header = uboot_payload[HEADER_START:HEADER_END]
    if len(header) != HEADER_BYTES:
        raise Toc1Error("extracted vendor-header length mismatch")
    if header[:5] != b"uboot":
        raise Toc1Error("extracted vendor-header does not begin with the expected uboot magic")
    return header


def extract_vendor_header(
    toc1: bytes,
    *,
    expected_toc1_sha256: str | None = TOC1_SHA256,
    expected_uboot_sha256: str | None = UBOOT_ITEM_SHA256,
) -> tuple[bytes, dict]:
    parsed = parse_toc1(toc1)
    if expected_toc1_sha256 is not None and parsed["package_sha256"] != expected_toc1_sha256:
        raise Toc1Error(f"TOC1 package SHA-256 mismatch: {parsed['package_sha256']}")
    uboot = next((item for item in parsed["items"] if item["name"] == "u-boot"), None)
    if uboot is None:
        raise Toc1Error("pinned TOC1 package has no u-boot item")
    uboot_offset = uboot["offset"]
    if expected_toc1_sha256 is not None and uboot_offset != UBOOT_ITEM_OFFSET:
        raise Toc1Error(f"TOC1 u-boot item offset mismatch: {uboot_offset:#x}")
    uboot_sha = sha256(uboot["data"])
    if expected_uboot_sha256 is not None and uboot_sha != expected_uboot_sha256:
        raise Toc1Error("TOC1 u-boot item SHA-256 mismatch")
    header = extract_header_from_uboot_payload(uboot["data"])
    manifest = {
        "format": "RG34XX H700 BL33 vendor header template",
        "host_only": True,
        "device_io_performed": False,
        "installable": False,
        "source": {
            "container": "Allwinner TOC1",
            "toc1_sha256": parsed["package_sha256"],
            "toc1_bytes": parsed["package_bytes"],
            "item": "u-boot",
            "item_offset": hex(uboot_offset),
            "item_sha256": uboot_sha,
            "item_slice_start": hex(HEADER_START),
            "item_slice_end": hex(HEADER_END),
            "package_slice_start": hex(uboot_offset + HEADER_START),
            "package_slice_end": hex(uboot_offset + HEADER_END),
            "slice_end_exclusive": True,
        },
        "header_bytes": len(header),
        "header_sha256": sha256(header),
        "header_magic": header[:5].decode("ascii"),
        "destination_loader_range": ["0x4", "0x640"],
        "source_contract": "The u-boot item begins at TOC1 package offset 0x800; BaseOS copies item-relative bytes [0x4,0x640), equal to absolute package bytes [0x804,0xe40), into BL33 loader offsets [+4,+0x640).",
        "limitations": [
            "This is only the vendor header template, not the complete 32 KiB native loader.",
            "It does not independently authenticate the paired p4+40 MiB firmware package.",
            "It does not create a bootable or installable image and does not qualify hardware.",
        ],
    }
    return header, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toc1", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        toc1 = args.toc1.read_bytes()
        header, manifest = extract_vendor_header(toc1)
        output = args.output_dir
        if output.exists() and (not output.is_dir() or any(output.iterdir())):
            raise Toc1Error(f"output directory must be new or empty: {output}")
        output.mkdir(parents=True, exist_ok=True)
        (output / "vendor-header-template.bin").write_bytes(header)
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except (OSError, Toc1Error) as exc:
        parser.error(str(exc))
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
