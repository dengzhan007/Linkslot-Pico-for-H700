#!/usr/bin/env python3
"""Audit the pinned H700 direct-SPL CPU startup profile from its final ELF.

This is deliberately bounded: it verifies the compiled-in sunxi A32 RMR
handoff hook, the build's secondary-entry feature gates, and the linked weak
SMP hooks. It does not infer the live reset state of CPU1-CPU3 or prove that no
other bus master / firmware can access DRAM.
"""

import argparse
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

EM_AARCH64 = 183
PT_LOAD = 1

# Pinned U-Boot v2026.10 arch/arm/include/asm/arch-sunxi/boot0.h,
# CONFIG_ARM_BOOT_HOOK_RMR branch, emitted as AArch32 words in start.S.
A32_RMR_HOOK_WORDS = [
    0xE24F000C, 0xE51F1010, 0xE0800001, 0xE580D000,
    0xE580E004, 0xE10FE000, 0xE580E008, 0xE101E300,
    0xE580E014, 0xEE11EF10, 0xE580E00C, 0xEE1CEF10,
    0xE580E010, 0xE59F1034, 0xE59F0034, 0xE5900024,
    0xE21000FF, 0x159F102C, 0xE59F002C, 0xE5810000,
    0xF57FF04F, 0xF57FF06F, 0xEE1C0F50, 0xE3800003,
    0xEE0C0F50, 0xF57FF06F, 0xE320F003, 0xEAFFFFFD,
]

REQUIRED_ENABLED = (
    "CONFIG_ENABLE_ARM_SOC_BOOT0_HOOK",
    "CONFIG_ARM_BOOT_HOOK_RMR",
    "CONFIG_MACH_SUN50I_H616",
)
REQUIRED_DISABLED = (
    "CONFIG_ARMV8_MULTIENTRY",
    "CONFIG_ARMV8_SPIN_TABLE",
    "CONFIG_ARMV8_PSCI",
    "CONFIG_ARMV8_SET_SMPEN",
    "CONFIG_DRIVER_GICV2",
    "CONFIG_GICV3_SUPPORT_GIC600",
)
REQUIRED_VALUES = {
    "CONFIG_SPL_TEXT_BASE": 0x20060,
    "CONFIG_SUNXI_RVBAR_ADDRESS": 0x09010040,
    "CONFIG_SUNXI_RVBAR_ALTERNATIVE": 0x08100040,
}

FUNCTION_RE = re.compile(r"^\s*([0-9a-fA-F]+) <([^>]+)>:$")
INSN_RE = re.compile(r"^\s*([0-9a-fA-F]+):\s+([a-zA-Z0-9_.]+)(?:\s+(.*?))?\s*$")


def parse_config(path):
    values = {}
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value.strip().strip('"')
        else:
            match = re.match(r"# (CONFIG_[A-Z0-9_]+) is not set$", line)
            if match:
                values[match.group(1)] = "n"
    return values


def elf_read_virtual(data, address, size):
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError("expected little-endian ELF64")
    machine = struct.unpack_from("<H", data, 0x12)[0]
    if machine != EM_AARCH64:
        raise ValueError("expected AArch64 ELF (e_machine=183), got %d" % machine)
    phoff = struct.unpack_from("<Q", data, 0x20)[0]
    phentsize = struct.unpack_from("<H", data, 0x36)[0]
    phnum = struct.unpack_from("<H", data, 0x38)[0]
    for index in range(phnum):
        fields = struct.unpack_from("<IIQQQQQQ", data, phoff + index * phentsize)
        p_type, _flags, p_offset, p_vaddr, _paddr, p_filesz = fields[:6]
        if p_type == PT_LOAD and p_vaddr <= address and address + size <= p_vaddr + p_filesz:
            start = p_offset + address - p_vaddr
            end = start + size
            if end > len(data):
                raise ValueError("ELF PT_LOAD points outside file")
            return data[start:end]
    raise ValueError("virtual range %#x..%#x is not file-backed by PT_LOAD" %
                     (address, address + size))


def parse_disassembly(disassembly):
    functions = {}
    instructions = []
    current = None
    for line in disassembly.splitlines():
        function = FUNCTION_RE.match(line)
        if function:
            address, name = int(function.group(1), 16), function.group(2)
            current = name
            functions.setdefault(name, {"address": address, "instructions": []})
            continue
        match = INSN_RE.match(line)
        if match:
            item = {
                "address": int(match.group(1), 16),
                "mnemonic": match.group(2).lower(),
                "operands": (match.group(3) or "").strip(),
                "function": current,
            }
            instructions.append(item)
            if current is not None:
                functions[current]["instructions"].append(item)
    return functions, instructions


