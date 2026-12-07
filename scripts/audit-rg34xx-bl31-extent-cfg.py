#!/usr/bin/env python3
"""Reachability-scoped scan of BL31 for the 32 KiB BL33 extent.

Route B of the P1 decision: instead of repeating runtime probes, walk the
monitor's control flow from its entry and ask a narrower question than the
existing whole-image sweep does:

    does any *reachable* instruction form an address inside
    [0x4a000000, 0x4a008000), and if not, is the walk complete?

"Complete" means every branch target is known: no BR/BLR, no undecodable
word, no gap. Only then does the tool report `no_reference`. An incomplete
walk reports the exact blockers instead of claiming absence of evidence.

This is a static argument about the loaded monitor bytes, not proof about
the silicon: caches, DMA masters, secure-world stubs loaded later, and data
written by earlier stages are outside its scope. `memory_layout_approved`
therefore stays false in every verdict.
"""

import argparse
import hashlib
import json
import struct
import sys

try:
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    from capstone.arm64_const import ARM64_OP_IMM, ARM64_OP_MEM, ARM64_OP_REG
except ImportError:  # pragma: no cover - CI installs the pinned wheel
    print("error: capstone is not installed", file=sys.stderr)
    sys.exit(2)

EXTENT_START = 0x4A000000
EXTENT_END = 0x4A008000


def parse_range(text):
    try:
        start, end = text.split(":", 1)
        return int(start, 0), int(end, 0)
    except ValueError:
        raise SystemExit("error: --extent must be START:END")


def tracked_value(value):
    return value & 0xFFFFFFFF


def analyze(raw, base, extent_start, extent_end, limit=2_000_000):
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.detail = True
    size = len(raw)

    findings = []
    materialized = []
    indirect = []
    gaps = []
    visited = set()
    work = [base]

    def decode(addr):
        offset = addr - base
        if offset < 0 or offset >= size:
            return None
        chunk = raw[offset:offset + 4]
        if len(chunk) < 4:
            return None
        return next(md.disasm(chunk, addr, 1), None)

    # Follow the mandatory entry branch before the worklist starts.
    entry = decode(base)
    if entry is None:
        return {"verdict": "incomplete", "findings": [], "materialized": [],
                "indirect": [], "gaps": ["entry does not decode"],
                "reachable": 0}
    if entry.mnemonic == "b" and entry.operands and \
            entry.operands[0].type == ARM64_OP_IMM:
        work = [entry.operands[0].imm]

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
            # Memory operand whose computed base is known.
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

            # Local constant tracking: movz / adrp / add-immediate.
            if (insn.mnemonic.startswith("movz") or insn.mnemonic == "mov") and \
                    len(operands) >= 2 and operands[0].type == ARM64_OP_REG and \
                    operands[1].type == ARM64_OP_IMM:
                dest = insn.reg_name(operands[0].reg)
                regs[dest] = tracked_value(operands[1].imm)
            elif insn.mnemonic == "adrp" and len(operands) >= 2:
                dest = insn.reg_name(operands[0].reg)
                regs[dest] = tracked_value(operands[1].imm)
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
                        tracked_value(regs[source] + delta)
            elif operands and operands[0].type == ARM64_OP_REG:
                regs.pop(insn.reg_name(operands[0].reg), None)

            # Literal loads: capstone reports the pool address as an immediate.
            if insn.mnemonic.startswith("ldr") and len(operands) >= 2 and \
                    operands[1].type == ARM64_OP_IMM:
                offset = operands[1].imm - base
                width = 8 if insn.op_str.split(",")[0].strip().startswith("x") else 4
                if 0 <= offset and offset + width <= size:
                    value = int.from_bytes(raw[offset:offset + width], "little")
                    if extent_start <= value < extent_end:
                        materialized.append({"pc": "0x%08x" % pc,
                                             "mnemonic": "ldr-literal",
                                             "value": "0x%x" % value})

            mnemonic = insn.mnemonic
            next_pc = pc + 4
            if mnemonic == "b":
                target = operands[0].imm if operands else None
                if target is not None:
                    work.append(target)
                break
            if mnemonic.startswith("b.") or mnemonic in (
                    "cbz", "cbnz", "tbz", "tbnz"):
                target = None
                for operand in operands:
                    if operand.type == ARM64_OP_IMM:
                        target = operand.imm
                if target is not None:
                    work.append(target)
                pc = next_pc
                continue
            if mnemonic == "bl":
                if operands:
                    work.append(operands[0].imm)
                pc = next_pc
                continue
            if mnemonic in ("br", "blr"):
                indirect.append({"pc": "0x%08x" % pc, "mnemonic": mnemonic})
                if mnemonic == "blr":
                    pc = next_pc
                    continue
                break
            if mnemonic in ("ret", "eret", "drps"):
                break
            pc = next_pc

    if findings:
        verdict = "reference_found"
    elif materialized or indirect or gaps:
        verdict = "incomplete"
    else:
        verdict = "no_reference"

    return {
        "verdict": verdict,
        "findings": findings,
        "materialized": materialized,
        "indirect": indirect,
        "gaps": gaps,
        "reachable": len(visited),
    }


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--monitor", required=True)
    parser.add_argument("--base", default="0x48000000")
    parser.add_argument("--extent", default="0x4a000000:0x4a008000")
    parser.add_argument("--sha256")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    extent_start, extent_end = parse_range(args.extent)
    raw = open(args.monitor, "rb").read()
    digest = hashlib.sha256(raw).hexdigest()
    if args.sha256 and digest != args.sha256.lower():
        print("FAIL: monitor SHA-256 %s is not %s" % (digest, args.sha256),
              file=sys.stderr)
        return 3

    result = analyze(raw, int(args.base, 0), extent_start, extent_end)
    result.update({
        "schema": "h700-bl31-extent-cfg/v1",
        "monitor_sha256": digest,
        "monitor_bytes": len(raw),
        "base": "0x%08x" % int(args.base, 0),
        "extent": "0x%08x:0x%08x" % (extent_start, extent_end),
        "memory_layout_approved": False,
    })

    code = {"no_reference": 0, "reference_found": 1, "incomplete": 2}[result["verdict"]]
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, sort_keys=True)
            handle.write("\n")
    print(json.dumps({k: result[k] for k in
                      ("verdict", "reachable", "findings", "indirect", "gaps")},
                     sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
