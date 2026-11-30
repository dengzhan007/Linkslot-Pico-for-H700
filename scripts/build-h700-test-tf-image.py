#!/usr/bin/env python3
"""Assemble a NON-BOOTABLE RG34XX test-media candidate from a full-card backup.

This tool only creates a regular output file. It never opens a block device.
The output replaces the observed primary Boot0 extent at LBA 16 with the
128 KiB raw capsule and replaces p4+40 MiB with the paired native firmware.
Boot-ROM lookup behavior is not silicon-qualified; output remains bootable=false.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import zlib
from pathlib import Path

SECTOR = 512
BOOT0_PRIMARY_LBA = 16
BOOT0_BACKUP_LBA = 512
BOOT0_BYTES = 65536
CAPSULE_BYTES = 131072
FIRMWARE_BYTES = 287232
BOOT_PARTITION_LBA = 303104
BOOT_PARTITION_SECTORS = 131072
FIRMWARE_OFFSET = 40 * 1024 * 1024
IMAGE_OFFSET = 48 * 1024 * 1024
STOCK_FIRMWARE_SHA256 = "dc9dc3ae66b30244911e7054ca66136991626cabb0d59c796c4b253a126f28e9"
STOCK_IMAGE_SHA256 = "d71e5bd87b23fb409d7a837cf90d153ae117af518fe6ee330a96d2c7a5f76fc3"
RAW_SHA256 = "40c6ad62d8058a17ce975dd7f1a25754efd2a350b5dd1a0a20e2d6553b08a491"
CAPSULE_SHA256 = "55c62e4f469b578dcfb73937809dee51c620ba359e66d4028810940f26deb569"
FIRMWARE_SHA256 = "845b601993717c4e2c4b9602d4be1492f0f2d02280adda8ad73d3cbfbc257ded"
SPL_SHA256 = "b9ffa2396b6b5153e3e37a38311dc3eb1cec953c98ef3c506b12296e42cf0c69"
STOCK_BOOT0_SHA256 = "b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b"
GENERATION = "7f27078b518cd6ec7853b6c3715fe9d8bf7e9d1ca8d5e3d4d59722b52b51c3d7"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def spl_generation(manifest: dict) -> str | None:
    return manifest.get("generation") or manifest.get("native_loader", {}).get("generation")


def valid_source_primary_boot0(data: bytes) -> bool:
    """Accept the observed 64 KiB stock or 128 KiB BaseOS primary eGON layout."""
    if len(data) != CAPSULE_BYTES:
        return False
    stock_64k = data[:BOOT0_BYTES]
    return (
        sha(stock_64k) == STOCK_BOOT0_SHA256 and egon_valid(stock_64k, BOOT0_BYTES)
    ) or egon_valid(data, CAPSULE_BYTES)


def fnv1a(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_at(path: Path, offset: int, length: int) -> bytes:
    with path.open("rb") as stream:
        stream.seek(offset)
        data = stream.read(length)
    require(len(data) == length, f"short read at offset {offset:#x}")
    return data


def egon_valid(blob: bytes, expected_size: int) -> bool:
    if len(blob) != expected_size or len(blob) < 0x20 or blob[4:12] != b"eGON.BT0":
        return False
    if struct.unpack_from("<I", blob, 0x10)[0] != expected_size:
        return False
    words = list(struct.unpack(f"<{len(blob)//4}I", blob))
    stored = words[3]
    words[3] = 0x5F0A6C39
    return (sum(words) & 0xFFFFFFFF) == stored


def gpt_partitions(image: Path) -> tuple[int, dict[str, tuple[int, int]]]:
    size = image.stat().st_size
    require(size % SECTOR == 0, "source disk image is not 512-byte aligned")
    total = size // SECTOR
    header = read_at(image, SECTOR, SECTOR)
    require(header[:8] == b"EFI PART", "missing primary GPT header")
    header_size = struct.unpack_from("<I", header, 12)[0]
    require(92 <= header_size <= SECTOR, "invalid GPT header size")
    saved_crc = struct.unpack_from("<I", header, 16)[0]
    h = bytearray(header[:header_size])
    struct.pack_into("<I", h, 16, 0)
    require((zlib.crc32(h) & 0xFFFFFFFF) == saved_crc, "primary GPT header CRC mismatch")
    current_lba, backup_lba = struct.unpack_from("<QQ", header, 24)
    table_lba = struct.unpack_from("<Q", header, 72)[0]
    count, stride, table_crc = struct.unpack_from("<III", header, 80)
    require(current_lba == 1 and backup_lba == total - 1, "unexpected GPT LBA geometry")
    require(0 < count <= 128 and stride == 128, "unsupported GPT entry geometry")
    table_bytes = count * stride
    require(table_lba * SECTOR + table_bytes <= size, "GPT entry table outside image")
    table = read_at(image, table_lba * SECTOR, table_bytes)
    require((zlib.crc32(table) & 0xFFFFFFFF) == table_crc, "GPT entry-array CRC mismatch")
    backup = read_at(image, (total - 1) * SECTOR, SECTOR)
    require(backup[:8] == b"EFI PART", "missing backup GPT header")
    backup_size = struct.unpack_from("<I", backup, 12)[0]
    require(92 <= backup_size <= SECTOR, "invalid backup GPT header size")
    backup_crc = struct.unpack_from("<I", backup, 16)[0]
    backup_check = bytearray(backup[:backup_size])
    struct.pack_into("<I", backup_check, 16, 0)
    require((zlib.crc32(backup_check) & 0xFFFFFFFF) == backup_crc, "backup GPT header CRC mismatch")
    backup_current, backup_primary = struct.unpack_from("<QQ", backup, 24)
    backup_table_lba = struct.unpack_from("<Q", backup, 72)[0]
    backup_count, backup_stride, backup_table_crc = struct.unpack_from("<III", backup, 80)
    require(backup_current == total - 1 and backup_primary == 1 and
            backup_count == count and backup_stride == stride and backup_table_crc == table_crc,
            "primary/backup GPT metadata differs")
    backup_table = read_at(image, backup_table_lba * SECTOR, table_bytes)
    require(backup_table == table, "primary/backup GPT entry arrays differ")
    parts = {}
    occupied = []
    for index in range(count):
        entry = table[index * stride:(index + 1) * stride]
        if not any(entry[:16]):
            continue
        first, last = struct.unpack_from("<QQ", entry, 32)
        require(first <= last and last < total, "invalid GPT partition bounds")
        name = entry[56:128].decode("utf-16-le").rstrip("\0")
        require(name and name not in parts, "empty or duplicate GPT partition name")
        parts[name] = (first, last - first + 1)
        occupied.append((first, last + 1, name))
    require("boot" in parts, "GPT has no partition named 'boot'")
    boot_lba, boot_sectors = parts["boot"]
    require((boot_lba, boot_sectors) == (BOOT_PARTITION_LBA, BOOT_PARTITION_SECTORS),
            "RG34XX boot partition geometry differs from pinned source")
    for start, end, name in occupied:
        require(end <= BOOT0_PRIMARY_LBA or start >= BOOT0_PRIMARY_LBA + CAPSULE_BYTES // SECTOR,
                f"GPT partition {name!r} overlaps primary capsule write range")
        require(end <= BOOT0_BACKUP_LBA or start >= BOOT0_BACKUP_LBA + BOOT0_BYTES // SECTOR,
                f"GPT partition {name!r} overlaps secondary Boot0 range")
    return total, parts


def validate_inputs(source: Path, raw: Path, capsule: Path, firmware: Path,
                    native_manifest_path: Path, spl_manifest_path: Path,
                    capsule_manifest_path: Path) -> dict:
    require(all(path.is_file() for path in
                (source, raw, capsule, firmware, native_manifest_path, spl_manifest_path, capsule_manifest_path)),
            "all input files must exist")
    total_sectors, parts = gpt_partitions(source)
    native = json.loads(native_manifest_path.read_text())
    spl = json.loads(spl_manifest_path.read_text())
    cap = json.loads(capsule_manifest_path.read_text())
    raw_bytes = raw.read_bytes()
    capsule_bytes = capsule.read_bytes()
    firmware_bytes = firmware.read_bytes()
    require(len(raw_bytes) == 6252 and sha(raw_bytes) == RAW_SHA256,
            "LK raw is not the pinned 6,252-byte candidate")
    require(native.get("target") == "rg34xx" and native.get("generation") == GENERATION and
            native.get("source_boot0_sha256") == STOCK_BOOT0_SHA256,
            "native manifest target/generation/stock Boot0 mismatch")
    require(native.get("lk_bl33_override", {}).get("raw_sha256") == sha(raw_bytes),
            "native manifest does not bind the supplied LK raw")
    require(native.get("firmware_bytes") == FIRMWARE_BYTES and
            native.get("firmware_sha256") == FIRMWARE_SHA256 and
            len(firmware_bytes) == FIRMWARE_BYTES and sha(firmware_bytes) == FIRMWARE_SHA256 and
            native.get("firmware_fnv") == fnv1a(firmware_bytes),
            "candidate firmware differs from the paired native manifest")
    require(native.get("loader_bytes") == 32768 and
            native.get("loader_sha256") == "695189f54c1acb41febbcd9b076ff3075def437f7ad15933661f4b75ceed9e88",
            "native loader extent/hash differs from the paired candidate")
    require(spl.get("spl_bytes") == 49152 and spl.get("spl_sha256") == SPL_SHA256 and
            spl_generation(spl) == GENERATION and spl.get("native_dram") is True and
            spl.get("inner_mode") == "adopt-only" and spl.get("protocol_version") == 2 and
            spl.get("raw_capsule") == native.get("raw_capsule"),
            "SPL is not the paired RG34XX raw-capsule v2 adopt-only build")
    require(cap.get("raw_image_bytes") == CAPSULE_BYTES and cap.get("raw_image_sha256") == CAPSULE_SHA256 and
            cap.get("generation") == GENERATION and cap.get("native_sha256") == SPL_SHA256 and
            cap.get("stock_sha256") == STOCK_BOOT0_SHA256 and cap.get("diagnostic") is False and
            cap.get("durable_install_eligible") is False and cap.get("hardware_qualified") is False,
            "capsule manifest is not the paired non-installable capsule")
    require(cap.get("native_manifest_sha256") == sha(native_manifest_path.read_bytes()),
            "capsule/native manifest hash mismatch")
    require(cap.get("inner_manifest_sha256") == sha(spl_manifest_path.read_bytes()),
            "capsule/SPL manifest hash mismatch")
    require(len(capsule_bytes) == CAPSULE_BYTES and sha(capsule_bytes) == CAPSULE_SHA256 and
            egon_valid(capsule_bytes, CAPSULE_BYTES),
            "capsule bytes/hash/eGON checksum mismatch")
    embedded_stock = capsule_bytes[0x1000:0x11000]
    embedded_spl = capsule_bytes[0x11000:0x1D000]
    require(sha(embedded_stock) == STOCK_BOOT0_SHA256 and egon_valid(embedded_stock, BOOT0_BYTES),
            "capsule embedded stock Boot0 invalid")
    require(sha(embedded_spl) == SPL_SHA256 and egon_valid(embedded_spl, 49152) and
            cap.get("native_fnv") == fnv1a(embedded_spl) and
            cap.get("stock_fnv") == fnv1a(embedded_stock),
            "capsule embedded SPL/stock payload integrity mismatch")
    regions = native.get("firmware_regions")
    require(isinstance(regions, list) and len(regions) == 4, "native firmware extent table missing")
    extents = []
    for item in regions:
        off, count, destination = item.get("offset"), item.get("bytes"), item.get("destination")
        require(isinstance(off, int) and isinstance(count, int) and isinstance(destination, int) and
                off >= 0 and count > 0 and off % SECTOR == 0 and count % SECTOR == 0 and
                off + count <= len(firmware_bytes), "invalid firmware extent")
        extents.append((off, off + count))
    for left, right in zip(sorted(extents), sorted(extents)[1:]):
        require(left[1] <= right[0], "native firmware extents overlap")
    loader = next((item for item in regions if item.get("name") == "loader"), None)
    require(loader and loader.get("destination") == 0x4A000000 and loader.get("bytes") == 32768,
            "firmware does not carry the exact 32 KiB BL33 loader at 0x4a000000")
    boot_lba, boot_sectors = parts["boot"]
    boot_start = boot_lba * SECTOR
    require(FIRMWARE_OFFSET + FIRMWARE_BYTES <= boot_sectors * SECTOR and
            IMAGE_OFFSET + native["image_bytes"] <= boot_sectors * SECTOR,
            "native payload exceeds p4")
    require(native.get("image_sha256") == STOCK_IMAGE_SHA256 and
            native.get("boot_partition_lba") == BOOT_PARTITION_LBA,
            "native candidate is not based on the pinned RG34XX BOL4/p4 layout")
    original_boot0 = read_at(source, BOOT0_PRIMARY_LBA * SECTOR, CAPSULE_BYTES)
    backup_boot0 = read_at(source, BOOT0_BACKUP_LBA * SECTOR, BOOT0_BYTES)
    require(valid_source_primary_boot0(original_boot0),
            "source disk primary Boot0 is neither the pinned 64 KiB stock image nor a valid 128 KiB eGON image")
    require(egon_valid(backup_boot0, BOOT0_BYTES),
            "source disk secondary Boot0 is not a valid 64 KiB eGON image")
    old_firmware = read_at(source, boot_start + FIRMWARE_OFFSET, FIRMWARE_BYTES)
    old_image = read_at(source, boot_start + IMAGE_OFFSET, native["image_bytes"])
    require(sha(old_firmware) == STOCK_FIRMWARE_SHA256,
            "source p4+40 MiB firmware is not the pinned stock generation")
    require(sha(old_image) == STOCK_IMAGE_SHA256,
            "source p4+48 MiB BOL4 image is not the pinned RG34XX source")
    return {
        "source_bytes": source.stat().st_size,
        "source_sha256": sha_file(source),
        "source_disk_sectors": total_sectors,
        "boot_partition_lba": boot_lba,
        "boot_partition_sectors": boot_sectors,
        "primary_boot0_lba": BOOT0_PRIMARY_LBA,
        "secondary_boot0_lba_preserved": BOOT0_BACKUP_LBA,
        "raw_lk_sha256": sha(raw_bytes),
        "capsule_sha256": sha(capsule_bytes),
        "firmware_sha256": sha(firmware_bytes),
        "generation": GENERATION,
        "output_changes": [
            {"offset": BOOT0_PRIMARY_LBA * SECTOR, "bytes": CAPSULE_BYTES, "purpose": "primary capsule candidate"},
            {"offset": boot_start + FIRMWARE_OFFSET, "bytes": FIRMWARE_BYTES, "purpose": "paired native firmware"}
        ],
        "active_bol4_preserved_sha256": sha(old_image),
        "hardware_qualified": False,
        "bootable": False,
        "installable": False,
        "device_io_performed": False,
        "payload_execution_authorized": False,
        "warning": "Host-assembled candidate only. Boot-ROM lookup, physical WDT retention, BL33 memory ownership and UART observation remain unqualified."
    }


def compare_outside_ranges(left: Path, right: Path, ranges: list[tuple[int, int]]) -> bool:
    size = left.stat().st_size
    if right.stat().st_size != size:
        return False
    cursor = 0
    with left.open("rb") as a, right.open("rb") as b:
        for start, length in sorted(ranges) + [(size, 0)]:
            while cursor < start:
                count = min(4 * 1024 * 1024, start - cursor)
                if a.read(count) != b.read(count):
                    return False
                cursor += count
            a.seek(start + length)
            b.seek(start + length)
            cursor = start + length
    return True


def build(source: Path, raw: Path, capsule: Path, firmware: Path,
          native_manifest: Path, spl_manifest: Path, capsule_manifest: Path,
          output_dir: Path) -> dict:
    require(not output_dir.exists(), "output directory must be new; never overwrite prior evidence")
    report = validate_inputs(source, raw, capsule, firmware, native_manifest, spl_manifest, capsule_manifest)
    output_dir.mkdir(parents=True)
    image_out = output_dir / "rg34xx-h700-test-candidate.img"
    shutil.copyfile(source, image_out)
    boot_start = report["boot_partition_lba"] * SECTOR
    with image_out.open("r+b", buffering=0) as stream:
        stream.seek(BOOT0_PRIMARY_LBA * SECTOR)
        require(stream.write(capsule.read_bytes()) == CAPSULE_BYTES, "short capsule write to output image")
        stream.seek(boot_start + FIRMWARE_OFFSET)
        require(stream.write(firmware.read_bytes()) == FIRMWARE_BYTES, "short firmware write to output image")
        stream.flush()
    report["output_image"] = image_out.name
    report["output_bytes"] = image_out.stat().st_size
    report["output_sha256"] = sha_file(image_out)
    report["source_unchanged"] = sha_file(source) == report["source_sha256"]
    require(report["source_unchanged"], "source image changed during assembly")
    report["readback_checks"] = {
        "capsule_exact": sha(read_at(image_out, BOOT0_PRIMARY_LBA * SECTOR, CAPSULE_BYTES)) == CAPSULE_SHA256,
        "firmware_exact": sha(read_at(image_out, boot_start + FIRMWARE_OFFSET, FIRMWARE_BYTES)) == FIRMWARE_SHA256,
        "secondary_boot0_unchanged": read_at(image_out, BOOT0_BACKUP_LBA * SECTOR, BOOT0_BYTES) ==
                                     read_at(source, BOOT0_BACKUP_LBA * SECTOR, BOOT0_BYTES),
        "bol4_image_unchanged": read_at(image_out, boot_start + IMAGE_OFFSET, 8556544) ==
                                read_at(source, boot_start + IMAGE_OFFSET, 8556544),
        "all_outside_declared_ranges_unchanged": compare_outside_ranges(
            source, image_out, [(BOOT0_PRIMARY_LBA * SECTOR, CAPSULE_BYTES),
                                (boot_start + FIRMWARE_OFFSET, FIRMWARE_BYTES)])
    }
    require(all(report["readback_checks"].values()), "candidate image readback verification failed")
    (output_dir / "preflight.json").write_text(json.dumps(report, indent=2) + "\n")
    (output_dir / "SHA256SUMS.txt").write_text(
        f"{report['output_sha256']}  {image_out.name}\n"
        f"{report['raw_lk_sha256']}  source-lk.raw.sha256\n"
        f"{report['capsule_sha256']}  source-capsule.bin\n"
        f"{report['firmware_sha256']}  source-firmware.bin\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source-disk", "lk-raw", "capsule", "firmware", "native-manifest",
                 "spl-manifest", "capsule-manifest", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    report = build(args.source_disk, args.lk_raw, args.capsule, args.firmware,
                   args.native_manifest, args.spl_manifest, args.capsule_manifest, args.output_dir)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
