#!/usr/bin/env python3
"""Audit a built SPL ELF/map against the P2 gates.

Two modes:

  baseline  the pinned upstream defconfig SPL. Checks ELF identity, entry,
            size gates and reports direct/indirect branch counts. It makes no
            claim about the BaseOS handoff.
  direct    a build that is supposed to carry the direct EL3->AArch32 handoff.
            Requires the `baseos_direct_handoff` symbol and a direct call to
            it; unresolved indirect branches make the verdict `incomplete`.

Exit codes:
  2 bad input
  3 a size or identity gate failed
  5 the requested proof is not present (verdict incomplete)
"""

import argparse
import json
import re
import struct
import sys

try:
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
except ImportError:  # pragma: no cover
    print("error: capstone is not installed", file=sys.stderr)
    sys.exit(2)

CODE_LIMIT = 0x2C000
BSS_END_LIMIT = 0x34000


def load_elf(path):
    data = open(path, "rb").read()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError("expected a little-endian ELF64")
    if struct.unpack_from("<H", data, 0x12)[0] != 0xB7:
        raise ValueError("expected AArch64")
    e_entry = struct.unpack_from("<Q", data, 0x18)[0]
    e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
    e_shentsize = struct.unpack_from("<H", data, 0x3A)[0]
    e_shnum = struct.unpack_from("<H", data, 0x3C)[0]
    e_shstrndx = struct.unpack_from("<H", data, 0x3E)[0]
    headers = []
    for index in range(e_shnum):
        headers.append(struct.unpack_from("<IIQQQQIIQQ", data,
                                          e_shoff + index * e_shentsize))
    names = headers[e_shstrndx]
    shstr = data[names[4]:names[4] + names[5]]

    def name_of(header):
        start = header[0]
        return shstr[start:shstr.find(b"\x00", start)].decode()

    text = None
    execs = []
    extents = []
    e_phoff = struct.unpack_from("<Q", data, 0x20)[0]
    e_phentsize = struct.unpack_from("<H", data, 0x36)[0]
    e_phnum = struct.unpack_from("<H", data, 0x38)[0]
    for index in range(e_phnum):
        fields = struct.unpack_from("<IIQQQQQQ", data,
                                    e_phoff + index * e_phentsize)
        p_type, p_flags, p_offset, p_vaddr, _paddr, p_filesz = fields[:6]
        if p_type == 1 and p_flags & 1 and p_filesz:
            execs.append((data[p_offset:p_offset + p_filesz], p_vaddr))
    for header in headers:
        name = name_of(header)
        flags = header[2]
        section_type = header[1]
        if flags & 0x2 and section_type != 8:  # SHF_ALLOC, not SHT_NOBITS
            extents.append((header[3], header[5]))
        if flags & 0x4 and section_type != 8 and not execs:  # SHF_EXECINSTR
            execs.append((data[header[4]:header[4] + header[5]], header[3]))
        if name == ".text":
            text = (data[header[4]:header[4] + header[5]], header[3])
    if text is None:
        raise ValueError("no .text section")
    return data, e_entry, execs, extents


def load_map(path):
    symbols = {}
    pattern = re.compile(r"^\s*0x([0-9a-fA-F]+)\s+([A-Za-z_.$][\w.$]*)")
    for line in open(path, encoding="utf-8", errors="replace"):
        match = pattern.match(line)
        if match:
            symbols.setdefault(match.group(2), int(match.group(1), 16))
    if not symbols:
        raise ValueError("no '0xADDR symbol' lines in map")
    return symbols


def load_config(path):
    values = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("CONFIG_") and "=" in line:
            key, value = line.rstrip("\n").split("=", 1)
            values[key] = value
    return values


def nearest(symbols, address):
    best = None
    for name, value in symbols.items():
        if value <= address and (best is None or value > symbols[best]):
            best = name
    return best


def instructions_at(execs, engine, address, limit):
    for text, base in execs:
        if base <= address < base + len(text):
            found = []
            for insn in engine.disasm(text[address - base:], address):
                found.append(insn)
                if len(found) >= limit:
                    break
            return found
    return []


def collect_instructions(execs, engine):
    insns = []
    by_addr = {}
    for text, base in execs:
        offset = 0
        while offset < len(text):
            consumed = 0
            for insn in engine.disasm(text[offset:], base + offset):
                consumed += insn.size
                insns.append(insn)
                by_addr[insn.address] = insn
            offset += consumed if consumed else 4
    return insns, by_addr


