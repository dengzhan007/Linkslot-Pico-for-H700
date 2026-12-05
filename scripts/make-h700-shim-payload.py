#!/usr/bin/env python3
"""Wrap a P4 payload in the 64-byte shim container (header + dual CRC-32).

Mirrors tools/make-h700-shim-payload.ps1 so the Linux CI can build the same
container without PowerShell. The CRC is the standard reflected CRC-32
(poly 0xEDB88320, init/final xor 0xFFFFFFFF) that h700_shim_crc32() implements,
so zlib.crc32 produces identical values.
"""
from __future__ import annotations

import argparse
import struct
import zlib
from pathlib import Path

HEADER_SIZE = 64
MAGIC = 0x31594150  # "PAY1"
LOADER_BASE = 0x4A000000
LOADER_END = 0x4A008000


def build_header(payload: bytes, load: int, entry: int, api: int, arch: int) -> bytes:
    if api == 0 or arch == 0:
        raise SystemExit("api version and architecture must be non-zero")
    if load + len(payload) > 0x100000000:
        raise SystemExit("load window wraps the 32-bit address space")
    if not (load + len(payload) <= LOADER_BASE or load >= LOADER_END):
        raise SystemExit("load window overlaps the BL33 loader extent")
    fields = [MAGIC, HEADER_SIZE, api, arch, load, len(payload), entry, 0, 0, 0]
    raw = struct.pack("<10I6I", *fields, *([0] * 6))
    header_crc = zlib.crc32(raw) & 0xFFFFFFFF
    payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
    fields[7] = header_crc
    fields[8] = payload_crc
    return struct.pack("<10I6I", *fields, *([0] * 6))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--load", type=lambda s: int(s, 0), required=True)
    parser.add_argument("--entry", type=lambda s: int(s, 0), required=True)
    parser.add_argument("--api", type=int, default=1)
    parser.add_argument("--arch", type=int, default=1)
    args = parser.parse_args()

    raw = args.input.read_bytes()
    if not raw:
        raise SystemExit("payload is empty")
    # The loader rejects a payload_size that is zero or not a multiple of 4
    # (H700_SHIM_BAD_PAYLOAD_SIZE), because it copies word-wise on the target.
    # Pad the ARTEFACT to the next word boundary and report both lengths.
    padding = (-len(raw)) % 4
    payload = raw + b"\x00" * padding
    header = build_header(payload, args.load, args.entry, args.api, args.arch)
    args.output.write_bytes(header + payload)
    print(
        "payload=%d raw=%d pad=%d header_crc=0x%08x payload_crc=0x%08x container=%d"
        % (
            len(payload),
            len(raw),
            padding,
            struct.unpack_from("<I", header, 28)[0],
            struct.unpack_from("<I", header, 32)[0],
            len(header) + len(payload),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())