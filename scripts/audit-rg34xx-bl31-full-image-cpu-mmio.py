#!/usr/bin/env python3
"""Heuristic whole-payload scan for CPU/SoC MMIO and BL33 memory candidates in matched BL31.

The scanner uses overlapping AArch64 decode windows at every aligned word.
Data and literal-pool bytes may decode as instructions, so results are leads,
not a call graph or proof that a path executes.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import struct
from pathlib import Path
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from capstone.arm64_const import ARM64_OP_IMM, ARM64_OP_MEM, ARM64_OP_REG

BASE = 0x48000000
EXPECTED_SIZE = 107216
EXPECTED_SHA = "676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31"
WINDOW = 40
BL33_ACTIVE_LOADER_START = 0x4A000000
BL33_ACTIVE_LOADER_END = 0x4A008000
BL33_NOMINAL_SLOT_END = 0x4A100000
# Separate the active 32 KiB loader input extent from the remaining nominal 1 MiB slot.
RANGES = (
    (BL33_ACTIVE_LOADER_START, BL33_ACTIVE_LOADER_END, "BL33_ACTIVE_32K_LOADER_EXTENT"),
    (BL33_ACTIVE_LOADER_END, BL33_NOMINAL_SLOT_END, "BL33_NOMINAL_SLOT_REMAINDER"),
    (0x03001000, 0x03002000, "CPUX_CCU"),
    (0x03002000, 0x03003000, "DMA"),
    (0x0300B000, 0x0300B400, "PIO"),
    (0x03000000, 0x03010000, "SID_SYS"),
    (0x030F0000, 0x03100000, "IOMMU"),
    (0x07000000, 0x07010000, "AON_CPUCFG_PRCM"),
    (0x08100000, 0x08110000, "CPU_SUBSYSTEM"),
    (0x09010000, 0x09010200, "C0_CPUX_CFG"),
)

DMA_BASE = 0x03002000
DMA_SECURITY_OFFSET = 0x20
# H700-family CONFIG_ARCH_SUN50IW9 driver reference: 16 channels, 0x40-byte stride.
# The exact RG34XX kernel config/build is not yet matched, so these are source labels,
# not proof that all 16 channels exist or are active on this running unit.
DMA_FAMILY_CHANNEL_COUNT = 16
DMA_CHANNEL_STRIDE = 0x40
DMA_CHANNEL_BASE_OFFSET = 0x100
DMA_CHANNEL_REGISTERS = {
    0x00: ("ENABLE", "channel enable/control"),
    0x04: ("PAUSE", "channel pause control"),
    0x08: ("LLI_ADDR", "linked-list descriptor address"),
    0x0C: ("CFG", "channel configuration (source marked read-only)"),
    0x10: ("CUR_SRC", "current source address (source marked read-only)"),
    0x14: ("CUR_DST", "current destination address (source marked read-only)"),
    0x18: ("BYTE_COUNT", "remaining byte count (source marked read-only)"),
    0x1C: ("PARAM", "channel parameter (source marked read-only)"),
}
IOMMU_BASE = 0x030F0000
IOMMU_CONTROL_REGISTERS = {
    0x0010: ("RESET", "IOMMU reset control"),
    0x0020: ("ENABLE", "IOMMU enable"),
    0x0030: ("BYPASS", "per-master IOMMU bypass mask"),
    0x0050: ("TTB", "translation-table base"),
    0x0060: ("TLB_ENABLE", "TLB enable"),
    0x0080: ("TLB_FLUSH_ENABLE", "TLB flush request"),
    0x0084: ("TLB_INVALIDATE_MODE", "TLB invalidate mode"),
    0x0088: ("TLB_INVALIDATE_START", "TLB invalidate start address"),
    0x008C: ("TLB_INVALIDATE_END", "TLB invalidate end address"),
    0x0090: ("TLB_INVALIDATE_ADDR", "TLB invalidate address"),
    0x0094: ("TLB_INVALIDATE_MASK", "TLB invalidate address mask"),
    0x0098: ("TLB_INVALIDATE_ENABLE", "TLB invalidate enable"),
    0x0100: ("INT_ENABLE", "IOMMU interrupt enable mask"),
    0x0104: ("INT_CLEAR", "IOMMU interrupt clear"),
    0x0108: ("INT_STATUS", "IOMMU interrupt status"),
}
PIO_BASE = 0x0300B000
# Source-family labels from the sun50iw9p1 pinctrl bank layout.
# PH is bank 7 (7 * 0x24 = 0xfc); PI is bank 8 (8 * 0x24 = 0x120).
PIO_REGISTERS = {
    0x100: ("PH_CFG1", "PH8-PH15 mux fields"),
    0x110: ("PH_DRV0", "PH0-PH7 drive fields"),
    0x118: ("PH_PUL0", "PH0-PH7 pull fields"),
    0x124: ("PI_CFG1", "PI8-PI15 mux fields"),
    0x130: ("PI_DAT0", "PI0-PI15 data bits"),
    0x134: ("PI_DRV0", "PI0-PI7 drive fields"),
    0x13C: ("PI_PUL0", "PI0-PI7 pull fields"),
}

def label(address: int) -> str | None:
    for low, high, name in RANGES:
        if low <= address < high:
            return name
    return None

def dma_register(address: int) -> tuple[str, str] | None:
    """Label DMA_SEC and CONFIG_ARCH_SUN50IW9-family channel register candidates."""
    if address == DMA_BASE + DMA_SECURITY_OFFSET:
        return ("DMA_SEC", "per-channel security attribution")
    first = DMA_BASE + DMA_CHANNEL_BASE_OFFSET
    last = first + DMA_FAMILY_CHANNEL_COUNT * DMA_CHANNEL_STRIDE
    if first <= address < last:
        relative = address - first
        channel = relative // DMA_CHANNEL_STRIDE
        register_offset = relative % DMA_CHANNEL_STRIDE
        register = DMA_CHANNEL_REGISTERS.get(register_offset)
        if register:
            name, semantics = register
            return (f"DMA_CH{channel}_{name}", semantics)
    return None


def iommu_register(address: int) -> tuple[str, str] | None:
    """Label control registers from the sun50iw9-family IOMMU driver header."""
    if not (IOMMU_BASE <= address < IOMMU_BASE + 0x1000):
        return None
    register = IOMMU_CONTROL_REGISTERS.get(address - IOMMU_BASE)
    if register:
        name, semantics = register
        return (f"IOMMU_{name}", semantics)
    return None


def pio_register(address: int) -> tuple[str, str] | None:
    """Return family-reference register and pin-field names for known PIO offsets."""
    if not (PIO_BASE <= address < PIO_BASE + 0x400):
        return None
    return PIO_REGISTERS.get(address - PIO_BASE)

def canon(name: str) -> str:
    if name.startswith("w") and name[1:].isdigit():
        return "x" + name[1:]
    return name

def shift(operand) -> int:
    try:
        return int(operand.shift.value)
    except (AttributeError, TypeError, ValueError):
        return 0

def raw_word_value_hits(raw: bytes) -> list[dict]:
    """Find aligned words in labelled ranges; a hit may be an instruction encoding."""
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    result = []
    for off in range(0, len(raw) - 3, 4):
        value = struct.unpack_from("<I", raw, off)[0]
        name = label(value)
        if name:
            item = {
                "file_offset": "0x%08x" % off,
                "image_address": "0x%08x" % (BASE + off),
                "value": "0x%08x" % value,
                "window": name,
            }
            decoded = next(md.disasm(raw[off:off + 4], BASE + off, count=1), None)
            if decoded is not None and decoded.size == 4:
                item["single_word_decode"] = {"mnemonic": decoded.mnemonic, "operands": decoded.op_str}
            result.append(item)
    return result

def instruction_hits(raw: bytes) -> list[dict]:
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.detail = True
    hits: dict[tuple[int, int, str], dict] = {}
    for off in range(0, len(raw) - 3, 4):
        start = BASE + off
        regs: dict[str, int] = {}
        listing: list[str] = []
        for ins in md.disasm(raw[off:min(len(raw), off + WINDOW * 4)], start, count=WINDOW):
            ops = ins.operands if ins.id else []
            listing.append("%08x: %s %s" % (ins.address, ins.mnemonic, ins.op_str))
            if ins.mnemonic in ("movz", "movk", "movn") and len(ops) >= 2:
                if ops[0].type == ARM64_OP_REG and ops[1].type == ARM64_OP_IMM:
                    original = ins.reg_name(ops[0].reg)
                    dest = canon(original)
                    imm = int(ops[1].imm)
                    sh = shift(ops[1])
                    mask = (1 << (32 if original.startswith("w") else 64)) - 1
                    cmask = 0xffff << sh
                    if ins.mnemonic == "movz":
                        value = (imm << sh) & mask
                    elif ins.mnemonic == "movn":
                        value = (~(imm << sh)) & mask
                    else:
                        value = (regs.get(dest, 0) & ~cmask) | ((imm << sh) & cmask)
                    regs[dest] = value & mask
            elif ins.mnemonic in ("adr", "adrp"):
                if len(ops) >= 2 and ops[0].type == ARM64_OP_REG and ops[1].type == ARM64_OP_IMM:
                    value = int(ops[1].imm)
                    if ins.mnemonic == "adrp":
                        value &= ~0xfff
                    regs[canon(ins.reg_name(ops[0].reg))] = value
            elif ins.mnemonic == "mov" and len(ops) >= 2 and ops[0].type == ARM64_OP_REG:
                dest = canon(ins.reg_name(ops[0].reg))
                if ops[1].type == ARM64_OP_REG:
                    source = canon(ins.reg_name(ops[1].reg))
                    if source in regs:
                        regs[dest] = regs[source]
                elif ops[1].type == ARM64_OP_IMM:
                    width = 0xffffffff if ins.reg_name(ops[0].reg).startswith("w") else 0xffffffffffffffff
                    regs[dest] = int(ops[1].imm) & width
            elif ins.mnemonic in ("add", "sub") and len(ops) >= 3:
                if ops[0].type == ARM64_OP_REG and ops[1].type == ARM64_OP_REG and ops[2].type == ARM64_OP_IMM:
                    dest_name = ins.reg_name(ops[0].reg)
                    dest = canon(dest_name)
                    source = canon(ins.reg_name(ops[1].reg))
                    if source in regs:
                        amount = int(ops[2].imm) << shift(ops[2])
                        value = regs[source] + amount if ins.mnemonic == "add" else regs[source] - amount
                        width = 0xffffffff if dest_name.startswith("w") else 0xffffffffffffffff
                        regs[dest] = value & width
            if ins.mnemonic.startswith(("ldr", "str", "ldp", "stp", "ldur", "stur")):
                for op in ops:
                    if op.type != ARM64_OP_MEM or not op.mem.base:
                        continue
                    base = canon(ins.reg_name(op.mem.base))
                    if base not in regs:
                        continue
                    address = regs[base] + int(op.mem.disp)
                    name = label(address)
                    if name:
                        key = (ins.address, address, ins.mnemonic)
                        row = {
                            "pc": "0x%08x" % ins.address,
                            "address": "0x%08x" % address,
                            "mnemonic": ins.mnemonic,
                            "operands": ins.op_str,
                            "window": name,
                            "decode_window_start": "0x%08x" % start,
                            "context": listing[-WINDOW:],
                        }
                        dma_info = dma_register(address)
                        if dma_info:
                            row["dma_register"] = dma_info[0]
                            row["dma_register_semantics"] = dma_info[1]
                        iommu_info = iommu_register(address)
                        if iommu_info:
                            row["iommu_register"] = iommu_info[0]
                            row["iommu_register_semantics"] = iommu_info[1]
                        pio_info = pio_register(address)
                        if pio_info:
                            row["pio_register"] = pio_info[0]
                            row["pio_pin_field"] = pio_info[1]
                        hits[key] = row
            if ins.mnemonic in ("b", "br", "ret", "eret", "drps") or ins.mnemonic.startswith("b."):
                break
            if ins.mnemonic in ("bl", "blr"):
                regs.clear()
    return sorted(hits.values(), key=lambda row: (int(row["pc"], 16), int(row["address"], 16)))

def region_disassembly(raw: bytes, start: int, end: int) -> tuple[str, list[dict]]:
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.detail = True
    first = max(start, BASE)
    last = min(end, BASE + len(raw))
    listing = []
    branches = []
    for ins in md.disasm(raw[first - BASE:last - BASE], first):
        byte_text = " ".join("%02x" % byte for byte in ins.bytes)
        listing.append("%08x: %-11s %s %s" % (ins.address, byte_text, ins.mnemonic, ins.op_str))
        if ins.mnemonic in ("b", "bl", "b.eq", "b.ne", "cbz", "cbnz", "tbz", "tbnz"):
            if ins.operands and ins.operands[-1].type == ARM64_OP_IMM:
                branches.append({
                    "pc": "0x%08x" % ins.address,
                    "mnemonic": ins.mnemonic,
                    "target": "0x%08x" % int(ins.operands[-1].imm),
                })
    return "\n".join(listing) + "\n", branches


def reachable_instruction_addresses(disassembly: str) -> set[int]:
    """Parse instruction PCs emitted by the primary-entry reachable CFG walk."""
    return {
        int(match.group(1), 16)
        for match in re.finditer(r"(?m)^([0-9a-fA-F]{8}):", disassembly)
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reports-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    monitor = args.reports_root.resolve() / "rg34xx-inventory-20261126-timer/toc1-extracted/items/monitor.bin"
    raw = monitor.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) != EXPECTED_SIZE or digest != EXPECTED_SHA:
        raise RuntimeError("monitor payload identity mismatch; refusing whole-image scan")
    raw_words = raw_word_value_hits(raw)
    accesses = instruction_hits(raw)
    out = args.out.resolve()
    reachable_path = out / "bl31-reachable-disassembly.txt"
    reachable_pcs = (
        reachable_instruction_addresses(reachable_path.read_text(encoding="utf-8"))
        if reachable_path.is_file() else set()
    )
    for hit in accesses:
        hit["primary_entry_reachable"] = int(hit["pc"], 16) in reachable_pcs
    for hit in raw_words:
        hit["address_in_primary_entry_reachable_disassembly"] = int(hit["image_address"], 16) in reachable_pcs
    # The full-image candidate pass identified a dense cluster of CPUCFG
    # accesses here. Save a contiguous linear listing so reviewers can inspect
    # function shape and direct calls; it remains a candidate region, not CFG proof.
    cpu_region_listing, cpu_region_branches = region_disassembly(
        raw, 0x48002D00, 0x48003180
    )
    counts = {name: sum(1 for hit in accesses if hit["window"] == name) for _, _, name in RANGES}
    bl33_active_extent_hits = [
        hit for hit in accesses if hit["window"] == "BL33_ACTIVE_32K_LOADER_EXTENT"
    ]
    bl33_slot_remainder_hits = [
        hit for hit in accesses if hit["window"] == "BL33_NOMINAL_SLOT_REMAINDER"
    ]
    bl33_active_extent_words = [
        hit for hit in raw_words if hit["window"] == "BL33_ACTIVE_32K_LOADER_EXTENT"
    ]
    bl33_slot_remainder_words = [
        hit for hit in raw_words if hit["window"] == "BL33_NOMINAL_SLOT_REMAINDER"
    ]
    dma_security_hits = [
        hit for hit in accesses
        if hit["address"] == "0x%08x" % (DMA_BASE + DMA_SECURITY_OFFSET)
    ]
    reachable_dma_security_hits = [hit for hit in dma_security_hits if hit["primary_entry_reachable"]]
    dma_channel_hits = [
        hit for hit in accesses
        if DMA_BASE + DMA_CHANNEL_BASE_OFFSET
        <= int(hit["address"], 16)
        < DMA_BASE + DMA_CHANNEL_BASE_OFFSET + DMA_FAMILY_CHANNEL_COUNT * DMA_CHANNEL_STRIDE
    ]
    iommu_hits = [
        hit for hit in accesses
        if IOMMU_BASE <= int(hit["address"], 16) < IOMMU_BASE + 0x1000
    ]
    iommu_control_hits = [hit for hit in iommu_hits if "iommu_register" in hit]
    reachable_iommu_control_hits = [
        hit for hit in iommu_control_hits if hit["primary_entry_reachable"]
    ]
    report = {
        "schema": "rg34xx-bl31-whole-image-cpu-mmio-candidates-v3",
        "monitor": {"size": len(raw), "sha256": digest, "base": "0x48000000"},
        "method": "all aligned overlapping AArch64 decode windows, max %d instructions" % WINDOW,
        "raw_word_value_candidates": raw_words,
        "decoded_memory_access_candidates": accesses,
        "candidate_counts_by_window": counts,
        "reachable_disassembly_present": reachable_path.is_file(),
        "bl33_active_loader_extent_reference_candidates": bl33_active_extent_hits,
        "bl33_nominal_slot_remainder_reference_candidates": bl33_slot_remainder_hits,
        "bl33_active_loader_extent_raw_word_candidates": bl33_active_extent_words,
        "bl33_nominal_slot_remainder_raw_word_candidates": bl33_slot_remainder_words,
        "dma_security_register_candidates": dma_security_hits,
        "primary_entry_reachable_dma_security_candidates": reachable_dma_security_hits,
        "dma_channel_register_candidate_count": len(dma_channel_hits),
        "dma_channel_model": {
            "source_family": "CONFIG_ARCH_SUN50IW9 vendor driver",
            "channels": DMA_FAMILY_CHANNEL_COUNT,
            "stride_bytes": DMA_CHANNEL_STRIDE,
            "register_offsets": {hex(k): v[0] for k, v in DMA_CHANNEL_REGISTERS.items()},
            "exact_rg34xx_kernel_build_matched": False,
        },
        "iommu_register_candidate_count": len(iommu_hits),
        "iommu_control_register_candidate_count": len(iommu_control_hits),
        "primary_entry_reachable_iommu_control_candidates": reachable_iommu_control_hits,
        "iommu_register_source_family": "sun50iw9p1 vendor IOMMU driver header",
        "limitations": [
            "Overlapping disassembly may decode data/literal bytes as instructions.",
            "Window-local register tracking is not a call graph and can produce false positives.",
            "No candidate does not prove the peripheral is never accessed through indirect or secure paths.",
            "DMA_SEC configures channel security attribution; a write to it is not evidence of a DMA transfer or DRAM destination.",
            "The 16-channel, 0x40-byte DMA layout is sourced from a CONFIG_ARCH_SUN50IW9 family driver; the exact RG34XX kernel build is not matched.",
            "The IOMMU map is from a sun50iw9p1 family driver; its presence does not establish enablement or a mapping for this BL33 slot.",
            "IOMMU/DMA candidates from overlapping decode are not proof of an executed path or of a transfer.",
            "BL33 memory-operation candidates use the same overlapping decode and window-local constant tracker; they are not a complete CFG or proof that an unreported path never accesses the extent.",
            "Raw 32-bit word-value candidates may be instruction encodings; only the separate memory-operation candidate list represents decoded load/store references.",
            "The active 32 KiB loader extent is distinct from the remaining nominal 1 MiB BL33 slot; neither is declared free by this scan.",
            "Use candidates only to guide a second control-flow/source review.",
            "No device MMIO, writes, flash or payload execution were performed.",
        ],
    }
    out.mkdir(parents=True, exist_ok=True)
    report["cpu_control_region_direct_branches"] = cpu_region_branches
    (out / "full-image-cpu-mmio-candidates.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (out / "cpu-control-region-0x48002d00-0x48003180.txt").write_text(
        cpu_region_listing, encoding="utf-8"
    )
    lines = [
        "# BL31 whole-image CPU/MMIO and BL33 memory candidate scan", "",
        "- Monitor: %d bytes, SHA-256 %s." % (len(raw), digest),
        "- Method: all aligned overlapping AArch64 decode windows, max %d instructions per window." % WINDOW,
        "- Raw aligned 32-bit words whose values fall in marked ranges: %d (not necessarily pointers or literal-pool entries)." % len(raw_words),
        "- Decoded memory-operation candidates: %d." % len(accesses), "",
        "## Candidate counts by window", "",
    ]
    for name, count in counts.items():
        lines.append("- %s: %d" % (name, count))
    lines += [
        "", "## BL33 loader-extent reference candidates", "",
        "- Active 32 KiB loader extent `[0x4a000000,0x4a008000)`: %d decoded memory-operation candidates and %d raw-word-value candidates."
        % (len(bl33_active_extent_hits), len(bl33_active_extent_words)),
        "- Remaining nominal 1 MiB slot `[0x4a008000,0x4a100000)`: %d decoded memory-operation candidates and %d raw-word-value candidates."
        % (len(bl33_slot_remainder_hits), len(bl33_slot_remainder_words)),
        "- Static overlapping-decode candidates do not establish execution or prove absence of indirect accesses.",
    ]
    for hit in bl33_slot_remainder_words[:40]:
        decode = hit.get("single_word_decode", {})
        lines.append("- Slot-remainder raw word `%s` at `%s` (`%s %s`; primary-entry disassembly=%s); not by itself a memory reference." % (
            hit["value"], hit["image_address"], decode.get("mnemonic", "undecoded"), decode.get("operands", ""),
            hit["address_in_primary_entry_reachable_disassembly"]
        ))
    for hit in bl33_active_extent_hits[:40]:
        lines.append("- Active extent candidate `%s`: `%s %s` -> `%s` (decode window `%s`)." % (
            hit["pc"], hit["mnemonic"], hit["operands"], hit["address"], hit["decode_window_start"]
        ))
    if len(bl33_active_extent_hits) > 40:
        lines.append("- Additional active-extent candidates omitted from this text summary: %d." % (
            len(bl33_active_extent_hits) - 40
        ))

    lines += ["", "## DMA security-attribute candidates", ""]
    if dma_security_hits:
        for hit in dma_security_hits:
            reachability = "primary-entry reachable" if hit["primary_entry_reachable"] else "not proven primary-entry reachable"
            lines.append("- `%s`: `%s %s` (%s; %s)." % (
                hit["pc"], hit["mnemonic"], hit["operands"],
                hit.get("dma_register_semantics", "register identity unresolved"),
                reachability
            ))
    else:
        lines.append("- No statically decoded access candidate to DMA_SEC.")
    lines.append(
        "- Decoded candidates in the CONFIG_ARCH_SUN50IW9 16-channel DMA register window "
        "`[0x03002100,0x03002500)`: %d." % len(dma_channel_hits)
    )
    lines += ["", "## IOMMU control-register candidates", ""]
    if iommu_control_hits:
        for hit in iommu_control_hits:
            reachability = "primary-entry reachable" if hit["primary_entry_reachable"] else "not proven primary-entry reachable"
            lines.append("- `%s`: `%s %s` (%s; %s)." % (
                hit["pc"], hit["mnemonic"], hit["operands"],
                hit["iommu_register_semantics"], reachability
            ))
    else:
        lines.append("- No labelled IOMMU control-register access candidate was decoded.")
    lines.append(
        "- All decoded accesses in the IOMMU aperture `[0x030f0000,0x03100000)`: %d."
        % len(iommu_hits)
    )
    lines += [
        "", "## Interpretation", "",
        "- These are leads only. Overlapping decoding can interpret data as instructions.",
        "- A hit outside the primary-entry reachable report is not proof that the path executes.",
        "- A missing hit does not prove the absence of indirect/secure-world CPU control.",
        "- No hardware MMIO, boot-media write, flash or payload execution occurred.", "",
    ]
    (out / "FULL-IMAGE-MMIO.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
