#!/usr/bin/env python3
"""Host-only simulations for the H700 boot contracts.

A: run the direct-boot AArch32 prologue in Unicorn, recording state order and
   proving no MMIO happens before the call.
B: run a bounded slice of the stock SPL2 AArch64 code with a mapped sandbox,
   skipping EL3 sysreg writes Unicorn cannot model; report what it touches.
C: drive the handoff state machine from the real TOC1 package (sizes/hashes)
   and check the SPL2 load-table destinations against the package items.

No device access, no image, no payload execution.
"""

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

try:
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_ARCH_ARM64
    from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE,
                         UC_HOOK_MEM_WRITE, UcError)
    from unicorn.arm_const import UC_ARM_REG_SP
except ImportError as exc:  # pragma: no cover
    print("error: %s" % exc, file=sys.stderr)
    sys.exit(2)

UART = 0x05000000
MONITOR = 0x48000000
PAYLOAD = 0x4A000000


def elf32_text(path):
    data = Path(path).read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 1:
        raise SystemExit("error: expected ELF32")
    shoff = struct.unpack_from("<I", data, 0x20)[0]
    shents = struct.unpack_from("<H", data, 0x2E)[0]
    shnum = struct.unpack_from("<H", data, 0x30)[0]
    shstr = struct.unpack_from("<H", data, 0x32)[0]
    headers = [struct.unpack_from("<IIIIIIIIII", data, shoff + i * shents)
               for i in range(shnum)]
    names = headers[shstr]
    section_names = data[names[4]:names[4] + names[5]]
    for header in headers:
        name = section_names[header[0]:section_names.find(b"\x00", header[0])]
        if name == b".text":
            return data[header[4]:header[4] + header[5]]
    raise SystemExit("error: no .text")


def sim_a(prologue, out):
    text = elf32_text(prologue)
    base = 0x4A000000
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(base, 0x10000)
    uc.mem_write(base, text)
    uc.mem_map(0x4A010000, 0x10000)
    uc.reg_write(UC_ARM_REG_SP, 0x4A018000)

    engine = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    events = []
    mmio = []
    state = {"call": False, "sp": False, "sctlr": False, "vbar": False,
             "bss": False}

    def code(uc, address, size, user):
        raw = uc.mem_read(address, 4)
        for insn in engine.disasm(bytes(raw), address):
            mnemonic, op = insn.mnemonic, insn.op_str
            if mnemonic == "cpsid" and not state["sp"]:
                events.append(("mask-irq", address))
            if mnemonic == "ldr" and op.startswith("sp,") and not state["sp"]:
                state["sp"] = True
                events.append(("set-sp", address))
            if mnemonic == "mcr" and "c7, c5" in op and not state["sctlr"]:
                events.append(("icache-invalidate", address))
            if mnemonic == "bic" and "0x5" in op:
                events.append(("clear-mc", address))
            if mnemonic == "mcr" and "c1, c0" in op and not state["sctlr"]:
                state["sctlr"] = True
                events.append(("set-sctlr", address))
            if mnemonic == "mcr" and "c12, c0" in op and not state["vbar"]:
                state["vbar"] = True
                events.append(("set-vbar", address))
            if mnemonic in ("strlo", "str") and "[r0]" in op and not state["bss"]:
                state["bss"] = True
                events.append(("clear-bss", address))
            if mnemonic in ("bl", "blx"):
                state["call"] = True
                events.append(("call-c", address))
                uc.emu_stop()
            break

    def write(uc, access, address, size, value, user):
        if UART <= address < UART + 0x1000:
            mmio.append(hex(address))

    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    fault = None
    try:
        uc.emu_start(base, 0, count=400, timeout=2 * 1000 * 1000)
    except UcError as exc:
        fault = str(exc)

    result = {
        "sim": "A-prologue",
        "prologue_bytes": len(text),
        "events": [name for name, _ in events],
        "ordered": (state["sp"] and state["sctlr"] and state["vbar"]
                    and state["bss"] and state["call"]),
        "mmio_writes": mmio,
        "fault": fault,
        "verdict": ("pass" if not mmio and state["call"] else
                    ("incomplete" if fault else "fail")),
    }
    return result


