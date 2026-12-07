#!/usr/bin/env python3
"""Guard the direct-boot candidate set.

The EL3 -> AArch32 stub is a candidate, not a production component. This
checker enforces three things:

  1. every declared component exists;
  2. no component is referenced by a production build script (accidental
     linkage would ship an unvalidated entry path);
  3. the declared CI workflow actually names the stub, the contract and the
     machine-code checker.

`memory_layout_approved` stays false; this only guards scope.
"""

import argparse
import json
import os
import sys


def scan_reference(path, needles):
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return []
    return [needle for needle in needles if needle in text]


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    try:
        config = json.load(open(args.config, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    root = args.root
    errors = []
    components = config.get("components") or []
    if not components:
        errors.append("no components declared")

    for relative in components:
        if not os.path.isfile(os.path.join(root, relative)):
            errors.append("missing component: %s" % relative)

    needles = [os.path.basename(item) for item in components
               if item.endswith((".S", ".h", ".c"))]
    for script in config.get("production_build_scripts") or []:
        path = os.path.join(root, script)
        if not os.path.isfile(path):
            errors.append("missing production script: %s" % script)
            continue
        for needle in scan_reference(path, needles):
            errors.append("%s is linked from production script %s"
                          % (needle, script))

    workflow = config.get("ci_workflow")
    if workflow:
        path = os.path.join(root, workflow)
        if not os.path.isfile(path):
            errors.append("missing CI workflow: %s" % workflow)
        else:
            text = open(path, encoding="utf-8", errors="replace").read()
            required = [os.path.basename(item) for item in components
                        if item.endswith((".S", ".c", ".h")) or
                        os.path.basename(item).startswith("check-")]
            for name in required:
                if name not in text:
                    errors.append("CI workflow does not name %s" % name)

    result = {
        "schema": "h700-direct-boot-candidate-check/v1",
        "status": config.get("status"),
        "components": components,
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
        return 1
    print("PASS: direct-boot candidate set is scoped")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
