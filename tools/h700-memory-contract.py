#!/usr/bin/env python3
"""Check one H700 memory-range contract against the linked second stage.

Every address the boot path touches must appear in exactly one range:

    BL33 slot | second-stage text/data | BSS | stack | staging | descriptors

The checker is mechanical: it rejects overlaps, ranges outside their declared
window, and a BL33 range that is not the 32 KiB slot. It never approves
ownership: `memory_layout_approved` stays false, and ranges whose owner is
`unknown` are listed as such instead of being treated as available DRAM.
"""

import argparse
import json
import sys

BL33_BASE = 0x4A000000
BL33_BYTES = 0x8000

STAGE_RANGE_NAMES = {"stage_text", "stage_bss", "stage_stack"}


class ContractError(Exception):
    pass


def to_int(value, field):
    if isinstance(value, bool):
        raise ContractError("bad %s: %r" % (field, value))
    if isinstance(value, int):
        return value
    try:
        return int(value, 0)
    except (TypeError, ValueError):
        raise ContractError("bad %s: %r" % (field, value))


def stage_ranges(manifest):
    ranges = []

    load = manifest["load"]
    ranges.append({
        "name": "stage_text",
        "base": to_int(load["base"], "load.base"),
        "bytes": to_int(load["end"], "load.end") - to_int(load["base"], "load.base"),
        "owner": "stage",
    })

    if manifest.get("bss"):
        base = to_int(manifest["bss"]["base"], "bss.base")
        end = to_int(manifest["bss"]["end"], "bss.end")
        ranges.append({"name": "stage_bss", "base": base, "bytes": end - base,
                       "owner": "stage"})

    for section in manifest.get("sections", []):
        if section.get("name") == ".stack":
            base = to_int(section["addr"], "stack.addr")
            ranges.append({"name": "stage_stack", "base": base,
                           "bytes": section["size"], "owner": "stage"})

    return ranges


def contract_ranges(contract):
    ranges = []
    for item in contract.get("ranges", []):
        base = to_int(item["base"], "range.base")
        size = to_int(item["bytes"], "range.bytes")
        if size <= 0:
            raise ContractError("range %s has no size" % item.get("name"))
        ranges.append({
            "name": item["name"],
            "base": base,
            "bytes": size,
            "owner": item.get("owner", "unknown"),
        })
    return ranges


def check(ranges, window_base, window_bytes):
    errors = []
    ordered = sorted(ranges, key=lambda r: r["base"])

    for earlier, later in zip(ordered, ordered[1:]):
        if earlier["base"] + earlier["bytes"] > later["base"]:
            errors.append("%s [0x%08x,+%d) overlaps %s [0x%08x,+%d)"
                          % (earlier["name"], earlier["base"], earlier["bytes"],
                             later["name"], later["base"], later["bytes"]))

    bl33 = [r for r in ranges if r["name"] == "bl33"]
    if not bl33:
        errors.append("the contract does not declare the BL33 slot")
    elif bl33[0]["base"] != BL33_BASE or bl33[0]["bytes"] != BL33_BYTES:
        errors.append("bl33 range is not the 32 KiB slot")

    window_end = window_base + window_bytes
    for item in ranges:
        if item["name"] in STAGE_RANGE_NAMES:
            if item["base"] < window_base or item["base"] + item["bytes"] > window_end:
                errors.append("%s is outside the second-stage window"
                              % item["name"])
    return errors


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--json-out")
    parser.add_argument("--require-known", action="store_true",
                        help="fail when a range has no known owner")
    args = parser.parse_args(argv)

    try:
        manifest = json.load(open(args.manifest, encoding="utf-8"))
        contract = json.load(open(args.contract, encoding="utf-8"))
        ranges = stage_ranges(manifest) + contract_ranges(contract)
        window = manifest["window"]
        errors = check(ranges, to_int(window["base"], "window.base"),
                       to_int(window["bytes"], "window.bytes"))
        if any(r["owner"] == "unknown" for r in ranges) and args.require_known:
            errors.append("a range has no known owner")
    except (OSError, KeyError, TypeError, ValueError, ContractError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    code = 0
    if any("overlap" in e for e in errors):
        code = 3
    elif any("window" in e for e in errors):
        code = 4
    elif errors:
        code = 5

    result = {
        "schema": "h700-memory-contract/v1",
        "ranges": [{"name": r["name"], "base": "0x%08x" % r["base"],
                    "bytes": r["bytes"], "owner": r["owner"]}
                   for r in sorted(ranges, key=lambda r: r["base"])],
        "unknown": [r["name"] for r in ranges if r["owner"] == "unknown"],
        "memory_layout_approved": False,
        "errors": errors,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, sort_keys=True)
            handle.write("\n")
    if errors:
        for message in errors:
            print("FAIL: %s" % message, file=sys.stderr)
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
