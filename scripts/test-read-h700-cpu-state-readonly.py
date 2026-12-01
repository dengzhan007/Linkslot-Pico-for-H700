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
    expected_registers = {
        "SYS_CFG_VER_REG": 0x03000024,
        "C0_RST_CTRL": 0x09010000,
        "C0_CPU_STATUS": 0x09010080,
        "DBG_REG0": 0x090100C0,
        "DBG_REG1": 0x090100C4,
    }
    expected_banks = {
        "primary_09010040": 0x09010040,
        "alternate_08100040": 0x08100040,
    }
    assert module.REGISTERS == expected_registers
    assert module.RVBAR_BANKS == expected_banks
    expected_offsets = list(expected_registers.values())
    for base in expected_banks.values():
        for core in range(4):
            expected_offsets.extend((base + core * 8, base + core * 8 + 4))

    def fake_open(device, flags):
        assert device == "/dev/mock"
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
    os.geteuid = lambda: 0  # emulate root; no real /dev/mem is opened
    try:
        got = module.read_words("/dev/mock", fake_open, fake_pread, fake_close)
        assert calls == expected_offsets
        assert len(calls) == 21 and len(set(calls)) == 21
        assert closed == [77]
        assert got["C0_RST_CTRL"]["value"] == "0x13ff0101"
        assert got["SYS_CFG_VER_REG"]["value"] == "0x00000000"
        assert module.classify_selector(got)["rules_match"] is True

        values[0x03000024] = 1
        got2 = module.read_words("/dev/mock", fake_open, fake_pread, fake_close)
        assert module.classify_selector(got2)["rules_match"] is False
        assert closed == [77, 77]

        short_calls = []
        short_closed = []

        def short_pread(fd, size, offset):
            short_calls.append(offset)
            if offset == module.REGISTERS["C0_RST_CTRL"]:
                return b"\x01\x02"
            return struct.pack("<I", values.get(offset, offset & 0xffffffff))

        short = module.read_words("/dev/mock", fake_open, short_pread,
                                  lambda fd: short_closed.append(fd))
        assert short["C0_RST_CTRL"]["status"] == "SHORT_READ"
        assert short["C0_RST_CTRL"]["bytes"] == 2
        assert short_calls == expected_offsets
        assert short_closed == [77]

        error_calls = []
        error_closed = []

        def failing_pread(fd, size, offset):
            error_calls.append(offset)
            raise OSError(14, "Bad address")

        try:
            module.read_words("/dev/mock", fake_open, failing_pread,
                              lambda fd: error_closed.append(fd))
        except OSError as exc:
            assert exc.errno == 14
        else:
            raise AssertionError("pread EFAULT was swallowed or bypassed")
        assert error_calls == [expected_offsets[0]]
        assert error_closed == [77]
    finally:
        os.geteuid = original_geteuid

    print("PASS: exact 21-address O_RDONLY/pread capture; no retry/fallback; fd closes on success, short read, and EFAULT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
