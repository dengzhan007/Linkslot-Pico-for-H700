#!/usr/bin/env python3
"""Emit the host-side direct-boot candidate build list.

This is the step before any SPL patch: it records exactly which files a direct
boot would consume, their hashes, and the entry-contract values the stub must
program. It deliberately produces no image and no patch.

Output: JSON manifest with `produces_image: false` and
`memory_layout_approved: false`.
"""

import argparse
import hashlib
import json
import os
import sys

EXPECTED_SCR = "H700_A32_SCR_VALUE"
EXPECTED_SPSR = "H700_A32_SPSR_VALUE"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    try:
        config = json.load(open(args.config, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    errors = []
    components = []
    for relative in config.get("components") or []:
        path = os.path.join(args.root, relative)
        if not os.path.isfile(path):
            errors.append("missing component: %s" % relative)
            continue
        components.append({"path": relative, "sha256": sha256(path),
                           "bytes": os.path.getsize(path)})

    header = os.path.join(args.root, "platform/h700/boot/h700_a32_entry.h")
    if os.path.isfile(header):
        text = open(header, encoding="utf-8", errors="replace").read()
        if EXPECTED_SCR not in text or EXPECTED_SPSR not in text:
            errors.append("entry contract header no longer states the "
                          "SCR/SPSR values")
    else:
        errors.append("missing entry contract header")

    manifest = {
        "schema": "h700-direct-boot-host-build/v1",
        "status": config.get("status", "candidate"),
        "components": components,
        "entry_contract": {
            "scr_el3": "0x31 (NS=1, RW=0, RES1[5:4]=1, EA/IRQ/FIQ=0)",
            "spsr_el3": EXPECTED_SPSR,
            "target": "non-secure AArch32 EL1 / SVC",
            "midr": "0x410fd034 (Cortex-A53 r0p4)",
        },
        "produces_image": False,
        "memory_layout_approved": False,
        "errors": errors,
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")

    if errors:
        for message in errors:
            print("FAIL: %s" % message, file=sys.stderr)
        return 1
    print("PASS: direct-boot host build list (%d components)" % len(components))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
