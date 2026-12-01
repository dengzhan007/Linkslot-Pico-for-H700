#!/usr/bin/env python3
"""Verify that a downloaded RG34XX card image can serve as the assembly source.

The assembler already checks the source while it assembles, but that check needs
the three manifests and a profile. This verifier needs none of them: it only
looks at what a BaseOS-built card image must contain for the pinned RG34XX
generation, so a 1.5 GB download can be judged (and its SHA-256 recorded) before
any assembly runs.

Checks, all fail-closed:
  * image size is 512-byte aligned and the GPT pair is intact (primary header,
    entry-array and backup header CRCs, and the backup table matching the
    primary);
  * the `boot` partition sits at LBA 303104 with 131,072 sectors;
  * LBA 16 carries either the pinned 64 KiB stock Boot0 or a valid 128 KiB eGON
    image, and LBA 512 carries a valid 64 KiB eGON Boot0;
  * p4+40 MiB carries the pinned stock firmware and p4+48 MiB the pinned BOL4.

Host-only: reads a regular file, never opens a block device, writes nothing but
an optional JSON report.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent

# Pinned RG34XX generation as committed in BaseOS-MultiFrontend
# (manifest/native/rg34xx/manifest).  These are the stock values a BaseOS-built
# card image always carries, because build-image.sh writes the native release
# verbatim and re-checks it with cmp.
PINNED = {
    "stock_boot0_sha256": "b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b",
    "firmware_sha256": "dc9dc3ae66b30244911e7054ca66136991626cabb0d59c796c4b253a126f28e9",
    "firmware_bytes": 287232,
    "bol4_sha256": "d71e5bd87b23fb409d7a837cf90d153ae117af518fe6ee330a96d2c7a5f76fc3",
    "bol4_bytes": 8556544,
    "capsule_session": "bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f",
    "boot_partition_lba": 303104,
    "boot_partition_sectors": 131072,
}


def _load_assembler():
    spec = importlib.util.spec_from_file_location(
        "h700_image", HERE / "build-h700-test-tf-image.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify(image: pathlib.Path, stock_boot0_sha256: str | None = None) -> dict:
    asm = _load_assembler()
    stock_boot0_sha256 = stock_boot0_sha256 or PINNED["stock_boot0_sha256"]

    total_sectors, parts = asm.gpt_partitions(image)
    boot_lba, boot_sectors = parts["boot"]
    boot_start = boot_lba * asm.SECTOR

    primary = asm.read_at(image, asm.BOOT0_PRIMARY_LBA * asm.SECTOR, asm.CAPSULE_BYTES)
    secondary = asm.read_at(image, asm.BOOT0_BACKUP_LBA * asm.SECTOR, asm.BOOT0_BYTES)
    firmware = asm.read_at(image, boot_start + asm.FIRMWARE_OFFSET, PINNED["firmware_bytes"])
    bol4 = asm.read_at(image, boot_start + asm.IMAGE_OFFSET, PINNED["bol4_bytes"])

    report = {
        "source_image": image.name,
        "source_bytes": image.stat().st_size,
        "source_sha256": asm.sha_file(image),
        "source_disk_sectors": total_sectors,
        "boot_partition": {"lba": boot_lba, "sectors": boot_sectors},
        "partitions": sorted(parts),
        "primary_boot0": {
            "stock_64k_sha256": asm.sha(primary[:asm.BOOT0_BYTES]),
            "is_pinned_stock": asm.sha(primary[:asm.BOOT0_BYTES]) == stock_boot0_sha256,
            "is_128k_egon": asm.egon_valid(primary, asm.CAPSULE_BYTES),
        },
        "secondary_boot0_sha256": asm.sha(secondary),
        "firmware_sha256": asm.sha(firmware),
        "bol4_sha256": asm.sha(bol4),
        "expected": dict(PINNED, stock_boot0_sha256=stock_boot0_sha256),
    }

    failures = []
    if (boot_lba, boot_sectors) != (PINNED["boot_partition_lba"], PINNED["boot_partition_sectors"]):
        failures.append("boot partition geometry differs from the pinned layout")
    if not (report["primary_boot0"]["is_pinned_stock"] or report["primary_boot0"]["is_128k_egon"]):
        failures.append("primary Boot0 is neither the pinned stock image nor a valid 128 KiB eGON")
    if not asm.egon_valid(secondary, asm.BOOT0_BYTES):
        failures.append("secondary Boot0 is not a valid 64 KiB eGON image")
    if report["firmware_sha256"] != PINNED["firmware_sha256"]:
        failures.append("p4+40 MiB firmware is not the pinned stock firmware")
    if report["bol4_sha256"] != PINNED["bol4_sha256"]:
        failures.append("p4+48 MiB BOL4 is not the pinned RG34XX image")

    report["source_session_capsule_sha256"] = asm.sha(primary)
    report["failures"] = failures
    report["usable_as_source"] = not failures
    report["device_io_performed"] = False
    report["payload_execution_authorized"] = False
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-disk", type=pathlib.Path, required=True)
    parser.add_argument("--stock-boot0-sha256")
    parser.add_argument("--report", type=pathlib.Path)
    args = parser.parse_args()

    report = verify(args.source_disk, args.stock_boot0_sha256)
    text = json.dumps(report, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text)
    print(text, end="")
    if report["failures"]:
        for item in report["failures"]:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    print("PASS: source image matches the pinned RG34XX generation", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
