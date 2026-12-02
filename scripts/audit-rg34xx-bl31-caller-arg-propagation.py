#!/usr/bin/env python3
"""One-level caller-argument propagation over the matched RG34XX BL31 image.

`audit-rg34xx-bl31-full-image-cpu-mmio.py` tracks address constants inside one
decode window and drops them at every `bl`. The PSCI callback review in CI #624
had to recover the DMA controller base by hand because the callbacks pass
0x03002000 into helpers. This script automates that recovery and reports which
labelled SoC windows are reachable that way, so an "absent" window can be stated
with the same mechanism that reports the present ones.

Limits (also printed in the report):
  * linear tracking bounded by function-ending branches; not a control-flow graph;
  * one call level, x0-x7 arguments only; no ldp/stp or register-offset forms;
  * argument registers are cleared at a call because the callee may clobber them;
  * a zero count never proves absence of indirect, table-driven or secure-world
    access.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

BASE = 0x48000000
EXPECTED_SIZE = 107216
EXPECTED_SHA = "676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31"
WINDOW = 48

WINDOWS = (
    (0x03000000, 0x03001000, "SYS_CFG"),
    (0x03001000, 0x03002000, "CPUX_CCU"),
    (0x03002000, 0x03003000, "DMA"),
    (0x0300B000, 0x0300B400, "PIO"),
    (0x030F0000, 0x03100000, "IOMMU"),
    (0x07000000, 0x07010000, "AON_RTC_CPUCFG"),
    (0x09010000, 0x09010200, "C0_CPUX_CFG"),
)

DMA_BASE = 0x03002000
DMA_IRQ_EN = {DMA_BASE + 0x00: "DMA_IRQ_EN0", DMA_BASE + 0x04: "DMA_IRQ_EN1"}
DMA_CHANNEL_FIRST = DMA_BASE + 0x100
DMA_CHANNEL_STRIDE = 0x40
DMA_FAMILY_CHANNELS = 16
DMA_CHANNEL_REGISTERS = {
    0x00: "ENABLE",
    0x04: "PAUSE",
    0x08: "LLI_ADDR",
    0x0C: "CFG",
    0x10: "CUR_SRC",
    0x14: "CUR_DST",
    0x18: "BYTE_COUNT",
    0x1C: "PARAM",
}


def label(address: int) -> "str | None":
    for low, high, name in WINDOWS:
        if low <= address < high:
            return name
    return None


def register_name(address: int) -> "str | None":
    """Name a DMA IRQ_EN or CONFIG_ARCH_SUN50IW9-family channel register."""
    if address in DMA_IRQ_EN:
        return DMA_IRQ_EN[address]
    last = DMA_CHANNEL_FIRST + DMA_FAMILY_CHANNELS * DMA_CHANNEL_STRIDE
    if DMA_CHANNEL_FIRST <= address < last:
        relative = address - DMA_CHANNEL_FIRST
        name = DMA_CHANNEL_REGISTERS.get(relative % DMA_CHANNEL_STRIDE)
        if name:
            return "DMA_CH%d_%s" % (relative // DMA_CHANNEL_STRIDE, name)
    return None


def word_at(raw: bytes, address: int) -> "int | None":
    offset = address - BASE
    if offset < 0 or offset + 4 > len(raw):
        return None
    return struct.unpack_from("<I", raw, offset)[0]


def branch_kind(word: int) -> "str | None":
    if (word & 0xFFFFFC1F) == 0xD65F0000:
        return "return"
    if (word & 0xFFFFFC1F) == 0xD61F0000:
        return "branch"
    if word == 0xD69F03E0:
        return "return"
    if (word & 0xFC000000) == 0x94000000:
        return "call"
    if (word & 0xFC000000) == 0x14000000:
        return "branch"
    if (word & 0xFF000010) == 0x54000000:
        return "branch"
    if (word & 0x7E000000) == 0x34000000:
        return "branch"
    if (word & 0x7E000000) == 0x36000000:
        return "branch"
    return None


def call_target(pc: int, word: int) -> int:
    immediate = word & 0x03FFFFFF
    if immediate & 0x02000000:
        immediate -= 0x04000000
    return pc + immediate * 4


def walk(
    raw: bytes,
    start: int,
    limit: int,
    seeds: "dict[int, int] | None" = None,
    calls: "list[dict] | None" = None,
    stop_at_branch: bool = True,
) -> "list[dict]":
    """Linear walk; records labelled memory accesses and (optionally) call sites."""
    regs = {int(key): int(value) for key, value in (seeds or {}).items()}
    accesses: "list[dict]" = []
    address = start
    for _ in range(limit):
        word = word_at(raw, address)
        if word is None:
            break
        pc = address
        address += 4
        mask32 = word & 0x7F800000
        mask64 = word & 0xFF800000
        if mask32 == 0x52800000 or mask64 == 0xD2800000:
            bits = 32 if mask32 == 0x52800000 else 64
            shift = 16 * ((word >> 21) & 0x3)
            regs[word & 0x1F] = (((word >> 5) & 0xFFFF) << shift) & ((1 << bits) - 1)
            continue
        if mask32 == 0x72800000 or mask64 == 0xF2800000:
            bits = 32 if mask32 == 0x72800000 else 64
            shift = 16 * ((word >> 21) & 0x3)
            field = 0xFFFF << shift
            merged = (regs.get(word & 0x1F, 0) & ~field) | (((word >> 5) & 0xFFFF) << shift)
            regs[word & 0x1F] = merged & ((1 << bits) - 1)
            continue
        if mask32 == 0x12800000 or mask64 == 0x92800000:
            bits = 32 if mask32 == 0x12800000 else 64
            shift = 16 * ((word >> 21) & 0x3)
            regs[word & 0x1F] = (~(((word >> 5) & 0xFFFF) << shift)) & ((1 << bits) - 1)
            continue
        if ((word >> 23) & 0x3F) == 0x22 and ((word >> 29) & 0x1) == 0:
            bits = 64 if (word >> 31) & 0x1 else 32
            source = (word >> 5) & 0x1F
            destination = word & 0x1F
            if source in regs and destination != 31:
                amount = ((word >> 10) & 0xFFF) << (12 if (word >> 22) & 0x1 else 0)
                value = regs[source] - amount if (word >> 30) & 0x1 else regs[source] + amount
                regs[destination] = value & ((1 << bits) - 1)
            else:
                regs.pop(destination, None)
            continue
        if (word & 0x3B000000) == 0x39000000 and ((word >> 22) & 0x3) in (0, 1):
            size = (word >> 30) & 0x3
            offset = ((word >> 10) & 0xFFF) * (4 if size == 2 else 8)
            base = (word >> 5) & 0x1F
            if base in regs:
                target = regs[base] + offset
                window = label(target)
                if window:
                    accesses.append({
                        "pc": "0x%08x" % pc,
                        "kind": "load" if (word >> 22) & 0x1 else "store",
                        "width": 32 if size == 2 else 64,
                        "address": "0x%08x" % target,
                        "window": window,
                        "register": register_name(target),
                        "seed_origin": {"x%d" % key: "0x%08x" % value for key, value in (seeds or {}).items()},
                    })
            continue
        kind = branch_kind(word)
        if kind == "call":
            if calls is not None:
                calls.append({"pc": pc, "target": call_target(pc, word), "regs": dict(regs)})
            regs.clear()
            continue
        if kind is not None:
            regs.clear()
            if stop_at_branch:
                break
            continue
    return accesses


def analyze(raw: bytes) -> dict:
    """Sweep the image, then re-walk each callee with its caller's arguments."""
    calls: "list[dict]" = []
    walk(raw, BASE, len(raw) // 4, calls=calls, stop_at_branch=False)
    seeds: "list[dict]" = []
    seen: "set[tuple]" = set()
    for call in calls:
        for index in range(8):
            value = call["regs"].get(index)
            if value is None:
                continue
            window = label(value)
            if window is None:
                continue
            key = (call["target"], index, value)
            if key in seen:
                continue
            seen.add(key)
            seeds.append({
                "caller_pc": "0x%08x" % call["pc"],
                "callee": "0x%08x" % call["target"],
                "argument": "x%d" % index,
                "value": "0x%08x" % value,
                "window": window,
            })
    propagated: "list[dict]" = []
    for seed in seeds:
        callee = int(seed["callee"], 16)
        index = int(seed["argument"][1:])
        value = int(seed["value"], 16)
        for access in walk(raw, callee, WINDOW, seeds={index: value}):
            access["via_caller"] = seed["caller_pc"]
            access["via_argument"] = seed["argument"]
            propagated.append(access)
    return {"calls": calls, "seeds": seeds, "accesses": propagated}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--monitor", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    raw = args.monitor.resolve().read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) != EXPECTED_SIZE or digest != EXPECTED_SHA:
        raise RuntimeError("monitor payload identity mismatch; refusing propagation scan")

    result = analyze(raw)
    seeds = result["seeds"]
    accesses = result["accesses"]
    by_window: "dict[str, int]" = {}
    for seed in seeds:
        by_window[seed["window"]] = by_window.get(seed["window"], 0) + 1
    access_by_window: "dict[str, int]" = {}
    for access in accesses:
        access_by_window[access["window"]] = access_by_window.get(access["window"], 0) + 1
    dma_irq = [item for item in accesses if item["register"] in ("DMA_IRQ_EN0", "DMA_IRQ_EN1")]
    dma_channel = [
        item for item in accesses
        if item["register"] and item["register"].startswith("DMA_CH")
    ]
    iommu_seeds = [item for item in seeds if item["window"] == "IOMMU"]
    iommu_accesses = [item for item in accesses if item["window"] == "IOMMU"]

    report = {
        "schema": "rg34xx-bl31-caller-arg-propagation-v1",
        "monitor": {"size": len(raw), "sha256": digest, "base": "0x48000000"},
        "method": "whole-image linear sweep; every call site with a labelled x0-x7 argument re-walks the callee for %d instructions" % WINDOW,
        "call_sites": len(result["calls"]),
        "labelled_argument_seeds": seeds,
        "seed_counts_by_window": by_window,
        "propagated_accesses": accesses,
        "access_counts_by_window": access_by_window,
        "propagated_dma_irq_en": dma_irq,
        "propagated_dma_channel": dma_channel,
        "iommu_argument_seed_count": len(iommu_seeds),
        "iommu_propagated_access_count": len(iommu_accesses),
        "dma_channel_enable_lli_count": sum(
            1 for item in dma_channel if item["register"].endswith(("_ENABLE", "_LLI_ADDR"))
        ),
        "limitations": [
            "Linear tracking bounded by function-ending branches; not a control-flow graph.",
            "One call level; x0-x7 only; ldp/stp and register-offset addressing are not modelled.",
            "Argument registers are cleared at a call, so a base held in a callee-saved register across a call is missed.",
            "A zero count never proves absence of indirect, table-driven or secure-world access.",
            "No hardware MMIO, media write, flash or payload execution was performed.",
        ],
    }

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "bl31-caller-arg-propagation.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    lines = [
        "# BL31 caller-argument propagation (IOMMU / DMA ownership follow-up)",
        "",
        "- Monitor: %d bytes, SHA-256 %s." % (len(raw), digest),
        "- Method: %s." % report["method"],
        "- Call sites observed in the linear sweep: %d." % report["call_sites"],
        "- Call sites whose argument register held a labelled SoC address: %d." % len(seeds),
        "",
        "## Seeds by window",
        "",
    ]
    for name in sorted(by_window):
        lines.append("- %s: %d" % (name, by_window[name]))
    if not by_window:
        lines.append("- none")
    lines += ["", "## Propagated accesses by window", ""]
    for name in sorted(access_by_window):
        lines.append("- %s: %d" % (name, access_by_window[name]))
    if not access_by_window:
        lines.append("- none")
    lines += [
        "",
        "## DMA interrupt-enable recovery (positive control)",
        "",
        "- Propagated accesses to `DMA_IRQ_EN0/1`: %d." % len(dma_irq),
        "- Propagated accesses to a channel register: %d (ENABLE/LLI_ADDR among them: %d)."
        % (len(dma_channel), report["dma_channel_enable_lli_count"]),
        "- This reproduces the CI #624 hand audit mechanically; the same mechanism is what makes the"
        " IOMMU result below comparable rather than merely absent.",
        "",
        "## IOMMU aperture",
        "",
        "- Call sites passing an IOMMU-aperture argument: %d." % len(iommu_seeds),
        "- Propagated accesses inside `[0x030f0000,0x03100000)`: %d." % len(iommu_accesses),
        "",
        "## Limits",
        "",
    ]
    lines += ["- %s" % item for item in report["limitations"]]
    lines.append("")
    (out / "BL31-CALLER-ARG-PROPAGATION.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())