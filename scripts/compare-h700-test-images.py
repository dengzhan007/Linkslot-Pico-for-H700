#!/usr/bin/env python3
"""Bound exactly where a control image and a candidate image differ.

The control image exists to make one claim: swapping the vendor BL33 for the
Linkslot LK raw changes the loader extent and the capsule derived from it, and
nothing else on the card.  The capsule has to differ because the matched SPL
embeds the firmware FNV it will adopt; everything else must be byte-identical.

So the check is a bound, not an equality: all differences must fall inside the
128 KiB capsule range or the 32 KiB loader extent, and the firmware must differ
nowhere else.  A claim like that has to be measured, not asserted in prose.

Usage:
  compare-h700-test-images.py --control  out/control/preflight.json \\
                              --candidate out/candidate/preflight.json

Each input is a preflight.json written by scripts/build-h700-test-tf-image.py;
the images they name are read next to them.  Everything is read-only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

SECTOR = 512
BLOCK = 4 * 1024 * 1024


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def sha_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(BLOCK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_preflight(path: pathlib.Path) -> dict:
    report = json.loads(path.read_text())
    if report.get("mode") not in ("control", "candidate"):
        raise SystemExit(f"{path}: not a control/candidate preflight report")
    image = path.parent / report["output_image"]
    if not image.is_file():
        raise SystemExit(f"{path}: output image {image.name} is missing")
    report["_image"] = image
    return report


def read_at(path: pathlib.Path, offset: int, length: int) -> bytes:
    with path.open("rb") as stream:
        stream.seek(offset)
        data = stream.read(length)
    if len(data) != length:
        raise SystemExit(f"short read at {offset:#x} in {path.name}")
    return data


def compare(control: dict, candidate: dict, loader_bytes: int, loader_off: int) -> dict:
    left, right = control["_image"], candidate["_image"]
    failures: list[str] = []

    if left.stat().st_size != right.stat().st_size:
        failures.append("images differ in size")
    if control["boot_partition_lba"] != candidate["boot_partition_lba"]:
        failures.append("boot partition LBA differs")
    if control["generation"] != candidate["generation"]:
        failures.append("generation differs; the pair is not same-generation")
    if sha_file(left) == sha_file(right):
        failures.append("images are identical; nothing separates control from candidate")

    capsule_off = control["primary_boot0_lba"] * SECTOR
    capsule_bytes = control["output_changes"][0]["bytes"]
    capsule_equal = (read_at(left, capsule_off, capsule_bytes) ==
                     read_at(right, capsule_off, capsule_bytes))
    capsule_blocks = sum(1 for i in range(0, capsule_bytes, 4096)
                         if read_at(left, capsule_off + i, min(4096, capsule_bytes - i))
                         != read_at(right, capsule_off + i, min(4096, capsule_bytes - i)))

    firmware_entry = next((item for item in control["output_changes"]
                           if item["purpose"].startswith("control native firmware")
                           or item["purpose"].startswith("paired native firmware")), None)
    if firmware_entry is None:
        raise SystemExit("preflight report has no firmware range")
    firmware_off = firmware_entry["offset"]
    firmware_bytes = firmware_entry["bytes"]

    control_fw = read_at(left, firmware_off, firmware_bytes)
    candidate_fw = read_at(right, firmware_off, firmware_bytes)
    differing = [i for i in range(0, firmware_bytes, 4096)
                 if control_fw[i:i + 4096] != candidate_fw[i:i + 4096]]
    loader_end = loader_off + loader_bytes
    outside_loader = [i for i in differing if i + 4096 <= loader_off or i >= loader_end]
    if outside_loader:
        failures.append(
            f"firmware differs outside the loader extent at block offsets {outside_loader[:4]}")

    # Everything outside the two written ranges must be byte-identical.
    ranges = sorted([(capsule_off, capsule_bytes), (firmware_off, firmware_bytes)])
    cursor = 0
    tail_diff = None
    size = left.stat().st_size
    with left.open("rb") as a, right.open("rb") as b:
        for start, length in ranges + [(size, 0)]:
            while cursor < start:
                count = min(BLOCK, start - cursor)
                if a.read(count) != b.read(count):
                    tail_diff = cursor
                    break
                cursor += count
            if tail_diff is not None:
                break
            a.seek(start + length)
            b.seek(start + length)
            cursor = start + length
    if tail_diff is not None:
        failures.append(f"images differ outside the declared ranges at {tail_diff:#x}")

    return {
        "control_image": left.name,
        "candidate_image": right.name,
        "control_sha256": sha_file(left),
        "candidate_sha256": sha_file(right),
        "image_bytes": left.stat().st_size,
        "generation": control["generation"],
        "capsule_identical": capsule_equal,
        "capsule_blocks_differing": capsule_blocks,
        "allowed_difference_ranges": [
            {"offset": capsule_off, "bytes": capsule_bytes, "purpose": "capsule (SPL embeds the adopted firmware FNV)"},
            {"offset": firmware_off + loader_off, "bytes": loader_bytes, "purpose": "BL33 loader extent"},
        ],
        "firmware_range": {"offset": firmware_off, "bytes": firmware_bytes},
        "loader_extent": {"offset_in_firmware": loader_off, "bytes": loader_bytes},
        "firmware_blocks_differing": len(differing),
        "firmware_differs_only_in_loader": not outside_loader,
        "differences_outside_declared_ranges": tail_diff is None,
        "differences_confined_to_capsule_and_loader": not failures,
        "failures": failures,
        "device_io_performed": False,
        "payload_execution_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", type=pathlib.Path, required=True)
    parser.add_argument("--candidate", type=pathlib.Path, required=True)
    parser.add_argument("--loader-bytes", type=int, default=32768)
    parser.add_argument("--loader-offset", type=int, default=0,
                        help="loader offset inside the firmware (native firmware_regions)")
    parser.add_argument("--report", type=pathlib.Path)
    args = parser.parse_args()

    report = compare(load_preflight(args.control), load_preflight(args.candidate),
                     args.loader_bytes, args.loader_offset)
    text = json.dumps(report, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text)
    print(text, end="")
    for item in report["failures"]:
        print(f"FAIL: {item}", file=sys.stderr)
    return 0 if report["differences_confined_to_capsule_and_loader"] else 1


if __name__ == "__main__":
    sys.exit(main())
