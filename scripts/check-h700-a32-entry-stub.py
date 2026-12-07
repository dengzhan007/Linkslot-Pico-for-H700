#!/usr/bin/env python3
"""Check the machine code of the EL3 -> AArch32 entry stub.

Unicorn's ARM64 register set does not expose SCR_EL3/SPSR_EL3, so a faithful
ERET model is not available here. This checker instead disassembles the
assembled stub and pins the contract in instruction order:

    msr vbar_el1, x1
    mov  x2, #1          -> msr scr_el3, x2
    mov  x2, #0x1d3      -> msr spsr_el3, x2
    msr  elr_el3, x0
    dsb sy; isb; eret

Any missing write, wrong constant, or branch before ERET fails.
"""

import argparse
import struct
import sys

try:
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
except ImportError:  # pragma: no cover
    print("error: capstone is not installed", file=sys.stderr)
    sys.exit(2)

EXPECTED = [
    ("msr", "vbar_el1"),
    ("mov", None),
    ("msr", "scr_el3"),
    ("mov", None),
    ("msr", "spsr_el3"),
    ("msr", "elr_el3"),
    ("dsb", None),
    ("isb", None),
    ("eret", None),
]
SCR_VALUE = 0x1
SPSR_VALUE = 0x1D3


def text_from_elf(path):
    data = open(path, "rb").read()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise SystemExit("error: expected a little-endian ELF64 object")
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
    for header in headers:
        name = shstr[header[0]:shstr.find(b"\x00", header[0])].decode()
        if name == ".text":
            return data[header[4]:header[4] + header[5]]
    raise SystemExit("error: no .text section")


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf")
    parser.add_argument("--bin")
    args = parser.parse_args(argv)

    raw = text_from_elf(args.elf) if args.elf else open(args.bin, "rb").read()
    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    instructions = list(engine.disasm(raw, 0))

    errors = []
    if len(instructions) < len(EXPECTED):
        errors.append("only %d instructions" % len(instructions))

    constants = []
    for index, (mnemonic, operand) in enumerate(EXPECTED):
        if index >= len(instructions):
            break
        insn = instructions[index]
        if insn.mnemonic != mnemonic:
            errors.append("instruction %d is %s, expected %s"
                          % (index, insn.mnemonic, mnemonic))
            continue
        if operand and operand not in insn.op_str:
            errors.append("instruction %d does not reference %s"
                          % (index, operand))
        if mnemonic == "mov":
            try:
                constants.append(int(insn.op_str.split("#")[1], 0))
            except (IndexError, ValueError):
                errors.append("instruction %d has no immediate" % index)

    if constants != [SCR_VALUE, SPSR_VALUE]:
        errors.append("constants are %r, expected [0x1, 0x1d3]"
                      % (constants,))

    for insn in instructions:
        if insn.mnemonic.startswith("b") or insn.mnemonic in ("br", "blr"):
            errors.append("branch before ERET at 0x%x" % insn.address)

    if errors:
        for message in errors:
            print("FAIL: %s" % message, file=sys.stderr)
        return 1
    print("PASS: EL3 to AArch32 entry stub")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
