#!/usr/bin/env python3
"""Audit an opt-in, diagnostic-only pre-BL33 logger build against the baseline SPL."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

EXPECTED_BASELINE_RAW_SHA256 = "808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999"
EXPECTED_FORMAT = (
    b"EL1ENTRY SCTLR=%016lx TTBR0=%016lx TTBR1=%016lx "
    b"TCR=%016lx MAIR=%016lx\r"
)
EXPECTED_MRS = ["sctlr_el1", "ttbr0_el1", "ttbr1_el1", "tcr_el1", "mair_el1"]
REQUIRED_STACK_FUNCTIONS = [
    "board_init_f",
    "baseos_early_mmc",
    "baseos_vendor_handoff",
    "h700_spl_print_el1_entry_snapshot",
    "printf",
    "_vprintf",
    "putc",
    "serial_putc",
    "get_current",
    "_serial_putc",
    "ns16550_putc",
]
EARLY_STACK_TOP = 0x508C0
CONSUMED_BOOT0_TRAMPOLINE_END = 0x50044


def run(command: list[str]) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def parse_disassembly(text: str) -> dict[str, dict[str, object]]:
    function_re = re.compile(r"^\s*([0-9a-fA-F]+) <([^>]+)>:$")
    insn_re = re.compile(
        r"^\s*([0-9a-fA-F]+):\s+([a-zA-Z.]+)(?:\s+(.*?))?\s*$"
    )
    functions: dict[str, dict[str, object]] = {}
    current: str | None = None
    for line in text.splitlines():
        fn = function_re.match(line)
        if fn:
            current = fn.group(2)
            functions[current] = {
                "address": int(fn.group(1), 16),
                "instructions": [],
            }
            continue
        ins = insn_re.match(line)
        if ins and current is not None:
            instructions = functions[current]["instructions"]
            assert isinstance(instructions, list)
            instructions.append({
                "address": int(ins.group(1), 16),
                "mnemonic": ins.group(2).lower(),
                "operands": (ins.group(3) or "").strip().lower(),
                "raw": line.strip(),
            })
    return functions


def direct_targets(function: dict[str, object]) -> list[tuple[int, str, int]]:
    instructions = function["instructions"]
    assert isinstance(instructions, list)
    targets: list[tuple[int, str, int]] = []
    for ins in instructions:
        mnemonic = str(ins["mnemonic"])
        if mnemonic not in ("bl", "b"):
            continue
        operands = str(ins["operands"])
        match = re.match(r"(?:0x)?([0-9a-f]+)", operands)
        if match:
            targets.append((int(ins["address"]), mnemonic, int(match.group(1), 16)))
    return targets


def parse_stack_usage(root: Path) -> dict[str, int]:
    records: dict[str, int] = {}
    files = list(root.rglob("*.su"))
    for path in files:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            fields = line.split("\t")
            if len(fields) < 2:
                continue
            try:
                frame = int(fields[-2].strip(), 10)
            except ValueError:
                continue
            function = fields[0].rsplit(":", 1)[-1].strip()
            if function:
                records[function] = max(records.get(function, 0), frame)
    if not files:
        raise FileNotFoundError("no GCC .su files found below " + str(root))
    return records


def audit(
    elf: Path,
    raw: Path,
    baseline_raw: Path,
    stack_usage_root: Path,
    config: Path,
    objdump: str,
    nm: str,
    halt_after_snapshot: bool = False,
) -> dict:
    if not all(path.is_file() for path in (elf, raw, baseline_raw)):
        raise FileNotFoundError("diagnostic ELF, diagnostic raw and baseline raw are required")

    symbols_text = run([nm, "-n", str(elf)])
    symbols: dict[str, int] = {}
    for line in symbols_text.splitlines():
        fields = line.split()
        if len(fields) >= 3:
            try:
                symbols[fields[-1]] = int(fields[0], 16)
            except ValueError:
                pass

    required_symbols = [
        "_image_binary_end",
        "baseos_vendor_handoff",
        "h700_spl_print_el1_entry_snapshot",
        "printf",
        "_vprintf",
    ]
    if not halt_after_snapshot:
        required_symbols[2:2] = ["baseos_direct_handoff", "h700_el3_enter_a32"]
    missing = [name for name in required_symbols if name not in symbols]
    if missing:
        raise AssertionError("missing diagnostic ELF symbols: " + ", ".join(missing))

    disassembly = run([objdump, "-d", "--no-show-raw-insn", str(elf)])
    functions = parse_disassembly(disassembly)
    for name in required_symbols[1:]:
        if name not in functions:
            raise AssertionError("missing disassembled function: " + name)

    handoff = functions["baseos_vendor_handoff"]
    handoff_calls = direct_targets(handoff)
    logger_sites = [pc for pc, _mn, target in handoff_calls
                    if target == symbols["h700_spl_print_el1_entry_snapshot"]]
    direct_handoff_symbol = symbols.get("baseos_direct_handoff")
    direct_sites = [pc for pc, _mn, target in handoff_calls
                    if direct_handoff_symbol is not None and target == direct_handoff_symbol]
    if len(logger_sites) != 1:
        raise AssertionError("expected exactly one snapshot logger call inside baseos_vendor_handoff")
    if halt_after_snapshot:
        if direct_sites:
            raise AssertionError("halt diagnostic unexpectedly calls direct handoff")
        forbidden_names = ("mmc_bread", "memcpy", "baseos_direct_handoff",
                           "h700_el3_enter_a32")
        forbidden_targets = {symbols[name] for name in forbidden_names
                             if name in symbols}
        if any(target in forbidden_targets for _pc, _mn, target in handoff_calls):
            raise AssertionError("halt diagnostic reads the TOC or copies/enters a payload before stopping")
        handoff_ins = handoff["instructions"]
        assert isinstance(handoff_ins, list)
        after_logger = [ins for ins in handoff_ins if int(ins["address"]) > logger_sites[0]]
        if any(str(ins["mnemonic"]) in ("bl", "blr") for ins in after_logger):
            raise AssertionError("halt diagnostic has a call after the snapshot logger")
        loop_branches = []
        for ins in after_logger:
            if str(ins["mnemonic"]) != "b":
                continue
            targets = direct_targets({"instructions": [ins]})
            if targets and targets[0][2] <= int(ins["address"]):
                loop_branches.append(targets[0][2])
        if not loop_branches:
            raise AssertionError("halt diagnostic has no bounded self/backward branch after snapshot")
    else:
        if len(direct_sites) != 1:
            raise AssertionError("expected exactly one direct-handoff call inside baseos_vendor_handoff")
        if logger_sites[0] >= direct_sites[0]:
            raise AssertionError("snapshot logger is not called before direct ERET")

    logger = functions["h700_spl_print_el1_entry_snapshot"]
    logger_instructions = logger["instructions"]
    assert isinstance(logger_instructions, list)
    mrs = [
        str(ins["operands"]).split(",", 1)[1].strip()
        for ins in logger_instructions if ins["mnemonic"] == "mrs"
    ]
    if mrs != EXPECTED_MRS:
        raise AssertionError("unexpected logger MRS order: " + repr(mrs))
    logger_calls = direct_targets(logger)
    if not any(target == symbols["printf"] for _pc, _mn, target in logger_calls):
        raise AssertionError("snapshot logger does not call/tail-branch to SPL printf")

    if b"\n" in EXPECTED_FORMAT or not EXPECTED_FORMAT.endswith(b"\r"):
        raise AssertionError("snapshot output must end in CR and contain no LF")
    elf_bytes = elf.read_bytes()
    if EXPECTED_FORMAT not in elf_bytes:
        raise AssertionError("ELF does not contain the audited CR-terminated %016lx snapshot format")

    raw_bytes = raw.read_bytes()
    if EXPECTED_FORMAT not in raw_bytes:
        raise AssertionError("snapshot format string is missing from raw SPL image")
    baseline_bytes = baseline_raw.read_bytes()
    if len(raw_bytes) != 0xC000:
        raise AssertionError("diagnostic raw image is not the fixed 48 KiB SPL window")
    if len(baseline_bytes) != 0xC000:
        raise AssertionError("baseline raw image is not the fixed 48 KiB SPL window")
    baseline_sha = hashlib.sha256(baseline_bytes).hexdigest()
    if baseline_sha != EXPECTED_BASELINE_RAW_SHA256:
        raise AssertionError(
            "production baseline SPL raw changed: expected %s got %s"
            % (EXPECTED_BASELINE_RAW_SHA256, baseline_sha)
        )
    diagnostic_sha = hashlib.sha256(raw_bytes).hexdigest()
    if diagnostic_sha == baseline_sha:
        raise AssertionError("diagnostic SPL raw is identical to baseline; logger was not linked")

    image_end = symbols["_image_binary_end"]
    end_offset = image_end - 0x20000
    if end_offset < 0 or end_offset > len(raw_bytes):
        raise AssertionError("diagnostic ELF logical end lies outside 48 KiB image")
    if any(raw_bytes[end_offset:]):
        raise AssertionError("non-zero data exists after diagnostic logical image end")
    if raw_bytes.find(EXPECTED_FORMAT) < 0:
        raise AssertionError("snapshot format string is missing from raw SPL image")

    config_text = config.read_text(encoding="utf-8")
    if "CONFIG_CYCLIC=y" not in config_text or "CONFIG_SPL_CYCLIC=y" not in config_text:
        raise AssertionError("expected SPL cyclic scheduling is not enabled in this diagnostic config")
    if "CONFIG_SPL_DM_MMC=y" in config_text:
        raise AssertionError("SPL DM_MMC path changed; re-audit the MMC callback chain")

    required_functions = [
        "baseos_early_mmc", "mmc_init", "cyclic_register",
        "mmc_cyclic_cd_poll", "mmc_getcd", "board_mmc_getcd",
        "ns16550_putc", "schedule",
    ]
    missing_functions = [name for name in required_functions if name not in functions]
    if missing_functions:
        raise AssertionError("missing cyclic/serial audit functions: " + ", ".join(missing_functions))

    if not any(target == symbols.get("mmc_init") for _pc, _mn, target in direct_targets(functions["baseos_early_mmc"])):
        raise AssertionError("early MMC path no longer calls mmc_init")
    if not any(target == symbols.get("cyclic_register") for _pc, _mn, target in direct_targets(functions["mmc_init"])):
        raise AssertionError("mmc_init no longer registers its card-detect cyclic callback")
    if not any(target == symbols.get("mmc_getcd") for _pc, _mn, target in direct_targets(functions["mmc_cyclic_cd_poll"])):
        raise AssertionError("MMC cyclic callback no longer calls mmc_getcd")

    mmc_instructions = functions["mmc_init"]["instructions"]
    assert isinstance(mmc_instructions, list)
    callback_arg_ok = False
    for i, ins in enumerate(mmc_instructions):
        if ins["mnemonic"] != "adrp":
            continue
        page_match = re.match(r"x1, (0x[0-9a-f]+|[0-9a-f]+)", str(ins["operands"]))
        if not page_match:
            continue
        page = int(page_match.group(1), 16)
        for later in mmc_instructions[i + 1:i + 8]:
            if later["mnemonic"] != "add":
                continue
            add_match = re.match(r"x1, x1, #(0x[0-9a-f]+|[0-9]+)$", str(later["operands"]))
            if add_match and page + int(add_match.group(1), 0) == symbols["mmc_cyclic_cd_poll"]:
                callback_arg_ok = True
                break
    if not callback_arg_ok:
        raise AssertionError("mmc_init no longer passes mmc_cyclic_cd_poll to cyclic_register")

    ns_instructions = functions["ns16550_putc"]["instructions"]
    assert isinstance(ns_instructions, list)
    newline_gate_ok = False
    for i, ins in enumerate(ns_instructions[:-2]):
        if ins["mnemonic"] != "cmp" or not re.search(r"w[0-9]+, #0xa$", str(ins["operands"])):
            continue
        branch = ns_instructions[i + 1]
        sched = ns_instructions[i + 2]
        sched_targets = direct_targets({"instructions": [sched]})
        if (
            branch["mnemonic"] == "b.ne"
            and sched["mnemonic"] in ("b", "bl")
            and sched_targets
            and sched_targets[0][2] == symbols["schedule"]
        ):
            newline_gate_ok = True
            break
    if not newline_gate_ok:
        raise AssertionError("NS16550 schedule call is no longer guarded by LF (0x0a)")

    stack_records = parse_stack_usage(stack_usage_root)
    missing_stack = [name for name in REQUIRED_STACK_FUNCTIONS if name not in stack_records]
    if missing_stack:
        raise AssertionError("missing -fstack-usage records: " + ", ".join(missing_stack))
    frames = {name: stack_records[name] for name in REQUIRED_STACK_FUNCTIONS}
    known_chain = sum(frames.values())
    anchored_gap = EARLY_STACK_TOP - CONSUMED_BOOT0_TRAMPOLINE_END

    return {
        "schema": "h700-pre-bl33-entry-snapshot-diagnostic/v1",
        "verdict": "checked" if known_chain <= anchored_gap else "incomplete",
        "diagnostic_only": True,
        "installable": False,
        "payload_execution_authorized": False,
        "snapshot_logger_call_pc": hex(logger_sites[0]),
        "direct_handoff_call_pc": None if halt_after_snapshot else hex(direct_sites[0]),
        "snapshot_logger_precedes_direct_handoff": not halt_after_snapshot,
        "halt_after_snapshot": halt_after_snapshot,
        "direct_handoff_called": not halt_after_snapshot,
        "parks_in_el3_after_snapshot": halt_after_snapshot,
        "toc_package_read_before_halt": False if halt_after_snapshot else None,
        "bl33_copy_before_halt": False if halt_after_snapshot else None,
        "mrs_registers": mrs,
        "printf_format": EXPECTED_FORMAT.decode("ascii"),
        "snapshot_output_contains_lf": False,
        "snapshot_output_ends_with_cr": True,
        "spl_cyclic_enabled": True,
        "mmc_cyclic_cd_poll_registered": True,
        "ns16550_schedule_is_lf_gated": True,
        "cyclic_callback_avoided_by_snapshot_logger": True,
        "snapshot_logger_console_path_fully_accounted": True,
        "printf_symbol": hex(symbols["printf"]),
        "vprintf_symbol": hex(symbols["_vprintf"]),
        "diagnostic_elf_sha256": hashlib.sha256(elf_bytes).hexdigest(),
        "diagnostic_raw_sha256": diagnostic_sha,
        "baseline_raw_sha256": baseline_sha,
        "baseline_raw_matches_known_production_build": True,
        "diagnostic_raw_bytes": len(raw_bytes),
        "baseline_raw_bytes": len(baseline_bytes),
        "logical_image_end_vma": hex(image_end),
        "logical_image_end_file_offset": hex(end_offset),
        "fixed_window_tail_capacity_bytes": len(raw_bytes) - end_offset,
        "required_stack_usage_bytes": frames,
        "known_nested_call_chain_frame_sum_bytes": known_chain,
        "early_stack_anchor_gap_to_consumed_boot0_trampoline_bytes": anchored_gap,
        "known_call_chain_within_anchor_gap": known_chain <= anchored_gap,
        "global_early_stack_maximum_proven": False,
        "silicon_early_stack_high_water_proven": False,
        "indirect_console_callback_paths_fully_accounted": False,
        "stack_caveat": (
            "The CR-only logger path is statically checked: NS16550 calls schedule() only "
            "for LF, and the logger emits no LF, so the registered MMC cyclic callback is "
            "excluded from this logger call chain. The named GCC -fstack-usage frame sum "
            "still does not prove the global early-stack maximum or silicon high-water."
        ),
        "scope_note": (
            "host-only diagnostic SPL variant; baseline SPL was independently rebuilt and "
            "must match the pinned production raw; no device operation or payload execution"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--baseline-raw", required=True, type=Path)
    parser.add_argument("--stack-usage-root", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--objdump", default="llvm-objdump")
    parser.add_argument("--nm", default="llvm-nm")
    parser.add_argument("--halt-after-snapshot", action="store_true",
                        help="require the diagnostic ELF to park in EL3 after logging, with no AArch32 handoff")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()

    report = audit(
        args.elf, args.raw, args.baseline_raw, args.stack_usage_root,
        args.config, args.objdump, args.nm, args.halt_after_snapshot,
    )
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(payload, encoding="utf-8")
    print(payload, end="")
    return 0 if report["verdict"] == "checked" else 1


if __name__ == "__main__":
    raise SystemExit(main())
