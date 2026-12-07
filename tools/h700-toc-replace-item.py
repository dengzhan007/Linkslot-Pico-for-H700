#!/usr/bin/env python3
"""Replace one payload item inside a stock TOC1 package.

The SPL vendor-handoff reader locates items by name and copies
[offset, offset+size) to the target. Replacing the `u-boot` item therefore
requires keeping the item name and offset, updating the size, and proving the
new extent does not overlap any other item.

This tool only rewrites a host copy. It does not write a card, build a
capsule or approve the payload window.
"""

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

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
        name = data[base:base + NAME_BYTES].split(b"\x00", 1)[0].decode(
            "utf-8", "replace")
        offset, size = struct.unpack_from("<II", data, base + 64)
        if offset > len(data) or size > len(data) - offset:
            raise ValueError("item %d extent is outside the package" % index)
        items.append({"index": index, "base": base, "name": name,
                      "offset": offset, "size": size})
    return items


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
        items = parse_items(data)
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    matches = [item for item in items if item["name"] == args.item]
    if len(matches) != 1:
        print("error: expected one %r item, found %d"
              % (args.item, len(matches)), file=sys.stderr)
        return 3

    raw = Path(args.raw).read_bytes()
    item = matches[0]
    if item["offset"] + len(raw) > len(data):
        print("error: payload does not fit at item offset %#x" % item["offset"],
              file=sys.stderr)
        return 4

    for other in items:
        if other is item:
            continue
        if item["offset"] < other["offset"] + other["size"] \
                and other["offset"] < item["offset"] + len(raw):
            print("error: new item overlaps %r" % other["name"],
                  file=sys.stderr)
            return 4

    old_sha = hashlib.sha256(data).hexdigest()
    data[item["offset"]:item["offset"] + len(raw)] = raw
    struct.pack_into("<I", data, item["base"] + 68, len(raw))
    Path(args.out).write_bytes(data)

    report = {
        "schema": "h700-toc-item-replace/v1",
        "item": args.item,
        "offset": item["offset"],
        "old_size": item["size"],
        "new_size": len(raw),
        "old_package_sha256": old_sha,
        "new_package_sha256": hashlib.sha256(data).hexdigest(),
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "memory_layout_approved": False,
        "installable": False,
        "produces_image": False,
    }
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
