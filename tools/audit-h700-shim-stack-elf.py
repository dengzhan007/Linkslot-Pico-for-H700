#!/usr/bin/env python3
"""Extract ARM32 stack frames from the linked P4 shim ELF and sum known paths.

The path list explicitly models the indirect callbacks used by the FAT/PIO
path. It is not a whole-program call-graph proof and never substitutes for a
silicon stack-paint high-water measurement.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

FUNCTION = re.compile(r"^([0-9a-fA-F]+) <([^>]+)>:$")
INSTRUCTION = re.compile(r"^\s*[0-9a-fA-F]+:\s+([a-z][a-z0-9.]*)\s*(.*)$")
SUB_SP = re.compile(r"^sub\s+sp,\s*sp,\s*#(0x[0-9a-f]+|[0-9]+)", re.I)
PUSH = re.compile(r"^push\s+\{([^}]+)\}", re.I)
STMDB = re.compile(r"^stmdb\s+sp!,\s*\{([^}]+)\}", re.I)

PATHS = {
    "root-fat-open-and-directory-read": [
        "h700_shim_main", "h700_shim_platform_open", "fat_open",
        "fat_readdir", "read_sec", "h700_sunxi_mmc_fat_read",
        "sunxi_mmc_read_sector", "read_blocks_common", "wait_interrupt",
        "sd_time_ms", "__aeabi_uldivmod",
    ],
    "payload-header-or-partial-sector-read": [
        "h700_shim_main", "h700_shim_boot", "h700_shim_load_and_jump",
        "shim_counted_read_at", "fat_read", "read_sec",
        "h700_sunxi_mmc_fat_read", "sunxi_mmc_read_sector",
        "read_blocks_common", "wait_interrupt", "sd_time_ms",
        "__aeabi_uldivmod",
    ],
    "partition-mount-vbr-read": [
        "h700_shim_main", "h700_shim_platform_open",
        "fat_mount_partition", "try_vbr", "read_sec",
        "h700_sunxi_mmc_fat_read", "sunxi_mmc_read_sector",
        "read_blocks_common", "wait_interrupt", "sd_time_ms",
        "__aeabi_uldivmod",
    ],
    "pio-error-recovery": [
        "h700_shim_main", "h700_shim_platform_open", "fat_open",
        "fat_readdir", "read_sec", "h700_sunxi_mmc_fat_read",
        "sunxi_mmc_read_sector", "read_blocks_common", "recover_controller",
        "sd_time_ms", "__aeabi_uldivmod",
    ],
}


def register_count(spec):
    count = 0
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        if "-" in item:
            left, right = item.split("-", 1)
            if left[0] == right[0] and left[1:].isdigit() and right[1:].isdigit():
                count += abs(int(right[1:]) - int(left[1:])) + 1
                continue
        count += 1
    return count


def parse_frames(disassembly):
    functions = {}
    current = None
    seen = 0
    for line in disassembly.splitlines():
        match = FUNCTION.match(line.strip())
        if match:
            current = match.group(2).split("@")[0].strip()
            functions[current] = 0
            seen = 0
            continue
        if current is None or seen >= 24:
            continue
        insn = INSTRUCTION.match(line)
        if not insn:
            continue
        seen += 1
        mnemonic, operands = insn.group(1).lower(), insn.group(2).strip()
        if mnemonic == "push":
            push = PUSH.match(mnemonic + " " + operands)
            if push:
                functions[current] += register_count(push.group(1)) * 4
        elif mnemonic == "stmdb":
            push = STMDB.match(mnemonic + " " + operands)
            if push:
                functions[current] += register_count(push.group(1)) * 4
        sub = SUB_SP.match(mnemonic + " " + operands)
        if sub:
            functions[current] += int(sub.group(1), 0)
    return functions


def analyze(disassembly, stack_budget):
    frames = parse_frames(disassembly)
    paths = []
    for name, symbols in PATHS.items():
        missing = [symbol for symbol in symbols if symbol not in frames]
        if missing:
            raise ValueError("%s: missing ELF functions: %s" %
                             (name, ", ".join(missing)))
        entries = [{"symbol": symbol, "frame_bytes": frames[symbol]}
                   for symbol in symbols]
        paths.append({
            "name": name,
            "symbols": entries,
            "stack_bytes": sum(item["frame_bytes"] for item in entries),
        })
    paths.sort(key=lambda item: item["stack_bytes"], reverse=True)
    maximum = paths[0]["stack_bytes"]
    return {
        "schema": "h700-shim-linked-stack-paths/v1",
        "scope": (
            "enumerated source-grounded paths with explicit indirect callback "
            "targets; not a whole-program call-graph proof or silicon high-water"
        ),
        "production_lto_elf": True,
        "global_max_proven": False,
        "silicon_high_water_proven": False,
        "stack_budget_bytes": stack_budget,
        "max_enumerated_path_bytes": maximum,
        "remaining_budget_bytes": stack_budget - maximum,
        "within_declared_stack_budget": maximum <= stack_budget,
        "paths": paths,
    }


def self_test():
    fixture = """00001000 <root>:
    1000: push {r4, r5, r11, lr}
    1004: mov r11, sp
    1008: sub sp, sp, #32
    100c: bl 0x2000 <child>
00002000 <child>:
    2000: stmdb sp!, {r4-r7, lr}
    2004: sub sp, sp, #0x10
    2008: bx lr
"""
    got = parse_frames(fixture)
    assert got == {"root": 48, "child": 36}, got
    print("PASS: ARM push/stmdb and SP-sub frame decoder")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf")
    parser.add_argument("--objdump", default="llvm-objdump")
    parser.add_argument("--stack-budget", default="0x2300")
    parser.add_argument("--json-out")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.elf:
        parser.error("--elf is required unless --self-test is used")
    budget = int(args.stack_budget, 0)
    result = subprocess.run(
        [args.objdump, "-d", "--no-show-raw-insn", args.elf],
        check=True, capture_output=True, text=True)
    report = analyze(result.stdout, budget)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print("P4 linked ELF enumerated stack paths:")
    for path in report["paths"]:
        print("  %-40s %5d B" % (path["name"], path["stack_bytes"]))
    print("  stack budget: %d B; remaining after largest enumerated path: %d B" %
          (budget, report["remaining_budget_bytes"]))
    print("  global maximum and silicon high-water: NOT PROVEN")
    if not report["within_declared_stack_budget"]:
        print("FAIL: enumerated path exceeds the declared stack budget", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