def direct_branch_target(item):
    if item["mnemonic"] not in ("b", "bl"):
        return None
    match = re.match(r"\s*(?:#)?(0x[0-9a-fA-F]+|[0-9]+)", item["operands"])
    return int(match.group(1), 0) if match else None


def audit(elf_path, config_path, objdump):
    config = parse_config(config_path)
    errors = []
    for key in REQUIRED_ENABLED:
        if config.get(key) != "y":
            errors.append("required config is not enabled: %s" % key)
    for key in REQUIRED_DISABLED:
        if config.get(key) == "y":
            errors.append("secondary-core feature unexpectedly enabled: %s" % key)
    for key, expected in REQUIRED_VALUES.items():
        try:
            actual = int(config.get(key, "0"), 0)
        except ValueError:
            actual = -1
        if actual != expected:
            errors.append("%s=%s, expected %#x" % (key, config.get(key), expected))

    elf_data = Path(elf_path).read_bytes()
    text_base = REQUIRED_VALUES["CONFIG_SPL_TEXT_BASE"]
    entry = struct.unpack("<I", elf_read_virtual(elf_data, text_base, 4))[0]
    imm24 = entry & 0x00FFFFFF
    if imm24 & 0x00800000:
        imm24 -= 0x01000000
    hook_target = text_base + 8 + (imm24 << 2)
    expected_hook = text_base + 0x84
    if entry != 0xEA00001F or hook_target != expected_hook:
        errors.append("AArch32 _start hook branch mismatch: word=%#010x target=%#x" %
                      (entry, hook_target))

    hook_bytes = elf_read_virtual(elf_data, expected_hook, len(A32_RMR_HOOK_WORDS) * 4)
    hook_words = list(struct.unpack("<%dI" % len(A32_RMR_HOOK_WORDS), hook_bytes))
    if hook_words != A32_RMR_HOOK_WORDS:
        errors.append("compiled AArch32 RMR hook differs from pinned boot0.h sequence")

    literal_address = text_base + 0xF4
    literal_bytes = elf_read_virtual(elf_data, literal_address, 16)
    literals = list(struct.unpack("<4I", literal_bytes))
    expected_literals = [REQUIRED_VALUES["CONFIG_SUNXI_RVBAR_ADDRESS"],
                         0x03000000,
                         REQUIRED_VALUES["CONFIG_SUNXI_RVBAR_ALTERNATIVE"],
                         text_base]
    if literals != expected_literals:
        errors.append("AArch32 RMR hook literal pool mismatch: %s" %
                      [hex(value) for value in literals])
    rvbar_store_count = hook_words.count(0xE5810000)  # str r0, [r1]
    if rvbar_store_count != 1:
        errors.append("expected exactly one store through selected primary RVBAR pointer")

    command = [objdump, "-d", "--no-show-raw-insn", str(elf_path)]
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    functions, instructions = parse_disassembly(result.stdout)
    for name in ("lowlevel_init", "smp_kick_all_cpus"):
        if name not in functions:
            errors.append("missing linked startup function: %s" % name)

    lowlevel = functions.get("lowlevel_init", {}).get("instructions", [])
    lowlevel_ops = [(item["mnemonic"], item["operands"]) for item in lowlevel]
    if lowlevel_ops != [("mov", "x29, x30"), ("mov", "x30, x29"), ("ret", "")]:
        errors.append("lowlevel_init is no longer the audited no-op stub: %s" % lowlevel_ops)

    smp = functions.get("smp_kick_all_cpus", {}).get("instructions", [])
    smp_ops = [(item["mnemonic"], item["operands"]) for item in smp]
    if smp_ops != [("ret", "")]:
        errors.append("smp_kick_all_cpus is not a one-instruction ret stub: %s" % smp_ops)
    smp_address = functions.get("smp_kick_all_cpus", {}).get("address")
    direct_calls = [item for item in instructions if direct_branch_target(item) == smp_address]
    if direct_calls:
        errors.append("direct branch references to smp_kick_all_cpus found: %s" %
                      [hex(item["address"]) for item in direct_calls])
    smc_hvc = [item for item in instructions if item["mnemonic"] in ("smc", "hvc")]
    if smc_hvc:
        errors.append("SMC/HVC instruction present in direct SPL: %s" %
                      [hex(item["address"]) for item in smc_hvc])

    report = {
        "schema": "h700-direct-spl-cpu-startup-audit/v1",
        "verdict": "checked" if not errors else "incomplete",
        "elf": str(elf_path),
        "boot0_hook": {
            "enabled_by_config": True,
            "aarch32_entry_branch": hex(text_base),
            "hook_entry": hex(expected_hook),
            "hook_sequence_matches_pinned_u_boot_boot0_h": hook_words == A32_RMR_HOOK_WORDS,
            "selector_read": "read32(0x03000024) & 0xff",
            "alternate_selected_when": "(read32(0x03000024) & 0xff) != 0",
            "primary_rvbar_base": hex(literals[0]),
            "alternate_rvbar_base": hex(literals[2]),
            "target_entry_written": hex(literals[3]),
            "rvbar_pointer_stores": rvbar_store_count,
            "interpretation": "one selected primary RVBAR pointer is written before self RMR reset; no per-secondary RVBAR offset appears in this hook",
        },
        "secondary_startup_profile": {
            "disabled_config": {key: config.get(key, "absent") for key in REQUIRED_DISABLED},
            "lowlevel_init": lowlevel_ops,
            "smp_kick_all_cpus": smp_ops,
            "smp_kick_direct_branch_references": len(direct_calls),
            "smc_hvc_instruction_count": len(smc_hvc),
            "secondary_cpu_live_reset_state": "unknown",
            "interpretation": "the linked SPL build has no enabled multi-entry/spin-table/PSCI-server path and its weak SMP kick is a ret stub; this does not prove CPU1-CPU3 are held in reset or parked",
        },
        "limitations": [
            "static build/ELF evidence only; no pre-BL33 CPUCFG readback",
            "does not prove CPU1-CPU3 live reset, power, coherency, or parking state",
            "does not exclude Boot0/secure-world/other firmware or MMIO paths outside this bounded SPL startup profile",
            "does not audit DMA/IOMMU or other bus-master traffic",
            "does not approve any DRAM owner, lifetime, cacheability, permissions, or payload execution",
        ],
        "errors": errors,
    }
    return report