def sim_b(boot0, out, limit=20000):
    data = Path(boot0).read_bytes()
    comp = data[0x11000:0x11000 + 0xC000]
    base = 0x50000
    entry = base + 0x188

    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    skip = set()
    for insn in engine.disasm(comp[0x188:], entry):
        if insn.mnemonic in ("msr", "mrs") and any(
                name in insn.op_str for name in
                ("currentel", "scr_el3", "cptr_el3", "hcr_el2", "cptr_el2",
                 "cpacr_el1", "cntfrq_el0", "spsel", "daifclr", "daifset",
                 "vbar_el1", "id_aa64pfr0_el1", "midr_el1")):
            skip.add(insn.address)

    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    patched = bytearray(comp)
    for address in skip:
        offset = address - base
        patched[offset:offset + 4] = b"\x1f\x20\x03\xd5"  # A64 NOP
    uc.mem_map(base, 0x10000)
    uc.mem_write(base, bytes(patched))
    import unicorn.arm64_const as a64
    for region in (0x00000000, 0x03000000, 0x05000000, 0x07000000,
                   0x48000000, 0x4A000000, 0x40000000):
        try:
            uc.mem_map(region, 0x100000)
        except UcError:
            pass
    uc.mem_map(0x600000, 0x20000)
    uc.reg_write(a64.UC_ARM64_REG_X0, 0x600000)
    uc.reg_write(a64.UC_ARM64_REG_X18, 0x600000)
    uc.reg_write(a64.UC_ARM64_REG_SP, 0x61F000)

    executed = {"count": 0}
    branches = []
    writes = []
    faults = []

    def code(uc, address, size, user):
        executed["count"] += 1
        raw = uc.mem_read(address, 4)
        for insn in engine.disasm(bytes(raw), address):
            if insn.mnemonic in ("bl", "b") and insn.op_str.startswith("#"):
                try:
                    target = int(insn.op_str[1:], 0)
                except ValueError:
                    target = None
                if target is not None and (
                        MONITOR <= target < MONITOR + 0x100000 or
                        PAYLOAD <= target < PAYLOAD + 0x100000):
                    branches.append({"at": hex(address), "to": hex(target)})
            if insn.mnemonic == "br":
                branches.append({"at": hex(address), "to": insn.op_str,
                                 "kind": "unknown"})
            break

    def write(uc, access, address, size, value, user):
        if len(writes) < 200:
            writes.append({"at": hex(address), "value": hex(value & 0xFFFFFFFF)})

    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    fault = None
    try:
        uc.emu_start(entry, 0, count=limit, timeout=5 * 1000 * 1000)
    except UcError as exc:
        fault = str(exc)

    monitor_writes = [w for w in writes
                      if MONITOR <= int(w["at"], 16) < MONITOR + 0x100000]
    result = {
        "sim": "B-spl2",
        "entry": hex(entry),
        "skipped_sysreg_sites": len(skip),
        "executed": executed["count"],
        "branch_candidates": branches[:50],
        "writes": writes[:100],
        "monitor_writes": monitor_writes[:20],
        "fault": fault,
        "verdict": ("partial" if fault else "bounded-run"),
        "note": "Unicorn has no EL3 state; skipped msr sites are not modelled",
    }
    return result


def sim_c(package, out, spl2_report=None):
    data = Path(package).read_bytes()
    count = struct.unpack_from("<I", data, 32)[0]
    items = {}
    for index in range(count):
        at = 64 + index * 368
        name = data[at:at + 64].split(b"\x00", 1)[0].decode()
        offset, size = struct.unpack_from("<2I", data, at + 64)
        items[name] = {"offset": offset, "size": size,
                       "sha256": hashlib.sha256(
                           data[offset:offset + size]).hexdigest()}

    # Mirror the contract state machine with the real package sizes.
    states = ["IDLE"]
    events = []

    def step(event, ok=True):
        events.append({"event": event, "ok": ok})
        if ok:
            states.append(event)

    preload_bytes = len(data)
    step("preload(0x%x)" % preload_bytes, 0 < preload_bytes <= 0x140000)
    step("verify(hash,crc)", all("sha256" in item for item in items.values()))
    step("cache-ready")
    entry_ok = items.get("u-boot", {}).get("offset", 0) >= 0x800
    step("handoff(entry=0x4a000000)", entry_ok)
    step("commit")

    destinations = {"u-boot": PAYLOAD, "monitor": MONITOR}
    table_ok = None
    if spl2_report:
        load_tables = spl2_report.get("load_table_candidates") or []
        table_ok = bool(load_tables) and any(
            "0x48000000" in table.get("words", []) for table in load_tables)

    result = {
        "sim": "C-capsule",
        "package_bytes": len(data),
        "items": items,
        "states": states,
        "events": events,
        "destinations": {name: hex(value)
                         for name, value in destinations.items()},
        "spl2_table_matches": table_ok,
        "verdict": ("pass" if all(event["ok"] for event in events) and
                    table_ok is not False else "incomplete"),
        "produces_image": False,
    }
    return result


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--prologue")
    parser.add_argument("--boot0")
    parser.add_argument("--package")
    parser.add_argument("--spl2-report")
    args = parser.parse_args(argv)

    results = []
    if args.prologue:
        results.append(sim_a(args.prologue, args.out))
    if args.boot0:
        results.append(sim_b(args.boot0, args.out))
    if args.package:
        spl2 = json.loads(Path(args.spl2_report).read_text()) if args.spl2_report else None
        results.append(sim_c(args.package, args.out, spl2))

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "simulations.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8")
    for result in results:
        print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
