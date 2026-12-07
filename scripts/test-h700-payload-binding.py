#!/usr/bin/env python3
"""Mutation tests for the H700 payload binding contract."""

import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "tools/h700-payload-binding.py"
PACK = ROOT / "tools/h700-payload-package.py"
REPLACE = ROOT / "tools/h700-toc-replace-item.py"
CONFIG = ROOT / "config/h700-payload-binding.json"
PIN = ROOT / "integration/linkslot/upstream-snapshot.sha"


def make_raw(path, vectors=True):
    data = bytearray(32768)
    if vectors:
        for index in range(8):
            struct.pack_into("<I", data, 0x1000 + index * 4, 0xEAFFFFFE)
    path.write_bytes(data)
    return path


def run(work, raw, package, config=CONFIG, elf=None):
    cmd = [sys.executable, str(CHECK), "--config", str(config),
           "--raw", str(raw), "--package", str(package),
           "--pin-file", str(PIN)]
    if elf:
        cmd += ["--elf", str(elf)]
    return subprocess.run(cmd, capture_output=True, text=True)


def main():
    failures = []

    def expect(name, condition, detail=""):
        if condition:
            print("PASS: %s" % name)
        else:
            print("FAIL: %s %s" % (name, detail))
            failures.append(name)

    work = Path(tempfile.mkdtemp(prefix="h700-binding-"))
    try:
        raw = make_raw(work / "shim.bin")
        package = work / "toc.bin"
        subprocess.run([sys.executable, str(PACK), "--raw", str(raw),
                        "--out", str(package), "--offset", "0x1000"],
                       check=True, capture_output=True)

        result = run(work, raw, package)
        expect("valid binding", result.returncode == 0, result.stderr)
        manifest = json.loads(result.stdout)
        expect("item offset", manifest["toc"]["item_offset"] == 0x1000)
        expect("item size", manifest["toc"]["item_size"] == 32768)
        expect("never approved", manifest["memory_layout_approved"] is False)

        short = work / "short.bin"
        short.write_bytes(raw.read_bytes()[:-1])
        result = run(work, short, package)
        expect("raw size rejection", result.returncode != 0)

        badvec = work / "badvec.bin"
        badvec.write_bytes(raw.read_bytes())
        data = bytearray(badvec.read_bytes())
        struct.pack_into("<I", data, 0x1000, 0)
        badvec.write_bytes(data)
        result = run(work, badvec, package)
        expect("vector rejection", result.returncode != 0
               and "vector slot" in result.stdout)

        missing = work / "missing.bin"
        subprocess.run([sys.executable, str(PACK), "--raw", str(raw),
                        "--out", str(missing), "--offset", "0x1000",
                        "--name", "not-u-boot"], check=True,
                       capture_output=True)
        result = run(work, raw, missing)
        expect("missing item rejection", result.returncode != 0)

        duplicate = work / "duplicate.bin"
        duplicate.write_bytes(package.read_bytes())
        data = bytearray(duplicate.read_bytes())
        struct.pack_into("<I", data, 0x20, 2)
        data[64 + 368:64 + 368 + 64] = b"u-boot" + b"\x00" * 58
        struct.pack_into("<I", data, 64 + 368 + 64, 0x9000)
        struct.pack_into("<I", data, 64 + 368 + 68, 32768)
        duplicate.write_bytes(data)
        result = run(work, raw, duplicate)
        expect("duplicate item rejection", result.returncode != 0)

        truncated = work / "truncated.bin"
        truncated.write_bytes(package.read_bytes()[:0x100])
        result = run(work, raw, truncated)
        expect("truncated package rejection", result.returncode != 0)

        wrongsize = work / "wrongsize.bin"
        wrongsize.write_bytes(package.read_bytes())
        data = bytearray(wrongsize.read_bytes())
        struct.pack_into("<I", data, 64 + 68, 1024)
        wrongsize.write_bytes(data)
        result = run(work, raw, wrongsize)
        expect("item size rejection", result.returncode != 0)

        corrupt = work / "corrupt.bin"
        corrupt.write_bytes(package.read_bytes())
        data = bytearray(corrupt.read_bytes())
        data[0x1000] ^= 0xFF
        corrupt.write_bytes(data)
        result = run(work, raw, corrupt)
        expect("item hash rejection", result.returncode != 0)

        badcfg = work / "config-overlap.json"
        cfg = json.loads(CONFIG.read_text())
        cfg["second_stage"]["base"] = "0x4a000000"
        badcfg.write_text(json.dumps(cfg))
        result = run(work, raw, package, config=badcfg)
        expect("second-stage overlap rejection", result.returncode != 0)

        replaced = work / "replaced.bin"
        result = subprocess.run(
            [sys.executable, str(REPLACE), "--package", str(package),
             "--out", str(replaced), "--raw", str(raw)],
            capture_output=True, text=True)
        expect("stock item replacement", result.returncode == 0,
               result.stderr)
        result = run(work, raw, replaced)
        expect("replaced package still binds", result.returncode == 0,
               result.stderr)

        result = subprocess.run(
            [sys.executable, str(REPLACE), "--package", str(package),
             "--out", str(work / "missing-out.bin"), "--raw", str(raw),
             "--item", "not-u-boot"], capture_output=True, text=True)
        expect("replace missing item rejection", result.returncode != 0)

        huge = work / "huge.bin"
        huge.write_bytes(b"\x00" * 0x140000)
        result = subprocess.run(
            [sys.executable, str(REPLACE), "--package", str(package),
             "--out", str(work / "huge-out.bin"), "--raw", str(huge)],
            capture_output=True, text=True)
        expect("oversized replacement rejection", result.returncode != 0)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    if failures:
        print("FAILED: %s" % ", ".join(failures))
        return 1
    print("PASS: H700 payload binding mutations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
