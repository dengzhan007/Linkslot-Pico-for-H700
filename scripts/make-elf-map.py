#!/usr/bin/env python3
"""Write a map-style symbol file from an ELF symbol table.

Used where the toolchain cannot emit a linker map (zig's lld wrapper rejects
-Map), so the SPL audit can still resolve symbols by address.
"""

import struct
import sys


def main(argv):
    path, out = argv
    data = open(path, "rb").read()
    if data[:4] != b"\x7fELF":
        raise SystemExit("not an ELF")
    is64 = data[4] == 2
    if is64:
        shoff = struct.unpack_from("<Q", data, 0x28)[0]
        shents = struct.unpack_from("<H", data, 0x3A)[0]
        shnum = struct.unpack_from("<H", data, 0x3C)[0]
        fmt = "<IIQQQQIIQQ"
    else:
        shoff = struct.unpack_from("<I", data, 0x20)[0]
        shents = struct.unpack_from("<H", data, 0x2E)[0]
        shnum = struct.unpack_from("<H", data, 0x30)[0]
        fmt = "<IIIIIIIIII"

    lines = []
    for index in range(shnum):
        header = struct.unpack_from(fmt, data, shoff + index * shents)
        sh_type = header[1]
        if sh_type not in (2, 11):  # SYMTAB, DYNSYM
            continue
        offset, size = header[4], header[5]
        link = header[6]
        entsize = header[9]
        if entsize == 0:
            continue
        str_header = struct.unpack_from(fmt, data, shoff + link * shents)
        strings = data[str_header[4]:str_header[4] + str_header[5]]
        count = size // entsize
        for i in range(count):
            base = offset + i * entsize
            if is64:
                name, info, other, shndx, value, _ = struct.unpack_from(
                    "<IBBHQQ", data, base)
            else:
                name, value, _size, info, other, shndx = struct.unpack_from(
                    "<IIIBBH", data, base)
            if value == 0 or shndx == 0:
                continue
            end = strings.find(b"\x00", name)
            symbol = strings[name:end].decode("latin-1")
            if symbol:
                lines.append("0x%016x %s" % (value, symbol))

    with open(out, "w", encoding="utf-8") as handle:
        handle.write("\n".join(sorted(set(lines))) + "\n")
    print("wrote %d symbols" % len(set(lines)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
