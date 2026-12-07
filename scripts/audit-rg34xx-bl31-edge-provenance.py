#!/usr/bin/env python3
"""B2: provenance of the BL31 indirect edges that the CFG walk cannot resolve.

The CFG walk answers "which code is reachable". This tool answers the next
question for each unresolved BR/BLR: *where can its target come from, and is
that source bounded?*

For every site it reconstructs the defining instruction in the same block and
classifies the origin:

    literal     a constant loaded from the literal pool
    global      a pointer loaded from a fixed address (BSS/rodata)
    struct      a pointer loaded through an unknown base register
    table       a register-offset jump table
    context     no definition in the block (context/return register)

A `literal` whose value lies outside the extent is bounded. A `global` is
bounded only when every store the image contains writes a non-extent constant
to it; otherwise it stays unknown. Everything else is unknown by construction.

If any edge stays unknown the result is `incomplete` - the same fail-closed
rule as the CFG walk. Static analysis reaching its limit is recorded as such,
never smoothed into "no reference".
"""

import argparse
import hashlib
import json
import sys

try:
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    from capstone.arm64_const import ARM64_OP_IMM, ARM64_OP_MEM, ARM64_OP_REG
except ImportError:  # pragma: no cover
    print("error: capstone is not installed", file=sys.stderr)
    sys.exit(2)

EXTENT_START = 0x4A000000
EXTENT_END = 0x4A008000
SCAN_WORDS = 96


def canonical(name):
    if name.startswith("w") and name[1:].isdigit():
        return "x" + name[1:]
    return name


def is_block_end(mnemonic):
    return mnemonic in ("b", "br", "ret", "eret", "drps")

def is_conditional(mnemonic):
    return mnemonic.startswith("b.") or mnemonic in ("cbz", "cbnz", "tbz", "tbnz")


def writes_reg(insn, name):
    try:
        _, written = insn.regs_access()
    except Exception:
        return False
    target = canonical(name)
    for index in written:
        if canonical(insn.reg_name(index)) == target:
            return True
    return False

def make_engine():
    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    engine.detail = True
    return engine


def decode_at(engine, raw, base, address):
    offset = address - base
    if offset < 0 or offset + 4 > len(raw):
        return None
    return next(engine.disasm(raw[offset:offset + 4], address, 1), None)


def block_start(engine, raw, base, site):
    start = site
    for _ in range(SCAN_WORDS):
        previous = start - 4
        insn = decode_at(engine, raw, base, previous)
        if insn is None:
            break
        if is_block_end(insn.mnemonic):
            break
        # Conditional branches fall through to the site, so a definition
        # before them still reaches it; keep scanning backwards.
        start = previous
    return max(start, base)


def read_pointer(engine, raw, base, address, width=8):
    offset = address - base
    if offset < 0 or offset + width > len(raw):
        return None
    return int.from_bytes(raw[offset:offset + width], "little")