def branch_target(insn):
    for token in reversed(insn.op_str.replace(",", " ").split()):
        if token.startswith("#"):
            try:
                return int(token[1:], 0)
            except ValueError:
                return None
    return None


def cfg_checks(insns, by_addr, entry, symbols):
    index = {insn.address: i for i, insn in enumerate(insns)}
    def successors(insn):
        nxt = insn.address + insn.size
        mnemonic = insn.mnemonic
        if mnemonic == "b":
            target = branch_target(insn)
            return [target] if target is not None else []
        if mnemonic.startswith("b.") or mnemonic in (
                "cbz", "cbnz", "tbz", "tbnz", "bl"):
            target = branch_target(insn)
            return [target, nxt] if target is not None else [nxt]
        if mnemonic == "ret":
            return []
        if mnemonic in ("br", "blr"):
            return [nxt] if mnemonic == "blr" else []
        return [nxt]

    reachable = set()
    queue = [entry]
    while queue:
        address = queue.pop()
        if address in reachable or address not in by_addr:
            continue
        reachable.add(address)
        for target in successors(by_addr[address]):
            if target in by_addr:
                queue.append(target)

    vendor = symbols.get("baseos_vendor_handoff")
    adapter = symbols.get("baseos_direct_handoff")
    vendor_calls = []
    vendor_indirect = []
    if vendor is not None and adapter is not None:
        for address in sorted(reachable):
            insn = by_addr[address]
            if insn.mnemonic in ("b", "bl") \
                    and branch_target(insn) == adapter:
                if nearest(symbols, address) == "baseos_vendor_handoff":
                    vendor_calls.append(address)
            if insn.mnemonic in ("br", "blr"):
                if nearest(symbols, address) == "baseos_vendor_handoff":
                    i = index.get(address, 0)
                    context = " ; ".join(
                        "%s %s" % (prev.mnemonic, prev.op_str)
                        for prev in insns[max(0, i - 4):i])
                    vendor_indirect.append("%s %s %s | %s" % (
                        hex(address), insn.mnemonic, insn.op_str, context))
        if vendor_calls:
            vendor_indirect = [entry for entry in vendor_indirect
                               if int(entry.split()[0], 0) < vendor_calls[0]]

    return {
        "reachable": len(reachable),
        "vendor_reachable": vendor in reachable if vendor is not None else False,
        "adapter_call_sites": [hex(a) for a in vendor_calls],
        "vendor_indirect_before_call": vendor_indirect,
    }


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf", required=True)
    parser.add_argument("--map", required=True)
    parser.add_argument("--config")
    parser.add_argument("--mode", choices=["baseline", "direct"], default="baseline")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    errors = []
    incomplete = []

    data, entry, execs, extents = load_elf(args.elf)
    symbols = load_map(args.map)
    config = load_config(args.config) if args.config else {}

    high = max(base + size for base, size in extents) if extents else 0
    low = min(base for base, size in extents) if extents else 0
    code_bytes = high - low

    if code_bytes <= 0:
        errors.append("ELF has no allocated extents")
    if code_bytes > CODE_LIMIT:
        errors.append("allocated image is %#x bytes, over the %#x code limit"
                      % (code_bytes, CODE_LIMIT))

    bss_start = symbols.get("__bss_start")
    bss_end = symbols.get("__bss_end")
    if bss_start is None or bss_end is None:
        incomplete.append("map has no __bss_start/__bss_end")
    else:
        bss_gate = config.get("CONFIG_SPL_BSS_START_ADDR")
        if bss_gate not in (None, "0x30000", "196608"):
            incomplete.append("BSS base %s is not the audited 0x30000 layout"
                              % bss_gate)
        elif bss_end > BSS_END_LIMIT:
            errors.append("BSS ends at %#x, over the %#x limit"
                          % (bss_end, BSS_END_LIMIT))

    start_symbol = symbols.get("_start", symbols.get("__start"))
    if start_symbol is not None and start_symbol != entry:
        errors.append("ELF entry %#x does not match _start %#x"
                      % (entry, start_symbol))

    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    calls = {"bl": 0, "blr": 0, "br": 0, "b": 0}
    indirect_sites = []
    handoff_call = False
    direct_handoff = symbols.get("baseos_direct_handoff")
    for text, text_addr in execs:
        offset = 0
        while offset < len(text):
            consumed = 0
            for insn in engine.disasm(text[offset:], text_addr + offset):
                consumed += insn.size
                mnemonic = insn.mnemonic
                if mnemonic not in calls:
                    continue
                calls[mnemonic] += 1
                if mnemonic in ("blr", "br"):
                    indirect_sites.append({"at": insn.address,
                                           "kind": mnemonic,
                                           "operand": insn.op_str})
                    continue
                if mnemonic.startswith("b") and insn.op_str.startswith("#"):
                    try:
                        target = int(insn.op_str[1:], 0)
                    except ValueError:
                        continue
                    if direct_handoff is not None and target == direct_handoff:
                        handoff_call = True
            offset += consumed if consumed else 4

    if args.mode == "direct":
        if direct_handoff is None:
            incomplete.append("no baseos_direct_handoff symbol in the build")
        elif not handoff_call:
            incomplete.append("no direct call to baseos_direct_handoff")

        entry_stub = symbols.get("h700_el3_enter_a32")
        adapter_call = False
        stub_verified = False
        stub_detail = []
        if entry_stub is None:
            incomplete.append("no h700_el3_enter_a32 symbol in the build")
        elif direct_handoff is not None:
            for insn in instructions_at(execs, engine, direct_handoff, 8):
                if insn.mnemonic in ("b", "bl") \
                        and insn.op_str.startswith("#"):
                    adapter_call = int(insn.op_str[1:], 0) == entry_stub
                    break
                if insn.mnemonic in ("br", "blr"):
                    break
            if not adapter_call:
                incomplete.append(
                    "baseos_direct_handoff does not branch to h700_el3_enter_a32")

            expected = [
                ("msr", "vbar_el1, x1"),
                ("mov", "x2, #0x31"),
                ("msr", "scr_el3, x2"),
                ("mov", "x2, #0x1d3"),
                ("msr", "spsr_el3, x2"),
                ("msr", "elr_el3, x0"),
                ("dsb", "sy"),
                ("isb", ""),
                ("eret", ""),
            ]
            stub = instructions_at(execs, engine, entry_stub, len(expected))
            stub_detail = [(i.mnemonic, " ".join(i.op_str.split()))
                           for i in stub[:len(expected)]]
            if stub_detail != expected:
                incomplete.append("h700_el3_enter_a32 machine code differs: %r"
                                  % (stub_detail,))
            else:
                stub_verified = True

        insns, by_addr = collect_instructions(execs, engine)
        cfg = cfg_checks(insns, by_addr, entry, symbols)
        if not cfg["vendor_reachable"]:
            incomplete.append("CFG: baseos_vendor_handoff unreachable from entry")
        sites = cfg["adapter_call_sites"]
        if len(sites) != 1:
            incomplete.append(
                "CFG: expected one reachable direct call to handoff, found %d"
                % len(sites))
        if cfg["vendor_indirect_before_call"]:
            incomplete.append(
                "CFG: unresolved indirect branch before handoff: %s"
                % ", ".join(cfg["vendor_indirect_before_call"]))
    else:
        cfg = {}

    report = {
        "schema": "h700-spl-elf-audit/v1",
        "mode": args.mode,
        "verdict": ("rejected" if errors else
                    ("incomplete" if incomplete else "checked")),
        "elf": {"entry": hex(entry), "low": hex(low), "high": hex(high),
                "code_bytes": code_bytes},
        "bss": {"start": hex(bss_start) if bss_start is not None else None,
                "end": hex(bss_end) if bss_end is not None else None,
                "limit": hex(BSS_END_LIMIT)},
        "config": {k: config.get(k) for k in
                   ("CONFIG_SPL_TEXT_BASE", "CONFIG_SPL_MAX_SIZE",
                    "CONFIG_SPL_BSS_START_ADDR", "CONFIG_SPL_BSS_MAX_SIZE")},
        "branches": calls,
        "indirect_sites": indirect_sites[:200],
        "handoff_call": handoff_call,
        "handoff_addr": hex(direct_handoff) if direct_handoff is not None else None,
        "entry_stub": hex(symbols["h700_el3_enter_a32"])
        if "h700_el3_enter_a32" in symbols else None,
        "adapter_call": adapter_call if args.mode == "direct" else None,
        "stub_verified": stub_verified if args.mode == "direct" else None,
        "stub_sequence": stub_detail if args.mode == "direct" else [],
        "cfg": cfg,
        "errors": errors,
        "incomplete": incomplete,
        "produces_image": False,
        "installable": False,
    }

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")
    print(json.dumps(report, indent=2, sort_keys=True))

    if errors:
        return 3
    if incomplete:
        return 5
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as exc:  # parse/shape failure, distinct from gate failure
        print("error: %s" % exc, file=sys.stderr)
        sys.exit(2)
