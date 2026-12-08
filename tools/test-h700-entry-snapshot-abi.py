#!/usr/bin/env python3
"""Compile and audit the host-only H700 EL3 -> AArch32 snapshot ABI specimen."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "platform/h700/boot/diag/h700_el3_entry_snapshot.S"

EXPECTED = [
    ("msr", "vbar_el1, x1"),
    ("mov", "x2, #0x31"),
    ("msr", "scr_el3, x2"),
    ("isb", ""),
    ("mrs", "x4, sctlr_el1"),
    ("mrs", "x5, ttbr0_el1"),
    ("lsr", "x6, x5, #32"),
    ("mrs", "x7, ttbr1_el1"),
    ("lsr", "x8, x7, #32"),
    ("mrs", "x9, tcr_el1"),
    ("lsr", "x10, x9, #32"),
    ("mrs", "x11, mair_el1"),
    ("lsr", "x12, x11, #32"),
    ("mov", "x2, #0x1d3"),
    ("msr", "spsr_el3, x2"),
    ("msr", "elr_el3, x0"),
    ("dsb", "sy"),
    ("isb", ""),
    ("eret", ""),
]

INSN = re.compile(r"^\s*[0-9a-fA-F]+:\s+([a-zA-Z.]+)(?:\s+(.*?))?\s*$")


def split_snapshot_words(values: dict[str, int]) -> list[int]:
    """Reference packing contract: nine low 32-bit words into AArch32 r4-r12."""
    names = ("sctlr_el1", "ttbr0_el1", "ttbr1_el1", "tcr_el1", "mair_el1")
    for name in names:
        if name not in values or not isinstance(values[name], int):
            raise ValueError("missing integer snapshot value: " + name)
        if not 0 <= values[name] <= 0xFFFFFFFFFFFFFFFF:
            raise ValueError("snapshot value out of 64-bit range: " + name)

    return [
        values["sctlr_el1"] & 0xFFFFFFFF,
        values["ttbr0_el1"] & 0xFFFFFFFF,
        (values["ttbr0_el1"] >> 32) & 0xFFFFFFFF,
        values["ttbr1_el1"] & 0xFFFFFFFF,
        (values["ttbr1_el1"] >> 32) & 0xFFFFFFFF,
        values["tcr_el1"] & 0xFFFFFFFF,
        (values["tcr_el1"] >> 32) & 0xFFFFFFFF,
        values["mair_el1"] & 0xFFFFFFFF,
        (values["mair_el1"] >> 32) & 0xFFFFFFFF,
    ]


def parse_disassembly(text: str) -> list[tuple[str, str]]:
    instructions: list[tuple[str, str]] = []
    for line in text.splitlines():
        match = INSN.match(line)
        if not match:
            continue
        mnemonic = match.group(1).lower()
        operands = re.sub(r"\s+", " ", (match.group(2) or "").strip().lower())
        if "//" in operands:
            operands = operands.split("//", 1)[0].strip()
        instructions.append((mnemonic, operands))
    return instructions


def compile_and_audit(cc: str, objdump: str, out_dir: Path) -> dict:
    if not SOURCE.is_file():
        raise FileNotFoundError(SOURCE)
    out_dir.mkdir(parents=True, exist_ok=True)
    obj = out_dir / "h700_el3_entry_snapshot.o"
    disasm_file = out_dir / "h700_el3_entry_snapshot.disasm.txt"

    subprocess.run(
        [cc, "--target=aarch64-none-elf", "-march=armv8-a", "-c", str(SOURCE), "-o", str(obj)],
        check=True,
        capture_output=True,
        text=True,
    )
    result = subprocess.run(
        [objdump, "-d", "--no-show-raw-insn", str(obj)],
        check=True,
        capture_output=True,
        text=True,
    )
    disasm_file.write_text(result.stdout, encoding="utf-8")
    actual = parse_disassembly(result.stdout)

    if actual != EXPECTED:
        raise AssertionError(
            "snapshot ABI disassembly differs from the reviewed contract:\n"
            + json.dumps({"expected": EXPECTED, "actual": actual}, indent=2)
        )

    sample = {
        "sctlr_el1": 0x00000000C50078D9,
        "ttbr0_el1": 0x123456789ABCDEF0,
        "ttbr1_el1": 0x0FEDCBA987654321,
        "tcr_el1": 0x0000000080803510,
        "mair_el1": 0xFF4400BB0000AA00,
    }
    words = split_snapshot_words(sample)
    if len(words) != 9 or any(word < 0 or word > 0xFFFFFFFF for word in words):
        raise AssertionError("snapshot ABI must produce exactly nine 32-bit words")
    if words != [
        0xC50078D9,
        0x9ABCDEF0, 0x12345678,
        0x87654321, 0x0FEDCBA9,
        0x80803510, 0x00000000,
        0x0000AA00, 0xFF4400BB,
    ]:
        raise AssertionError("64-bit high/low packing regression")

    return {
        "schema": "h700-pre-bl33-entry-snapshot-abi/v1",
        "verdict": "checked",
        "object": str(obj),
        "disassembly": str(disasm_file),
        "instruction_count": len(actual),
        "register_transport": "EL3 x4-x12 -> AArch32 r4-r12 low 32-bit views",
        "captured_registers": ["SCTLR_EL1", "TTBR0_EL1", "TTBR1_EL1", "TCR_EL1", "MAIR_EL1"],
        "memory_access_in_capture_stub": False,
        "mmio_access_in_capture_stub": False,
        "writes_to_captured_system_registers": False,
        "sample_word_count": len(words),
    }


def self_test() -> None:
    values = {
        "sctlr_el1": 0xFFFFFFFFFFFFFFFF,
        "ttbr0_el1": 0x123456789ABCDEF0,
        "ttbr1_el1": 0x0FEDCBA987654321,
        "tcr_el1": 0x0102030405060708,
        "mair_el1": 0x8877665544332211,
    }
    words = split_snapshot_words(values)
    assert len(words) == 9
    assert words[0] == 0xFFFFFFFF
    assert words[1:3] == [0x9ABCDEF0, 0x12345678]
    assert words[3:5] == [0x87654321, 0x0FEDCBA9]
    assert words[5:7] == [0x05060708, 0x01020304]
    assert words[7:9] == [0x44332211, 0x88776655]
    try:
        split_snapshot_words({"sctlr_el1": 0})
    except ValueError:
        pass
    else:
        raise AssertionError("incomplete snapshot accepted")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cc", default="clang")
    parser.add_argument("--objdump", default="llvm-objdump")
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        print("PASS: snapshot register packing")
    if args.out_dir:
        report = compile_and_audit(args.cc, args.objdump, args.out_dir)
        print(json.dumps(report, indent=2, sort_keys=True))
    elif not args.self_test:
        with tempfile.TemporaryDirectory(prefix="h700-entry-snapshot-") as temp:
            report = compile_and_audit(args.cc, args.objdump, Path(temp))
            print(json.dumps(report, indent=2, sort_keys=True))
    if args.self_test and not args.out_dir:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