def self_test():
    # The A32 branch at _start is the same word which AArch64 decodes as TST.
    word = 0xEA00001F
    imm24 = word & 0x00FFFFFF
    if imm24 & 0x00800000:
        imm24 -= 0x01000000
    assert 0x20060 + 8 + (imm24 << 2) == 0x200E4
    assert A32_RMR_HOOK_WORDS.count(0xE5810000) == 1
    config = """CONFIG_ARM_BOOT_HOOK_RMR=y
CONFIG_ENABLE_ARM_SOC_BOOT0_HOOK=y
# CONFIG_ARMV8_MULTIENTRY is not set
CONFIG_SPL_TEXT_BASE=0x20060
"""
    import tempfile
    with tempfile.NamedTemporaryFile("w", encoding="utf-8") as handle:
        handle.write(config)
        handle.flush()
        values = parse_config(handle.name)
    assert values["CONFIG_ARM_BOOT_HOOK_RMR"] == "y"
    assert values["CONFIG_ARMV8_MULTIENTRY"] == "n"
    assert int(values["CONFIG_SPL_TEXT_BASE"], 0) == 0x20060
    print("PASS: AArch32 hook branch, RMR sequence invariant and Kconfig parser")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf")
    parser.add_argument("--config")
    parser.add_argument("--objdump", default="llvm-objdump")
    parser.add_argument("--json-out")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.elf or not args.config:
        parser.error("--elf and --config are required unless --self-test is used")
    try:
        report = audit(args.elf, args.config, args.objdump)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    output = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.json_out:
        Path(args.json_out).write_text(output, encoding="utf-8")
    print("H700 direct-SPL CPU startup profile: %s" % report["verdict"])
    print("  RMR hook: %s; primary RVBAR write count: %s" %
          (report["boot0_hook"]["hook_sequence_matches_pinned_u_boot_boot0_h"],
           report["boot0_hook"]["rvbar_pointer_stores"]))
    print("  secondary startup: multientry/spin-table/PSCI server disabled; smp_kick refs=%d; SMC/HVC=%d" %
          (report["secondary_startup_profile"]["smp_kick_direct_branch_references"],
           report["secondary_startup_profile"]["smc_hvc_instruction_count"]))
    print("  CPU1-CPU3 live state: UNKNOWN; no ownership or hardware gate is changed")
    for error in report["errors"]:
        print("  ERROR: " + error, file=sys.stderr)
    return 0 if report["verdict"] == "checked" else 1


if __name__ == "__main__":
    sys.exit(main())
