#!/usr/bin/env python3
"""Compile and audit the host-only SPL-console EL1 snapshot logger candidate."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "platform/h700/boot/diag/h700_spl_entry_snapshot_printf.c"
EXPECTED_MRS = [
    ("sctlr_el1", "x1"),
    ("ttbr0_el1", "x2"),
    ("ttbr1_el1", "x3"),
    ("tcr_el1", "x4"),
    ("mair_el1", "x5"),
]


def run(command: list[str]) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def parse_instructions(disassembly: str) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    pattern = re.compile(r"^\s*[0-9a-fA-F]+:\s+([a-zA-Z.]+)(?:\s+(.*?))?\s*$")
    for line in disassembly.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        mnemonic = match.group(1).lower()
        operands = re.sub(r"\s+", " ", (match.group(2) or "").strip().lower())
        result.append((mnemonic, operands))
    return result


def section_sizes(objdump: str) -> dict[str, int]:
    sizes: dict[str, int] = {}
    for line in objdump.splitlines():
        match = re.match(r"^\s*\d+\s+(\S+)\s+([0-9a-fA-F]{8})\s+", line)
        if match:
            sizes[match.group(1)] = int(match.group(2), 16)
    return sizes


def audit(cc: str, objdump: str, out_dir: Path) -> dict:
    if not SOURCE.is_file():
        raise FileNotFoundError(SOURCE)
    out_dir.mkdir(parents=True, exist_ok=True)
    obj = out_dir / "h700_spl_entry_snapshot_printf.o"
    stack_usage = out_dir / "h700_spl_entry_snapshot_printf.su"
    disasm_path = out_dir / "h700_spl_entry_snapshot_printf.disasm.txt"

    run([
        cc, "--target=aarch64-none-elf", "-march=armv8-a", "-Os",
        "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
        "-fstack-usage", "-c", str(SOURCE), "-o", str(obj),
    ])
    disasm = run([objdump, "-dr", "--no-show-raw-insn", str(obj)])
    headers = run([objdump, "-h", str(obj)])
    disasm_path.write_text(disasm, encoding="utf-8")

    instructions = parse_instructions(disasm)
    mrs = []
    for mnemonic, operands in instructions:
        if mnemonic == "mrs":
            match = re.match(r"(x[0-9]+),\s*([a-z0-9_]+)$", operands)
            if not match:
                raise AssertionError("unrecognised MRS: " + operands)
            mrs.append((match.group(2), match.group(1)))

    if mrs != EXPECTED_MRS:
        raise AssertionError("unexpected snapshot MRS sequence: %r" % (mrs,))
    if any(mnemonic == "msr" for mnemonic, _ in instructions):
        raise AssertionError("snapshot logger unexpectedly writes a system register")
    if any(mnemonic in ("str", "stp", "stur", "stnp") for mnemonic, _ in instructions):
        raise AssertionError("logger helper unexpectedly emits a data-memory store")
    if "R_AARCH64_JUMP26\tprintf" not in disasm and "R_AARCH64_CALL26\tprintf" not in disasm:
        raise AssertionError("ELF object has no relocation to the SPL printf symbol")
    source_text = SOURCE.read_text(encoding="utf-8")
    match = re.search(r'"(EL1ENTRY SCTLR=.*?MAIR=%016lx.*?)"', source_text)
    if not match or not match.group(1).endswith("\\\\r") or "\\\\n" in match.group(1):
        raise AssertionError("snapshot output must end with CR and contain no LF")

    sizes = section_sizes(headers)
    text_bytes = sizes.get(".text")
    rodata_bytes = sizes.get(".rodata.str1.1")
    if text_bytes is None or rodata_bytes is None:
        raise AssertionError("missing expected .text / .rodata sections")
    if text_bytes > 64 or rodata_bytes > 128:
        raise AssertionError("candidate logger exceeds bounded host object size")

    if not stack_usage.is_file():
        # Clang names the file after the source rather than the object.
        alternate = obj.with_suffix(".su")
        if alternate.is_file():
            stack_usage = alternate
        else:
            raise AssertionError("compiler did not emit -fstack-usage output")
    su_text = stack_usage.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"h700_spl_print_el1_entry_snapshot\s+(\d+)\s+static", su_text)
    if not match:
        raise AssertionError("cannot read logger stack-usage record: " + su_text)
    stack_bytes = int(match.group(1))
    if stack_bytes != 0:
        raise AssertionError("logger helper should tail-call printf without its own frame")

    return {
        "schema": "h700-spl-entry-snapshot-printf/v1",
        "verdict": "checked",
        "object": str(obj),
        "disassembly": str(disasm_path),
        "mrs_registers": [name.upper() for name, _ in mrs],
        "mrs_output_registers": [register for _, register in mrs],
        "printf_relocation": True,
        "helper_own_stack_bytes": stack_bytes,
        "helper_text_bytes": text_bytes,
        "format_rodata_bytes": rodata_bytes,
        "helper_data_memory_stores": False,
        "helper_system_register_writes": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cc", default="clang")
    parser.add_argument("--objdump", default="llvm-objdump")
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args()
    if args.out_dir:
        report = audit(args.cc, args.objdump, args.out_dir)
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        with tempfile.TemporaryDirectory(prefix="h700-spl-entry-snapshot-") as temp:
            report = audit(args.cc, args.objdump, Path(temp))
            print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
