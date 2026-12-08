#!/usr/bin/env python3
"""Unit tests for the snapshot-halt test-image packager (no device I/O)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import struct
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "snapshot_halt_image", HERE / "build-h700-snapshot-halt-test-image.py")
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)


def make_egon(size: int) -> bytes:
    data = bytearray(size)
    struct.pack_into("<I", data, 0, 0xEA000016)  # branch from image base to +0x60
    data[4:12] = b"eGON.BT0"
    struct.pack_into("<I", data, 0x10, size)
    struct.pack_into("<I", data, 0x0C, module.EGON_CHECKSUM_MAGIC)
    checksum = sum(struct.unpack("<" + "I" * (size // 4), data)) & 0xFFFFFFFF
    struct.pack_into("<I", data, 0x0C, checksum)
    return bytes(data)


def test_egon_padding() -> None:
    raw = make_egon(module.RAW_SPL_BYTES)
    assert module.egon_valid(raw, module.RAW_SPL_BYTES)
    padded = module.pad_egon_to_primary_extent(raw)
    assert len(padded) == module.PRIMARY_BYTES
    assert module.egon_valid(padded, module.PRIMARY_BYTES)
    assert struct.unpack_from("<I", padded, 0x10)[0] == module.PRIMARY_BYTES
    assert padded[0x14:len(raw)] == raw[0x14:]
    assert not any(padded[len(raw):])


def test_input_binding() -> None:
    raw = make_egon(module.RAW_SPL_BYTES)
    elf = b"synthetic diagnostic ELF"
    embedded_boot0 = b"B" * 0x10000
    primary = bytearray(module.PRIMARY_BYTES)
    primary[0x1000:0x11000] = embedded_boot0
    package_sha = "a" * 64
    audit = {
        "verdict": "checked",
        "halt_after_snapshot": True,
        "parks_in_el3_after_snapshot": True,
        "direct_handoff_called": False,
        "toc_package_read_before_halt": False,
        "bl33_copy_before_halt": False,
        "direct_handoff_call_pc": None,
        "diagnostic_raw_bytes": len(raw),
        "diagnostic_raw_sha256": hashlib.sha256(raw).hexdigest(),
        "diagnostic_elf_sha256": hashlib.sha256(elf).hexdigest(),
    }
    diagnostic = {
        "diagnostic_mode": "halt-before-toc-read",
        "elf": {"sha256": hashlib.sha256(elf).hexdigest()},
        "boot0": {"sha256": hashlib.sha256(embedded_boot0).hexdigest()},
        "package": {"sha256": package_sha},
        "verification": {
            "toc_read_performed": False,
            "toc_fnv_audit": "not-applicable-before-package-read",
            "match": None,
        },
    }
    production = {
        "package": {"sha256": package_sha},
        "verification": {"match": True},
    }
    config = "\n".join((
        "CONFIG_SPL_TEXT_BASE=0x20060",
        "CONFIG_SPL_BSS_START_ADDR=0x30000",
        "CONFIG_SPL_STACK=0x52a00",
    ))
    result = module.validate_spl_inputs(
        raw, elf, map_data, audit, diagnostic, production, config, bytes(primary))
    assert result["raw_sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["production_toc_fnv_match"] is True
    assert result["diagnostic_toc_read_performed"] is False


def test_only_lba16_changes() -> None:
    padded = module.pad_egon_to_primary_extent(make_egon(module.RAW_SPL_BYTES))
    with tempfile.TemporaryDirectory() as temp:
        root = pathlib.Path(temp)
        source = root / "source.img"
        output = root / "output.img"
        source.write_bytes(bytes((i * 17) & 0xFF for i in range(1024 * 1024)))
        module.copy_with_primary_replacement(source, output, padded)
        assert module.compare_outside_primary(source, output)
        with output.open("rb") as stream:
            stream.seek(module.PRIMARY_LBA * module.SECTOR)
            assert stream.read(module.PRIMARY_BYTES) == padded
        assert source.read_bytes() != output.read_bytes()
        try:
            module.copy_with_primary_replacement(source, output, padded)
        except FileExistsError:
            pass
        else:
            raise AssertionError("existing output must not be overwritten")


def main() -> None:
    test_egon_padding()
    test_input_binding()
    test_only_lba16_changes()
    print("PASS: eGON padding, artifact binding and LBA16-only write-scope tests")


if __name__ == "__main__":
    main()
