#!/usr/bin/env python3
"""Emulate the captured RG34XX Boot0 RVBAR/RMR routine in isolation (host-only)."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

import unicorn as u
from unicorn import arm_const as a
from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, Cs
from capstone.arm import ARM_OP_IMM

BOOT0_BYTES = 131072
INNER_BOOT0_OFFSET = 0x1000
INNER_BOOT0_BYTES = 0x10000
INNER_BOOT0_SHA256 = "b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b"
SPL2_OFFSET = 0x11000
SPL2_BYTES = 0xC000
BOOT0_SHA256 = "bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f"
SECONDARY_CAPTURE_BYTES = 131072
SECONDARY_IMAGE_BYTES = 65536
SECONDARY_SHA256 = "4701a85e4db7e8339b91b92f691a83cc954ec63a09369087c2e41d80eafa9f5d"
BOOT0_LOAD_BASE = 0x20000
ROUTINE = 0x221A0
RVBAR_HIGH_CPU_SUBSYS = 0x08100044
RVBAR_HIGH_CPUXCFG = 0x09010044
RMR_READ_THUMB_WORD = 0x2F50EE1C
RMR_WRITE_THUMB_WORD = 0x2F50EE0C


def fnv1a32(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def egon_entry_address(image: bytes, load_base: int = BOOT0_LOAD_BASE) -> int:
    """Decode the ARM B instruction in the eGON header to its entry address."""
    if len(image) < 4:
        raise RuntimeError("eGON image is too short to contain an entry branch")
    instruction = struct.unpack_from("<I", image, 0)[0]
    if ((instruction >> 25) & 0x7) != 0x5:
        raise RuntimeError(f"eGON header word is not an ARM B instruction: {instruction:#x}")
    immediate = instruction & 0x00FFFFFF
    if immediate & 0x00800000:
        immediate -= 1 << 24
    return load_base + 8 + (immediate << 2)


def run_case(boot0: bytes, selector: int) -> dict:
    machine = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_THUMB)
    machine.mem_map(BOOT0_LOAD_BASE, 0x38000)
    machine.mem_map(0x08100000, 0x1000)
    machine.mem_map(0x09010000, 0x1000)
    machine.mem_write(BOOT0_LOAD_BASE, boot0)
    machine.reg_write(a.UC_ARM_REG_CPSR, 0x13)
    machine.reg_write(a.UC_ARM_REG_R2, selector)

    writes: list[dict[str, object]] = []
    rmr_values: list[int] = []
    invalid_accesses: list[dict[str, object]] = []

    def code_hook(uc, address, size, _data):
        instruction = struct.unpack("<I", uc.mem_read(address, 4))[0] if size == 4 else 0
        if instruction == RMR_READ_THUMB_WORD:
            # RMR read is modeled as reset-not-pending; the real instruction is skipped.
            uc.reg_write(a.UC_ARM_REG_R2, 0)
            uc.reg_write(a.UC_ARM_REG_PC, address + 5)
        elif instruction == RMR_WRITE_THUMB_WORD:
            rmr_values.append(uc.reg_read(a.UC_ARM_REG_R2))
            uc.emu_stop()

    def write_hook(_uc, _access, address, size, value, _data):
        if address in (
            RVBAR_HIGH_CPU_SUBSYS - 4, RVBAR_HIGH_CPUXCFG - 4,
            RVBAR_HIGH_CPU_SUBSYS, RVBAR_HIGH_CPUXCFG,
        ):
            writes.append({"address": hex(address), "size": size, "value": hex(value)})

    machine.hook_add(u.UC_HOOK_CODE, code_hook)
    machine.hook_add(u.UC_HOOK_MEM_WRITE, write_hook)
    machine.emu_start(ROUTINE | 1, 0x22200, count=1000)

    selected = (
        RVBAR_HIGH_CPU_SUBSYS
        if (selector & 0x7) == 0x2
        else RVBAR_HIGH_CPUXCFG
    )
    expected_writes = [{"address": hex(selected), "size": 4, "value": "0x0"}]
    if writes != expected_writes:
        raise RuntimeError(
            f"selector {selector:#x}: RVBAR writes {writes!r}, expected {expected_writes!r}"
        )
    if rmr_values != [3]:
        raise RuntimeError(f"selector {selector:#x}: RMR writes {rmr_values!r}, expected [3]")
    return {
        "selector_input_r2": hex(selector),
        "selector_low3": hex(selector & 0x7),
        "selected_rvbar_high_address": hex(selected),
        "rvbar_high_write": writes[0],
        "rmr_value": hex(rmr_values[0]),
    }


def run_thumb_function_entry_case(
    boot0: bytes, selector: int, payload: int, entry_address: int = 0x22188
) -> dict:
    """Replay the complete Thumb function entry, including its SYSCRL reads."""
    machine = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_THUMB)
    machine.mem_map(BOOT0_LOAD_BASE, 0x38000)
    machine.mem_map(0x03000000, 0x1000)
    machine.mem_map(0x08100000, 0x1000)
    machine.mem_map(0x09010000, 0x1000)
    machine.mem_write(BOOT0_LOAD_BASE, boot0)
    machine.mem_write(0x03000024, struct.pack("<I", selector))
    machine.reg_write(a.UC_ARM_REG_CPSR, 0x13)
    machine.reg_write(a.UC_ARM_REG_SP, 0x57000)
    machine.reg_write(a.UC_ARM_REG_R0, payload)

    writes: list[dict[str, object]] = []
    rmr_values: list[int] = []

    def code_hook(uc, address, size, _data):
        instruction = struct.unpack("<I", uc.mem_read(address, 4))[0] if size == 4 else 0
        if instruction == RMR_READ_THUMB_WORD:
            uc.reg_write(a.UC_ARM_REG_R2, 0)
            uc.reg_write(a.UC_ARM_REG_PC, address + 5)
        elif instruction == RMR_WRITE_THUMB_WORD:
            rmr_values.append(uc.reg_read(a.UC_ARM_REG_R2))
            uc.emu_stop()

    def write_hook(_uc, _access, address, size, value, _data):
        if address in (
            RVBAR_HIGH_CPU_SUBSYS - 4, RVBAR_HIGH_CPUXCFG - 4,
            RVBAR_HIGH_CPU_SUBSYS, RVBAR_HIGH_CPUXCFG,
        ):
            writes.append({"address": hex(address), "size": size, "value": hex(value)})

    machine.hook_add(u.UC_HOOK_CODE, code_hook)
    machine.hook_add(u.UC_HOOK_MEM_WRITE, write_hook)
    machine.emu_start(entry_address | 1, entry_address + 0x78, count=1000)

    selected = RVBAR_HIGH_CPU_SUBSYS if (selector & 0x7) == 0x2 else RVBAR_HIGH_CPUXCFG
    selected_low = selected - 4
    expected = [
        {"address": hex(selected_low), "size": 4, "value": hex(payload)},
        {"address": hex(selected), "size": 4, "value": "0x0"},
    ]
    if writes != expected:
        raise RuntimeError(
            f"function entry selector {selector:#x}, payload {payload:#x}: "
            f"writes {writes!r}, expected {expected!r}"
        )
    if rmr_values != [3]:
        raise RuntimeError(
            f"function entry selector {selector:#x}: RMR writes {rmr_values!r}, expected [3]"
        )
    return {
        "entry": hex(entry_address),
        "selector_read_from": "0x03000024",
        "selector_value": hex(selector),
        "payload_r0": hex(payload),
        "selected_rvbar_low_address": hex(selected_low),
        "selected_rvbar_high_address": hex(selected),
        "writes_in_order": writes,
        "rmr_value": hex(rmr_values[0]),
        "interpretation": "the function writes caller R0 to the selected RVBAR low word, then writes zero to the selected RVBAR high word before the modeled RMR write",
    }


def run_arm_case(boot0: bytes, selector: int) -> dict:
    machine = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_ARM)
    machine.mem_map(BOOT0_LOAD_BASE, 0x38000)
    machine.mem_map(0x03000000, 0x1000)
    machine.mem_map(0x08100000, 0x1000)
    machine.mem_map(0x09010000, 0x1000)
    machine.mem_write(BOOT0_LOAD_BASE, boot0)
    machine.mem_write(0x03000024, struct.pack("<I", selector))
    machine.reg_write(a.UC_ARM_REG_CPSR, 0x13)
    # This ARM path begins by saving registers through an R0 context pointer.
    machine.reg_write(a.UC_ARM_REG_R0, 0x34000)

    writes: list[dict[str, object]] = []
    rmr_values: list[int] = []
    invalid_accesses: list[dict[str, object]] = []

    def code_hook(uc, address, size, _data):
        instruction = struct.unpack("<I", uc.mem_read(address, 4))[0] if size == 4 else 0
        if instruction == 0xEE1C0F50:
            # Model an RMR read as reset-not-pending.
            uc.reg_write(a.UC_ARM_REG_R0, 0)
            uc.reg_write(a.UC_ARM_REG_PC, address + 4)
        elif instruction == 0xEE0C0F50:
            rmr_values.append(uc.reg_read(a.UC_ARM_REG_R0))
            uc.emu_stop()

    def write_hook(_uc, _access, address, size, value, _data):
        if address in (0x09010040, 0x08100040):
            writes.append({"address": hex(address), "size": size, "value": hex(value)})

    def invalid_write_hook(uc, access, address, size, value, _data):
        invalid_accesses.append({
            "pc": hex(uc.reg_read(a.UC_ARM_REG_PC)),
            "address": hex(address),
            "size": size,
            "value": hex(value),
            "r0_r3": [hex(uc.reg_read(a.UC_ARM_REG_R0 + i)) for i in range(4)],
        })
        return False

    machine.hook_add(u.UC_HOOK_CODE, code_hook)
    machine.hook_add(u.UC_HOOK_MEM_WRITE, write_hook)
    machine.hook_add(u.UC_HOOK_MEM_WRITE_UNMAPPED, invalid_write_hook)
    try:
        machine.emu_start(0x20100, 0x20200, count=1000)
    except u.UcError as exc:
        raise RuntimeError(
            f"ARM path emulation selector {selector:#x} failed: {exc}; "
            f"invalid={invalid_accesses[-1] if invalid_accesses else 'unknown'}"
        ) from exc

    selected = 0x08100040 if (selector & 0xFF) != 0 else 0x09010040
    expected_writes = [{"address": hex(selected), "size": 4, "value": hex(0x00020060)}]
    if writes != expected_writes:
        raise RuntimeError(
            f"ARM path selector {selector:#x}: writes {writes!r}, expected {expected_writes!r}"
        )
    if rmr_values != [3]:
        raise RuntimeError(f"ARM path selector {selector:#x}: RMR writes {rmr_values!r}, expected [3]")
    return {
        "selector_value_at_0x03000024": hex(selector),
        "selector_low8": hex(selector & 0xFF),
        "selected_rvbar_low_address": hex(selected),
        "rvbar_low_write": writes[0],
        "rmr_value": hex(rmr_values[0]),
    }


def scan_direct_call_xrefs(boot0: bytes, address_delta: int = 0) -> dict:
    """Find aligned direct BL/BLX encodings that target the audited Boot0 routines.

    This is a byte-wide candidate scan, not a reconstructed control-flow graph:
    Boot0 mixes code/data and ARM/Thumb states, so matches require manual context.
    """
    target_offsets = {
        0x22188: "thumb_rvbar_rmr_function_entry",
        0x221A0: "thumb_rvbar_selector_rmr_continuation",
        0x221E0: "cpu2_cpu3_helper",
        0x22224: "cpu2_cpu3_helper_wrapper",
        0x2AE08: "cpu2_cpu3_helper_entry_caller",
        0x2ADDC: "cpu2_cpu3_parent_function",
        0x21300: "arm_cpu_startup_stub",
        0x21304: "arm_cpu_startup_body",
    }
    targets = {address + address_delta: name for address, name in target_offsets.items()}
    found: dict[str, list[dict[str, str]]] = {name: [] for name in targets.values()}
    modes = (
        ("thumb", CS_MODE_THUMB, 2),
        ("arm", CS_MODE_ARM, 4),
    )
    for mode_name, mode, alignment in modes:
        decoder = Cs(CS_ARCH_ARM, mode)
        decoder.detail = True
        for offset in range(0, len(boot0) - alignment + 1, alignment):
            address = BOOT0_LOAD_BASE + offset
            ins = next(decoder.disasm(boot0[offset:offset + 4], address, count=1), None)
            if ins is None or ins.mnemonic.lower() not in ("bl", "blx"):
                continue
            if not ins.operands or ins.operands[0].type != ARM_OP_IMM:
                continue
            target = int(ins.operands[0].imm) & ~1
            if target not in targets:
                continue
            found[targets[target]].append({
                "mode": mode_name,
                "address": hex(ins.address),
                "instruction": f"{ins.mnemonic} {ins.op_str}",
                "target": hex(target),
                "bytes": boot0[offset:offset + ins.size].hex(),
            })
    pointer_matches: dict[str, list[str]] = {}
    for address, name in targets.items():
        pointer_values = (address, address | 1)
        locations: set[int] = set()
        for value in pointer_values:
            needle = struct.pack("<I", value)
            cursor = 0
            while True:
                cursor = boot0.find(needle, cursor)
                if cursor < 0:
                    break
                locations.add(BOOT0_LOAD_BASE + cursor)
                cursor += 1
        pointer_matches[name] = [hex(item) for item in sorted(locations)]

    return {
        "method": "scan each aligned halfword (Thumb) and word (ARM) for direct BL/BLX targets; byte-search for exact function-pointer literals",
        "scope": "entire supplied Boot0 image, including data; matches are candidates only",
        "targets": {name: hex(address) for address, name in targets.items()},
        "matches": found,
        "exact_function_pointer_literals": pointer_matches,
        "limitations": [
            "Boot0 mixes code and data; scanning all aligned offsets can decode data as instructions and produce false positives.",
            "Indirect calls, function-pointer tables with transformed/relocated values, tail branches, veneers outside the image, and caller mode/state transitions are not resolved. The exact-pointer byte search does not exclude encoded or computed targets.",
            "No match does not prove a routine is unreachable; a match does not prove the caller is on the normal boot path.",
        ],
    }


def trace_entry_reachable_control_flow(
    boot0: bytes,
    entry_address: int = BOOT0_LOAD_BASE + 0x1300,
    address_delta: int = 0,
    max_instructions: int = 50000,
) -> dict:
    """Bounded static CFG walk from a supplied ARM entry address.

    Direct branches/calls are followed. Register-indirect transfers are recorded
    as unresolved edges; they are never guessed or executed.
    """
    entry = entry_address
    end = BOOT0_LOAD_BASE + len(boot0)
    target_offsets = {
        0x22188: "thumb_rvbar_rmr_function_entry",
        0x221A0: "thumb_rvbar_selector_rmr_continuation",
        0x221E0: "cpu2_cpu3_helper",
        0x22224: "cpu2_cpu3_helper_wrapper",
        0x2ADDC: "cpu2_cpu3_parent_function",
        0x2AE08: "cpu2_cpu3_entry_caller",
    }
    targets = {address + address_delta: name for address, name in target_offsets.items()}
    decoders = {
        "arm": Cs(CS_ARCH_ARM, CS_MODE_ARM),
        "thumb": Cs(CS_ARCH_ARM, CS_MODE_THUMB),
    }
    for decoder in decoders.values():
        decoder.detail = True

    pending = [(entry, "arm")]
    visited: set[tuple[int, str]] = set()
    reachable: dict[str, list[str]] = {name: [] for name in targets.values()}
    indirect: list[dict[str, str]] = []
    direct_edges: list[dict[str, str]] = []
    decoded = 0
    truncated = False

    while pending:
        address, state = pending.pop()
        key = (address, state)
        if key in visited or not (BOOT0_LOAD_BASE <= address < end):
            continue
        visited.add(key)
        decoder = decoders[state]
        offset = address - BOOT0_LOAD_BASE
        ins = next(decoder.disasm(boot0[offset: min(offset + 4, len(boot0))], address, count=1), None)
        if ins is None:
            continue
        decoded += 1
        if decoded > max_instructions:
            truncated = True
            break
        if address in targets:
            reachable[targets[address]].append(f"{state}:{address:#x}")

        mnemonic = ins.mnemonic.lower()
        groups = set(ins.groups)
        is_call = ins.group(2)
        is_jump = ins.group(1)
        is_return = (
            ins.group(3)
            or (mnemonic.startswith("bx") and ins.op_str.strip().lower() == "lr")
            or (mnemonic.startswith("pop") and "pc" in ins.op_str.lower())
            or (mnemonic.startswith("ldm") and "pc" in ins.op_str.lower())
        )
        next_address = address + ins.size

        if is_return:
            continue

        if is_call or is_jump:
            immediate = next(
                (int(operand.imm) & ~1 for operand in reversed(ins.operands)
                 if operand.type == ARM_OP_IMM),
                None,
            )
            if immediate is not None:
                next_state = state
                if mnemonic.startswith("blx"):
                    next_state = "thumb" if state == "arm" else "arm"
                direct_edges.append({
                    "from": f"{state}:{address:#x}",
                    "to": f"{next_state}:{immediate:#x}",
                    "kind": "call" if is_call else "branch",
                    "mnemonic": mnemonic,
                })
                pending.append((immediate, next_state))
                # Calls and conditional branches also have a fall-through path.
                if is_call or mnemonic not in ("b", "b.w"):
                    pending.append((next_address, state))
            else:
                operand = ins.op_str
                indirect.append({
                    "at": f"{state}:{address:#x}",
                    "instruction": f"{mnemonic} {operand}",
                    "kind": "indirect-call" if is_call else "indirect-transfer",
                })
                # Continue only for calls. An indirect jump/return has no safe
                # statically known successor.
                if is_call:
                    pending.append((next_address, state))
            continue

        pending.append((next_address, state))

    return {
        "entry": f"arm:{entry:#x}",
        "method": "bounded recursive disassembly from eGON entry; direct branch/call edges followed; indirect edges recorded, never guessed",
        "decoded_instruction_count": min(decoded, max_instructions),
        "instruction_limit": max_instructions,
        "truncated": truncated,
        "reachable_target_functions": reachable,
        "indirect_control_transfers": indirect[:500],
        "indirect_control_transfer_count": len(indirect),
        "direct_edge_count": len(direct_edges),
        "direct_edges": direct_edges[:500],
        "limitations": [
            "This is a conservative instruction-level walk, not a full decompiler or proof of semantic reachability.",
            "It does not model computed PC writes, exception vectors, DMA/decompression, copied/relocated code, or code generated at runtime.",
            "A missing target can still be reached through an unresolved indirect edge or relocated copy; a found target is a static path candidate, not proof that runtime conditions take it.",
        ],
    }


def verify(
    boot0_path: Path, output_path: Path, secondary_boot0_path: Path | None = None
) -> dict:
    boot0 = boot0_path.read_bytes()
    digest = hashlib.sha256(boot0).hexdigest()
    if len(boot0) != BOOT0_BYTES or digest != BOOT0_SHA256:
        raise RuntimeError("primary Boot0 does not match the pinned 128 KiB RG34XX capture")
    if boot0[4:12] != b"eGON.BT0":
        raise RuntimeError("captured primary Boot0 is missing the eGON.BT0 signature")
    checked = bytearray(boot0)
    struct.pack_into("<I", checked, 12, 0x5F0A6C39)
    checksum = sum(struct.unpack(f"<{len(boot0) // 4}I", checked)) & 0xFFFFFFFF
    if checksum != struct.unpack_from("<I", boot0, 12)[0]:
        raise RuntimeError("captured primary Boot0 eGON checksum is invalid")
    primary_entry = egon_entry_address(boot0)
    if primary_entry != 0x20400:
        raise RuntimeError(f"primary Boot0 entry changed: {primary_entry:#x}")

    inner_boot0 = boot0[INNER_BOOT0_OFFSET:INNER_BOOT0_OFFSET + INNER_BOOT0_BYTES]
    spl2 = boot0[SPL2_OFFSET:SPL2_OFFSET + SPL2_BYTES]
    if len(inner_boot0) != INNER_BOOT0_BYTES or hashlib.sha256(inner_boot0).hexdigest() != INNER_BOOT0_SHA256:
        raise RuntimeError("primary inner 64 KiB Boot0 does not match its pinned component identity")
    if inner_boot0[4:12] != b"eGON.BT0" or egon_entry_address(inner_boot0) != 0x21300:
        raise RuntimeError("primary inner Boot0 eGON entry is not 0x21300")
    if len(spl2) != SPL2_BYTES or struct.unpack_from("<I", spl2, 0)[0] != 0xEA000016:
        raise RuntimeError("primary SPL2 component identity or size changed")
    if egon_entry_address(spl2) != 0x20060:
        raise RuntimeError("primary SPL2 entry is not 0x20060 when loaded at 0x20000")

    # Pin the outer selector's statically decoded RTC/WDT policy to the exact capture.
    outer_policy_words = {
        0x52C: 0xE30001F8,  # MOVW r0, #0x1f8
        0x534: 0xE3400700,  # MOVT r0, #0x700 -> RTC 0x070001f8
        0x53C: 0xE3100801,  # TST r0, #0x10000 (vendor resume)
        0x540: 0x1A00004D,  # resume -> stock inner Boot0 path
        0x7F0: 0xE3000138,  # GP14/GP15 pair read helper
        0x7F8: 0xE3400700,
        0x7FC: 0xE3800004,  # select GP15 by +4; GP14 otherwise
        0x808: 0xE5900000,  # read selected RTC word
        0x724: 0x8FB6D562,  # expected stock inner Boot0 FNV-1a
        0x728: 0xA53CCFFB,  # expected SPL2 FNV-1a
        0x72C: 0x030090B4,  # WDT_CFG base; WDT_MODE is +4
        0x734: 0x42535031,  # pending marker "BSP1"
    }
    for offset, expected in outer_policy_words.items():
        actual = struct.unpack_from("<I", boot0, offset)[0]
        if actual != expected:
            raise RuntimeError(
                f"outer selector word at capture offset {offset:#x}: "
                f"{actual:#010x} != {expected:#010x}"
            )
    stock_fnv = fnv1a32(inner_boot0)
    spl2_fnv = fnv1a32(spl2)
    if stock_fnv != outer_policy_words[0x724] or spl2_fnv != outer_policy_words[0x728]:
        raise RuntimeError("inner Boot0/SPL2 payload FNV-1a does not match the outer selector constants")

    # SPL2 is deliberately dual-state at the same reset vector:
    # eGON enters it in A32, while RMR requests a reset into A64 at 0x20060.
    spl2_entry_words = {
        0x60: 0xEA00001F,  # A32 eGON branch to 0x200e4; A64 TST X0, X0
        0x64: 0x14000049,  # A64 B 0x20188
        0xE4: 0xE24F000C,  # A32 context/setup entry
        0x120: 0xE5900024, # read SYSCRL + 0x24
        0x124: 0xE21000FF, # test low 8 bits
        0x130: 0xE5810000, # write selected RVBAR low
        0x134: 0xF57FF04F, # DSB SY
        0x138: 0xF57FF06F, # ISB SY
        0x13C: 0xEE1C0F50, # read RMR
        0x140: 0xE3800003, # ORR RMR with 3
        0x144: 0xEE0C0F50, # write RMR
        0x148: 0xF57FF06F, # ISB SY
        0x14C: 0xE320F003, # WFI if reset has not occurred
        0x150: 0xEAFFFFFD, # remain in WFI
        0x154: 0x09010040, # selector low8 == 0
        0x158: 0x03000000, # SYSCRL base
        0x15C: 0x08100040, # selector low8 != 0
        0x160: 0x00020060, # A64 reset vector
        0x188: 0x1400003C, # A64 branch to common EL setup at 0x20278
    }
    for offset, expected in spl2_entry_words.items():
        actual = struct.unpack_from("<I", spl2, offset)[0]
        if actual != expected:
            raise RuntimeError(
                f"SPL2 dual-state entry word at component offset {offset:#x}: "
                f"{actual:#010x} != {expected:#010x}"
            )

    # Pin the final AArch64 vendor-BL31 warm-reset handoff in the SPL2 main path.
    # VMA 0x247a8 maps to component offset 0x47a8.
    spl2_bl31_handoff_words = {
        0x4798: 0xF2A06000,  # form SYSCRL base 0x03000000
        0x279C: 0xB9400001,  # read SYSCRL + 0x24
        0x27A8: 0x12000821,  # selector & 7
        0x27AC: 0x7100083F,  # compare with 2
        0x27B0: 0xF2A12020,  # CPUXCFG RVBAR low 0x09010040
        0x27B4: 0xD17C4002,  # alternate CPU_SUBSYS low 0x08100040
        0x27B8: 0x9A821000,  # select alternate only when selector == 2
        0x27C4: 0x52A90001,  # BL31 vector 0x48000000
        0x27C8: 0xB8004481,  # write RVBAR low
        0x27D4: 0xB900041F,  # clear RVBAR high
        0x27D8: 0xD5033F9F,  # DSB
        0x27DC: 0xD5033FDF,  # ISB
        0x27E4: 0xD2800881,  # alternative high alias 0x08100044
        0x27E8: 0xF2A10201,
        0x27EC: 0xD2800062,  # RMR value 3
        0x27F4: 0xD51EC042,  # MSR RMR_EL3, x2
        0x27F8: 0xD5033FDF,
        0x27FC: 0xD503207F,  # WFI
        0x4800: 0x17FFFFFF,  # remain in WFI
    }
    for offset, expected in spl2_bl31_handoff_words.items():
        actual = struct.unpack_from("<I", spl2, offset)[0]
        if actual != expected:
            raise RuntimeError(
                f"SPL2 BL31 handoff word at component offset {offset:#x}: "
                f"{actual:#010x} != {expected:#010x}"
            )

    selectors = (0, 1, 2, 3, 7, 10)
    cases = [run_case(inner_boot0, selector) for selector in selectors]
    arm_selectors = (0, 1, 2, 0x100, 0x102)
    arm_cases = [run_arm_case(spl2, selector) for selector in arm_selectors]
    thumb_entry_cases = [
        run_thumb_function_entry_case(inner_boot0, selector, payload, entry_address=0x22188)
        for selector, payload in ((0, 0x00020060), (1, 0x12345678), (2, 0x00020060), (0x102, 0x89ABCDEF))
    ]
    call_xrefs = scan_direct_call_xrefs(inner_boot0)
    entry_cfg = trace_entry_reachable_control_flow(inner_boot0, entry_address=0x21300)
    arm_startup_stub_cfg = trace_entry_reachable_control_flow(inner_boot0, entry_address=0x21300)
    secondary_report = None
    if secondary_boot0_path is not None:
        secondary_capture = secondary_boot0_path.read_bytes()
        secondary = secondary_capture[:SECONDARY_IMAGE_BYTES]
        secondary_digest = hashlib.sha256(secondary).hexdigest()
        if len(secondary_capture) != SECONDARY_CAPTURE_BYTES:
            raise RuntimeError("secondary Boot0 capture length changed")
        if secondary_digest != SECONDARY_SHA256:
            raise RuntimeError("secondary Boot0 64 KiB eGON image does not match the pinned capture")
        if any(secondary_capture[SECONDARY_IMAGE_BYTES:]):
            raise RuntimeError("secondary Boot0 capture padding after the 64 KiB image is not zero")
        if secondary[4:12] != b"eGON.BT0":
            raise RuntimeError("secondary Boot0 image is missing the eGON.BT0 signature")
        secondary_checked = bytearray(secondary)
        struct.pack_into("<I", secondary_checked, 12, 0x5F0A6C39)
        secondary_checksum = sum(
            struct.unpack(f"<{SECONDARY_IMAGE_BYTES // 4}I", secondary_checked)
        ) & 0xFFFFFFFF
        if secondary_checksum != struct.unpack_from("<I", secondary, 12)[0]:
            raise RuntimeError("secondary Boot0 eGON checksum is invalid")
        secondary_entry = egon_entry_address(secondary)
        if secondary_entry != 0x21300:
            raise RuntimeError(f"secondary Boot0 entry changed: {secondary_entry:#x}")
        primary_body = inner_boot0[0x1000:0xF000]
        secondary_body = secondary[0x1000:0xF000]
        if primary_body != secondary_body:
            raise RuntimeError("primary/secondary Boot0 shifted code-body equivalence changed")
        secondary_report = {
            "capture_bytes": len(secondary_capture),
            "image_bytes": len(secondary),
            "sha256_image": secondary_digest,
            "egon_checksum_valid": True,
            "egon_entry": hex(secondary_entry),
            "primary_secondary_code_equivalence": {
                "primary_file_offset": "0x2000",
                "secondary_file_offset": "0x1000",
                "bytes_compared": len(primary_body),
                "identical": True,
                "file_offset_delta": "-0x1000",
            },
            "direct_call_xrefs": scan_direct_call_xrefs(secondary),
            "entry_reachable_control_flow": trace_entry_reachable_control_flow(
                secondary, entry_address=secondary_entry
            ),
            "thumb_function_entry_cases": [
                run_thumb_function_entry_case(secondary, selector, payload, entry_address=0x22188)
                for selector, payload in ((0, 0x00020060), (1, 0x12345678), (2, 0x00020060), (0x102, 0x89ABCDEF))
            ],
        }
    report = {
        "schema": "rg34xx-boot0-rvbar-rmr-emulation-v5",
        "execution_scope": "host-only Unicorn emulation of functions from the primary inner Boot0 and SPL2 components in the exact captured container; RMR read/write are modeled; no target hardware or MMIO was accessed",
        "boot0": {
            "bytes": len(boot0),
            "sha256": digest,
            "load_base": hex(BOOT0_LOAD_BASE),
            "egon_checksum_valid": True,
            "egon_entry": hex(primary_entry),
            "inner_boot0": {"file_offset": hex(INNER_BOOT0_OFFSET), "bytes": len(inner_boot0), "sha256": INNER_BOOT0_SHA256, "load_base": hex(BOOT0_LOAD_BASE), "egon_entry": "0x21300"},
            "spl2": {"file_offset": hex(SPL2_OFFSET), "bytes": len(spl2), "load_base": hex(BOOT0_LOAD_BASE), "egon_entry": "0x20060"},
        },
        "outer_selector": {
            "entry": "0x20400",
            "temporary_trampoline": "0x50000",
            "selected_component_destination": "0x20000",
            "inner_boot0_source": "0x21000",
            "inner_boot0_bytes": "0x10000",
            "spl2_source": "0x31000",
            "spl2_bytes": "0x0c000",
            "runtime_selected_component": "NOT_CAPTURED",
            "selection_policy": {
                "resume_register": "0x070001f8",
                "resume_mask": "0x00010000",
                "resume_set": "select_inner_boot0_stock_source_0x21000_if_stock_fnv_valid",
                "attempt_cookie_register": "0x07000138",
                "attempt_marker_register": "0x0700013c",
                "any_nonzero_attempt_pair": "select_inner_boot0_stock_source_0x21000_if_stock_fnv_valid",
                "normal_cold_path": "empty_attempt_pair_and_resume_clear; stock_and_spl2_fnv_valid; watchdog_mode_bit0_clear; watchdog_arm_and_attempt_commit_succeed; select_spl2_source_0x31000",
                "watchdog_registers": {
                    "cfg": "0x030090b4",
                    "mode": "0x030090b8",
                    "control": "0x030090b0"
                },
                "pending_marker": "0x42535031",
                "stock_fnv1a32": hex(stock_fnv),
                "spl2_fnv1a32": hex(spl2_fnv),
                "runtime_register_values": "NOT_CAPTURED",
            },
        },
        "routine": {
            "function_entry": "0x22188",
            "selector_continuation": hex(ROUTINE),
            "instruction_state": "Thumb",
            "selector_input": "primary inner Boot0 function entry 0x22188 reads SYSCRL+0x24 into R2; continuation 0x221a0 masks R2 with 0x7 and compares against 0x2",
            "branch": "R2[2:0] == 2 selects CPU_SUBSYS_CTRL; otherwise CPUXCFG",
            "selected_registers": {
                "CPU_SUBSYS_CTRL_RVBARADDR0_L": "0x08100040",
                "CPU_SUBSYS_CTRL_RVBARADDR0_H": hex(RVBAR_HIGH_CPU_SUBSYS),
                "CPUXCFG_RVBARADDR0_L": "0x09010040",
                "CPUXCFG_RVBARADDR0_H": hex(RVBAR_HIGH_CPUXCFG),
            },
            "actions": "write caller R0 to selected RVBAR low word; write zero to selected RVBAR high word; set modeled RMR value to 3",
            "rmr": "MRC/MCR p15,0,R2,c12,c0,2; modeled write value is 3",
        },
        "cases": cases,
        "arm_state_reset_path_cases": arm_cases,
        "thumb_function_entry_cases": thumb_entry_cases,
        "direct_call_xrefs": call_xrefs,
        "entry_reachable_control_flow": entry_cfg,
        "arm_startup_stub_reachable_control_flow": arm_startup_stub_cfg,
        "secondary_boot0_analysis": secondary_report,
        "spl2_dual_state_entry": {
            "eGON_a32_entry": "0x20060",
            "a32_entry_branch_target": "0x200e4",
            "a32_reset_setup": "save minimal CPU context; read SYSCRL+0x24; choose RVBAR low alias; write 0x20060; DSB/ISB; RMR := RMR | 3; ISB; WFI until reset",
            "selector_source": "0x03000024",
            "selector_predicate": "value & 0xff",
            "selector_zero_rvbar_low": "0x09010040",
            "selector_nonzero_rvbar_low": "0x08100040",
            "rvbar_low_value": "0x00020060",
            "rmr_value_model": "0x3 (isolated emulator models initial RMR as zero; captured code ORs 3 into the prior value)",
            "a64_reset_entry": "0x20060",
            "a64_entry_instruction": "TST X0, X0; B 0x20188",
            "a64_el_setup": "CurrentEL dispatch; conditional SCR_EL3/HCR_EL2/CPTR and CPACR setup; CNTFRQ handling; SPSel=1; continue at 0x24ad8",
            "semantic_boundary": "A32-to-A64 reset-mode handoff is present; this path alone does not prove CPU2/CPU3 startup or identify which RVBAR alias controls the executing core",
            "runtime_selector_value": "NOT_CAPTURED",
            "host_emulation_scope": "isolated A32 selector/RMR function only; RMR reset and subsequent A64 execution are not emulated",
        },
        "spl2_vendor_bl31_handoff": {
            "entry_vma": "0x000247a8",
            "selector_register": "0x03000024",
            "selector_predicate": "(value & 0x7) == 0x2",
            "selector_equal_2_rvbar_low": "0x08100040",
            "selector_other_rvbar_low": "0x09010040",
            "bl31_vector": "0x48000000",
            "selected_rvbar_high": "zero",
            "alternative_rvbar_high_argument": "0x08100044",
            "r0": "0x48000000",
            "r1": "0x08100044",
            "r2": "0x3",
            "r3": "selected_rvbar_low + 4",
            "rmr_el3_write": "3",
            "post_request": "ISB; WFI loop",
            "source_crosscheck": "BaseOS-MultiFrontend vendor-handoff.c at cbe253a43f46cf551cc9a6c79a84015bde3686cf",
            "semantic_boundary": "static final SPL2-to-vendor-BL31 warm-reset handoff; no reset was executed",
        },
        "separate_code_paths": {
            "cpu2_cpu3_helper": {
                "address": "0x221e0",
                "observed_fixed_rvbar_high_literal": hex(RVBAR_HIGH_CPUXCFG),
                "note": "separate helper; its fixed CPUXCFG literal must not be conflated with the selector-driven routine above",
            },
            "arm_state_reset_path": {
                "address": "0x20100",
                "selector_source": "0x03000024",
                "predicate": "selector & 0xff != 0",
                "rvbar_low_literals": ["0x09010040", "0x08100040"],
                "rvbar_low_value_written": "0x00020060",
                "note": "separate ARM-state RMR path; host replay directly reads the selector, and its predicate differs from the Thumb routine",
            },
        },
        "limitations": [
            "The full-function replay from 0x22188 models SYSCRL+0x24 and caller R0, observes the selected RVBAR low-word write followed by a zero high-word write, and models RMR value 3. It does not establish the live selector value or prove the caller executes in normal device boot.",
            "The separate CPU2/CPU3 helper's fixed 0x09010044 write remains a distinct unresolved address-alias question.",
            "The outer selector runtime choice between inner Boot0 and SPL2 is not captured; both candidates are analyzed at post-trampoline VMA 0x20000.",
            "No live SYSCRL value, H700 register alias decode, CPU power state, PSCI state, or hardware reset behavior was read or inferred.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boot0", type=Path, required=True)
    parser.add_argument("--boot0-secondary", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.boot0, args.out, args.boot0_secondary), indent=2))
