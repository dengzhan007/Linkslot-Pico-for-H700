#!/usr/bin/env python3
"""Build a host-only, one-shot RG34XX snapshot-halt test-card image.

The image contains three host-written regions: diagnostic primary eGON at
LBA 16, the BOSP bootstrap/checkpoint record at LBA 0x56000, and the pinned
stock Boot0 restore source at LBA 0x56001. At runtime the SPL checkpoints
LBA 0x56000 and restores stock Boot0 to LBA 16 before entering the
post-DRAM snapshot halt. All other source-image bytes remain unchanged.

This creates a file only. It never opens a block device or writes a TF card.
The image is unqualified and must only be used on a separate, replaceable
test TF after explicit authorization for this exact image hash and its
runtime test-card writes.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import pathlib
import shutil
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
SOURCE_IMAGE_SHA256 = "6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0"
SECTOR = 512
PRIMARY_LBA = 16
PRIMARY_BYTES = 128 * 1024
RAW_SPL_BYTES = 49_152
EGON_CHECKSUM_MAGIC = 0x5F0A6C39
EXPECTED_TEXT_BASE = 0x20060
EXPECTED_BRANCH_TARGET = 0x60
RESULT_LBA = 0x56000
SOURCE_LBA = RESULT_LBA + 1
BOOT0_BYTES = 0x10000
BOSP_MAGIC = 0x50534F42


def load_module(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load helper module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fnv1a32(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def make_bootstrap_journal() -> bytes:
    """Match verify-early-mmc.py's one-shot restore-primary handoff fixture."""
    journal = bytearray(SECTOR)
    struct.pack_into("<4I", journal, 0, BOSP_MAGIC, 1, 2, 10)
    struct.pack_into("<I", journal, 44 * 4, 0)  # no separate DRAM-control trial
    struct.pack_into("<I", journal, 45 * 4, PRIMARY_LBA)  # restore stock Boot0 to LBA 16
    struct.pack_into("<I", journal, 47 * 4, 1)  # enter vendor handoff after restore
    struct.pack_into("<I", journal, 508, fnv1a32(journal[:508]))
    return bytes(journal)


def require_regular_file(path: pathlib.Path, label: str) -> None:
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"{label} must be an existing regular file: {path}")


def parse_config(text: str, key: str) -> int:
    prefix = key + "="
    values = [line[len(prefix):].strip() for line in text.splitlines()
              if line.startswith(prefix)]
    if len(values) != 1:
        raise ValueError(f"{key} must appear exactly once in SPL config")
    return int(values[0], 0)


