#!/usr/bin/env python3
"""Reachability-scoped scan of BL31 for the 32 KiB BL33 extent.

Route B of the P1 decision: instead of repeating runtime probes, walk the
monitor's control flow from its entry and ask a narrower question than the
existing whole-image sweep does:

    does any *reachable* instruction form an address inside
    [0x4a000000, 0x4a008000), and if not, is the walk complete?

"Complete" means every branch target is known. Indirect sites are resolved
from the constants that feed them (MOV/ADRP+ADD, literal loads, and simple
dispatch tables); a site that cannot be resolved stays in `indirect` and the
verdict stays `incomplete`. Only with no findings, no materialised addresses,
no unresolved sites and no undecodable gaps does the tool report
`no_reference`.

This is a static argument about the loaded monitor bytes, not proof about
the silicon: caches, DMA masters, secure-world stubs loaded later, and data
written by earlier stages are outside its scope. `memory_layout_approved`
therefore stays false in every verdict.
"""

import argparse
import hashlib
import json
import sys

try:
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    from capstone.arm64_const import ARM64_OP_IMM, ARM64_OP_MEM, ARM64_OP_REG
except ImportError:  # pragma: no cover - CI installs the pinned wheel
    print("error: capstone is not installed", file=sys.stderr)
    sys.exit(2)

EXTENT_START = 0x4A000000
EXTENT_END = 0x4A008000
BLOCK_SCAN_WORDS = 96
TABLE_LIMIT = 128


def parse_range(text):
    try:
        start, end = text.split(":", 1)
        return int(start, 0), int(end, 0)
    except ValueError:
        raise SystemExit("error: --extent must be START:END")


def wrap32(value):
    return value & 0xFFFFFFFF


def canonical(name):
    if name.startswith("w") and name[1:].isdigit():
        return "x" + name[1:]
    return name


def is_block_end(mnemonic):
    return mnemonic in ("b", "br", "ret", "eret", "drps") or \
        mnemonic.startswith("b.") or mnemonic in ("cbz", "cbnz", "tbz", "tbnz")


def load_u64(raw, base, address):
    offset = address - base
    if offset < 0 or offset + 8 > len(raw):
        return None
    return int.from_bytes(raw[offset:offset + 8], "little")


def make_decoder(raw, base, md):
    def decode(addr):
        offset = addr - base
        if offset < 0 or offset + 4 > len(raw):
            return None
        return next(md.disasm(raw[offset:offset + 4], addr, 1), None)
    return decode


