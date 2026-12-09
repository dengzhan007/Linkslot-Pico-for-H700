#!/usr/bin/env python3
"""Check the single direct-boot memory manifest.

The manifest must describe every region the handoff touches, with an owner,
lifetime, cacheability, permissions and source. Regions that are still unknown
or only image-relative make the verdict `incomplete`; they are never approved.

Exit codes:
  2 bad manifest / missing field
  3 overlap between sibling ranges
  4 range outside its declared container
  5 an owner is unknown (verdict incomplete, not an approval)
  6 region escapes the second-stage window
"""

import argparse
import json
import sys

REQUIRED = ("name", "owner", "lifetime", "cacheability", "permissions",
            "source", "approved")
LIFETIMES = {"boot", "payload", "persistent"}
CACHEABILITY = {"mmu-off", "cached", "device", "unknown"}
PERMISSIONS = {"rwx", "rw", "rx", "r", "unknown"}
OWNERS = {"bl33-loader", "payload", "spl", "unknown"}


def to_int(value, field):
    if isinstance(value, int):
        return value
    if not isinstance(value, str):
        raise ValueError("bad %s: %r" % (field, value))
    return int(value, 0)


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def check(manifest):
    errors = []
    warnings = []
    unknown = False

    window = manifest.get("window") or {}
    window_base = to_int(window["base"], "window.base")
    window_bytes = to_int(window["bytes"], "window.bytes")
    window_end = window_base + window_bytes
    direct = manifest.get("direct_window") or {}
    direct_base = to_int(direct["base"], "direct_window.base") if direct else None
    direct_end = (direct_base + to_int(direct["bytes"], "direct_window.bytes")
                  if direct_base is not None else None)

    entries = {}
    for item in manifest.get("ranges") or []:
        name = item.get("name")
        for field in REQUIRED:
            if field not in item:
                errors.append("%s: missing %s" % (name or "<unnamed>", field))
        if item.get("owner") not in OWNERS:
            errors.append("%s: owner %r is not a declared owner"
                          % (name, item.get("owner")))
        if item.get("owner") == "unknown":
            unknown = True
        if item.get("lifetime") not in LIFETIMES:
            warnings.append("%s: lifetime %r" % (name, item.get("lifetime")))
        if item.get("cacheability") not in CACHEABILITY:
            warnings.append("%s: cacheability %r" % (name, item.get("cacheability")))
        if item.get("permissions") not in PERMISSIONS:
            warnings.append("%s: permissions %r" % (name, item.get("permissions")))
        if item.get("approved") is not False:
            errors.append("%s: approved must stay false" % name)
        if item.get("kind") == "image-relative":
            if "symbol" not in item:
                errors.append("%s: image-relative range needs a symbol" % name)
            # Image-relative payload objects belong to the declared second-stage
            # window, not to the separate 32 KiB BL33 loader slot. They have no
            # absolute extent here, so validate their parent before skipping the
            # sibling-range geometry checks below.
            if item.get("container") != window.get("name"):
                errors.append(
                    "%s: image-relative payload container must be %r"
                    % (name, window.get("name")))
            unknown = True
            continue
        if "base" not in item or "bytes" not in item:
            errors.append("%s: range needs base and bytes" % name)
            continue
        item["_base"] = to_int(item["base"], name + ".base")
        item["_bytes"] = to_int(item["bytes"], name + ".bytes")
        if item["_bytes"] <= 0:
            errors.append("%s: empty range" % name)
        if item.get("container") == "direct-map":
            if direct_base is None or direct_end is None:
                errors.append("%s: direct-map container is not declared" % name)
            elif (item["_base"] < direct_base or
                  item["_base"] + item["_bytes"] > direct_end):
                errors.append("%s escapes the direct map" % name)
        elif item["_base"] < window_base or item["_base"] + item["_bytes"] > window_end:
            if item.get("name") != "bl33-slot":
                errors.append("%s escapes the second-stage window" % name)
        entries[name] = item

    # Sibling overlap only: a container may contain its children.
    siblings = [e for e in entries.values() if e["name"] not in
                {c.get("container") for c in entries.values()}]
    siblings.sort(key=lambda e: e["_base"])
    for earlier, later in zip(siblings, siblings[1:]):
        if earlier["_base"] + earlier["_bytes"] > later["_base"]:
            errors.append("%s overlaps %s" % (earlier["name"], later["name"]))

    # A declared container must actually contain its child.
    for entry in entries.values():
        parent = entry.get("container")
        if parent and parent in entries:
            p = entries[parent]
            if (entry["_base"] < p["_base"] or
                    entry["_base"] + entry["_bytes"] > p["_base"] + p["_bytes"]):
                errors.append("%s is outside container %s" % (entry["name"], parent))

    bl33 = entries.get("bl33-slot")
    if bl33 is None:
        errors.append("bl33-slot is missing")
    elif bl33["_base"] != 0x4A000000 or bl33["_bytes"] != 0x8000:
        errors.append("bl33-slot is not the 32 KiB extent at 0x4a000000")

    return errors, warnings, unknown


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    try:
        manifest = load(args.manifest)
        errors, warnings, unknown = check(manifest)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 2

    verdict = "incomplete" if unknown else "checked"
    report = {
        "schema": "h700-boot-memory-report/v1",
        "verdict": verdict,
        "memory_layout_approved": False,
        "warnings": warnings,
        "errors": errors,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")

    for message in warnings:
        print("warning: %s" % message, file=sys.stderr)
    if errors:
        for message in errors:
            print("FAIL: %s" % message, file=sys.stderr)
        return 3
    if unknown:
        print("INCOMPLETE: unresolved owner or image-relative region; "
              "memory_layout_approved=false")
        return 5
    print("PASS: boot memory manifest is fully owned and disjoint")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
