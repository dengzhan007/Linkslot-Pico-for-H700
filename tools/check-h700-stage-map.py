#!/usr/bin/env python3
"""Check the static H700 stage map.

The map aggregates Boot0/SPL/SPL2/BL33/TOC/second-stage extents. It is a
description, not an approval: every stage must carry a source and confidence.
Overlapping loads fail unless both declare the same reuse group, distinct
phases, and non-empty source evidence; unknown ownership or attributes keep
the verdict `incomplete`.
"""

import argparse
import json
import sys

REQUIRED = ("name", "kind", "confidence", "source", "approved",
            "owner", "lifetime", "cacheability", "permissions")
KINDS = {"file", "load", "staging", "window", "anchor"}
CONFIDENCE = {"observed-static", "observed-source",
              "observed-host-fixture", "unknown"}
OWNERS = {"bl33-loader", "boot0", "payload", "spl", "unknown"}
LIFETIMES = {"boot", "payload", "persistent"}
ACTORS = {"brom", "bl31", "boot0", "spl", "bl33-loader", "payload", "none", "unknown"}
CACHEABILITY = {"mmu-off", "cached", "device", "unknown"}
PERMISSIONS = {"rwx", "rw", "rx", "r", "unknown"}
REQUIRED += ("writer", "reader", "executor")


def to_int(value, field):
    if isinstance(value, int):
        return value
    if not isinstance(value, str):
        raise ValueError("bad %s: %r" % (field, value))
    return int(value, 0)


