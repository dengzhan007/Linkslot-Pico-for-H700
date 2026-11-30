#!/usr/bin/env python3
"""Host safety/behavior tests for read-only H700 CPU register capture."""
from __future__ import annotations
import importlib.util
import os
import struct
from pathlib import Path

path = Path(__file__).with_name("read-h700-cpu-state-readonly.py")
spec = importlib.util.spec_from_file_location("h700_cpu_state_readonly", path)
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load CPU state collector")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def main() -> int:
    calls = []
    closed = []
    values = {
        0x03000024: 0,
        0x09010000: 0x13ff0101,
        0x09010080: 0x12345678,
        0x090100C0: 0x11,
        0x090100C4: 0x22,
    }
    def fake_open(path, flags):
        assert (flags & os.O_ACCMODE) == os.O_RDONLY
        assert not (flags & os.O_WRONLY)
        assert not (flags & os.O_RDWR)
        return 77
    def fake_pread(fd, size, offset):
        assert fd == 77 and size == 4
        calls.append(offset)
        return struct.pack("<I", values.get(offset, offset & 0xffffffff))
    def fake_close(fd):
        closed.append(fd)
    original_geteuid = os.geteuid
    os.geteuid = lambda: 0  # emulate the required root identity; no real device is opened
    try:
        got = module.read_words("/dev/mock", fake_open, fake_pread, fake_close)
    finally:
        os.geteuid = original_geteuid
    assert len(calls) == 5 + 16
    assert len(set(calls)) == len(calls)
    assert closed == [77]
    assert got["C0_RST_CTRL"]["value"] == "0x13ff0101"
    assert got["SYS_CFG_VER_REG"]["value"] == "0x00000000"
    assert module.classify_selector(got)["rules_match"] is True
    values[0x03000024] = 1
    os.geteuid = lambda: 0
    try:
        got2 = module.read_words("/dev/mock", fake_open, fake_pread, fake_close)
    finally:
        os.geteuid = original_geteuid
    assert module.classify_selector(got2)["rules_match"] is False
    print("PASS: CPU state probe uses read-only pread, captures exact register set, closes fd, and classifies selector")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())