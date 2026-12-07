#!/usr/bin/env python3
"""Build and check the H700 second-stage manifest.

The 32 KiB BL33 slot and the second-stage payload are two different build
products with two different memory contracts. This tool reads the linked ELF
and emits one manifest that states, in machine-checkable form, what the image
claims:

  * entry point
  * allocated section ranges (load span)
  * BSS and stack top
  * the window the image is allowed to occupy
  * whether any allocated byte overlaps the 32 KiB BL33 extent
  * the Linkslot baseline pin the image was built against

It never approves memory. `memory_layout_approved` is hard-coded false: a
passing manifest says "the image is internally consistent", not "this DRAM
belongs to us".
"""

import argparse
import json
import struct
import sys

BL33_BASE = 0x4A000000
BL33_BYTES = 0x8000

SHF_WRITE = 0x1
SHF_ALLOC = 0x2
SHT_NOBITS = 8
SHT_SYMTAB = 2

EHDR32 = struct.Struct("<16sHHIIIIIHHHHHH")
SHDR32 = struct.Struct("<IIIIIIIIII")
SYM32 = struct.Struct("<IIIBBH")


class ElfError(Exception):
    pass


def parse_elf(path):
    with open(path, "rb") as handle:
        data = handle.read()
    if len(data) < EHDR32.size or data[:4] != b"\x7fELF":
        raise ElfError("not an ELF file: %s" % path)
    if data[4] != 1 or data[5] != 1:
        raise ElfError("expected a 32-bit little-endian ELF: %s" % path)

    fields = EHDR32.unpack_from(data, 0)
    entry = fields[4]
    shoff = fields[6]
    shentsize = fields[11]
    shnum = fields[12]
    shstrndx = fields[13]
    if shentsize != SHDR32.size or shnum == 0 or shoff == 0:
        raise ElfError("no usable section table in %s" % path)

    headers = []
    for index in range(shnum):
        headers.append(SHDR32.unpack_from(data, shoff + index * shentsize))
    if shstrndx >= shnum:
        raise ElfError("bad section-name table index")

    names_off = headers[shstrndx][4]
    names_size = headers[shstrndx][5]
    names = data[names_off:names_off + names_size]

    def cstr(table, offset):
        end = table.find(b"\x00", offset)
        if end < 0:
            end = len(table)
        return table[offset:end].decode("utf-8", "replace")

    sections = []
    for header in headers:
        name = cstr(names, header[0])
        sections.append({
            "name": name,
            "type": header[1],
            "flags": header[2],
            "addr": header[3],
            "offset": header[4],
            "size": header[5],
            "link": header[6],
            "entsize": header[9],
        })

    symbols = {}
    for section in sections:
        if section["type"] != SHT_SYMTAB or section["entsize"] != SYM32.size:
            continue
        strtab = sections[section["link"]]
        strings = data[strtab["offset"]:strtab["offset"] + strtab["size"]]
        count = section["size"] // SYM32.size
        for index in range(count):
            sym = SYM32.unpack_from(data, section["offset"] + index * SYM32.size)
            name = cstr(strings, sym[0])
            if name:
                symbols[name] = sym[1]

    return {"entry": entry, "sections": sections, "symbols": symbols}


def allocated_span(sections):
    spans = [(s["addr"], s["addr"] + s["size"])
             for s in sections
             if (s["flags"] & SHF_ALLOC) and s["type"] != SHT_NOBITS and s["size"]]
    if not spans:
        return 0, 0
    return min(a for a, _ in spans), max(b for _, b in spans)


def bss_span(sections):
    spans = [(s["addr"], s["addr"] + s["size"])
             for s in sections
             if (s["flags"] & SHF_ALLOC) and s["type"] == SHT_NOBITS and s["size"]]
    if not spans:
        return None
    return min(a for a, _ in spans), max(b for _, b in spans)


