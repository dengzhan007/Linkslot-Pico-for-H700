#!/usr/bin/env python3
"""Unit tests for tools/check-h700-generation-provenance.py (P4)."""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
TOOL = os.path.join(ROOT, "tools", "check-h700-generation-provenance.py")
RECORD = os.path.join(ROOT, "config", "h700-generation-provenance.json")

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def run(record):
    fd, path = tempfile.mkstemp(prefix="genprov-", suffix=".json")
    os.close(fd)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(record, handle)
    try:
        return subprocess.run([sys.executable, TOOL, "--record", path],
                              capture_output=True, text=True)
    finally:
        os.unlink(path)


def main():
    base = json.load(open(RECORD, encoding="utf-8"))

    result = run(base)
    check(result.returncode == 3,
          "recorded drift exits 3 (got %d)" % result.returncode)
    check("EXPLAINED MODE MISMATCH" in result.stdout, "explained build-mode drift is reported on stdout")

    same = json.loads(json.dumps(base))
    same["records"]["rebuild_generation"]["value"] = \
        same["records"]["deployed_marker"]["value"]
    check(run(same).returncode == 0, "equal generations exit 0")

    missing = json.loads(json.dumps(base))
    missing["records"].pop("rebuild_generation")
    check(run(missing).returncode == 2, "a missing record exits 2")

    bad = json.loads(json.dumps(base))
    bad["records"]["deployed_marker"]["value"] = "deadbeef"
    check(run(bad).returncode == 2, "a short hex value exits 2")

    nosource = json.loads(json.dumps(base))
    nosource["records"]["deployed_marker"]["source"] = ""
    check(run(nosource).returncode == 2, "an empty source exits 2")

    approved = json.loads(json.dumps(base))
    approved["approvals"]["deployment_approved"] = True
    check(run(approved).returncode == 2, "an approved record exits 2")

    if failures:
        print("%d failure(s)" % len(failures))
        return 1
    print("h700-generation-provenance: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
