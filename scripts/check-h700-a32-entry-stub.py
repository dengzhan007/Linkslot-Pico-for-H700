#!/usr/bin/env python3
"""Check the machine code of the EL3 -> AArch32 entry stub.

Unicorn's ARM64 register set does not expose SCR_EL3/SPSR_EL3, so a faithful
ERET model is not available here. This checker instead disassembles the
assembled stub and pins the contract in instruction order:

    msr vbar_el1, x1
    mov  x2, #0x31       -> msr scr_el3, x2   (RES1[5:4] | NS=1)
    mov  x2, #0x1d3      -> msr spsr_el3, x2
    msr  elr_el3, x0
    dsb sy; isb; eret

Any missing write, wrong constant, or branch before ERET fails. The SCR value
is checked by mask, not by matching one literal: RES1[5:4] must be set, NS
must be 1, and RW/EA/IRQ/FIQ plus every unmodelled bit must be zero.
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
SCR_RES1 = 0x30
SCR_NS = 0x1
SCR_ALLOWED = 0x33  # NS | IRQ | FIQ | EA | RES1[5:4]
SPSR_VALUE = 0x1D3


def scr_ok(value):
    """Contract check, by mask rather than by one accepted literal."""
    if (value & SCR_RES1) != SCR_RES1:
        return False
    if value & ~SCR_ALLOWED:
        return False
    if value & 0x400:  # RW
        return False
    if not value & SCR_NS:
        return False
    if value & 0x0E:  # IRQ | FIQ | EA
        return False
    return True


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

    if len(constants) != 2 or not scr_ok(constants[0]):
        errors.append("SCR constant %r violates the RES1/NS/RW contract"
                      % (constants[0] if constants else None,))
    if len(constants) < 2 or constants[1] != SPSR_VALUE:
        errors.append("SPSR constant is not 0x1d3")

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
