#!/usr/bin/env python3
"""Host-only Unicorn replay of the captured RG34XX Boot0 TOC1 and final RMR handoff."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

import unicorn as u
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from unicorn import arm_const as a

BOOT0_BYTES = 131072
BOOT0_SHA256 = "bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f"
TOC1_BYTES = 1310720
TOC1_SHA256 = "e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604"
BOOT0_LOAD_BASE = 0x20000
TOC1_LOAD_BASE = 0x42E00000
SYSCRL_VERSION_REGISTER = 0x03000024
CPUXCFG_RVBAR_LOW = 0x09010040
CPU_SUBSYS_RVBAR_LOW = 0x08100040
ALT_RVBAR_HIGH_ARGUMENT = 0x08100044
MONITOR_BASE = 0x48000000


def verify(boot0_path: Path, toc1_path: Path, output_path: Path) -> dict:
    boot0 = boot0_path.read_bytes()
    toc1 = toc1_path.read_bytes()
    boot0_sha = hashlib.sha256(boot0).hexdigest()
    toc1_sha = hashlib.sha256(toc1).hexdigest()
    if len(boot0) != BOOT0_BYTES or boot0_sha != BOOT0_SHA256:
        raise RuntimeError("primary Boot0 does not match the pinned 128 KiB capture")
    if len(toc1) != TOC1_BYTES or toc1_sha != TOC1_SHA256:
        raise RuntimeError("TOC1 package does not match the pinned 1.25 MiB capture")
    if boot0[4:12] != b"eGON.BT0":
        raise RuntimeError("captured primary Boot0 is missing the eGON.BT0 signature")
    checked = bytearray(boot0)
    struct.pack_into("<I", checked, 12, 0x5F0A6C39)
    checksum = sum(struct.unpack(f"<{len(boot0) // 4}I", checked)) & 0xFFFFFFFF
    if checksum != struct.unpack_from("<I", boot0, 12)[0]:
        raise RuntimeError("captured primary Boot0 eGON checksum is invalid")

    machine = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_THUMB)
    machine.mem_map(0x20000, 0x38000)
    machine.mem_map(0x40000000, 0x10000000)
    machine.mem_map(0x03000000, 0x1000)
    machine.mem_map(0x08100000, 0x1000)
    machine.mem_map(0x09010000, 0x1000)
    machine.mem_write(BOOT0_LOAD_BASE, boot0)
    machine.mem_write(TOC1_LOAD_BASE, toc1)
    machine.reg_write(a.UC_ARM_REG_CPSR, 0x13)
    machine.reg_write(a.UC_ARM_REG_SP, 0x57000)
    machine.reg_write(a.UC_ARM_REG_LR, 0x57FF1)
    for index in range(3):
        machine.reg_write(a.UC_ARM_REG_R0 + index, 0x34000 + index * 4)

    reads: list[dict[str, object]] = []
    returned: list[int] = []
    reset_args: list[list[int]] = []
    invalid_accesses: list[dict[str, object]] = []
    call_log: list[dict[str, object]] = []

    def code_hook(uc, address, size, _data):
        normalized_address = address & ~1
        if normalized_address in (0x2AC18, 0x22880, 0x22958, 0x23880, 0x23958):
            call_log.append({
                "pc": hex(address),
                "r0_r3": [hex(uc.reg_read(a.UC_ARM_REG_R0 + i)) for i in range(4)],
            })
        instruction = struct.unpack("<I", uc.mem_read(address, 4))[0] if size == 4 else 0
        if instruction == 0x2F50EE1C:
            # Model the vendor RMR read while preserving the real instruction flow.
            uc.reg_write(a.UC_ARM_REG_R0 + 2, 0)
            uc.reg_write(a.UC_ARM_REG_PC, address + 5)
            return
        if instruction == 0x2F50EE0C:
            reset_args.append([uc.reg_read(a.UC_ARM_REG_R0 + i) for i in range(4)])
            uc.emu_stop()
            return
        if address == 0x57FF0:
            returned.append(uc.reg_read(a.UC_ARM_REG_R0))
            uc.emu_stop()
        elif address == 0x2AC18:
            sector, count, destination = [
                uc.reg_read(a.UC_ARM_REG_R0 + i) for i in range(3)
            ]
            start, length = sector * 512, count * 512
            if start < 0 or start + length > len(toc1):
                raise RuntimeError("Boot0 requested TOC1 data outside the pinned package")
            uc.mem_write(destination, toc1[start:start + length])
            reads.append({"source_offset": hex(start), "bytes": length, "destination": hex(destination)})
            uc.reg_write(a.UC_ARM_REG_R0, count)
            uc.reg_write(a.UC_ARM_REG_PC, uc.reg_read(a.UC_ARM_REG_LR))
        elif normalized_address in (0x22880, 0x22958, 0x23880, 0x23958):
            uc.reg_write(a.UC_ARM_REG_R0, 0)
            uc.reg_write(a.UC_ARM_REG_PC, uc.reg_read(a.UC_ARM_REG_LR))

    def invalid_memory_hook(uc, access, address, size, value, _data):
        invalid_accesses.append({
            "pc": hex(uc.reg_read(a.UC_ARM_REG_PC)),
            "address": hex(address),
            "size": size,
            "value": hex(value),
            "access": access,
            "r4_r7": [hex(uc.reg_read(a.UC_ARM_REG_R0 + i)) for i in range(4, 8)],
        })
        return False

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    handoff_disassembly = [
        f"0x{ins.address:08x}: {ins.mnemonic} {ins.op_str}".rstrip()
        for ins in md.disasm(boot0[0x2180:0x2280], 0x22180)
    ]
    print("Captured Boot0 final-handoff disassembly:")
    print("\\n".join(handoff_disassembly))

    machine.hook_add(u.UC_HOOK_CODE, code_hook)
    machine.hook_add(u.UC_HOOK_MEM_WRITE_UNMAPPED, invalid_memory_hook)
    try:
        machine.emu_start(0x2AC35, 0x58000, count=5_000_000)
    except u.UcError as exc:
        detail = invalid_accesses[-1] if invalid_accesses else {"pc": hex(machine.reg_read(a.UC_ARM_REG_PC))}
        pc = int(detail["pc"], 16)
        start = max(BOOT0_LOAD_BASE, pc - 16)
        end = min(BOOT0_LOAD_BASE + len(boot0), pc + 20)
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        nearby = [
            f"0x{ins.address:08x}: {ins.mnemonic} {ins.op_str}".rstrip()
            for ins in md.disasm(boot0[start - BOOT0_LOAD_BASE:end - BOOT0_LOAD_BASE], start)
        ]
        raise RuntimeError(
            f"Boot0 TOC1 emulation failed: {exc}; invalid access={detail}; "
            f"nearby instructions={nearby}; calls={call_log}; block_reads={reads}"
        ) from exc
    if returned != [0]:
        raise RuntimeError(f"Boot0 TOC1 loader did not return successfully: {returned!r}")
    entries = struct.unpack("<3I", machine.mem_read(0x34000, 12))
    if entries != (0x4A000000, 0, MONITOR_BASE):
        raise RuntimeError(f"unexpected Boot0 TOC1 entries: {tuple(hex(x) for x in entries)}")

    cases = []
    for revision in (0, 2):
        machine.mem_write(SYSCRL_VERSION_REGISTER, struct.pack("<I", revision))
        machine.reg_write(a.UC_ARM_REG_R0, entries[2])
        before = len(reset_args)
        machine.emu_start(0x22189, 0x58000, count=10_000)
        if len(reset_args) != before + 1:
            raise RuntimeError(f"Boot0 final handoff did not reach RMR for selector {revision}")
        args = reset_args[-1]
        selected_high = (
            CPU_SUBSYS_RVBAR_LOW + 4
            if (revision & 0x7) == 0x2
            else CPUXCFG_RVBAR_LOW + 4
        )
        expected = [MONITOR_BASE, ALT_RVBAR_HIGH_ARGUMENT, 3, selected_high]
        if args != expected:
            raise RuntimeError(
                f"Boot0 final handoff selector {revision} produced "
                f"{[hex(x) for x in args]}, expected {[hex(x) for x in expected]}"
            )
        cases.append({
            "syscrl_version_value": hex(revision),
            "syscrl_version_low3": hex(revision & 7),
            "r0_monitor_entry": hex(args[0]),
            "r1_alternate_rvbar_high_argument": hex(args[1]),
            "r2_rmr_value": hex(args[2]),
            "r3_selected_rvbar_high_address": hex(args[3]),
            "selected_rvbar_low_address": hex(selected_high - 4),
        })

    report = {
        "schema": "rg34xx-boot0-final-handoff-emulation-v1",
        "execution_scope": "host-only Unicorn emulation of the pinned captured Boot0; block reads are served from the pinned TOC1 file; no target hardware or MMIO was accessed",
        "boot0": {"bytes": len(boot0), "sha256": boot0_sha, "load_base": hex(BOOT0_LOAD_BASE), "egon_checksum_valid": True},
        "toc1": {"bytes": len(toc1), "sha256": toc1_sha, "load_base": hex(TOC1_LOAD_BASE)},
        "toc1_entries": [hex(x) for x in entries],
        "toc1_block_reads": reads,
        "final_handoff": {
            "routine_address": "0x00022189",
            "reset_instruction": "Thumb-2 MCR p15,0,R0,c12,c0,2 (RMR request path as modeled by the source verifier)",
            "selector_register": hex(SYSCRL_VERSION_REGISTER),
            "selector_rule": "(value & 0x7) == 0x2 selects CPU_SUBSYS_CTRL; all other values select CPUXCFG",
            "cases": cases,
            "interpretation": "The captured Boot0 itself chooses the RVBAR low/high pair by SYSCRL+0x24 and passes both the alternate high-word argument (R1) and selected high-word address (R3) to its final reset request.",
        },
        "limitations": [
            "The emulator proves the captured instruction path and register arguments for the two selector branches; it does not read the live SYSCRL selector or register aliases on H700 silicon.",
            "The separate CPU2/CPU3 helper at 0x231e0 still contains a fixed 0x09010044 literal; its interaction with the selected final-handoff alias remains a distinct unresolved question.",
            "RMR/system-reset side effects are modeled; no real reset, PSCI/SMC call, payload execution, or hardware application occurred.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boot0", type=Path, required=True)
    parser.add_argument("--toc1", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.boot0, args.toc1, args.out), indent=2))
