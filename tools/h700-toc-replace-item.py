#!/usr/bin/env python3
"""Replace one payload item inside a stock TOC1 package.

For a real Allwinner TOC1 input this validates the source package, keeps the
item offset, updates the item size, clears the unused tail of the old item
allocation, recalculates the TOC1 checksum and validates the output again.
Generic TOC-like fixtures remain supported for host mutation tests.

This tool only rewrites a host copy. It does not write a card, build a
capsule or approve the payload window.
"""

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

from parse_h700_toc1 import (
    TOC1_MAGIC,
    Toc1Error,
    allwinner_checksum,
    parse_toc1,
)

ITEM_BYTES = 368
NAME_BYTES = 64


def parse_items(data):
    count, total = struct.unpack_from("<II", data, 0x20)
    if not 1 <= count <= 64:
        raise ValueError("item count %d is out of range" % count)
    if total != len(data):
        raise ValueError("package declares %d bytes, found %d"
                         % (total, len(data)))
    items = []
    for index in range(count):
        base = 64 + index * ITEM_BYTES
        if base + ITEM_BYTES > len(data):
            raise ValueError("item %d header is outside the package" % index)
        name = data[base:base + NAME_BYTES].split(b"\\x00", 1)[0].decode(
            "utf-8", "replace")
        offset, size = struct.unpack_from("<II", data, base + 64)
        if offset > len(data) or size > len(data) - offset:
            raise ValueError("item %d extent is outside the package" % index)
        items.append({"index": index, "base": base, "name": name,
                      "offset": offset, "size": size})
    return items


def parse_package(data):
    if bytes(data[:16]) == TOC1_MAGIC:
        parsed = parse_toc1(bytes(data))
        return [
            {"index": item["index"], "base": 64 + item["index"] * ITEM_BYTES,
             "name": item["name"], "offset": item["offset"],
             "size": item["size"]}
            for item in parsed["items"]
        ], True
    return parse_items(data), False


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--item", default="u-boot")
    parser.add_argument("--raw", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    try:
        data = bytearray(Path(args.package).read_bytes())
        items, is_toc1 = parse_package(data)
        raw = Path(args.raw).read_bytes()
    except (OSError, ValueError, Toc1Error, struct.error) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    matches = [item for item in items if item["name"] == args.item]
    if len(matches) != 1:
        print("error: expected one %r item, found %d"
              % (args.item, len(matches)), file=sys.stderr)
        return 3

    item = matches[0]
    if not raw:
        print("error: replacement payload is empty", file=sys.stderr)
        return 4
    if len(raw) > item["size"]:
        print("error: payload is %d bytes, larger than the old item allocation %d"
              % (len(raw), item["size"]), file=sys.stderr)
        return 4

    new_end = item["offset"] + len(raw)
    old_end = item["offset"] + item["size"]
    if new_end > len(data):
        print("error: payload does not fit at item offset %#x" % item["offset"],
              file=sys.stderr)
        return 4

    for other in items:
        if other is item:
            continue
        if item["offset"] < other["offset"] + other["size"] \\
                and other["offset"] < new_end:
            print("error: new item overlaps %r" % other["name"],
                  file=sys.stderr)
            return 4

    old_sha = hashlib.sha256(data).hexdigest()
    old_checksum = struct.unpack_from("<I", data, 20)[0] if is_toc1 else None
    data[item["offset"]:new_end] = raw
    cleared_tail_bytes = old_end - new_end
    if cleared_tail_bytes:
        data[new_end:old_end] = b"\\x00" * cleared_tail_bytes
    struct.pack_into("<I", data, item["base"] + 68, len(raw))

    new_checksum = None
    if is_toc1:
        struct.pack_into("<I", data, 20, 0)
        new_checksum = allwinner_checksum(bytes(data))
        struct.pack_into("<I", data, 20, new_checksum)
        # Fail closed if the rebuilt directory/checksum is not a valid TOC1.
        parse_toc1(bytes(data))

    Path(args.out).write_bytes(data)
    report = {
        "schema": "h700-toc-item-replace/v2",
        "item": args.item,
        "offset": item["offset"],
        "old_size": item["size"],
        "new_size": len(raw),
        "cleared_tail_bytes": cleared_tail_bytes,
        "old_package_sha256": old_sha,
        "new_package_sha256": hashlib.sha256(data).hexdigest(),
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "toc1": None if not is_toc1 else {
            "checksum_algorithm": "allwinner-toc1-additive",
            "old_checksum": "0x%08x" % old_checksum,
            "new_checksum": "0x%08x" % new_checksum,
            "checksum_verified": True,
            "directory_verified": True,
        },
        "memory_layout_approved": False,
        "installable": False,
        "produces_image": False,
    }
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\\n",
            encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
