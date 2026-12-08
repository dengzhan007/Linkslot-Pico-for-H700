#!/usr/bin/env python3
"""Regression tests for real Allwinner TOC1 item replacement."""

import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from parse_h700_toc1 import (  # noqa: E402
    CHECKSUM_STAMP,
    TOC1_MAGIC,
    TOC1_MAGIC_WORD,
    allwinner_checksum,
    parse_toc1,
)

REPLACE = ROOT / "tools/h700-toc-replace-item.py"
BIND = ROOT / "tools/h700-payload-binding.py"
PIN = ROOT / "integration/linkslot/upstream-snapshot.sha"


def make_raw(path):
    data = bytearray(0x8000)
    for index in range(8):
        struct.pack_into("<I", data, 0x1000 + index * 4, 0xEAFFFFFE)
    path.write_bytes(data)
    return path


def make_stock_toc1(path):
    data = bytearray(0x140000)
    data[:16] = TOC1_MAGIC
    struct.pack_into("<I", data, 16, TOC1_MAGIC_WORD)
    struct.pack_into("<I", data, 20, 0)
    struct.pack_into("<II", data, 32, 4, len(data))
    data[60:64] = b"MIE;"
    specs = [
        ("u-boot", 0x800, 0x100000, 0xA5),
        ("monitor", 0x100800, 0x1A2D0, 0x5A),
        ("dtbo", 0x11AC00, 0x920, 0xC3),
        ("dtb", 0x11B800, 0x23400, 0x3C),
    ]
    for index, (name, offset, size, fill) in enumerate(specs):
        header = 64 + index * 368
        data[header:header + 64] = name.encode("ascii").ljust(64, b"\x00")
        struct.pack_into("<4I", data, header + 64, offset, size, 0, 3)
        data[header + 364:header + 368] = b"IIE;"
        data[offset:offset + size] = bytes([fill]) * size
    struct.pack_into("<I", data, 20, allwinner_checksum(bytes(data)))
    path.write_bytes(data)
    return bytes(data)


def run_replace(package, raw, output, report=None):
    command = [sys.executable, str(REPLACE), "--package", str(package),
               "--out", str(output), "--raw", str(raw)]
    if report:
        command += ["--json-out", str(report)]
    return subprocess.run(command, capture_output=True, text=True)


def main():
    failures = []

    def expect(name, condition, detail=""):
        if condition:
            print("PASS: %s" % name)
        else:
            print("FAIL: %s %s" % (name, detail))
            failures.append(name)

    with tempfile.TemporaryDirectory(prefix="h700-toc1-replace-") as temp:
        work = Path(temp)
        raw = make_raw(work / "shim.bin")
        stock = work / "stock-toc1.bin"
        stock_bytes = make_stock_toc1(stock)
        before = parse_toc1(stock_bytes)
        expect("synthetic stock TOC1 checksum validates",
               before["stored_checksum"] == "0x%08x" % struct.unpack_from("<I", stock_bytes, 20)[0])

        replaced = work / "toc-project.bin"
        report_path = work / "replace.json"
        result = run_replace(stock, raw, replaced, report_path)
        expect("real TOC1 replacement succeeds", result.returncode == 0,
               result.stderr)

        if result.returncode == 0:
            after_bytes = replaced.read_bytes()
            after = parse_toc1(after_bytes)
            after_by_name = {item["name"]: item for item in after["items"]}
            before_by_name = {item["name"]: item for item in before["items"]}
            report = json.loads(report_path.read_text())
            expect("replacement checksum is recomputed",
                   after["stored_checksum"] != before["stored_checksum"]
                   and report["toc1"]["checksum_verified"] is True)
            expect("u-boot item size matches raw",
                   after_by_name["u-boot"]["size"] == len(raw.read_bytes()))
            expect("non-u-boot item extents remain unchanged",
                   all((after_by_name[name]["offset"], after_by_name[name]["size"])
                       == (before_by_name[name]["offset"], before_by_name[name]["size"])
                       for name in ("monitor", "dtbo", "dtb")))
            expect("non-u-boot item payloads remain unchanged",
                   all(after_by_name[name]["sha256"] == before_by_name[name]["sha256"]
                       for name in ("monitor", "dtbo", "dtb")))
            expect("unused old u-boot allocation is zeroed",
                   not any(after_bytes[0x8800:0x100800])
                   and report["cleared_tail_bytes"] == 0xF8000)
            expect("replacement payload bytes match",
                   after_by_name["u-boot"]["sha256"]
                   == __import__("hashlib").sha256(raw.read_bytes()).hexdigest())

            binding = subprocess.run(
                [sys.executable, str(BIND), "--raw", str(raw),
                 "--package", str(replaced), "--pin-file", str(PIN),
                 "--stage-map", str(ROOT / "config/h700-stage-map.json")],
                capture_output=True, text=True)
            expect("payload binder accepts checksum-valid TOC1",
                   binding.returncode == 0, binding.stdout + binding.stderr)
            if binding.returncode == 0:
                manifest = json.loads(binding.stdout)
                expect("binder records TOC1 validation",
                       manifest["toc1"]["validated"] is True)
                expect("binder cross-checks all four item extents",
                       manifest["toc1"]["stage_map_checked"] is True
                       and len(manifest["toc1_stage_map"]["items"]) == 4)
                mapped = {item["item"]: item
                          for item in manifest["toc1_stage_map"]["items"]}
                expect("binder distinguishes direct and vendor-only items",
                       mapped["u-boot"]["active_in_direct_spl"] is True
                       and all(mapped[name]["active_in_direct_spl"] is False
                               and mapped[name]["profile"] == "vendor-handoff"
                               for name in ("monitor", "dtbo", "dtb")))

        corrupt = work / "corrupt-checksum.bin"
        broken = bytearray(stock_bytes)
        broken[20] ^= 1
        corrupt.write_bytes(broken)
        bad_result = run_replace(corrupt, raw, work / "should-not-exist.bin")
        expect("invalid source checksum is rejected",
               bad_result.returncode == 2 and not (work / "should-not-exist.bin").exists())

        huge = work / "oversized.bin"
        huge.write_bytes(b"\x00" * (0x100000 + 1))
        oversized = run_replace(stock, huge, work / "oversized-out.bin")
        expect("replacement larger than old item allocation is rejected",
               oversized.returncode == 4)

    if failures:
        print("FAILED: %s" % ", ".join(failures))
        return 1
    print("PASS: Allwinner TOC1 replacement regressions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
