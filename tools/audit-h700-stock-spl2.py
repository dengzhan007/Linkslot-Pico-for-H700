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
COMPONENT_VMA = 0x50000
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

    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    branch_targets = []
    rmr_sites = []
    for insn in engine.disasm(comp[A64_OFFSET:], COMPONENT_VMA + A64_OFFSET):
        if insn.mnemonic in ("b", "bl") and insn.op_str.startswith("#"):
            try:
                target = int(insn.op_str[1:], 0)
            except ValueError:
                continue
            if MONITOR_BASE <= target < MONITOR_END:
                branch_targets.append({"at": insn.address, "to": hex(target)})
        if insn.mnemonic == "msr" and "S3_0_C12_C12_6" in insn.op_str:
            rmr_sites.append(insn.address)

    monitor_seen = (any(hit["name"] == "monitor-base" for hit in literal_hits)
                    or bool(branch_targets))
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
        "monitor_branch_targets": branch_targets,
        "rmr_el3_sites": [hex(site) for site in rmr_sites],
        "monitor_referenced": monitor_seen,
        "verdict": "monitor-referenced" if monitor_seen else "incomplete",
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
