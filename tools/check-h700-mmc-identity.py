#!/usr/bin/env python3
"""Check the device-observed H700 MMC identity.

The contract records the kernel build and the sunxi-mmc version string. A
source that is not exactly matched keeps the verdict `incomplete` and forbids
DMA; matching requires a 40-hex commit and an evidence reference.
"""

import argparse
import json
import re
import sys

BUILD_ID = re.compile(r"^[0-9a-f]{40}$")
VERSION = "v3.35 2019-12-11 14:29"
BASE = 0x04020000


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    errors = []
    try:
        data = json.load(open(args.manifest, encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 2

    kernel = data.get("kernel") or {}
    driver = data.get("driver") or {}
    source = data.get("source") or {}
    policy = data.get("policy") or {}

    if not BUILD_ID.match(str(kernel.get("build_id", ""))):
        errors.append("kernel build_id is not a 40-hex SHA")
    if not str(kernel.get("release", "")).startswith("4.9.170"):
        errors.append("kernel release is not 4.9.170")
    if not kernel.get("evidence"):
        errors.append("kernel evidence is missing")

    if driver.get("name") != "sunxi-mmc":
        errors.append("driver name is not sunxi-mmc")
    if driver.get("version") != VERSION:
        errors.append("driver version is not %r" % VERSION)
    try:
        if int(str(driver.get("controller_base", "")), 0) != BASE:
            errors.append("controller base is not 0x04020000")
    except ValueError:
        errors.append("controller base is not an integer")
    if not driver.get("evidence"):
        errors.append("driver evidence is missing")

    status = source.get("status")
    commit = source.get("commit")
    if status not in ("matched", "candidate", "unmatched"):
        errors.append("source status must be matched, candidate or unmatched")
    elif status == "matched":
        if not BUILD_ID.match(str(commit or "")):
            errors.append("matched source needs a 40-hex commit")
        if not source.get("evidence"):
            errors.append("matched source needs evidence")
    elif status == "candidate":
        cand = source.get("candidate") or {}
        if not BUILD_ID.match(str(cand.get("commit") or "")):
            errors.append("candidate needs a 40-hex commit")
        if not BUILD_ID.match(str(cand.get("blob") or "")):
            errors.append("candidate needs a 40-hex blob")
        for field in ("repo", "path", "literal"):
            if not cand.get(field):
                errors.append("candidate needs %s" % field)
        if cand.get("literal") != driver.get("version"):
            errors.append("candidate literal must equal the observed version")
    if policy.get("dma_allowed") is not False:
        errors.append("dma_allowed must stay false")
    if policy.get("memory_layout_approved") is not False:
        errors.append("memory_layout_approved must stay false")

    report = {
        "schema": "h700-mmc-identity-report/v1",
        "verdict": ("rejected" if errors else
                    ("incomplete" if status != "matched" else "checked")),
        "kernel_build_id": kernel.get("build_id"),
        "driver_version": driver.get("version"),
        "source_status": status,
        "dma_allowed": False,
        "errors": errors,
    }
    if args.json_out:
        open(args.json_out, "w", encoding="utf-8").write(
            json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, sort_keys=True))

    for message in errors:
        print("FAIL: %s" % message, file=sys.stderr)
    if errors:
        return 3
    if status != "matched":
        print("INCOMPLETE: exact MMC source is not matched; DMA stays disabled")
        return 5
    print("PASS: MMC identity and source are matched")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
