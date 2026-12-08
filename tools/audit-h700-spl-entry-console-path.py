#!/usr/bin/env python3
"""Audit the final direct-SPL console path and fixed 48 KiB image capacity."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


FUNCTION = re.compile(r"^\s*([0-9a-fA-F]+) <([^>]+)>:$")
INSN = re.compile(r"^\s*([0-9a-fA-F]+):\s+([a-zA-Z.]+)(?:\s+(.*?))?\s*$")


def command(args: list[str]) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def parse_functions(disasm: str) -> dict[str, list[dict[str, object]]]:
    functions: dict[str, list[dict[str, object]]] = {}
    current: str | None = None
    for line in disasm.splitlines():
        fn = FUNCTION.match(line)
        if fn:
            current = fn.group(2)
            functions.setdefault(current, [])
            continue
        ins = INSN.match(line)
        if ins and current is not None:
            functions[current].append({
                "address": int(ins.group(1), 16),
                "mnemonic": ins.group(2).lower(),
                "operands": (ins.group(3) or "").strip().lower(),
                "raw": line.strip(),
            })
    return functions


def branch_targets(instructions: list[dict[str, object]], mnemonic: str = "bl") -> list[int]:
    targets: list[int] = []
    for ins in instructions:
        if ins["mnemonic"] != mnemonic:
            continue
        match = re.match(r"(?:#)?(0x[0-9a-f]+|[0-9a-f]+)", str(ins["operands"]))
        if match:
            targets.append(int(match.group(1), 16))
    return targets


def audit(elf: Path, raw: Path, objdump: str, nm: str, snapshot_logger_linked: bool = False) -> dict:
    if not elf.is_file() or not raw.is_file():
        raise FileNotFoundError("final SPL ELF and raw image are required")

    symbols_text = command([nm, "-n", str(elf)])
    symbols: dict[str, int] = {}
    for line in symbols_text.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            try:
                symbols[parts[-1]] = int(parts[0], 16)
            except ValueError:
                pass

    disasm = command([objdump, "-d", "--no-show-raw-insn", str(elf)])
    functions = parse_functions(disasm)
    required = [
        "board_init_f", "preloader_console_init", "serial_init", "puts",
        "serial_puts", "putc", "serial_putc", "baseos_early_mmc",
        "baseos_vendor_handoff", "baseos_direct_handoff", "h700_el3_enter_a32",
        "printf", "_vprintf",
    ]
    missing = [name for name in required if name not in functions or name not in symbols]
    if missing:
        raise AssertionError("missing required SPL console/handoff symbols: %s" % missing)

    board_calls = branch_targets(functions["board_init_f"])
    addr_console = symbols["preloader_console_init"]
    addr_early_mmc = symbols["baseos_early_mmc"]
    board_order = []
    for target in board_calls:
        if target == addr_console:
            board_order.append("preloader_console_init")
        elif target == addr_early_mmc:
            board_order.append("baseos_early_mmc")
    if not (
        "preloader_console_init" in board_order
        and "baseos_early_mmc" in board_order
        and board_order.index("preloader_console_init") < board_order.index("baseos_early_mmc")
    ):
        raise AssertionError("board_init_f does not initialize serial console before early MMC")

    if symbols["serial_init"] not in branch_targets(functions["preloader_console_init"]):
        raise AssertionError("preloader_console_init does not call serial_init")
    if symbols["puts"] not in branch_targets(functions["preloader_console_init"], "b"):
        raise AssertionError("preloader_console_init no longer emits its banner through puts")
    if symbols["serial_puts"] not in branch_targets(functions["puts"], "b"):
        raise AssertionError("puts lost its direct serial_puts path")
    if symbols["serial_putc"] not in branch_targets(functions["putc"], "b"):
        raise AssertionError("putc lost its direct serial_putc path")
    if symbols["baseos_vendor_handoff"] not in branch_targets(functions["baseos_early_mmc"]):
        raise AssertionError("baseos_early_mmc no longer calls baseos_vendor_handoff")
    if symbols["baseos_direct_handoff"] not in branch_targets(functions["baseos_vendor_handoff"]):
        raise AssertionError("vendor handoff no longer reaches direct handoff")
    if symbols["h700_el3_enter_a32"] not in branch_targets(functions["baseos_direct_handoff"], "b"):
        raise AssertionError("direct handoff wrapper no longer tail-branches to the EL3/A32 ERET stub")

    printf_calls = branch_targets(functions["printf"])
    if symbols["_vprintf"] not in printf_calls:
        raise AssertionError("printf no longer calls _vprintf")
    vprintf_text = "\n".join(str(ins["raw"]) for ins in functions["_vprintf"])
    # U-Boot's SPL formatter uses one 'l' length modifier for AArch64's
    # 64-bit unsigned long; the x conversion path retrieves a 64-bit GPR slot.
    has_long_modifier = any(
        ins["mnemonic"] == "cmp" and "w0, #0x6c" in str(ins["operands"])
        for ins in functions["_vprintf"]
    )
    has_hex_modifier = any(
        ins["mnemonic"] == "cmp" and "w0, #0x78" in str(ins["operands"])
        for ins in functions["_vprintf"]
    )
    has_64bit_va_fetch = any(
        ins["mnemonic"] == "ldr" and str(ins["operands"]).startswith("x1, [x19")
        for ins in functions["_vprintf"]
    )
    if not (has_long_modifier and has_hex_modifier and has_64bit_va_fetch):
        raise AssertionError("SPL formatter no longer has the audited %lx 64-bit argument path")

    raw_bytes = raw.read_bytes()
    image_end = symbols.get("_image_binary_end")
    if image_end is None:
        raise AssertionError("_image_binary_end symbol missing")
    # The selected Boot0/SPL2 file maps offset 0 to VMA 0x20000; the first
    # 0x60 bytes are the SPL header, so image end maps to offset end-0x20000.
    logical_end_offset = image_end - 0x20000
    if logical_end_offset < 0 or logical_end_offset > len(raw_bytes):
        raise AssertionError("SPL logical image end lies outside the raw 48 KiB image")
    image_capacity = 0xC000
    if len(raw_bytes) != image_capacity:
        raise AssertionError("SPL raw size changed: expected 0xc000, got %#x" % len(raw_bytes))

    last_nonzero = max((i for i, byte in enumerate(raw_bytes) if byte), default=-1)
    elf_sha = hashlib.sha256(elf.read_bytes()).hexdigest()
    raw_sha = hashlib.sha256(raw_bytes).hexdigest()

    return {
        "schema": "h700-spl-entry-console-path/v1",
        "verdict": "checked",
        "elf_sha256": elf_sha,
        "raw_sha256": raw_sha,
        "board_init_f_calls": board_order,
        "serial_console_initialized_before_early_mmc": True,
        "preloader_console_init_calls_serial_init": True,
        "preloader_console_init_emits_banner": True,
        "puts_has_direct_serial_puts_path": True,
        "putc_has_direct_serial_putc_path": True,
        "baseos_early_mmc_reaches_vendor_handoff": True,
        "vendor_handoff_reaches_direct_eret": True,
        "printf_uses_vprintf": True,
        "spl_printf_supports_aarch64_percent_lx": True,
        "raw_image_bytes": len(raw_bytes),
        "raw_image_capacity_bytes": image_capacity,
        "logical_image_end_vma": hex(image_end),
        "logical_image_end_file_offset": hex(logical_end_offset),
        "fixed_window_tail_capacity_bytes": image_capacity - logical_end_offset,
        "last_nonzero_file_offset": hex(last_nonzero),
        "zero_tail_after_logical_image_end": raw_bytes[logical_end_offset:] == bytes(len(raw_bytes) - logical_end_offset),
        "scope_note": (
            "diagnostic logger is linked in this separate host-only SPL build; no hardware execution"
            if snapshot_logger_linked else
            "path and current-image capacity only; candidate logger has not been linked into this SPL"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--objdump", default="llvm-objdump")
    parser.add_argument("--nm", default="llvm-nm")
    parser.add_argument("--snapshot-logger-linked", action="store_true",
                        help="mark this as a separate diagnostic ELF that contains the snapshot logger")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()

    report = audit(
        args.elf, args.raw, args.objdump, args.nm,
        snapshot_logger_linked=args.snapshot_logger_linked,
    )
    output = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(output, encoding="utf-8")
    print(output, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
