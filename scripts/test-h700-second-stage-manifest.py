#!/usr/bin/env python3
"""Unit tests for the second-stage manifest checks.

Synthetic ELF32 files are built here so the checks can run on any host,
without an ARM toolchain. The real build is exercised by
scripts/build-h700-second-stage.sh in CI.
"""

import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.normpath(os.path.join(HERE, "..", "tools",
                                     "h700-second-stage-manifest.py"))

SHF_WRITE = 0x1
SHF_ALLOC = 0x2
SHF_EXEC = 0x4
SHT_PROGBITS = 1
SHT_SYMTAB = 2
SHT_STRTAB = 3
SHT_NOBITS = 8

EHDR = struct.Struct("<16sHHIIIIIHHHHHH")
SHDR = struct.Struct("<IIIIIIIIII")
SYM = struct.Struct("<IIIBBH")

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def build_elf(entry, text_addr, text_size, bss_addr, bss_size, stack_top):
    shstr = b"\x00.text\x00.bss\x00.shstrtab\x00.symtab\x00.strtab\x00"
    names = {
        ".text": shstr.index(b".text"),
        ".bss": shstr.index(b".bss"),
        ".shstrtab": shstr.index(b".shstrtab"),
        ".symtab": shstr.index(b".symtab"),
        ".strtab": shstr.index(b".strtab"),
    }
    strtab = b"\x00h700_shim_stack_top\x00_end\x00"
    sym_names = {
        "h700_shim_stack_top": strtab.index(b"h700_shim_stack_top"),
        "_end": strtab.index(b"_end"),
    }

    text = b"\xaa" * text_size
    body = bytearray()
    offsets = {}

    def place(blob, align=4):
        while len(body) % align:
            body.append(0)
        offsets_len = len(body)
        body.extend(blob)
        return offsets_len

    text_off = place(text)
    shstr_off = place(shstr)
    strtab_off = place(strtab)
    syms = [(0, 0, 0, 0, 0, 0),
            (sym_names["h700_shim_stack_top"], stack_top, 0, 0x12, 0, 1),
            (sym_names["_end"], bss_addr + bss_size, 0, 0x11, 0, 1)]
    symtab = b"".join(SYM.pack(*s) for s in syms)
    sym_off = place(symtab)

    sections = [
        (0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        (names[".text"], SHT_PROGBITS, SHF_ALLOC | SHF_EXEC, text_addr,
         text_off, text_size, 0, 0, 4, 0),
        (names[".bss"], SHT_NOBITS, SHF_ALLOC | SHF_WRITE, bss_addr,
         0, bss_size, 0, 0, 4, 0),
        (names[".shstrtab"], SHT_STRTAB, 0, 0, shstr_off, len(shstr), 0, 0, 1, 0),
        (names[".symtab"], SHT_SYMTAB, 0, 0, sym_off, len(symtab), 5, 1, 4, SYM.size),
        (names[".strtab"], SHT_STRTAB, 0, 0, strtab_off, len(strtab), 0, 0, 1, 0),
    ]

    while len(body) % 4:
        body.append(0)
    shoff = EHDR.size + len(body)
    for section in sections:
        adjusted = list(section)
        adjusted[4] += EHDR.size   # section file offsets follow the 52-byte header
        body.extend(SHDR.pack(*adjusted))

    ident = b"\x7fELF" + bytes([1, 1, 1]) + b"\x00" * 9
    header = EHDR.pack(ident, 2, 40, 1, entry, 0, shoff, 0,
                       EHDR.size, 0, 0, SHDR.size, len(sections), 3)
    return header + bytes(body)


def run_tool(elf_bytes, entry="0x50000000", window_base="0x50000000",
             window_bytes="0x200000", pin="6122c8f2357ecae43295fdb1a158ff5ef7488325",
             extra=()):
    tmpdir = tempfile.mkdtemp()
    elf_path = os.path.join(tmpdir, "stage.elf")
    pin_path = os.path.join(tmpdir, "pin")
    out_path = os.path.join(tmpdir, "manifest.json")
    with open(elf_path, "wb") as handle:
        handle.write(elf_bytes)
    with open(pin_path, "w", encoding="utf-8") as handle:
        handle.write(pin + "\n")
    proc = subprocess.run(
        [sys.executable, TOOL, "--elf", elf_path, "--pin-file", pin_path,
         "--expect-entry", entry, "--window-base", window_base,
         "--window-bytes", window_bytes, "--json-out", out_path] + list(extra),
        capture_output=True, text=True)
    manifest = None
    if os.path.exists(out_path):
        manifest = json.load(open(out_path, encoding="utf-8"))
    return proc, manifest


def main():
    good = build_elf(0x50000000, 0x50000000, 0x400, 0x50001000, 0x200, 0x50100000)

    proc, manifest = run_tool(good)
    check(proc.returncode == 0, "valid image is accepted (rc=%d)" % proc.returncode)
    check(manifest is not None and manifest["memory_layout_approved"] is False,
          "manifest never claims the memory layout is approved")
    check(manifest["load"] == {"base": "0x50000000", "end": "0x50000400"},
          "load span is the allocated section span")

    proc, _ = run_tool(good, entry="0x4a000000")
    check(proc.returncode == 3, "entry mismatch exits 3 (rc=%d)" % proc.returncode)

    overlapping = build_elf(0x4a000000, 0x4a000000, 0x100, 0x4a001000, 0x100,
                            0x4a008000)
    proc, _ = run_tool(overlapping, entry="0x4a000000")
    check(proc.returncode == 5, "BL33 overlap exits 5 (rc=%d)" % proc.returncode)
    check("overlaps the BL33 extent" in proc.stderr, "overlap is named")

    outside = build_elf(0x50000000, 0x50000000, 0x400, 0x50001000, 0x200,
                        0x50300000)
    proc, _ = run_tool(outside)
    check(proc.returncode == 6, "stack beyond the window exits 6 (rc=%d)"
          % proc.returncode)

    low = build_elf(0x4f000000, 0x4f000000, 0x100, 0x4f001000, 0x100, 0x50001000)
    proc, _ = run_tool(low, entry="0x4f000000")
    check(proc.returncode == 4, "below-window load exits 4 (rc=%d)" % proc.returncode)

    proc, _ = run_tool(good, pin="not-a-sha")
    check(proc.returncode == 7, "bad pin exits 7 (rc=%d)" % proc.returncode)

    bl33 = build_elf(0x4a000000, 0x4a000000, 0x400, 0x4a001000, 0x200, 0x4a008000)
    proc, manifest = run_tool(bl33, extra=["--bl33"])
    check(proc.returncode == 0, "BL33 image is accepted with --bl33 (rc=%d)"
          % proc.returncode)
    check(manifest is not None and manifest["window"]["base"] == "0x4a000000",
          "--bl33 uses the 32 KiB slot as its window")

    proc, _ = run_tool(b"not an elf")
    check(proc.returncode == 2, "non-ELF exits 2 (rc=%d)" % proc.returncode)

    if failures:
        print("%d check(s) failed" % len(failures))
        return 1
    print("PASS: second-stage manifest checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
