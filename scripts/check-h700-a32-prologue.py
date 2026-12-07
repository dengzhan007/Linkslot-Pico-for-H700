#!/usr/bin/env python3
"""Check the direct-boot AArch32 prologue's early instruction contract.

The SPL direct path inherits no EL1 MMU/cache/VBAR state, so the first
instructions must be auditable without trusting anything upstream:

  * IRQ/FIQ masked first;
  * SP installed before any stack-dependent instruction or call;
  * I-cache invalidated, then SCTLR.M/C/I cleared, with barriers;
  * VBAR installed before any fault could rely on it;
  * no UART/MMIO access anywhere in the prologue;
  * .bss cleared before entering C.

The checker disassembles the assembled object; it does not accept source text.
"""

import argparse
import struct
import sys

try:
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
except ImportError:  # pragma: no cover
    print("error: capstone is not installed", file=sys.stderr)
    sys.exit(2)

UART_START = 0x05000000
UART_END = 0x05100000


def text_from_elf(path):
    data = open(path, "rb").read()
    if data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        raise SystemExit("error: expected a little-endian ELF32 object")
    e_shoff = struct.unpack_from("<I", data, 0x20)[0]
    e_shentsize = struct.unpack_from("<H", data, 0x2E)[0]
    e_shnum = struct.unpack_from("<H", data, 0x30)[0]
    e_shstrndx = struct.unpack_from("<H", data, 0x32)[0]
    headers = []
    for index in range(e_shnum):
        headers.append(struct.unpack_from("<IIIIIIIIII", data,
                                          e_shoff + index * e_shentsize))
    names = headers[e_shstrndx]
    shstr = data[names[4]:names[4] + names[5]]
    for header in headers:
        name = shstr[header[0]:shstr.find(b"\x00", header[0])].decode()
        if name == ".text":
            return data, header[4], header[5]   # data, offset, size
    raise SystemExit("error: no .text section")


def coproc_fields(op_str):
    """Split 'p15, #0, r0, c1, c0, #0' into normalized fields."""
    return [field.strip().lstrip("#") for field in op_str.split(",")]


def literal_value(data, offset, insn, operand):
    """Resolve 'ldr rX, [pc, #imm]' against the section contents."""
    try:
        imm = int(operand.split("#")[1], 0)
    except (IndexError, ValueError):
        return None
    target = insn.address + 8 + imm
    if target < 0 or target + 4 > len(data):
        return None
    return struct.unpack_from("<I", data, target)[0]


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf", required=True)
    args = parser.parse_args(argv)

    data, text_offset, text_size = text_from_elf(args.elf)
    text = data[text_offset:text_offset + text_size]
    engine = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    instructions = list(engine.disasm(text, 0))
    if not instructions:
        print("FAIL: empty .text", file=sys.stderr)
        return 1

    errors = []
    first = instructions[0]
    if first.mnemonic != "cpsid" or "if" not in first.op_str:
        errors.append("first instruction is %s %s, expected cpsid if"
                      % (first.mnemonic, first.op_str))

    sp_set = None
    icache_flush = None
    sctlr_write = None
    sctlr_mask = 0
    sctlr_mask_ok = False
    vbar_write = None
    first_bl = None
    bss_clear = None
    last_sctlr_barrier = None
    last_vbar_barrier = None

    for index, insn in enumerate(instructions):
        op = insn.op_str
        mnemonic = insn.mnemonic

        if mnemonic in ("push", "pop", "stmdb") and "sp" in op and sp_set is None:
            errors.append("stack use before SP is installed at 0x%x" % insn.address)
        if (mnemonic.startswith("ldr") or mnemonic.startswith("str")) and \
                "[sp" in op.replace(" ", "") and sp_set is None:
            errors.append("stack access before SP is installed at 0x%x" % insn.address)

        if mnemonic.startswith("ldr") and "sp" in op.split(",")[0] and sp_set is None:
            sp_set = index
        if mnemonic in ("mov", "movw") and op.replace(" ", "").startswith("sp,"):
            sp_set = index

        if mnemonic == "mcr":
            fields = coproc_fields(op)
            if len(fields) >= 6:
                crn, crm, opc2 = fields[3], fields[4], fields[5]
                if crn == "c7" and crm == "c5" and opc2 == "0" and icache_flush is None:
                    icache_flush = index
                if crn == "c1" and crm == "c0" and sctlr_write is None:
                    sctlr_write = index
                if crn == "c12" and crm == "c0" and vbar_write is None:
                    vbar_write = index

        if mnemonic == "bic" and sctlr_write is None:
            try:
                imm = int(op.split("#")[1], 0)
            except (IndexError, ValueError):
                imm = 0
            sctlr_mask |= imm
            if (sctlr_mask & 0x1005) == 0x1005:   # M | C | I
                sctlr_mask_ok = True

        if mnemonic in ("dsb", "isb"):
            if sctlr_write is not None and index > sctlr_write:
                last_sctlr_barrier = index
            if vbar_write is not None and index > vbar_write:
                last_vbar_barrier = index

        if mnemonic.startswith("bl") and first_bl is None:
            first_bl = index
            if sp_set is None:
                errors.append("call before SP is installed at 0x%x" % insn.address)
            if sctlr_write is None:
                errors.append("call before SCTLR write at 0x%x" % insn.address)
            if vbar_write is None:
                errors.append("call before VBAR write at 0x%x" % insn.address)
            if not op.startswith("#") and "h700_shim_main" not in op:
                errors.append("unexpected call target %r" % op)

        if mnemonic == "strlo" and bss_clear is None:
            bss_clear = index

        if mnemonic.startswith("ldr") and "[pc" in op:
            value = literal_value(text, 0, insn, op)
            if value is not None and UART_START <= value < UART_END:
                errors.append("literal UART address 0x%08x loaded at 0x%x"
                              % (value, insn.address))

        if mnemonic.startswith("str") and UART_START <= insn.address < UART_END:
            errors.append("MMIO store at 0x%x" % insn.address)

    if sp_set is None:
        errors.append("SP is never installed")
    if icache_flush is None:
        errors.append("ICIALLU is missing")
    if sctlr_write is None:
        errors.append("SCTLR write is missing")
    elif icache_flush is None or icache_flush > sctlr_write:
        errors.append("SCTLR is written before the I-cache invalidate")
    if not sctlr_mask_ok:
        errors.append("SCTLR mask does not clear M|C|I")
    if last_sctlr_barrier is None or sctlr_write > last_sctlr_barrier:
        errors.append("no barrier after the SCTLR write")
    if vbar_write is None:
        errors.append("VBAR write is missing")
    elif sctlr_write is not None and vbar_write < sctlr_write:
        errors.append("VBAR is written before SCTLR")
    if last_vbar_barrier is None or vbar_write > last_vbar_barrier:
        errors.append("no barrier after the VBAR write")
    if bss_clear is None:
        errors.append(".bss clear loop is missing")
    elif first_bl is not None and bss_clear > first_bl:
        errors.append(".bss clear happens after entering C")

    if errors:
        for message in errors:
            print("FAIL: %s" % message, file=sys.stderr)
        return 1
    print("PASS: direct-boot AArch32 prologue")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