def classify(engine, raw, base, site, reg_name):
    """Return the origin record for one indirect site."""
    reg_name = canonical(reg_name)
    start = block_start(engine, raw, base, site)
    regs = {}
    pc = start
    while pc < site:
        insn = decode_at(engine, raw, base, pc)
        if insn is None:
            break
        ops = insn.operands
        mnemonic = insn.mnemonic

        def drop():
            if ops and ops[0].type == ARM64_OP_REG:
                regs.pop(canonical(insn.reg_name(ops[0].reg)), None)

        if mnemonic.startswith("movz") or mnemonic in ("movn", "mov", "adr", "adrp"):
            if len(ops) >= 2 and ops[0].type == ARM64_OP_REG:
                dest = canonical(insn.reg_name(ops[0].reg))
                if ops[1].type == ARM64_OP_REG:
                    source = canonical(insn.reg_name(ops[1].reg))
                    regs[dest] = regs.get(source, {"origin": "context"})
                elif ops[1].type == ARM64_OP_IMM:
                    value = ops[1].imm
                    shift = ops[1].shift.value if hasattr(ops[1], "shift") and \
                        ops[1].shift is not None else 0
                    if mnemonic == "movn":
                        value = ~value
                    value = value << shift if mnemonic.startswith("movz") else value
                    if mnemonic == "adrp":
                        value &= ~0xFFF
                    regs[dest] = {"origin": "constant", "value": value}
                else:
                    drop()
        elif mnemonic.startswith("movk") and len(ops) >= 2:
            if ops[0].type == ARM64_OP_REG and ops[1].type == ARM64_OP_IMM:
                dest = canonical(insn.reg_name(ops[0].reg))
                if dest in regs and regs[dest]["origin"] == "constant":
                    shift = ops[1].shift.value if hasattr(ops[1], "shift") and \
                        ops[1].shift is not None else 0
                    mask = 0xFFFF << shift
                    regs[dest]["value"] = (regs[dest]["value"] & ~mask) | \
                        ((ops[1].imm << shift) & mask)
        elif mnemonic in ("add", "sub") and len(ops) >= 3:
            if ops[0].type == ARM64_OP_REG and ops[1].type == ARM64_OP_REG:
                dest = canonical(insn.reg_name(ops[0].reg))
                source = canonical(insn.reg_name(ops[1].reg))
                if ops[2].type == ARM64_OP_IMM:
                    if source in regs and regs[source]["origin"] == "constant":
                        delta = ops[2].imm
                        if len(ops) >= 4 and ops[3].type == ARM64_OP_IMM:
                            delta <<= ops[3].imm
                        if mnemonic == "sub":
                            delta = -delta
                        regs[dest] = {"origin": "constant",
                                      "value": regs[source]["value"] + delta}
                    else:
                        drop()
                elif ops[2].type == ARM64_OP_REG and source in regs:
                    shift = ops[3].imm if len(ops) >= 4 and ops[3].type == ARM64_OP_IMM else 0
                    regs[dest] = {"origin": "table",
                                  "base": regs[source].get("value"),
                                  "shift": shift}
                else:
                    drop()
            else:
                drop()
        elif mnemonic.startswith("ldr") and len(ops) >= 2 and \
                ops[0].type == ARM64_OP_REG:
            dest = canonical(insn.reg_name(ops[0].reg))
            width = 8 if insn.op_str.split(",")[0].strip().startswith("x") else 4
            if ops[1].type == ARM64_OP_IMM:
                value = read_pointer(engine, raw, base, ops[1].imm, width)
                if value is None:
                    drop()
                else:
                    regs[dest] = {"origin": "literal", "value": value}
            elif ops[1].type == ARM64_OP_MEM:
                base_reg = canonical(insn.reg_name(ops[1].mem.base))
                if base_reg in regs and regs[base_reg]["origin"] == "constant" and \
                        ops[1].mem.index == 0:
                    address = regs[base_reg]["value"] + ops[1].mem.disp
                    value = read_pointer(engine, raw, base, address, width)
                    regs[dest] = {"origin": "global", "address": address,
                                  "value": value}
                else:
                    regs[dest] = {"origin": "struct", "base": base_reg}
            else:
                drop()
        else:
            # Only a real destination write invalidates a tracked constant.
            # CBZ/CMP/STR and friends read their first operand and must not
            # erase it here.
            if ops and ops[0].type == ARM64_OP_REG and \
                    writes_reg(insn, insn.reg_name(ops[0].reg)):
                regs.pop(canonical(insn.reg_name(ops[0].reg)), None)
        pc += insn.size or 4

    origin = regs.get(reg_name, {"origin": "context"})
    record = {"pc": "0x%08x" % site, "reg": reg_name}
    record.update(origin)
    return record


