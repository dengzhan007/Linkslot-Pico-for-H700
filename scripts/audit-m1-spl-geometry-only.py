#!/usr/bin/env python3
"""Fail-closed audit that the M1 geometry-only SPL has no reachable device path."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

FUNCTION = re.compile(r"^\s*([0-9a-fA-F]+) <([^>]+)>:\s*$")
INSTRUCTION = re.compile(
    r"^\s*([0-9a-fA-F]+):\s+[0-9a-fA-F]+\s+([a-zA-Z0-9.]+)\s*(.*?)\s*$"
)
FORBIDDEN_REACHABLE = {
    "baseos_early_mmc", "mmc_initialize", "mmc_init", "find_mmc_device",
    "mmc_start_init", "sunxi_sram_init", "tzpc_init", "timer_init",
    "clock_init", "clock_init_safe", "clock_h6_set_cpu_pll",
    "spl_early_init", "sunxi_board_init", "blk_dread", "blk_dwrite",
    "h700_m1_spl_preflight_gpt", "h700_m1_spl_find_boot_partition",
    "h700_m1_package_read_validate_streaming",
}


def audit(manifest: dict, callgraph: dict, nm_text: str,
          disassembly: str) -> dict:
    if manifest.get("geometry_only") is not True:
        raise ValueError("manifest is not a geometry-only fixture")
    if not str(manifest.get("board_init_f_behavior", "")).startswith(
        "non-returning inert loop"
    ):
        raise ValueError("board_init_f is not declared as an inert loop")
    for key in ("candidate_eligible", "hardware_qualified",
                "device_io_performed", "media_write_performed",
                "firmware_flash_performed", "payload_executed",
                "firmware_payload_read_at_runtime"):
        if manifest.get(key) is not False:
            raise ValueError(f"{key} must remain explicitly false")

    if callgraph.get("root") != "board_init_f":
        raise ValueError("geometry callgraph root must be board_init_f")
    reachable = callgraph.get("reachable_functions")
    if not isinstance(reachable, list) or reachable != ["board_init_f"]:
        raise ValueError(f"geometry fixture has non-root reachable functions: {reachable!r}")
    if callgraph.get("reachable_store_instruction_count") != 0 or \
       callgraph.get("reachable_store_instructions") != []:
        raise ValueError("geometry-only entry must not contain reachable store instructions")
    if callgraph.get("known_initialization_or_device_io_paths_reachable") != []:
        raise ValueError("known initialization/device-I/O path is reachable")
    if callgraph.get("execution_safe") is not False or \
       callgraph.get("execution_authorized") is not False:
        raise ValueError("geometry audit must never authorize execution")

    functions: dict[str, list[tuple[str, str]]] = {}
    current = None
    for line in disassembly.splitlines():
        match = FUNCTION.match(line)
        if match:
            current = match.group(2)
            functions[current] = []
            continue
        if current is None:
            continue
        match = INSTRUCTION.match(line)
        if match:
            functions[current].append((match.group(2).lower(), match.group(3).strip()))
    if "board_init_f" not in functions:
        raise ValueError("linked disassembly lacks board_init_f")
    instructions = functions["board_init_f"]
    if not instructions or any(mnemonic != "b" for mnemonic, _ in instructions):
        raise ValueError("geometry board_init_f must contain only unconditional branch instructions")
    for _, operands in instructions:
        if not re.search(r"<board_init_f(?:\+0x[0-9a-f]+)?>", operands):
            raise ValueError("geometry board_init_f branch must remain inside its inert loop")

    symbols = {line.split()[-1] for line in nm_text.splitlines() if len(line.split()) >= 3}
    required = {"m1_package_scratch", "m1_boot_partitions",
                "h700_m1_spl_geometry_anchor", "board_init_f"}
    if not required.issubset(symbols):
        raise ValueError("geometry ELF is missing required linked symbols: " +
                         ", ".join(sorted(required - symbols)))

    forbidden = sorted(FORBIDDEN_REACHABLE.intersection(reachable))
    if forbidden:
        raise ValueError("forbidden reachable device paths: " + ", ".join(forbidden))

    return {
        "schema": "m1-spl-geometry-only-contract-v1",
        "result": "PASS_INERT_ENTRY_AND_LINKED_M1_GEOMETRY",
        "root": "board_init_f",
        "reachable_functions": reachable,
        "reachable_store_instruction_count": 0,
        "linked_geometry_symbols": sorted(required),
        "execution_authorized": False,
        "candidate_eligible": False,
        "hardware_qualified": False,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--callgraph", type=Path, required=True)
    ap.add_argument("--nm", type=Path, required=True)
    ap.add_argument("--disassembly", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    try:
        result = audit(json.loads(args.manifest.read_text()),
                       json.loads(args.callgraph.read_text()),
                       args.nm.read_text(errors="replace"),
                       args.disassembly.read_text(errors="replace"))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise SystemExit("FAIL CLOSED: " + str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
