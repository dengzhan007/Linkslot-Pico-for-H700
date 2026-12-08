#!/usr/bin/env python3
"""Audit the stock SPL2 component embedded in the archived Boot0 container.

This is a binary-level audit of the first stage the device actually runs. It
does not rebuild anything and does not touch the device.

What it establishes:
  * the component header/size/tag are consistent;
  * the ARM entry branch and its target offset;
  * which absolute targets (monitor 0x48000000, payload 0x4a000000, watchdog
    0x030090b0/0x14af) appear as literal words or AArch64 branch targets;
  * whether an RMR_EL3 write appears in the AArch64 region.

Exit codes: 2 bad input, 3 inconsistent header, 5 expected reference missing
(verdict incomplete).
"""

import argparse
import json
import struct
import sys

try:
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
except ImportError:  # pragma: no cover
    print("error: capstone is not installed", file=sys.stderr)
    sys.exit(2)

COMPONENT_OFFSET = 0x11000
COMPONENT_SIZE = 0xC000
# Outer 0x50000 is only the temporary trampoline; selected SPL2 is copied to 0x20000.
COMPONENT_VMA = 0x20000
A64_OFFSET = 0x188

MONITOR_BASE = 0x48000000
MONITOR_END = 0x48100000
PAYLOAD_BASE = 0x4A000000
WDT_CTRL = 0x030090B0
WDT_VALUE = 0x000014AF
LITERALS = {
    MONITOR_BASE: "monitor-base",
    PAYLOAD_BASE: "payload-base",
    WDT_CTRL: "watchdog-ctrl",
    WDT_VALUE: "watchdog-restart",
}


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--boot0", required=True)
    parser.add_argument("--offset", type=lambda s: int(s, 0),
                        default=COMPONENT_OFFSET)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    data = open(args.boot0, "rb").read()
    comp = data[args.offset:args.offset + COMPONENT_SIZE]
    if len(comp) != COMPONENT_SIZE:
        print("error: component is truncated (%d bytes)" % len(comp),
              file=sys.stderr)
        return 2
    if comp[4:12] != b"eGON.BT0":
        print("error: component has no eGON.BT0 header", file=sys.stderr)
        return 2
    if comp[0x14:0x18] != b"SPL\x02":
        print("error: component tag is not SPL\\x02", file=sys.stderr)
        return 2

    declared = u32(comp, 0x10)
    entry_word = u32(comp, 0)
    branch_offset = None
    if (entry_word >> 24) == 0xEA:
        imm = entry_word & 0x00FFFFFF
        if imm & 0x00800000:
            imm -= 1 << 24
        branch_offset = 8 + (imm << 2)
    else:
        print("error: entry word is not an ARM branch", file=sys.stderr)
        return 3
    if declared != COMPONENT_SIZE:
        print("error: declared size %#x != %#x"
              % (declared, COMPONENT_SIZE), file=sys.stderr)
        return 3

    literal_hits = []
    for offset in range(0, COMPONENT_SIZE - 3, 4):
        value = u32(comp, offset)
        if value in LITERALS:
            literal_hits.append({"at": COMPONENT_VMA + offset,
                                 "value": hex(value),
                                 "name": LITERALS[value]})

    # A monotonic load table is the plausible owner of these literals: it
    # carries both the monitor and the payload destinations within a small
    # window even when no adrp/add references it directly.
    load_tables = []
    for hit in literal_hits:
        if hit["name"] != "monitor-base":
            continue
        start = hit["at"] - 0x20
        end = hit["at"] + 0x40
        words = []
        for address in range(start, end, 4):
            offset = address - COMPONENT_VMA
            if 0 <= offset <= COMPONENT_SIZE - 4:
                words.append(u32(comp, offset))
        if PAYLOAD_BASE in words:
            load_tables.append({
                "at": hex(hit["at"]),
                "window": [hex(address) for address in (start, end)],
                "words": [hex(word) for word in words],
                "has_monitor": True,
                "has_payload": True,
            })

    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    engine.detail = True
    branch_targets = []
    rmr_sites = []
    msr_sites = []
    mrs_sites = []
    constant_sites = []
    indirect_hits = []
    store_hits = []
    registers = {}

    def reg_name(operand):
        return insn.reg_name(operand.reg)

    for insn in engine.disasm(comp[A64_OFFSET:], COMPONENT_VMA + A64_OFFSET):
        ops = insn.operands
        mnemonic = insn.mnemonic

        if mnemonic in ("b", "bl") and insn.op_str.startswith("#"):
            try:
                target = int(insn.op_str[1:], 0)
            except ValueError:
                target = None
            if target is not None and MONITOR_BASE <= target < MONITOR_END:
                branch_targets.append({"at": insn.address, "to": hex(target)})

        if mnemonic == "msr":
            msr_sites.append({"at": insn.address, "text": insn.op_str})
            if "S3_0_C12_C12_6" in insn.op_str:
                rmr_sites.append(insn.address)
        elif mnemonic == "mrs":
            mrs_sites.append({"at": insn.address, "text": insn.op_str})

        if mnemonic in ("br", "blr") and ops and ops[0].type == 1:  # REG
            name = reg_name(ops[0])
            value = registers.get(name)
            if value in LITERALS:
                indirect_hits.append({"at": insn.address, "kind": mnemonic,
                                      "reg": name, "value": hex(value),
                                      "name": LITERALS[value]})
            continue

        destination = None
        if ops and ops[0].type == 1 and mnemonic.startswith(("mov", "adr")):
            destination = reg_name(ops[0])

        if mnemonic in ("movz", "movk") and destination is not None and len(ops) >= 2:
            shift = 0
            if "lsl" in insn.op_str:
                try:
                    shift = int(insn.op_str.split("lsl #")[1], 0)
                except (IndexError, ValueError):
                    shift = 0
            value = (ops[1].imm & 0xFFFF) << shift
            if mnemonic == "movz":
                registers[destination] = value
            else:
                registers[destination] = (registers.get(destination, 0) &
                                          ~(0xFFFF << shift)) | value

        elif mnemonic == "adrp" and destination is not None and len(ops) >= 2:
            registers[destination] = ops[1].imm

        elif mnemonic == "adr" and destination is not None and len(ops) >= 2:
            registers[destination] = ops[1].imm

        elif mnemonic == "mov" and destination is not None and len(ops) >= 2 and ops[1].type == 2:
            registers[destination] = ops[1].imm

        elif mnemonic in ("add", "sub") and destination is not None and len(ops) >= 3:
            base = registers.get(reg_name(ops[1])) if ops[1].type == 1 else None
            if base is not None and ops[2].type == 2:  # IMM
                delta = ops[2].imm if mnemonic == "add" else -ops[2].imm
                registers[destination] = (base + delta) & 0xFFFFFFFFFFFFFFFF

        elif mnemonic.startswith("ldr") and destination is not None and len(ops) >= 2:
            if ops[1].type == 3:  # MEM
                base_name = insn.reg_name(ops[1].mem.base) if ops[1].mem.base else None
                if base_name == "pc":
                    base = insn.address
                else:
                    base = registers.get(base_name)
                index = None
                if ops[1].mem.index:
                    index = registers.get(insn.reg_name(ops[1].mem.index))
                if base is not None and (not ops[1].mem.index or index is not None):
                    address = base + ops[1].mem.disp + (index or 0)
                    offset = address - COMPONENT_VMA
                    if 0 <= offset <= COMPONENT_SIZE - 4:
                        registers[destination] = u32(comp, offset)

        if destination is not None and registers.get(destination) in LITERALS:
            value = registers[destination]
            constant_sites.append({"at": insn.address, "reg": destination,
                                   "value": hex(value),
                                   "name": LITERALS[value],
                                   "via": mnemonic})

        if mnemonic.startswith("str") and ops and ops[0].type == 1:
            source = reg_name(ops[0])
            value = registers.get(source)
            if value in LITERALS:
                address = None
                if len(ops) >= 2 and ops[1].type == 3 and ops[1].mem.base:
                    base = registers.get(insn.reg_name(ops[1].mem.base))
                    if base is not None:
                        address = base + ops[1].mem.disp
                store_hits.append({"at": insn.address, "reg": source,
                                   "value": hex(value),
                                   "name": LITERALS[value],
                                   "address": hex(address) if address else None})

    monitor_seen = (any(hit["name"] == "monitor-base" for hit in literal_hits)
                    or bool(branch_targets)
                    or any(hit["name"] == "monitor-base" for hit in indirect_hits)
                    or any(hit["name"] == "monitor-base" for hit in store_hits))
    if any(hit["name"] == "monitor-base" for hit in indirect_hits):
        verdict = "monitor-used-in-branch"
    elif any(hit["name"] == "monitor-base" for hit in store_hits):
        verdict = "monitor-stored"
    elif monitor_seen:
        verdict = "monitor-referenced"
    else:
        verdict = "incomplete"

    report = {
        "schema": "h700-stock-spl2-audit/v1",
        "component": {
            "offset": hex(args.offset),
            "size": COMPONENT_SIZE,
            "vma": hex(COMPONENT_VMA),
            "tag": comp[0x14:0x18].decode("latin-1"),
            "entry_branch_offset": branch_offset,
            "declared_size": hex(declared),
        },
        "literal_hits": literal_hits,
        "constant_sites": constant_sites,
        "store_hits": store_hits,
        "indirect_hits": indirect_hits,
        "msr_sites": msr_sites,
        "mrs_sites": mrs_sites,
        "load_table_candidates": load_tables,
        "monitor_branch_targets": branch_targets,
        "rmr_el3_sites": [hex(site) for site in rmr_sites],
        "monitor_referenced": monitor_seen,
        "verdict": verdict,
        "errors": [],
        "produces_image": False,
        "installable": False,
    }

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")
    print(json.dumps(report, indent=2, sort_keys=True))

    if not monitor_seen:
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
