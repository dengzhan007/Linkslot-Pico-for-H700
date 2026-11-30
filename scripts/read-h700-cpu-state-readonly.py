#!/usr/bin/env python3
"""Read-only H700 CPU reset/status/RVBAR snapshot for a trusted Linux environment.

Reads only documented candidate CPUCFG/SYS_CFG words via O_RDONLY + pread.
Never writes MMIO, maps /dev/mem writable, or attempts fallback access methods.
Address semantics are family/source-derived candidates; output is evidence, not
proof that H700 aliases match the H616 reference map.
"""
from __future__ import annotations
import argparse
import json
import os
import struct
import sys

REGISTERS = {
    "SYS_CFG_VER_REG": 0x03000024,
    "C0_RST_CTRL": 0x09010000,
    "C0_CPU_STATUS": 0x09010080,
    "DBG_REG0": 0x090100C0,
    "DBG_REG1": 0x090100C4,
}
RVBAR_BANKS = {
    "primary_09010040": 0x09010040,
    "alternate_08100040": 0x08100040,
}

def read_words(device: str = "/dev/mem", opener=os.open, preader=os.pread, closer=os.close) -> dict:
    if not hasattr(os, "pread"):
        raise OSError("os.pread unavailable; refusing mmap or alternate access")
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        raise PermissionError("root required for read-only /dev/mem access")
    fd = opener(device, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
    result = {}
    try:
        addresses = dict(REGISTERS)
        for bank_name, base in RVBAR_BANKS.items():
            for core in range(4):
                addresses["%s_RVBAR%d_LO" % (bank_name, core)] = base + core * 8
                addresses["%s_RVBAR%d_HI" % (bank_name, core)] = base + core * 8 + 4
        for name, address in addresses.items():
            raw = preader(fd, 4, address)
            if len(raw) != 4:
                result[name] = {"address": "0x%08x" % address, "status": "SHORT_READ", "bytes": len(raw)}
            else:
                result[name] = {"address": "0x%08x" % address, "status": "READ_OK",
                                "value": "0x%08x" % struct.unpack("<I", raw)[0]}
    finally:
        closer(fd)
    return result

def classify_selector(registers: dict) -> dict:
    item = registers.get("SYS_CFG_VER_REG", {})
    if item.get("status") != "READ_OK":
        return {"status": "UNKNOWN_READ_FAILED"}
    raw = int(item["value"], 16)
    selector = raw & 7
    spl_base = 0x08100040 if selector == 2 else 0x09010040
    bl31_base = 0x09010040 if selector == 0 else 0x08100040
    return {"status": "READ_OK", "selector_low3": selector,
            "spl_rvbar_base": "0x%08x" % spl_base,
            "bl31_psci_rvbar_base": "0x%08x" % bl31_base,
            "rules_match": spl_base == bl31_base}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="/dev/mem")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        registers = read_words(args.device)
    except (OSError, PermissionError) as exc:
        print("ERROR: read-only CPU register capture failed: %s" % exc, file=sys.stderr)
        return 2
    result = {
        "schema": "h700-cpu-state-readonly-v1",
        "read_method": "O_RDONLY + one 32-bit pread per register",
        "registers": registers,
        "rvbar_selector_analysis": classify_selector(registers),
        "mmio_writes_performed": False,
        "writable_mapping_used": False,
        "fallback_access_attempted": False,
        "scope_note": "Linux-time snapshot only; does not prove the earlier pre-BL33 reset state. H700 register aliases require silicon confirmation.",
    }
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print("H700 CPU state (read-only; Linux-time snapshot)")
        for name, item in registers.items():
            print("%s %s %s" % (name, item["address"], item.get("value", item["status"])))
        analysis = result["rvbar_selector_analysis"]
        print("RVBAR selector: %s" % analysis)
        print("MMIO writes: no; writable mapping: no; fallback: no")
        print(result["scope_note"])
    return 0 if all(v.get("status") == "READ_OK" for v in registers.values()) else 3

if __name__ == "__main__":
    raise SystemExit(main())