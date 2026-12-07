#!/usr/bin/env python3
"""Build a host-only TOC fixture carrying one payload item.

The fixture follows the layout the pinned BaseOS vendor-handoff reader uses:

    +0x20  u32 item count
    +0x24  u32 total package bytes
    +0x40  item[0] (368 bytes)
           +0x00  64-byte name field
           +0x40  u32 payload offset
           +0x44  u32 payload size
           payload bytes at that offset

This is a binding fixture, not a bootable TOC1 image. It carries no vendor
header, no checksum and no monitor item.
"""

import argparse
import struct
import sys
from pathlib import Path

ITEM_BYTES = 368
NAME_BYTES = 64
PACKAGE_BYTES = 0x140000


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--name", default="u-boot")
    parser.add_argument("--offset", default="0x1000")
    parser.add_argument("--package-bytes", default=str(PACKAGE_BYTES))
    args = parser.parse_args(argv)

    raw = Path(args.raw).read_bytes()
    offset = int(args.offset, 0)
    package_bytes = int(args.package_bytes, 0)
    if len(args.name.encode()) >= NAME_BYTES:
        print("error: item name is too long", file=sys.stderr)
        return 2
    if offset < ITEM_BYTES + 64 or offset + len(raw) > package_bytes:
        print("error: payload does not fit the package", file=sys.stderr)
        return 2

    package = bytearray(package_bytes)
    struct.pack_into("<I", package, 0x20, 1)
    struct.pack_into("<I", package, 0x24, package_bytes)
    item = 64
    name = args.name.encode()
    package[item:item + len(name)] = name
    struct.pack_into("<I", package, item + 64, offset)
    struct.pack_into("<I", package, item + 68, len(raw))
    package[offset:offset + len(raw)] = raw

    Path(args.out).write_bytes(package)
    print("wrote %s: item=%s offset=%#x size=%d" %
          (args.out, args.name, offset, len(raw)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