def stores_to(engine, raw, base, address):
    """Find store instructions anywhere in the image that target `address`."""
    writers = []
    regs = {}
    pc = base
    end = base + len(raw)
    while pc < end:
        insn = decode_at(engine, raw, base, pc)
        if insn is None:
            pc += 4
            continue
        ops = insn.operands
        mnemonic = insn.mnemonic
        if mnemonic in ("adr", "adrp") and len(ops) >= 2 and \
                ops[0].type == ARM64_OP_REG and ops[1].type == ARM64_OP_IMM:
            value = ops[1].imm
            if mnemonic == "adrp":
                value &= ~0xFFF
            regs[canonical(insn.reg_name(ops[0].reg))] = value
        elif mnemonic in ("add", "sub") and len(ops) >= 3 and \
                ops[0].type == ARM64_OP_REG and ops[1].type == ARM64_OP_REG and \
                ops[2].type == ARM64_OP_IMM:
            dest = canonical(insn.reg_name(ops[0].reg))
            source = canonical(insn.reg_name(ops[1].reg))
            if source in regs:
                delta = ops[2].imm
                if len(ops) >= 4 and ops[3].type == ARM64_OP_IMM:
                    delta <<= ops[3].imm
                regs[dest] = regs[source] + (-delta if mnemonic == "sub" else delta)
            else:
                regs.pop(dest, None)
        elif mnemonic.startswith("st") and ops:
            for operand in ops:
                if operand.type == ARM64_OP_MEM:
                    base_reg = canonical(insn.reg_name(operand.mem.base))
                    if base_reg in regs and ops[1].type == ARM64_OP_MEM and \
                            regs[base_reg] + operand.mem.disp == address:
                        writers.append({"pc": "0x%08x" % pc,
                                        "mnemonic": mnemonic,
                                        "writes": insn.op_str})
        elif ops and ops[0].type == ARM64_OP_REG:
            regs.pop(canonical(insn.reg_name(ops[0].reg)), None)
        pc += insn.size or 4
    return writers


def evaluate(engine, raw, base, cfg):
    edges = []
    for site in cfg.get("indirect", []):
        pc = int(site["pc"], 16)
        record = classify(engine, raw, base, pc, site.get("reg", ""))
        verdict = "unknown"
        if record["origin"] == "literal":
            verdict = "bounded" if not (EXTENT_START <= record["value"] < EXTENT_END) \
                else "extent_constant"
        elif record["origin"] == "constant":
            verdict = "bounded" if not (EXTENT_START <= record["value"] < EXTENT_END) \
                else "extent_constant"
        elif record["origin"] == "global":
            writers = stores_to(engine, raw, base, record["address"])
            record["writers"] = writers
            verdict = "unknown" if writers or record["value"] is None \
                else "global_without_writer"
        record["verdict"] = verdict
        edges.append(record)

    closed = all(edge["verdict"] in ("bounded",) for edge in edges)
    return {
        "schema": "h700-bl31-edge-provenance/v1",
        "edges": edges,
        "verdict": "closed" if closed and edges else "incomplete",
        "memory_layout_approved": False,
    }


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--monitor", required=True)
    parser.add_argument("--cfg", required=True)
    parser.add_argument("--base", default="0x48000000")
    parser.add_argument("--sha256")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    raw = open(args.monitor, "rb").read()
    digest = hashlib.sha256(raw).hexdigest()
    if args.sha256 and digest != args.sha256.lower():
        print("FAIL: monitor SHA-256 %s is not %s" % (digest, args.sha256),
              file=sys.stderr)
        return 3

    cfg = json.load(open(args.cfg, encoding="utf-8"))
    result = evaluate(make_engine(), raw, int(args.base, 0), cfg)
    result["monitor_sha256"] = digest
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, sort_keys=True)
            handle.write("\n")
    print(json.dumps({"verdict": result["verdict"], "edges": result["edges"]},
                     sort_keys=True))
    return 0 if result["verdict"] == "closed" else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