def evaluate(elf, window_base, window_bytes, expected_entry, pin,
             check_overlap=True):
    errors = []

    if elf["entry"] != expected_entry:
        errors.append("entry 0x%08x is not 0x%08x" % (elf["entry"], expected_entry))

    start, end = allocated_span(elf["sections"])
    if start == 0 and end == 0:
        errors.append("no allocated sections in the ELF")
    if start < window_base:
        errors.append("load start 0x%08x is below the window 0x%08x"
                      % (start, window_base))
    if end > window_base + window_bytes:
        errors.append("load end 0x%08x exceeds the window 0x%08x"
                      % (end, window_base + window_bytes))

    bl33_end = BL33_BASE + BL33_BYTES
    if check_overlap and start < bl33_end and end > BL33_BASE:
        errors.append("allocated range [0x%08x,0x%08x) overlaps the BL33 extent"
                      % (start, end))

    bss = bss_span(elf["sections"])
    if bss and bss[1] > window_base + window_bytes:
        errors.append("BSS end 0x%08x exceeds the window" % bss[1])

    stack = elf["symbols"].get("h700_shim_stack_top")
    if stack is None:
        errors.append("h700_shim_stack_top is missing")
    elif stack > window_base + window_bytes:
        errors.append("stack top 0x%08x exceeds the window" % stack)

    if not (isinstance(pin, dict) and pin):
        errors.append("baseline pin is missing")
    elif len(pin.get("sha", "")) != 40:
        errors.append("baseline pin is not a 40-character SHA: %r" % pin.get("sha"))

    manifest = {
        "schema": "h700-second-stage-manifest/v1",
        "elf": None,
        "entry": "0x%08x" % elf["entry"],
        "sections": [
            {
                "name": s["name"],
                "addr": "0x%08x" % s["addr"],
                "size": s["size"],
                "alloc": bool(s["flags"] & SHF_ALLOC),
                "nobits": s["type"] == SHT_NOBITS,
            }
            for s in elf["sections"]
            if s["size"] and (s["flags"] & SHF_ALLOC)
        ],
        "load": {"base": "0x%08x" % start, "end": "0x%08x" % end},
        "bss": None if not bss else {"base": "0x%08x" % bss[0],
                                     "end": "0x%08x" % bss[1]},
        "stack_top": None if stack is None else "0x%08x" % stack,
        "window": {"base": "0x%08x" % window_base, "bytes": window_bytes},
        "bl33_extent": {"base": "0x%08x" % BL33_BASE, "bytes": BL33_BYTES},
        "pin": pin,
        "memory_layout_approved": False,
        "errors": errors,
    }
    return errors, manifest


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf", required=True)
    parser.add_argument("--window-base", default="0x50000000")
    parser.add_argument("--window-bytes", default="0x200000")
    parser.add_argument("--expect-entry", default="0x50000000")
    parser.add_argument("--bl33", action="store_true",
                        help="evaluate the BL33 image itself: its window is the slot")
    parser.add_argument("--pin-file", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    if args.bl33:
        args.window_base = "0x4a000000"
        args.window_bytes = "0x8000"
        args.expect_entry = "0x4a000000"

    base = int(args.window_base, 0)
    size = int(args.window_bytes, 0)
    entry = int(args.expect_entry, 0)

    try:
        pin_sha = open(args.pin_file, "r", encoding="utf-8").read().strip()
    except OSError as exc:
        print("error: cannot read the pin file: %s" % exc, file=sys.stderr)
        return 2

    try:
        elf = parse_elf(args.elf)
    except (OSError, ElfError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    errors, manifest = evaluate(elf, base, size, entry, {"sha": pin_sha},
                                check_overlap=not args.bl33)
    manifest["elf"] = args.elf

    if errors:
        for message in errors:
            print("FAIL: %s" % message, file=sys.stderr)
        code = 4
        if any("entry" in m for m in errors):
            code = 3
        elif any("pin" in m for m in errors):
            code = 7
        elif any("overlap" in m for m in errors):
            code = 5
        elif any("stack" in m or "BSS" in m for m in errors):
            code = 6
    else:
        code = 0

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2, sort_keys=True)
            handle.write("\n")

    print(json.dumps(manifest, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