def resolve_indirect(raw, base, decode, site_pc, target_reg):
    """Return {"target": int|None, "table": [int], "via": str}.

    Scans backwards to the start of the block, then replays it forward with a
    tiny constant tracker. Only straight-line definitions of the target
    register are trusted; anything else is reported as unresolved.
    """
    start = site_pc
    for _ in range(BLOCK_SCAN_WORDS):
        previous = start - 4
        if previous < base:
            break
        insn = decode(previous)
        if insn is None:
            break
        if is_block_end(insn.mnemonic) or insn.mnemonic == "bl":
            if insn.mnemonic in ("bl",):
                start = previous + 4
                break
            if is_block_end(insn.mnemonic) and previous + 4 != site_pc:
                start = previous + 4
                break
        if is_block_end(insn.mnemonic) and previous + 4 == site_pc:
            break
        start = previous
    if start < base:
        start = base

    values = {}
    pc = start
    while pc < site_pc:
        insn = decode(pc)
        if insn is None:
            break
        ops = insn.operands
        mnemonic = insn.mnemonic

        if mnemonic.startswith("movz") or mnemonic == "movn":
            if len(ops) >= 2 and ops[0].type == ARM64_OP_REG and \
                    ops[1].type == ARM64_OP_IMM:
                dest = canonical(insn.reg_name(ops[0].reg))
                value = ops[1].imm
                shift = ops[1].shift.value if hasattr(ops[1], "shift") and \
                    ops[1].shift is not None else 0
                value = value << shift
                if mnemonic == "movn":
                    value = ~value & 0xFFFFFFFFFFFFFFFF
                values[dest] = (value, None)
        elif mnemonic.startswith("movk"):
            if len(ops) >= 2 and ops[0].type == ARM64_OP_REG and \
                    ops[1].type == ARM64_OP_IMM:
                dest = canonical(insn.reg_name(ops[0].reg))
                if dest in values:
                    shift = ops[1].shift.value if hasattr(ops[1], "shift") and \
                        ops[1].shift is not None else 0
                    mask = 0xFFFF << shift
                    values[dest] = ((values[dest][0] & ~mask) |
                                    ((ops[1].imm << shift) & mask),
                                    values[dest][1])
        elif mnemonic == "mov":
            if len(ops) >= 2 and ops[0].type == ARM64_OP_REG:
                dest = canonical(insn.reg_name(ops[0].reg))
                if ops[1].type == ARM64_OP_REG:
                    source = canonical(insn.reg_name(ops[1].reg))
                    if source in values:
                        values[dest] = values[source]
                    else:
                        values.pop(dest, None)
                elif ops[1].type == ARM64_OP_IMM:
                    values[dest] = (ops[1].imm, None)
        elif mnemonic in ("adr", "adrp") and len(ops) >= 2:
            if ops[0].type == ARM64_OP_REG and ops[1].type == ARM64_OP_IMM:
                dest = canonical(insn.reg_name(ops[0].reg))
                value = ops[1].imm
                if mnemonic == "adrp":
                    value &= ~0xFFF
                values[dest] = (value, None)
        elif mnemonic in ("add", "sub") and len(ops) >= 3 and \
                ops[0].type == ARM64_OP_REG and ops[1].type == ARM64_OP_REG and \
                ops[2].type == ARM64_OP_IMM:
            dest = canonical(insn.reg_name(ops[0].reg))
            source = canonical(insn.reg_name(ops[1].reg))
            if source in values:
                delta = ops[2].imm
                if len(ops) >= 4 and ops[3].type == ARM64_OP_IMM:
                    delta <<= ops[3].imm
                if mnemonic == "sub":
                    delta = -delta
                values[dest] = (values[source][0] + delta, None)
            else:
                values.pop(dest, None)
        elif mnemonic.startswith("ldr") and len(ops) >= 2 and \
                ops[0].type == ARM64_OP_REG:
            dest = canonical(insn.reg_name(ops[0].reg))
            width = 8 if insn.op_str.split(",")[0].strip().startswith("x") else 4
            if ops[1].type == ARM64_OP_IMM:
                address = ops[1].imm
                offset = address - base
                if 0 <= offset and offset + width <= len(raw):
                    value = int.from_bytes(raw[offset:offset + width], "little")
                    values[dest] = (value, None)
                else:
                    values.pop(dest, None)
            elif ops[1].type == ARM64_OP_MEM:
                base_reg = canonical(insn.reg_name(ops[1].mem.base))
                if base_reg in values and ops[1].mem.index == 0:
                    address = values[base_reg][0] + ops[1].mem.disp
                    value = load_u64(raw, base, address) if width == 8 else None
                    if value is None and width == 4:
                        offset = address - base
                        if 0 <= offset and offset + 4 <= len(raw):
                            value = int.from_bytes(raw[offset:offset + 4], "little")
                    if value is None:
                        values.pop(dest, None)
                    else:
                        values[dest] = (value, address)
                else:
                    values.pop(dest, None)
        else:
            if ops and ops[0].type == ARM64_OP_REG:
                values.pop(canonical(insn.reg_name(ops[0].reg)), None)
        pc += 4

    target_reg = canonical(target_reg)
    if target_reg not in values:
        return {"target": None, "table": [], "via": "unresolved"}
    value, loaded_from = values[target_reg]
    if not (base <= value < base + len(raw)):
        return {"target": None, "table": [], "via": "target outside the image"}

    table = []
    if loaded_from is not None:
        for index in range(TABLE_LIMIT):
            entry = load_u64(raw, base, loaded_from + index * 8)
            if entry is None or not (base <= entry < base + len(raw)):
                break
            table.append(entry)
    return {"target": value, "table": table,
            "via": "table" if table else "constant"}