def validate_spl_inputs(raw: bytes, spl_elf: bytes, audit: dict,
                        diagnostic: dict, production: dict,
                        config_text: str, source_primary: bytes) -> dict:
    if len(raw) != RAW_SPL_BYTES:
        raise ValueError(f"diagnostic SPL must be {RAW_SPL_BYTES} bytes")
    if not egon_valid(raw, RAW_SPL_BYTES):
        raise ValueError("diagnostic SPL raw eGON header/checksum is invalid")
    if audit.get("verdict") != "checked":
        raise ValueError("snapshot audit verdict is not checked")
    required_true = (
        "halt_after_snapshot",
        "parks_in_el3_after_snapshot",
    )
    for key in required_true:
        if audit.get(key) is not True:
            raise ValueError(f"snapshot audit {key} is not true")
    required_false = (
        "direct_handoff_called",
        "toc_package_read_before_halt",
        "bl33_copy_before_halt",
    )
    for key in required_false:
        if audit.get(key) is not False:
            raise ValueError(f"snapshot audit {key} is not false")
    if audit.get("direct_handoff_call_pc") is not None:
        raise ValueError("halt diagnostic unexpectedly has a direct-handoff PC")
    if audit.get("diagnostic_raw_bytes") != len(raw):
        raise ValueError("snapshot audit diagnostic raw length does not match SPL input")
    if audit.get("diagnostic_raw_sha256") != sha_bytes(raw):
        raise ValueError("snapshot audit diagnostic raw SHA-256 does not match SPL input")
    if audit.get("diagnostic_elf_sha256") != sha_bytes(spl_elf):
        raise ValueError("snapshot audit diagnostic ELF SHA-256 does not match ELF input")
    if diagnostic.get("elf", {}).get("sha256") != sha_bytes(spl_elf):
        raise ValueError("diagnostic build-inputs ELF SHA-256 does not match ELF input")
    if diagnostic.get("diagnostic_mode") != "halt-before-toc-read":
        raise ValueError("diagnostic build-inputs mode is not halt-before-toc-read")
    verification = diagnostic.get("verification", {})
    if verification.get("toc_read_performed") is not False:
        raise ValueError("diagnostic build-inputs does not prove TOC read is absent")
    if verification.get("toc_fnv_audit") != "not-applicable-before-package-read":
        raise ValueError("diagnostic TOC FNV scope is not explicitly not-applicable")
    if verification.get("match") is not None:
        raise ValueError("diagnostic TOC FNV match must be null/not-applicable, not pass")
    production_verification = production.get("verification", {})
    if production_verification.get("match") is not True:
        raise ValueError("production build-inputs TOC FNV verification did not pass")
    diagnostic_package = diagnostic.get("package", {}).get("sha256")
    production_package = production.get("package", {}).get("sha256")
    if not diagnostic_package or diagnostic_package != production_package:
        raise ValueError("production and diagnostic builds do not share the same package SHA")
    boot0_sha = diagnostic.get("boot0", {}).get("sha256")
    embedded_boot0 = source_primary[0x1000:0x11000]
    embedded_boot0_sha = sha_bytes(embedded_boot0)
    if boot0_sha != embedded_boot0_sha:
        raise ValueError("SPL DRAM-parameter Boot0 does not match the source image's embedded Boot0")
    if len(embedded_boot0) != BOOT0_BYTES or embedded_boot0[4:12] != b"eGON.BT0":
        raise ValueError("embedded stock Boot0 restore source has an invalid eGON header")
    boot0_fnv = fnv1a32(embedded_boot0)
    expected_boot0_fnv = next(
        (int(flag.split("=", 1)[1].rstrip("u"), 0)
         for flag in diagnostic.get("defines", [])
         if flag.startswith("-DBASEOS_BOOT0_FNV=")),
        None)
    if expected_boot0_fnv is None or boot0_fnv != expected_boot0_fnv:
        raise ValueError("embedded stock Boot0 FNV does not match the SPL build define")
    if raw[4:12] != b"eGON.BT0":
        raise ValueError("diagnostic SPL does not have an eGON.BT0 header")
    declared_size = struct.unpack_from("<I", raw, 0x10)[0]
    if declared_size != len(raw):
        raise ValueError("diagnostic SPL eGON length does not match its raw size")
    if parse_config(config_text, "CONFIG_SPL_TEXT_BASE") != EXPECTED_TEXT_BASE:
        raise ValueError("SPL text base is not 0x20060")
    if parse_config(config_text, "CONFIG_SPL_BSS_START_ADDR") != 0x30000:
        raise ValueError("SPL BSS start differs from the audited SRAM layout")
    if parse_config(config_text, "CONFIG_SPL_STACK") != 0x52A00:
        raise ValueError("SPL stack differs from the audited SRAM layout")
    instruction = struct.unpack_from("<I", raw, 0)[0]
    if (instruction & 0x0F000000) != 0x0A000000:
        raise ValueError("eGON first instruction is not an unconditional ARM branch")
    imm24 = instruction & 0x00FFFFFF
    if imm24 & 0x00800000:
        imm24 -= 1 << 24
    branch_target = 8 + (imm24 << 2)
    if branch_target != EXPECTED_BRANCH_TARGET:
        raise ValueError(f"eGON branch target {branch_target:#x} != {EXPECTED_BRANCH_TARGET:#x}")
    return {
        "raw_sha256": sha_bytes(raw),
        "elf_sha256": sha_bytes(spl_elf),
        "embedded_boot0_sha256": embedded_boot0_sha,
        "embedded_boot0_fnv1a32": f"0x{boot0_fnv:08x}",
        "package_sha256": diagnostic_package,
        "production_toc_fnv_match": True,
        "diagnostic_toc_read_performed": False,
        "text_base": EXPECTED_TEXT_BASE,
        "branch_target_offset": branch_target,
    }