def check(manifest):
    errors = []
    unknown = False
    entries = []
    for stage in manifest.get("stages") or []:
        name = stage.get("name") or "<unnamed>"
        for field in REQUIRED:
            if field not in stage:
                errors.append("%s: missing %s" % (name, field))
        if stage.get("approved") is not False:
            errors.append("%s: approved must stay false" % name)
        if stage.get("kind") not in KINDS:
            errors.append("%s: bad kind %r" % (name, stage.get("kind")))
        if stage.get("confidence") not in CONFIDENCE:
            errors.append("%s: bad confidence %r" % (name, stage.get("confidence")))
        if stage.get("confidence") == "unknown":
            unknown = True
        if not stage.get("source"):
            errors.append("%s: empty source" % name)

        if stage.get("owner") not in OWNERS:
            errors.append("%s: bad owner %r" % (name, stage.get("owner")))
        if stage.get("owner") == "unknown":
            unknown = True
        if stage.get("lifetime") not in LIFETIMES:
            errors.append("%s: bad lifetime %r" % (name, stage.get("lifetime")))
        if stage.get("cacheability") not in CACHEABILITY:
            errors.append("%s: bad cacheability %r" % (name, stage.get("cacheability")))
        if stage.get("cacheability") == "unknown":
            unknown = True
        if stage.get("permissions") not in PERMISSIONS:
            errors.append("%s: bad permissions %r" % (name, stage.get("permissions")))
        if stage.get("permissions") == "unknown":
            unknown = True
        for field in ("writer", "reader", "executor"):
            value = stage.get(field)
            if value not in ACTORS:
                errors.append("%s: bad %s %r" % (name, field, value))
            elif value == "unknown":
                unknown = True

        reuse_fields = ("reuse_group", "phase", "reuse_evidence")
        reuse_present = [field in stage for field in reuse_fields]
        if any(reuse_present):
            if not all(reuse_present):
                errors.append("%s: reuse_group, phase and reuse_evidence must appear together" % name)
            elif (stage.get("kind") != "load"
                  or not all(isinstance(stage.get(field), str) and stage[field].strip()
                             for field in reuse_fields)):
                errors.append("%s: reuse metadata is valid only on loads and must be non-empty" % name)

        if stage.get("kind") == "anchor":
            if "base" not in stage:
                errors.append("%s: anchor needs base" % name)
            else:
                to_int(stage["base"], name + ".base")
            if "bytes" in stage:
                errors.append("%s: an anchor must not claim an extent yet" % name)
            unknown = True
            continue
        if stage.get("kind") == "file":
            if "file_offset" not in stage:
                errors.append("%s: file stage needs file_offset" % name)
            for banned in ("base", "bytes", "entry"):
                if banned in stage:
                    errors.append(
                        "%s: a file stage cannot declare runtime %s" % (name, banned))
            continue

        if "base" not in stage or "bytes" not in stage:
            errors.append("%s: range needs base and bytes" % name)
            continue
        base = to_int(stage["base"], name + ".base")
        size = to_int(stage["bytes"], name + ".bytes")
        if size <= 0:
            errors.append("%s: empty range" % name)
        if "entry" in stage:
            entry = to_int(stage["entry"], name + ".entry")
            if entry & 3:
                errors.append("%s: entry is not 4-byte aligned" % name)
            if not (base <= entry < base + size):
                errors.append("%s: entry is outside the stage" % name)
        if "bss_base" in stage:
            bss = to_int(stage["bss_base"], name + ".bss_base")
            if bss & 7:
                errors.append("%s: BSS base is not 8-byte aligned" % name)
            if "bss_bytes" not in stage:
                errors.append("%s: bss_base without bss_bytes" % name)
        entries.append({"name": name, "kind": stage["kind"],
                        "base": base, "bytes": size})

    loads = sorted((e for e in entries if e["kind"] == "load"),
                   key=lambda e: e["base"])
    for index, earlier in enumerate(loads):
        earlier_end = earlier["base"] + earlier["bytes"]
        for later in loads[index + 1:]:
            if earlier_end <= later["base"]:
                continue
            a = next(
                item for item in manifest.get("stages") or []
                if item.get("name") == earlier["name"])
            b = next(
                item for item in manifest.get("stages") or []
                if item.get("name") == later["name"])
            declared_reuse = (
                a.get("reuse_group")
                and a.get("reuse_group") == b.get("reuse_group")
                and a.get("phase") and b.get("phase")
                and a.get("phase") != b.get("phase")
                and a.get("reuse_evidence") and b.get("reuse_evidence"))
            if not declared_reuse:
                errors.append("%s overlaps %s without a proven reuse declaration"
                              % (earlier["name"], later["name"]))

    window = manifest.get("payload_window")
    if not isinstance(window, dict):
        errors.append("missing payload_window")
    else:
        wbase = to_int(window.get("base"), "payload_window.base")
        wbytes = to_int(window.get("bytes"), "payload_window.bytes")
        wstage = window.get("stage")
        match = [s for s in (manifest.get("stages") or [])
                 if s.get("name") == wstage]
        if not match:
            errors.append("payload_window.stage %r is not a stage" % wstage)
        elif (to_int(match[0].get("base"), wstage + ".base") != wbase
              or to_int(match[0].get("bytes"), wstage + ".bytes") != wbytes):
            errors.append("payload_window disagrees with stage %r" % wstage)
        target = manifest.get("payload_target_bytes")
        if target is None:
            errors.append("missing payload_target_bytes")
        else:
            want = to_int(target, "payload_target_bytes")
            status = manifest.get("payload_target_status")
            if status not in ("supported", "blocked"):
                errors.append("bad payload_target_status %r" % status)
            elif want > wbytes and status != "blocked":
                errors.append(
                    "a %d-byte target exceeds the %d-byte window and is not blocked"
                    % (want, wbytes))
            elif status == "blocked" and not manifest.get("payload_target_blocker"):
                errors.append("a blocked payload target needs a blocker reason")

    if manifest.get("memory_layout_approved") is not False:
        errors.append("memory_layout_approved must stay false")
    return errors, unknown


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    try:
        manifest = json.load(open(args.manifest, encoding="utf-8"))
        errors, unknown = check(manifest)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 2

    report = {
        "schema": "h700-stage-map-report/v1",
        "verdict": "incomplete" if unknown else "checked",
        "stages": len(manifest.get("stages") or []),
        "errors": errors,
        "memory_layout_approved": False,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")

    for message in errors:
        print("FAIL: %s" % message, file=sys.stderr)
    if errors:
        return 3
    if unknown:
        print("INCOMPLETE: a stage has unknown confidence")
        return 5
    print("PASS: static stage map is complete and disjoint")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