def walk(raw, base, extent_start, extent_end, decode, seeds, limit):
    findings, materialized, sites, gaps = [], [], [], []
    visited = set()
    work = list(seeds)
    steps = 0

    while work and steps < limit:
        pc = work.pop()
        if pc in visited:
            continue
        regs = {}
        while True:
            steps += 1
            if steps >= limit:
                gaps.append("step limit reached")
                break
            insn = decode(pc)
            if insn is None:
                gaps.append("0x%08x does not decode" % pc)
                break
            visited.add(pc)
            operands = insn.operands

            for operand in operands:
                if operand.type == ARM64_OP_MEM:
                    base_reg = insn.reg_name(operand.mem.base)
                    if base_reg in regs:
                        address = regs[base_reg] + operand.mem.disp
                        if extent_start <= address < extent_end:
                            findings.append({"pc": "0x%08x" % pc,
                                             "mnemonic": insn.mnemonic,
                                             "address": "0x%08x" % address})
                elif operand.type == ARM64_OP_IMM and \
                        extent_start <= (operand.imm & 0xFFFFFFFFFFFFFFFF) < extent_end:
                    materialized.append({"pc": "0x%08x" % pc,
                                         "mnemonic": insn.mnemonic,
                                         "value": "0x%x" % (operand.imm & 0xFFFFFFFF)})

            if (insn.mnemonic.startswith("movz") or insn.mnemonic == "mov") and \
                    len(operands) >= 2 and operands[0].type == ARM64_OP_REG and \
                    operands[1].type == ARM64_OP_IMM:
                regs[insn.reg_name(operands[0].reg)] = wrap32(operands[1].imm)
            elif insn.mnemonic == "adrp" and len(operands) >= 2:
                regs[insn.reg_name(operands[0].reg)] = wrap32(operands[1].imm)
            elif insn.mnemonic in ("add", "sub") and len(operands) >= 3 and \
                    operands[0].type == ARM64_OP_REG and \
                    operands[1].type == ARM64_OP_REG and \
                    operands[2].type == ARM64_OP_IMM:
                source = insn.reg_name(operands[1].reg)
                if source in regs:
                    delta = operands[2].imm
                    if len(operands) >= 4 and operands[3].type == ARM64_OP_IMM:
                        delta <<= operands[3].imm
                    if insn.mnemonic == "sub":
                        delta = -delta
                    regs[insn.reg_name(operands[0].reg)] = \
                        wrap32(regs[source] + delta)
            elif operands and operands[0].type == ARM64_OP_REG:
                regs.pop(insn.reg_name(operands[0].reg), None)

            if insn.mnemonic.startswith("ldr") and len(operands) >= 2 and \
                    operands[1].type == ARM64_OP_IMM:
                offset = operands[1].imm - base
                width = 8 if insn.op_str.split(",")[0].strip().startswith("x") else 4
                if 0 <= offset and offset + width <= len(raw):
                    value = int.from_bytes(raw[offset:offset + width], "little")
                    if extent_start <= value < extent_end:
                        materialized.append({"pc": "0x%08x" % pc,
                                             "mnemonic": "ldr-literal",
                                             "value": "0x%x" % value})

            mnemonic = insn.mnemonic
            next_pc = pc + 4
            if mnemonic == "b":
                if operands and operands[0].type == ARM64_OP_IMM:
                    work.append(operands[0].imm)
                break
            if mnemonic.startswith("b.") or mnemonic in (
                    "cbz", "cbnz", "tbz", "tbnz"):
                # The branch target is the last immediate operand; TBZ/TBNZ
                # also carry the bit index as an immediate.
                target = None
                for operand in operands:
                    if operand.type == ARM64_OP_IMM:
                        target = operand.imm
                if target is not None:
                    work.append(target)
                pc = next_pc
                continue
            if mnemonic == "bl":
                if operands and operands[0].type == ARM64_OP_IMM:
                    work.append(operands[0].imm)
                pc = next_pc
                continue
            if mnemonic == "blr":
                reg = insn.reg_name(operands[0].reg) if operands else ""
                sites.append({"pc": pc, "mnemonic": mnemonic, "reg": reg})
                pc = next_pc
                continue
            if mnemonic == "br":
                reg = insn.reg_name(operands[0].reg) if operands else ""
                sites.append({"pc": pc, "mnemonic": mnemonic, "reg": reg})
                break
            if mnemonic in ("ret", "eret", "drps"):
                break
            pc = next_pc

    return findings, materialized, sites, gaps, visited