def egon_valid(blob: bytes, expected_size: int) -> bool:
    if len(blob) != expected_size or blob[4:12] != b"eGON.BT0":
        return False
    if struct.unpack_from("<I", blob, 0x10)[0] != expected_size:
        return False
    words = list(struct.unpack("<" + "I" * (expected_size // 4), blob))
    stored = words[3]
    words[3] = EGON_CHECKSUM_MAGIC
    return (sum(words) & 0xFFFFFFFF) == stored


def pad_egon_to_primary_extent(raw: bytes) -> bytes:
    if len(raw) != RAW_SPL_BYTES or len(raw) > PRIMARY_BYTES:
        raise ValueError("unexpected diagnostic SPL raw length")
    padded = bytearray(raw)
    padded.extend(b"\x00" * (PRIMARY_BYTES - len(padded)))
    struct.pack_into("<I", padded, 0x10, PRIMARY_BYTES)
    struct.pack_into("<I", padded, 0x0C, EGON_CHECKSUM_MAGIC)
    checksum = sum(struct.unpack("<" + "I" * (PRIMARY_BYTES // 4), padded)) & 0xFFFFFFFF
    struct.pack_into("<I", padded, 0x0C, checksum)
    result = bytes(padded)
    if not egon_valid(result, PRIMARY_BYTES):
        raise ValueError("padded primary eGON checksum/length validation failed")
    expected_prefix = bytearray(raw)
    struct.pack_into("<I", expected_prefix, 0x0C, checksum)
    struct.pack_into("<I", expected_prefix, 0x10, PRIMARY_BYTES)
    if result[:len(raw)] != bytes(expected_prefix):
        raise ValueError("padding changed bytes outside the eGON checksum/length fields")
    if any(result[len(raw):]):
        raise ValueError("primary eGON padding is not zero-filled")
    return result


def copy_with_primary_replacement(source: pathlib.Path, output: pathlib.Path,
                                  primary: bytes, journal: bytes, boot0: bytes) -> None:
    if len(primary) != PRIMARY_BYTES:
        raise ValueError("primary replacement must be exactly 128 KiB")
    if len(journal) != SECTOR or len(boot0) != BOOT0_BYTES:
        raise ValueError("bootstrap journal/Boot0 extents have invalid lengths")
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing output: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output)
    with output.open("r+b") as stream:
        for lba, payload in (
            (PRIMARY_LBA, primary),
            (RESULT_LBA, journal),
            (SOURCE_LBA, boot0),
        ):
            stream.seek(lba * SECTOR)
            stream.write(payload)
        stream.flush()


def compare_outside_primary(source: pathlib.Path, output: pathlib.Path) -> bool:
    """Compare every byte except the three explicitly authorized build regions."""
    size = source.stat().st_size
    if output.stat().st_size != size:
        return False
    allowed = sorted((
        (PRIMARY_LBA * SECTOR, PRIMARY_BYTES),
        (RESULT_LBA * SECTOR, SECTOR),
        (SOURCE_LBA * SECTOR, BOOT0_BYTES),
    ))
    chunk_size = 8 * 1024 * 1024
    with source.open("rb") as left, output.open("rb") as right:
        offset = 0
        while offset < size:
            amount = min(chunk_size, size - offset)
            a = left.read(amount)
            b = right.read(amount)
            if len(a) != amount or len(b) != amount:
                return False
            cursor = 0
            for start, length in allowed:
                lo = max(0, start - offset)
                hi = min(amount, start + length - offset)
                if lo >= hi:
                    continue
                if cursor < lo and a[cursor:lo] != b[cursor:lo]:
                    return False
                cursor = max(cursor, hi)
            if cursor < amount and a[cursor:] != b[cursor:]:
                return False
            offset += amount
    return True


def build(args: argparse.Namespace) -> dict:
    for path, label in (
        (args.source_disk, "source image"),
        (args.spl_raw, "diagnostic SPL raw"),
        (args.spl_elf, "diagnostic SPL ELF"),
        (args.spl_audit, "snapshot audit"),
        (args.spl_build_inputs, "diagnostic build-inputs"),
        (args.production_build_inputs, "production build-inputs"),
        (args.spl_config, "SPL config"),
    ):
        require_regular_file(path, label)

    assembler = load_module("h700_image_assembler", HERE / "build-h700-test-tf-image.py")
    verifier = load_module("h700_source_image_verifier", HERE / "verify-h700-source-image.py")
    source_report = verifier.verify(args.source_disk)
    if source_report["failures"] or not source_report["usable_as_source"]:
        raise ValueError("source image failed pinned RG34XX source verification")
    if source_report["source_sha256"] != SOURCE_IMAGE_SHA256:
        raise ValueError("source image SHA-256 differs from the pinned BaseOS artifact")

    source_primary = assembler.read_at(
        args.source_disk, PRIMARY_LBA * SECTOR, PRIMARY_BYTES)
    raw = args.spl_raw.read_bytes()
    spl_elf = args.spl_elf.read_bytes()
    audit = json.loads(args.spl_audit.read_text(encoding="utf-8"))
    diagnostic = json.loads(args.spl_build_inputs.read_text(encoding="utf-8"))
    production = json.loads(args.production_build_inputs.read_text(encoding="utf-8"))
    config_text = args.spl_config.read_text(encoding="utf-8")
    input_report = validate_spl_inputs(
        raw, spl_elf, audit, diagnostic, production, config_text, source_primary)

    # The SPL's native raw header describes 48 KiB. The BootROM primary slot is
    # 128 KiB in this pinned image generation; pad and re-seal that same eGON
    # image extent without changing code bytes or its 0x20060 entry.
    # The pinned early-mmc path requires a valid initial BOSP record and a
    # stock Boot0 source at p4+24 MiB. The latter is copied from the verified
    # Boot0 embedded in the source image's primary eGON extent.
    source_journal = assembler.read_at(args.source_disk, RESULT_LBA * SECTOR, SECTOR)
    source_boot0_slot = assembler.read_at(args.source_disk, SOURCE_LBA * SECTOR, BOOT0_BYTES)
    if source_journal != b"\\xff" * SECTOR or source_boot0_slot != b"\\xff" * BOOT0_BYTES:
        raise ValueError("reserved p4+24 MiB bootstrap extents are not blank; refusing to overwrite")
    embedded_boot0 = source_primary[0x1000:0x11000]
    journal = make_bootstrap_journal()
    padded = pad_egon_to_primary_extent(raw)
    output = args.output_dir / "snapshot-halt-test.img"
    copy_with_primary_replacement(args.source_disk, output, padded, journal, embedded_boot0)
    if not compare_outside_primary(args.source_disk, output):
        raise ValueError("output image differs from source outside the three declared build regions")

    output_primary = assembler.read_at(output, PRIMARY_LBA * SECTOR, PRIMARY_BYTES)
    if output_primary != padded:
        raise ValueError("output LBA16 bytes do not match the padded diagnostic eGON")
    if assembler.read_at(output, RESULT_LBA * SECTOR, SECTOR) != journal:
        raise ValueError("output BOSP bootstrap journal does not match its expected record")
    if assembler.read_at(output, SOURCE_LBA * SECTOR, BOOT0_BYTES) != embedded_boot0:
        raise ValueError("output Boot0 restore source does not match the pinned embedded Boot0")
    output_report = verifier.verify(output)
    if output_report["failures"] or not output_report["usable_as_source"]:
        raise ValueError("output image failed post-build GPT/Boot0/firmware/BOL4 verification")
    if output_report["primary_boot0"]["is_128k_egon"] is not True:
        raise ValueError("output LBA16 is not a valid 128 KiB eGON image")
    if output_report["secondary_boot0_sha256"] != source_report["secondary_boot0_sha256"]:
        raise ValueError("secondary Boot0 changed")
    if output_report["firmware_sha256"] != source_report["firmware_sha256"]:
        raise ValueError("p4+40 MiB firmware changed")
    if output_report["bol4_sha256"] != source_report["bol4_sha256"]:
        raise ValueError("p4+48 MiB BOL4 changed")
    if output_report["boot_partition"] != source_report["boot_partition"]:
        raise ValueError("GPT boot partition geometry changed")

    report = {
        "mode": "snapshot-halt-primary-egon",
        "source_image": source_report,
        "output_image": {
            "name": output.name,
            "bytes": output.stat().st_size,
            "sha256": assembler.sha_file(output),
            "primary_lba16_sha256": sha_bytes(padded),
            "primary_lba16_bytes": PRIMARY_BYTES,
            "primary_lba16_egon_valid": True,
            "bootstrap_journal_sha256": sha_bytes(journal),
            "bootstrap_boot0_sha256": sha_bytes(embedded_boot0),
            "bootstrap_boot0_fnv1a32": f"0x{fnv1a32(embedded_boot0):08x}",
            "secondary_boot0_sha256": output_report["secondary_boot0_sha256"],
            "firmware_sha256": output_report["firmware_sha256"],
            "bol4_sha256": output_report["bol4_sha256"],
        },
        "diagnostic_spl": input_report,
        "write_scope": {
            "regions": [
                {"name": "diagnostic primary eGON", "start_lba": PRIMARY_LBA,
                 "sector_count": PRIMARY_BYTES // SECTOR, "bytes": PRIMARY_BYTES},
                {"name": "BOSP bootstrap/checkpoint record", "start_lba": RESULT_LBA,
                 "sector_count": 1, "bytes": SECTOR},
                {"name": "stock Boot0 restore source", "start_lba": SOURCE_LBA,
                 "sector_count": BOOT0_BYTES // SECTOR, "bytes": BOOT0_BYTES},
            ],
            "all_bytes_outside_declared_regions_unchanged": True,
        },
        "runtime_media_io": {
            "reads": [
                {"start_lba": RESULT_LBA, "sector_count": 1, "purpose": "validate BOSP bootstrap and update checkpoints"},
                {"start_lba": SOURCE_LBA, "sector_count": BOOT0_BYTES // SECTOR, "purpose": "read pinned stock Boot0 restore source"},
            ],
            "writes": [
                {"start_lba": RESULT_LBA, "sector_count": 1, "purpose": "persist/read back checkpoints 20, 21, 30 and 31"},
                {"start_lba": PRIMARY_LBA, "sector_count": BOOT0_BYTES // SECTOR, "purpose": "restore stock Boot0 before post-DRAM snapshot halt; read back every sector"},
            ],
            "one_shot_restore": True,
            "restore_is_conditional_on_all_prior_checks_passing": True,
        },
        "safety": {
            "device_io_performed": False,
            "original_card_modified": False,
            "runtime_writes_to_test_tf": True,
            "payload_execution_authorized": False,
            "installable_release": False,
            "hardware_qualified": False,
            "bootability": "not-tested-on-silicon",
            "separate_replaceable_test_tf_required": True,
            "automatic_fallback_from_valid_but_hung_primary_guaranteed": False,
            "manual_poweroff_or_test_card_removal_may_be_required": True,
        },
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "preflight.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (args.output_dir / "source-report.json").write_text(
        json.dumps(source_report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (args.output_dir / "output-report.json").write_text(
        json.dumps(output_report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-disk", type=pathlib.Path, required=True)
    parser.add_argument("--spl-raw", type=pathlib.Path, required=True)
    parser.add_argument("--spl-elf", type=pathlib.Path, required=True)
    parser.add_argument("--spl-audit", type=pathlib.Path, required=True)
    parser.add_argument("--spl-build-inputs", type=pathlib.Path, required=True)
    parser.add_argument("--production-build-inputs", type=pathlib.Path, required=True)
    parser.add_argument("--spl-config", type=pathlib.Path, required=True)
    parser.add_argument("--output-dir", type=pathlib.Path, required=True)
    args = parser.parse_args()
    try:
        report = build(args)
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    print("PASS: host-only snapshot-halt image built; no device I/O performed", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
