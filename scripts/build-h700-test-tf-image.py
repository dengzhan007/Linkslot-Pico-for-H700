#!/usr/bin/env python3
"""Assemble a NON-BOOTABLE RG34XX test-media image from a full-card backup.

Two modes, both host-only (this tool never opens a block device):

  candidate  writes the 128 KiB capsule at LBA 16 and the paired native
             firmware at p4+40 MiB; the firmware carries the Linkslot LK raw.
  control    writes the same capsule and a native firmware whose 32 KiB BL33
             loader is the vendor u-boot rebuilt from BaseOS source, so the
             only difference between the control and candidate images is that
             loader extent.

Why control also writes the firmware range: the source image is a BaseOS-built
card image, and BaseOS writes the native release committed in its own repository.
The control generation rebuilt from BaseOS source turns out to be byte-exact to
that pinned release (loader 48b2a837, firmware dc9dc3ae, image d71e5bd8), so for
control the firmware write is a no-op over the source and the capsule is the only
real change.  The report records that instead of pretending otherwise; the
candidate's firmware is the same generation with the LK raw in the loader extent.

All expected hashes come from a profile produced by
`scripts/make-h700-image-profile.py`.  Hard-coded candidate constants were
removed because they silently went stale every time the generation changed.

Output is always bootable=false / installable=false: Boot-ROM lookup, BL33
memory ownership and external observation remain unqualified.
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
LOADER_EXTENT_BYTES = 32768
MODES = ("candidate", "control")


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


def valid_source_primary_boot0(data: bytes, stock_boot0_sha256: str | None = None) -> bool:
    """Accept the observed 64 KiB stock or 128 KiB BaseOS primary eGON layout."""
    if len(data) != CAPSULE_BYTES:
        return False
    stock_64k = data[:BOOT0_BYTES]
    if stock_boot0_sha256 and sha(stock_64k) == stock_boot0_sha256 and egon_valid(stock_64k, BOOT0_BYTES):
        return True
    return egon_valid(data, CAPSULE_BYTES)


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


def load_profile(path: Path) -> dict:
    profile = json.loads(path.read_text())
    require(profile.get("target") == "rg34xx", "profile target is not rg34xx")
    require(profile.get("mode") in MODES, f"profile mode must be one of {MODES}")
    for key in ("generation", "stock_boot0_sha256", "loader", "firmware", "spl", "capsule", "bol4"):
        require(key in profile, f"profile is missing {key!r}")
    require(profile["loader"].get("bytes") == LOADER_EXTENT_BYTES, "profile loader extent is not 32 KiB")
    if profile["mode"] == "candidate":
        require(profile.get("lk_override"), "candidate profile must carry lk_override")
    else:
        require(profile.get("lk_override") is None, "control profile must not carry lk_override")
    return profile


def validate_inputs(source: Path, capsule: Path, firmware: Path,
                    native_manifest_path: Path, spl_manifest_path: Path,
                    capsule_manifest_path: Path, profile: dict,
                    raw: Path | None = None) -> dict:
    mode = profile["mode"]
    required = [source, capsule, firmware, native_manifest_path, spl_manifest_path, capsule_manifest_path]
    if mode == "candidate":
        require(raw is not None, "candidate mode requires --lk-raw")
        required.append(raw)
    require(all(path.is_file() for path in required), "all input files must exist")

    total_sectors, parts = gpt_partitions(source)
    native = json.loads(native_manifest_path.read_text())
    spl = json.loads(spl_manifest_path.read_text())
    cap = json.loads(capsule_manifest_path.read_text())
    capsule_bytes = capsule.read_bytes()
    firmware_bytes = firmware.read_bytes()
    generation = profile["generation"]
    require(profile["capsule"].get("bytes") == CAPSULE_BYTES, "profile capsule extent is not 128 KiB")

    # Manifest bindings
    require(native.get("target") == "rg34xx" and native.get("generation") == generation and
            native.get("source_boot0_sha256") == profile["stock_boot0_sha256"],
            "native manifest target/generation/stock Boot0 mismatch")
    require(native.get("loader_bytes") == profile["loader"]["bytes"] and
            native.get("loader_sha256") == profile["loader"]["sha256"],
            "native loader extent/hash differs from the profile")
    require(native.get("firmware_bytes") == profile["firmware"]["bytes"] and
            native.get("firmware_sha256") == profile["firmware"]["sha256"] and
            len(firmware_bytes) == profile["firmware"]["bytes"] and
            sha(firmware_bytes) == profile["firmware"]["sha256"] and
            native.get("firmware_fnv") == fnv1a(firmware_bytes) == profile["firmware"]["fnv"],
            "firmware differs from the profiled native manifest")
    require(spl.get("spl_bytes") == profile["spl"]["bytes"] and
            spl.get("spl_sha256") == profile["spl"]["sha256"] and
            spl_generation(spl) == generation and spl.get("native_dram") is True and
            spl.get("inner_mode") == "adopt-only" and spl.get("protocol_version") == 2 and
            spl.get("raw_capsule") == native.get("raw_capsule"),
            "SPL is not the profiled RG34XX raw-capsule v2 adopt-only build")
    require(cap.get("raw_image_bytes") == CAPSULE_BYTES and
            cap.get("raw_image_sha256") == profile["capsule"]["sha256"] and
            cap.get("generation") == generation and cap.get("native_sha256") == profile["spl"]["sha256"] and
            cap.get("stock_sha256") == profile["stock_boot0_sha256"] and cap.get("diagnostic") is False and
            cap.get("durable_install_eligible") is False and cap.get("hardware_qualified") is False,
            "capsule manifest is not the profiled non-installable capsule")
    require(cap.get("native_manifest_sha256") == sha(native_manifest_path.read_bytes()),
            "capsule/native manifest hash mismatch")
    require(cap.get("inner_manifest_sha256") == sha(spl_manifest_path.read_bytes()),
            "capsule/SPL manifest hash mismatch")
    require(len(capsule_bytes) == CAPSULE_BYTES and
            sha(capsule_bytes) == profile["capsule"]["sha256"] and
            egon_valid(capsule_bytes, CAPSULE_BYTES),
            "capsule bytes/hash/eGON checksum mismatch")

    embedded_stock = capsule_bytes[0x1000:0x11000]
    embedded_spl = capsule_bytes[0x11000:0x1D000]
    require(sha(embedded_stock) == profile["stock_boot0_sha256"] and
            egon_valid(embedded_stock, BOOT0_BYTES), "capsule embedded stock Boot0 invalid")
    require(sha(embedded_spl) == profile["spl"]["sha256"] and egon_valid(embedded_spl, 49152),
            "capsule embedded SPL integrity mismatch")
    require(fnv1a(embedded_spl) == cap.get("native_fnv") and fnv1a(embedded_stock) == cap.get("stock_fnv"),
            "capsule embedded FNV mismatch")

    # Firmware layout
    regions = native.get("firmware_regions")
    require(isinstance(regions, list) and len(regions) == 4, "native firmware extent table missing")
    extents = []
    # The firmware is written as one file at a fixed byte offset, so its internal
    # regions are byte-granular (real RG34XX extents are e.g. 107,216 and 2,336
    # bytes).  Only the extents themselves have to be sane and non-overlapping.
    for item in regions:
        off, count, destination = item.get("offset"), item.get("bytes"), item.get("destination")
        require(isinstance(off, int) and isinstance(count, int) and isinstance(destination, int) and
                off >= 0 and count > 0 and off + count <= len(firmware_bytes),
                "invalid firmware extent")
        extents.append((off, off + count))
    for left, right in zip(sorted(extents), sorted(extents)[1:]):
        require(left[1] <= right[0], "native firmware extents overlap")
    loader = next((item for item in regions if item.get("name") == "loader"), None)
    require(loader and loader.get("destination") == 0x4A000000 and loader.get("bytes") == LOADER_EXTENT_BYTES,
            "firmware does not carry the exact 32 KiB BL33 loader at 0x4a000000")

    boot_lba, boot_sectors = parts["boot"]
    boot_start = boot_lba * SECTOR
    require(FIRMWARE_OFFSET + FIRMWARE_BYTES <= boot_sectors * SECTOR and
            IMAGE_OFFSET + profile["bol4"]["bytes"] <= boot_sectors * SECTOR,
            "native payload exceeds p4")
    require(native.get("image_sha256") == profile["bol4"]["sha256"] and
            native.get("boot_partition_lba") == boot_lba,
            "native candidate is not based on the profiled RG34XX BOL4/p4 layout")

    original_boot0 = read_at(source, BOOT0_PRIMARY_LBA * SECTOR, CAPSULE_BYTES)
    backup_boot0 = read_at(source, BOOT0_BACKUP_LBA * SECTOR, BOOT0_BYTES)
    require(valid_source_primary_boot0(original_boot0, profile["stock_boot0_sha256"]),
            "source disk primary Boot0 is neither the pinned stock image nor a valid 128 KiB eGON image")
    require(egon_valid(backup_boot0, BOOT0_BYTES),
            "source disk secondary Boot0 is not a valid 64 KiB eGON image")
    old_firmware = read_at(source, boot_start + FIRMWARE_OFFSET, FIRMWARE_BYTES)
    old_image = read_at(source, boot_start + IMAGE_OFFSET, profile["bol4"]["bytes"])
    require(sha(old_image) == profile["bol4"]["sha256"],
            "source p4+48 MiB BOL4 image is not the profiled RG34XX source")

    overide_check = None
    if mode == "candidate":
        raw_bytes = raw.read_bytes()
        override = native.get("lk_bl33_override") or {}
        require(len(raw_bytes) == profile["lk_override"]["bytes"] == override.get("raw_bytes") and
                sha(raw_bytes) == profile["lk_override"]["sha256"] == override.get("raw_sha256"),
                "LK raw differs from the profiled override")
        require(override.get("loader_extent_bytes") == LOADER_EXTENT_BYTES and
                override.get("loader_extent_preserved") is True and
                override.get("device_execution_verified") is False,
                "native override does not preserve the 32 KiB loader extent")
        require(sha(old_firmware) != profile["firmware"]["sha256"],
                "candidate firmware is identical to the source firmware; nothing would be tested")
        overide_check = {"lk_replaces_vendor_loader": True, "raw_sha256": sha(raw_bytes)}
    loader_offset = loader["offset"]
    profiled_loader = firmware_bytes[loader_offset:loader_offset + LOADER_EXTENT_BYTES]
    source_loader = old_firmware[loader_offset:loader_offset + LOADER_EXTENT_BYTES]
    require(sha(profiled_loader) == profile["loader"]["sha256"],
            "firmware loader extent is not the profiled 32 KiB loader")

    if mode == "control":
        require(not native.get("lk_bl33_override"),
                "control firmware was built with the LK override; rebuild without the patch")
        require(sha(original_boot0) != sha(capsule_bytes),
                "control capsule equals the source capsule; nothing would be tested")
        # The control generation rebuilt from BaseOS source is byte-exact to the
        # pinned vendor release (loader 48b2a837, firmware dc9dc3ae, image
        # d71e5bd8), so its firmware write is a no-op over the source image.
        # That is a pass, not a failure: it is what proves the rebuild is
        # faithful.  Record it rather than rejecting it.
        overide_check = {
            "lk_replaces_vendor_loader": False,
            "isolated_variable": "capsule (+ firmware only when the rebuild differs)",
            "loader_extent_matches_source": profiled_loader == source_loader,
            "firmware_matches_source": sha(old_firmware) == sha(firmware_bytes),
        }

    output_changes = [
        {"offset": BOOT0_PRIMARY_LBA * SECTOR, "bytes": CAPSULE_BYTES,
         "purpose": "control capsule" if mode == "control" else "primary capsule candidate"},
        {"offset": boot_start + FIRMWARE_OFFSET, "bytes": FIRMWARE_BYTES,
         "purpose": "control native firmware (vendor loader)" if mode == "control"
                    else "paired native firmware"},
    ]

    return {
        "mode": mode,
        "source_bytes": source.stat().st_size,
        "source_sha256": sha_file(source),
        "source_disk_sectors": total_sectors,
        "boot_partition_lba": boot_lba,
        "boot_partition_sectors": boot_sectors,
        "primary_boot0_lba": BOOT0_PRIMARY_LBA,
        "secondary_boot0_lba_preserved": BOOT0_BACKUP_LBA,
        "raw_lk_sha256": profile["lk_override"]["sha256"] if profile["lk_override"] else None,
        "capsule_sha256": sha(capsule_bytes),
        "firmware_sha256": sha(firmware_bytes),
        "generation": generation,
        "override": overide_check,
        "output_changes": output_changes,
        "active_bol4_preserved_sha256": sha(old_image),
        "hardware_qualified": False,
        "bootable": False,
        "installable": False,
        "device_io_performed": False,
        "payload_execution_authorized": False,
        "warning": "Host-assembled image only. Boot-ROM lookup, physical WDT retention, "
                   "BL33 memory ownership and UART observation remain unqualified.",
    }


def compare_outside_ranges(left: Path, right: Path, ranges: list[tuple[int, int]]) -> bool:
    size = left.stat().st_size
    if right.stat().st_size != size:
        return False
    return _compare(left, right, ranges, size)


def _compare(left: Path, right: Path, ranges: list[tuple[int, int]], size: int) -> bool:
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


def build(source: Path, capsule: Path, firmware: Path,
          native_manifest: Path, spl_manifest: Path, capsule_manifest: Path,
          profile_path: Path, output_dir: Path, raw: Path | None = None) -> dict:
    require(not output_dir.exists(), "output directory must be new; never overwrite prior evidence")
    profile = load_profile(profile_path)
    report = validate_inputs(source, capsule, firmware, native_manifest, spl_manifest,
                             capsule_manifest, profile, raw)
    output_dir.mkdir(parents=True)
    name = "rg34xx-h700-test-candidate.img" if profile["mode"] == "candidate" \
        else "rg34xx-h700-control.img"
    image_out = output_dir / name
    shutil.copyfile(source, image_out)
    boot_start = report["boot_partition_lba"] * SECTOR
    with image_out.open("r+b", buffering=0) as stream:
        stream.seek(BOOT0_PRIMARY_LBA * SECTOR)
        require(stream.write(capsule.read_bytes()) == CAPSULE_BYTES, "short capsule write to output image")
        stream.seek(boot_start + FIRMWARE_OFFSET)
        require(stream.write(firmware.read_bytes()) == FIRMWARE_BYTES,
                "short firmware write to output image")
        stream.flush()
    report["output_image"] = image_out.name
    report["output_bytes"] = image_out.stat().st_size
    report["output_sha256"] = sha_file(image_out)
    report["source_unchanged"] = sha_file(source) == report["source_sha256"]
    require(report["source_unchanged"], "source image changed during assembly")
    checks = {
        "capsule_exact": sha(read_at(image_out, BOOT0_PRIMARY_LBA * SECTOR, CAPSULE_BYTES)) ==
                         profile["capsule"]["sha256"],
        "secondary_boot0_unchanged": read_at(image_out, BOOT0_BACKUP_LBA * SECTOR, BOOT0_BYTES) ==
                                     read_at(source, BOOT0_BACKUP_LBA * SECTOR, BOOT0_BYTES),
        "bol4_image_unchanged": read_at(image_out, boot_start + IMAGE_OFFSET, profile["bol4"]["bytes"]) ==
                                read_at(source, boot_start + IMAGE_OFFSET, profile["bol4"]["bytes"]),
    }
    changed = [(BOOT0_PRIMARY_LBA * SECTOR, CAPSULE_BYTES)]
    checks["firmware_exact"] = (sha(read_at(image_out, boot_start + FIRMWARE_OFFSET, FIRMWARE_BYTES))
                                == profile["firmware"]["sha256"])
    changed.append((boot_start + FIRMWARE_OFFSET, FIRMWARE_BYTES))
    checks["all_outside_declared_ranges_unchanged"] = compare_outside_ranges(source, image_out, changed)
    report["readback_checks"] = checks
    require(all(report["readback_checks"].values()), "image readback verification failed")
    (output_dir / "preflight.json").write_text(json.dumps(report, indent=2) + "\n")
    sums = [f"{report['output_sha256']}  {image_out.name}",
            f"{report['capsule_sha256']}  source-capsule.bin",
            f"{report['firmware_sha256']}  source-firmware.bin"]
    if report["raw_lk_sha256"]:
        sums.append(f"{report['raw_lk_sha256']}  source-lk.raw.sha256")
    (output_dir / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source-disk", "capsule", "firmware", "native-manifest", "spl-manifest",
                 "capsule-manifest", "profile", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--lk-raw", type=Path)
    args = parser.parse_args()
    report = build(args.source_disk, args.capsule, args.firmware, args.native_manifest,
                   args.spl_manifest, args.capsule_manifest, args.profile, args.output_dir,
                   args.lk_raw)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
