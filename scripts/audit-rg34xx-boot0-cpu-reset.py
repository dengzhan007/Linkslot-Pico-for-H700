#!/usr/bin/env python3
"""Read-only static audit of RG34XX Boot0 CPU reset and primary BL31 handoff."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM

BOOT0_LOAD_BASE = 0x20000
PRIMARY_BYTES = 131072
PRIMARY_INNER_OFFSET = 0x1000
PRIMARY_INNER_BYTES = 0x10000
PRIMARY_INNER_SHA256 = "b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b"
PRIMARY_SPL2_OFFSET = 0x11000
PRIMARY_SPL2_BYTES = 0xC000
PRIMARY_SPL2_FNV1A32 = 0xA53CCFFB
PRIMARY_SHA256 = "bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f"
RESET_DEFAULT = 0x13FF0101
SID_BASE = 0x03006000
SID_SIZE = 0x1000
H616_CPUCFG_BASE = 0x09010000
H616_RVBAR_HI_BASE = H616_CPUCFG_BASE + 0x0044
SUN50IW9P1_CPUXCFG_BASE = 0x09010000
SUN50IW9P1_CPU_SUBSYS_CTRL_BASE = 0x08100000


def h616_rvbar_hi_register_address(core: int) -> int:
    """Return the H616-reference per-core RVBAR high-word register address."""
    if isinstance(core, bool) or not isinstance(core, int) or not 0 <= core <= 3:
        raise ValueError("core must be an integer from 0 through 3")
    return H616_RVBAR_HI_BASE + core * 8


def sun50iw9p1_rvbar_high_address(selector_value: int) -> int:
    """Return the SUN50IW9P1 family-reference RVBAR0_H address."""
    if isinstance(selector_value, bool) or not isinstance(selector_value, int):
        raise TypeError("selector_value must be an integer")
    base = (
        SUN50IW9P1_CPU_SUBSYS_CTRL_BASE
        if (selector_value & 0x7) == 0x2
        else SUN50IW9P1_CPUXCFG_BASE
    )
    return base + 0x44


def u32(raw: bytes, offset: int) -> int:
    return struct.unpack_from("<I", raw, offset)[0]


def fnv1a32(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def normalize(value: str) -> str:
    return re.sub(r"\s+", "", value.lower())


def disassemble(raw: bytes, start: int, end: int) -> dict[int, object]:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    offset = start - BOOT0_LOAD_BASE
    if offset < 0 or end > BOOT0_LOAD_BASE + len(raw):
        raise RuntimeError("Boot0 disassembly range is outside captured image")
    return {ins.address: ins for ins in md.disasm(raw[offset:end-BOOT0_LOAD_BASE], start)}


def require(insns: dict[int, object], address: int, mnemonic: str, fragment: str = "") -> object:
    ins = insns.get(address)
    if ins is None:
        raise RuntimeError("missing Boot0 instruction at 0x%08x" % address)
    if ins.mnemonic.lower() != mnemonic.lower():
        raise RuntimeError("Boot0 instruction at 0x%08x is %s, expected %s" % (
            address, ins.mnemonic, mnemonic
        ))
    if fragment and normalize(fragment) not in normalize(ins.op_str):
        raise RuntimeError("Boot0 operands at 0x%08x changed: %s" % (address, ins.op_str))
    return ins


def require_reg_imm(ins, register: str, immediate: int) -> None:
    if len(ins.operands) < 2:
        raise RuntimeError("missing immediate operand at 0x%08x" % ins.address)
    if ins.reg_name(ins.operands[0].reg) != register:
        raise RuntimeError("unexpected destination register at 0x%08x: %s" % (
            ins.address, ins.op_str
        ))
    if ins.operands[1].type != ARM_OP_IMM or int(ins.operands[1].imm) != immediate:
        raise RuntimeError("unexpected immediate at 0x%08x: %s" % (
            ins.address, ins.op_str
        ))


def literal_target(ins) -> int:
    if len(ins.operands) < 2 or ins.operands[1].type != ARM_OP_MEM:
        raise RuntimeError("expected PC-relative literal load at 0x%08x" % ins.address)
    mem = ins.operands[1].mem
    if ins.reg_name(mem.base) != "pc":
        raise RuntimeError("expected PC-relative literal load at 0x%08x" % ins.address)
    return ((ins.address + 4) & ~3) + int(mem.disp)


def branch_target(ins) -> int:
    if not ins.operands or ins.operands[0].type != ARM_OP_IMM:
        raise RuntimeError("expected immediate branch target at 0x%08x" % ins.address)
    return int(ins.operands[0].imm)


def cpu_reset_bit_asserted(reset_value: int, core: int) -> bool:
    """Decode the H616-reference C0_RST_CTRL convention: zero asserts reset."""
    if isinstance(reset_value, bool) or not isinstance(reset_value, int):
        raise TypeError("reset_value must be an integer")
    if isinstance(core, bool) or not isinstance(core, int) or not 0 <= core <= 3:
        raise ValueError("core must be an integer from 0 through 3")
    return (reset_value & (1 << core)) == 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports-root", type=Path, required=True)
    parser.add_argument("--baseos-root", type=Path, required=True)
    parser.add_argument("--bl31-report", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    reports = args.reports_root.resolve()
    baseos = args.baseos_root.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    boot0_dir = reports / "rg34xx-inventory-20261126-timer"
    raw = (boot0_dir / "boot0-primary.bin").read_bytes()
    meta = json.loads((boot0_dir / "boot0-primary.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) != PRIMARY_BYTES or meta.get("sha256_full") != PRIMARY_SHA256 or digest != PRIMARY_SHA256:
        raise RuntimeError("primary Boot0 image no longer matches the pinned 128 KiB capture")
    if not meta.get("checksum_valid"):
        raise RuntimeError("primary Boot0 eGON checksum validation is not true")

    inner = raw[PRIMARY_INNER_OFFSET:PRIMARY_INNER_OFFSET + PRIMARY_INNER_BYTES]
    inner_digest = hashlib.sha256(inner).hexdigest()
    if len(inner) != PRIMARY_INNER_BYTES or inner_digest != PRIMARY_INNER_SHA256:
        raise RuntimeError("primary inner Boot0 does not match the pinned 64 KiB component")
    inner_checked = bytearray(inner)
    struct.pack_into("<I", inner_checked, 12, 0x5F0A6C39)
    inner_checksum = sum(struct.unpack(f"<{PRIMARY_INNER_BYTES // 4}I", inner_checked)) & 0xFFFFFFFF
    if inner_checksum != struct.unpack_from("<I", inner, 12)[0]:
        raise RuntimeError("primary inner Boot0 eGON checksum is invalid")

    spl2 = raw[PRIMARY_SPL2_OFFSET:PRIMARY_SPL2_OFFSET + PRIMARY_SPL2_BYTES]
    if len(spl2) != PRIMARY_SPL2_BYTES or fnv1a32(spl2) != PRIMARY_SPL2_FNV1A32:
        raise RuntimeError("primary SPL2 component does not match the pinned 48 KiB FNV identity")
    spl2_words = {
        0x60: 0xEA00001F, 0x64: 0x14000049, 0xE4: 0xE24F000C,
        0x120: 0xE5900024, 0x124: 0xE21000FF, 0x130: 0xE5810000,
        0x134: 0xF57FF04F, 0x138: 0xF57FF06F, 0x13C: 0xEE1C0F50,
        0x140: 0xE3800003, 0x144: 0xEE0C0F50, 0x148: 0xF57FF06F,
        0x14C: 0xE320F003, 0x150: 0xEAFFFFFD, 0x154: 0x09010040,
        0x158: 0x03000000, 0x15C: 0x08100040, 0x160: 0x00020060,
        0x188: 0x1400003C,
    }
    for offset, expected in spl2_words.items():
        if u32(spl2, offset) != expected:
            raise RuntimeError("SPL2 dual-state entry word changed at component offset 0x%x" % offset)
    spl2_bl31_words = {
        0x4798: 0xF2A06000, 0x479C: 0xB9400001, 0x47A8: 0x12000821,
        0x47AC: 0x7100083F, 0x47B0: 0xF2A12020, 0x47B4: 0xD17C4002,
        0x47B8: 0x9A821000, 0x47C4: 0x52A90001, 0x47C8: 0xB8004481,
        0x47D4: 0xB900041F, 0x47D8: 0xD5033F9F, 0x47DC: 0xD5033FDF,
        0x47E4: 0xD2800881, 0x47E8: 0xF2A10201, 0x47EC: 0xD2800062,
        0x47F4: 0xD51EC042, 0x47F8: 0xD5033FDF, 0x47FC: 0xD503207F,
        0x4800: 0x17FFFFFF,
    }
    for offset, expected in spl2_bl31_words.items():
        if u32(spl2, offset) != expected:
            raise RuntimeError("SPL2 BL31 handoff word changed at component offset 0x%x" % offset)

    # The outer selector copies the inner Boot0 to 0x20000 before entry.
    # Component offset 0x21e0 therefore executes at VMA 0x221e0.
    helper = disassemble(inner, 0x221E0, 0x22216)
    caller = disassemble(inner, 0x22224, 0x2223E)

    literal_pairs = (
        (0x221E0, 0x090100C4),
        (0x221F6, 0x09010044),
        (0x22204, 0x09010000),
    )
    literal_map = {}
    for pc, expected in literal_pairs:
        load = require(helper, pc, "ldr", "pc")
        address = literal_target(load)
        actual = u32(inner, address - BOOT0_LOAD_BASE)
        if actual != expected:
            raise RuntimeError("Boot0 literal at 0x%08x is 0x%08x, expected 0x%08x" % (
                address, actual, expected
            ))
        literal_map["0x%08x" % pc] = {
            "literal_address": "0x%08x" % address,
            "literal_value": "0x%08x" % actual,
        }

    # DBG_REG1 bit clear, one-hot mask ORed into 0x09010044, C0_RST_CTRL bit clear.
    for pc, mnemonic, fragment in (
        (0x221EA, "ldr", "r3, [r2]"),
        (0x221EC, "mvns", "r5, r4"),
        (0x221EE, "ands", "r3, r5"),
        (0x221F0, "str", "r3, [r2]"),
        (0x221FA, "ldr", "r2, [r3]"),
        (0x221FC, "orrs", "r4, r2"),
        (0x221FE, "str", "r4, [r3]"),
        (0x22208, "ldr", "r2, [r3]"),
        (0x2220A, "ands", "r5, r2"),
        (0x2220C, "str", "r5, [r3]"),
    ):
        require(helper, pc, mnemonic, fragment)

    gate_load = require(caller, 0x2222A, "ldr", "pc")
    gate_literal_address = literal_target(gate_load)
    gate_value = u32(inner, gate_literal_address - BOOT0_LOAD_BASE)
    if gate_value != 0x03006248:
        raise RuntimeError("Boot0 CPU-reset gate literal changed: 0x%08x" % gate_value)
    if not (SID_BASE <= gate_value < SID_BASE + SID_SIZE):
        raise RuntimeError("Boot0 CPU-reset gate address no longer falls in the documented H616 SID window")

    require(caller, 0x2222C, "ldr", "r3, [r3]")
    shift = require(caller, 0x2222E, "lsls", "r3, r3")
    if int(shift.operands[-1].imm) != 2:
        raise RuntimeError("Boot0 gate shift is no longer two bits")
    branch = require(caller, 0x22230, "bpl")
    if branch_target(branch) != 0x2223E:
        raise RuntimeError("Boot0 CPU-reset gate skip target changed")
    require_reg_imm(require(caller, 0x22232, "movs"), "r0", 2)
    call2 = require(caller, 0x22234, "bl")
    require_reg_imm(require(caller, 0x22238, "movs"), "r0", 3)
    call3 = require(caller, 0x2223A, "bl")
    if branch_target(call2) != 0x221E0 or branch_target(call3) != 0x221E0:
        raise RuntimeError("Boot0 CPU2/CPU3 reset helper targets changed")

    # H616 reference semantics: C0_RST_CTRL[3:0] is CPU[3:0] reset.
    reset_low_nibble = RESET_DEFAULT & 0xF
    if reset_low_nibble != 0x1:
        raise RuntimeError("unexpected H616 C0_RST_CTRL default low nibble")
    h616_reference_reset_state = {
        "cpu%d" % core: (
            "asserted" if cpu_reset_bit_asserted(RESET_DEFAULT, core) else "deasserted"
        )
        for core in range(4)
    }
    if h616_reference_reset_state != {
        "cpu0": "deasserted",
        "cpu1": "asserted",
        "cpu2": "asserted",
        "cpu3": "asserted",
    }:
        raise RuntimeError("unexpected H616 C0_RST_CTRL reset-default interpretation")

    source_path = baseos / "experiments/h700-boot-speed/spl/native-boot.c"
    spl = source_path.read_text(encoding="utf-8")
    expected_spl = (
        "ulong rvbar = (readl((void *)0x03000024) & 7) == 2 ? 0x08100040 : 0x09010040;",
        "writel(0x48000000, (void *)rvbar);",
        "writel(0, (void *)(rvbar + 4));",
    )
    for fragment in expected_spl:
        if fragment not in spl:
            raise RuntimeError("native SPL primary RVBAR handoff changed: " + fragment)
    if re.search(r"rvbar\s*\+\s*(?:8|0xc|0x10|0x14|0x18|0x1c)\b", spl, re.IGNORECASE):
        raise RuntimeError("native SPL unexpectedly writes per-core RVBAR offsets")
    if re.search(r"0x09010000|0x0901004c|0x09010054|0x0901005c|0x090100c4", spl, re.IGNORECASE):
        raise RuntimeError("native SPL source now directly writes secondary CPU reset/debug/RVBAR registers")

    vendor_handoff_path = baseos / "experiments/h700-boot-speed/spl/vendor-handoff.c"
    vendor_handoff = vendor_handoff_path.read_text(encoding="utf-8")
    expected_vendor_handoff = (
        "if (level != 12 || result[46] != 16) return -1;",
        "ulong rvbar = (readl((void *)0x03000024) & 7) == 2 ? 0x08100040 : 0x09010040;",
        "writel(0x48000000, (void *)rvbar);",
        "writel(0, (void *)(rvbar + 4));",
        "msr rmr_el3, x2; isb; 1: wfi; b 1b",
    )
    for fragment in expected_vendor_handoff:
        if fragment not in vendor_handoff:
            raise RuntimeError("pinned vendor BL31 handoff source changed: " + fragment)

    bl31 = json.loads(args.bl31_report.read_text(encoding="utf-8"))
    mmio_refs = bl31.get("cpu_startup_mmio_references", [])
    reset_refs = bl31.get("cpu_reset_mmio_accesses", [])
    if reset_refs:
        raise RuntimeError("BL31 now contains tracked direct CPU reset/secondary RVBAR MMIO references")
    c0_mode_refs = [
        item for item in mmio_refs
        if item.get("kind") == "memory-effective-address" and item.get("address") == "0x09010010"
    ]
    if not c0_mode_refs:
        raise RuntimeError("expected BL31 CPUCFG C0_CTRL_REG0 AArch64-mode setup was not recovered")

    report = {
        "schema": "rg34xx-boot0-cpu-reset-static-audit-v5",
        "primary_boot0": {
            "bytes": len(inner),
            "capture_bytes": len(raw),
            "sha256": inner_digest,
            "capture_sha256": digest,
            "component_file_offset": "0x00001000",
            "load_base": "0x00020000",
            "eGON_checksum_valid": True,
            "eGON_entry": "0x00021300",
            "routine_address": "0x000221e0",
            "routine_component_file_offset": "0x000021e0",
            "routine_capture_file_offset": "0x000031e0",
            "caller_address": "0x00022224",
        },
        "boot0_cpu_reset_helper": {
            "debug_register": "0x090100c4 (DBG_REG1)",
            "debug_power_request_action": "clear C_DBGPWRUPREQ[core]",
            "rvbar_high_register": "0x09010044 (manual names RVBARADDR0_H / CPU0 high word)",
            "rvbar_high_action": "OR the one-hot core mask into 0x09010044; H616 map identifies this as CPU0 RVBARADDR0_H, not the selected CPU2/CPU3 high-word register",
            "h616_rvbar_high_registers": { "cpu%d" % core: "0x%08x" % h616_rvbar_hi_register_address(core) for core in range(4) },
            "sun50iw9p1_family_reference": {
                "source": "MYIR-ALLWINNER/brandy-2.0 cpu_ncat.h at 5a77bc013b189f055a567656d28980c72334a32f",
                "symbol": "RVBARADDR0_H",
                "selector_register": "0x03000024 (SYSCRL + 0x24)",
                "selector_condition": "(value & 0x7) == 0x2",
                "selected_address": "0x08100044",
                "otherwise_address": "0x09010044",
                "scope": "SUN50IW9P1 family source reference; not exact RG34XX Boot0 source/build or H700 silicon readback",
            },
            "captured_boot0_addressing": {
                "literal_address": "0x09010044",
                "uses_dynamic_SYSCRL_selector_in_helper": False,
                "interpretation": "captured helper uses fixed CPUXCFG-window literal; whether this is correct for RG34XX selector/alias state is unknown",
            },
            "h700_rvbar_register_alias_semantics": "NOT_VERIFIED",
            "reset_register": "0x09010000 (C0_RST_CTRL)",
            "reset_action": "write C0_RST_CTRL & ~(1 << core), asserting reset for selected CPU[3:0] bit",
            "invoked_for": [2, 3],
            "condition_register": "0x03006248",
            "condition_register_block": "SID peripheral window (H616 family reference)",
            "condition_register_block_base": "0x03006000",
            "condition_register_offset": "0x248",
            "condition_register_block_size": "0x1000",
            "condition_register_field_definition": "not present in the H616 public register tables; do not assign a fuse/strap meaning",
            "condition": "bit 29 set; LSLS #2 moves original bit29 to N, BPL skips when clear",
        },
        "h616_register_reference": {
            "source": "H616 User Manual v1.0, section 3.2.5.1, page 36",
            "register": "0x09010000 C0_RST_CTRL",
            "reset_default": "0x13ff0101",
            "cpu_reset_bits_3_to_0": "0x1",
            "cpu0": "deasserted by reset default",
            "cpu1_cpu2_cpu3": "asserted by reset default",
            "bit_semantics": "0 assert reset; 1 deassert reset",
            "reference_url": "https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf",
            "caveat": "H700 CPUCFG equivalence and live register state require on-device readback; H616 manual is a family reference",
        },
        "outer_selector_boot_branch": {
            "normal_clean_cold": "SPL2 at capture +0x11000, loaded at 0x20000",
            "resume_or_nonzero_attempt_pair": "inner stock Boot0 at capture +0x1000, loaded at 0x20000",
            "runtime_register_values": "NOT_CAPTURED",
            "source_policy": "retention 0x070001f8 bit16; attempt pair 0x07000138/0x0700013c",
        },
        "spl2_entry_path": {
            "component_capture_offset": "0x00011000",
            "component_bytes": len(spl2),
            "fnv1a32": "0x%08x" % fnv1a32(spl2),
            "load_vma": "0x00020000",
            "eGON_a32_entry": "0x00020060",
            "a32_branch_target": "0x000200e4",
            "a32_reset_setup": "save context; read SYSCRL+0x24; choose RVBAR low alias; write 0x20060; DSB/ISB; RMR := RMR | 3; ISB; WFI loop if reset does not occur",
            "selector": {
                "register": "0x03000024",
                "predicate": "value & 0xff",
                "zero_rvbar_low": "0x09010040",
                "nonzero_rvbar_low": "0x08100040"
            },
            "a64_reset_entry": "0x00020060",
            "a64_entry": "TST X0, X0; B 0x20188",
            "a64_el_setup_entry": "0x00020188",
            "a64_main_continuation": "0x00024ad8",
            "runtime_selector_value": "NOT_CAPTURED",
            "semantic_boundary": "A32-to-A64 warm-reset handoff is present; this entry path does not itself show CPU2/CPU3 reset release or per-core startup",
            "host_emulation": "A32 selector/RMR function is replayed separately by audit-rg34xx-boot0-handoff.py; reset and A64 continuation are not executed"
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
        "native_spl": {
            "source_commit": "cbe253a43f46cf551cc9a6c79a84015bde3686cf",
            "writes_primary_rvbar_pair_only": True,
            "does_not_directly_write_c0_rst_ctrl": True,
            "does_not_directly_write_secondary_rvbar_offsets": True,
        },
        "vendor_bl31": {
            "cpu_cfg_accesses": mmio_refs,
            "direct_cpu_reset_or_secondary_rvbar_accesses": reset_refs,
            "observed_cpu0_mode_register_address": "0x09010010 (C0_CTRL_REG0)",
            "interpretation": "Only primary CPU0 mode setup is statically tracked; no direct C0_RST_CTRL / DBG_REG1 / CPU1-CPU3 RVBAR access was recovered",
        },
        "secondary_core_assessment": {
            "status": "PROBABLE_NOT_DEVICE_VERIFIED",
            "cpu1": {
                "boot0_reset_helper_invoked": False,
                "h616_reference_reset_default": h616_reference_reset_state["cpu1"],
            },
            "cpu2": {
                "boot0_reset_helper_invoked_conditionally": True,
                "condition": "bit29 of 0x03006248",
                "helper_reset_action": "clear reset bit; cannot deassert reset under H616 reference semantics",
                "h616_reference_reset_default": h616_reference_reset_state["cpu2"],
            },
            "cpu3": {
                "boot0_reset_helper_invoked_conditionally": True,
                "condition": "bit29 of 0x03006248",
                "helper_reset_action": "clear reset bit; cannot deassert reset under H616 reference semantics",
                "h616_reference_reset_default": h616_reference_reset_state["cpu3"],
            },
            "h616_reference_reset_state": h616_reference_reset_state,
            "native_spl_secondary_rvbar_or_reset_writes_found": False,
            "direct_bl31_secondary_reset_or_rvbar_writes_found": False,
            "gate_bit29_live_value": "NOT_CAPTURED",
            "c0_rst_ctrl_live_value": "NOT_CAPTURED",
            "h700_register_equivalence": "NOT_VERIFIED",
            "assessment_boundary": "Normal clean-cold path selects SPL2 and performs an A32-to-A64 warm-reset handoff; resume/recovery selects inner stock Boot0 with conditional CPU2/CPU3 helper. No secondary-core release was recovered in the reviewed SPL2 entry shim, native SPL source, or matched BL31 direct-MMIO scan, but indirect/secure paths and live H700 register state are not proven.",
        },
        "limitations": [
            "The file named boot0-secondary.bin is a second Boot0 image copy/slot, not CPU1 firmware. This report audits the primary inner Boot0 at capture offset 0x1000, not the outer selector entry at 0x20400.",
            "The reset default is a hardware reset value, not live readback at BL31->BL33 handoff.",
            "The 0x03006248 feature-bit runtime value is not captured; CPU2/CPU3 helper runs only when bit29 is set.",
            "0x03006248 falls inside the H616 SID address window at offset 0x248, but the public H616 register list does not define this word or bit29. Its exact H700 meaning is unknown; only a masked single-bit read should be considered, never a full SID dump.",

            "The write to 0x09010044 is anomalous under the H616 map: it is CPU0 RVBARADDR0_H; CPU2/CPU3 high words are 0x09010054/0x0901005c. H700 alias/equivalence is unverified, so do not infer a confirmed silicon bug or live vector corruption.",
            "The scan follows direct statically decoded instructions and direct MMIO references; indirect/secure/ROM behavior is not fully modeled.",
            "No hardware MMIO, CPU state, reset bits, or RVBAR values were read. No firmware, Boot0, TOC1, SD or payload was written or executed.",
        ],
    }
    (out / "boot0-cpu-reset-report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    markdown = [
        "# RG34XX Boot0 / BL31 CPU startup static audit",
        "",
        "- Primary inner Boot0: %d bytes, SHA-256 %s; captured at +0x1000 inside the 128 KiB outer container." % (len(inner), inner_digest),
        "- Normal clean-cold outer-selector path selects the 48 KiB SPL2 candidate at capture +0x11000; resume/attempt-recovery selects the inner stock Boot0.",
        "- SPL2 has a dual-state entry at 0x20060: A32 eGON entry branches to 0x200e4, writes one selected RVBAR low alias, requests RMR|3, then WFI; the A64 interpretation of 0x20060 branches to 0x20188 and continues to 0x24ad8.",
        "- The A64 SPL2 main path later hands off to vendor BL31 at 0x48000000: (SYSCRL+0x24 & 7)==2 selects 0x08100040, otherwise 0x09010040; it writes vector low/high, sets RMR_EL3=3, then WFI. This matches the pinned vendor-handoff.c source.",
        "- The SPL2 A32→A64 entry is a core warm-reset transition, not evidence of CPU2/CPU3 startup. The live SYSCRL selector and alias semantics are unknown.",
        "- CPU reset helper: 0x221e0 (inner-image offset 0x21e0; primary-capture offset 0x31e0); caller 0x22224.",
        "- Helper clears DBG_REG1.C_DBGPWRUPREQ[core], ORs one-hot bit into 0x09010044, then writes C0_RST_CTRL & ~(1 << core). Under the H616 map, 0x09010044 is CPU0 RVBARADDR0_H; CPU2/CPU3 high words are 0x09010054/0x0901005c. H700 alias semantics are unverified.",
        "- Caller reads 0x03006248; bit 29 selects helper calls for core 2 and core 3. Core 1 is not passed to this helper.",
        "- Gate address 0x03006248 is in the H616 SID window [0x03006000,0x03007000), offset 0x248; the public register tables do not define this word/bit29.",

        "- H616 C0_RST_CTRL reset default 0x13ff0101: CPU0 reset bit=1 (deasserted); CPU1-3 bits=0 (asserted). This is a family reference, not H700 live readback.",
        "- The helper reset write keeps selected CPU2/CPU3 reset bits asserted; it never sets/deasserts C0_RST_CTRL bits. Its call is gated by bit29 at 0x03006248; that value is unknown.",
        "- CPU1 is not passed to the helper. Under H616 reference semantics its reset-default bit remains asserted unless an unreviewed stage releases it.",
        "- Native SPL programs the primary RVBAR pair only; BL31 statically references CPU0 mode register 0x09010010, with no direct reset/secondary RVBAR access recovered.",
        "",
        "## Required interpretation",
        "",
        "- The outer selector has two distinct paths: clean cold boot selects SPL2 for an A32→A64 warm-reset handoff; resume or a nonzero attempt pair selects inner stock Boot0, where the CPU2/CPU3 helper is conditionally reachable.",
        "- Static evidence makes CPU1-CPU3 hold-off PROBABLE, not device-verified: the reviewed SPL2 entry shim and native SPL source do not directly release secondary cores, the inner stock Boot0 helper only runs under the unknown bit29 gate and its reset writes assert bits under the H616 reference convention, and matched BL31 has no recovered direct secondary reset/RVBAR writes. H700 alias semantics and indirect/secure paths remain unresolved.",
        "- Treat CPU1-CPU3 hold-off as PROBABLE, not device-verified. Before executing a diagnostic BL33, collect read-only C0_RST_CTRL (0x09010000), C0_CPU_STATUS (0x09010080), RVBARADDR0-3 and DBG_REG0/1 via an existing trusted environment.",
        "- Do not enable SMP. Keep the single-core LK gate open until live readback or a reviewed explicit Boot0/SPL hold-off patch proves the other cores remain in reset for the full LK lifetime.",
        "- The Boot0 helper writes 0x09010044 for core2/core3 calls. Under the H616 map this is CPU0 RVBARADDR0_H, not CPU2/CPU3 RVBARADDR2_H/3_H; do not interpret it as secondary-vector setup. H700 alias semantics remain unverified.",
        "- H616 User Manual v1.0 section 3.2.5.1 page 36 and section 3.2.5.17 page 41: https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf",
        "- No hardware MMIO or write operation was performed.",
        "",
    ]
    (out / "BOOT0-CPU-STARTUP.md").write_text("\n".join(markdown), encoding="utf-8")
    print("\n".join(markdown))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