def analyze(raw, base, extent_start, extent_end, limit=2_000_000, resolve=True):
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.detail = True
    decode = make_decoder(raw, base, md)

    entry = decode(base)
    if entry is None:
        return {"verdict": "incomplete", "findings": [], "materialized": [],
                "indirect": [], "resolved": [], "gaps": ["entry does not decode"],
                "reachable": 0}

    seeds = [base]
    if entry.mnemonic == "b" and entry.operands and \
            entry.operands[0].type == ARM64_OP_IMM:
        seeds = [entry.operands[0].imm]

    resolved = []
    unresolved = []
    findings, materialized, gaps, visited = [], [], [], set()
    all_seeds = list(seeds)
    seen_seeds = set(all_seeds)

    for _ in range(4):
        findings, materialized, sites, gaps, visited = walk(
            raw, base, extent_start, extent_end, decode, all_seeds, limit)
        unresolved = []
        new_seeds = []
        for site in sites:
            if not resolve:
                unresolved.append({"pc": "0x%08x" % site["pc"],
                                   "mnemonic": site["mnemonic"]})
                continue
            info = resolve_indirect(raw, base, decode, site["pc"], site["reg"])
            if info["target"] is None:
                unresolved.append({"pc": "0x%08x" % site["pc"],
                                   "mnemonic": site["mnemonic"],
                                   "reg": site["reg"],
                                   "why": info["via"]})
                continue
            resolved.append({"pc": "0x%08x" % site["pc"],
                             "mnemonic": site["mnemonic"],
                             "target": "0x%08x" % info["target"],
                             "via": info["via"],
                             "table": ["0x%08x" % value for value in info["table"]]})
            for target in [info["target"]] + info["table"]:
                if target not in seen_seeds:
                    seen_seeds.add(target)
                    new_seeds.append(target)
        if not new_seeds:
            break
        all_seeds.extend(new_seeds)

    # De-duplicate records produced by repeated walks.
    unique_findings = {tuple(sorted(item.items())): item for item in findings}
    unique_materialized = {tuple(sorted(item.items())): item
                           for item in materialized}
    findings = list(unique_findings.values())
    materialized = list(unique_materialized.values())

    if findings:
        verdict = "reference_found"
    elif materialized or unresolved or gaps:
        verdict = "incomplete"
    else:
        verdict = "no_reference"

    return {
        "verdict": verdict,
        "findings": findings,
        "materialized": materialized,
        "indirect": unresolved,
        "resolved": resolved,
        "gaps": gaps,
        "reachable": len(visited),
    }


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--monitor", required=True)
    parser.add_argument("--base", default="0x48000000")
    parser.add_argument("--extent", default="0x4a000000:0x4a008000")
    parser.add_argument("--sha256")
    parser.add_argument("--no-resolve", action="store_true",
                        help="report every indirect site as unresolved")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    extent_start, extent_end = parse_range(args.extent)
    raw = open(args.monitor, "rb").read()
    digest = hashlib.sha256(raw).hexdigest()
    if args.sha256 and digest != args.sha256.lower():
        print("FAIL: monitor SHA-256 %s is not %s" % (digest, args.sha256),
              file=sys.stderr)
        return 3

    result = analyze(raw, int(args.base, 0), extent_start, extent_end,
                     resolve=not args.no_resolve)
    result.update({
        "schema": "h700-bl31-extent-cfg/v1",
        "monitor_sha256": digest,
        "monitor_bytes": len(raw),
        "base": "0x%08x" % int(args.base, 0),
        "extent": "0x%08x:0x%08x" % (extent_start, extent_end),
        "memory_layout_approved": False,
    })

    code = {"no_reference": 0, "reference_found": 1,
            "incomplete": 2}[result["verdict"]]
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, sort_keys=True)
            handle.write("\n")
    print(json.dumps({k: result[k] for k in
                      ("verdict", "reachable", "findings", "indirect",
                       "resolved", "gaps")}, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
