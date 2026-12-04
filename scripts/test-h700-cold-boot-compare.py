#!/usr/bin/env python3
"""Host regression for scripts/compare-h700-cold-boots.py."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "scripts", "compare-h700-cold-boots.py")

BASE = """
DIAG_SCTLR=0x30c00822
DIAG_CTR=0x84448004
MMU_TABLE_DEV=0x00000000
DIAG_SCTLR_MMU=0x30c01827
DIAG_P2_BRANCH=cached
MMU_CANARY=0x5a5a1234
SCRATCH_COHERENT_BAD=0x00000000
H700_WDT_HEARTBEAT=0x00000007
"""


def run(a_text, b_text, extra=()):
    with tempfile.TemporaryDirectory() as tmp:
        a = os.path.join(tmp, "a.log")
        b = os.path.join(tmp, "b.log")
        for path, text in ((a, a_text), (b, b_text)):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        process = subprocess.run(
            [sys.executable, TOOL, "--a", a, "--b", b] + list(extra),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return process.returncode, json.loads(process.stdout.decode("utf-8"))


def main():
    failures = 0

    def check(condition, message):
        nonlocal failures
        if not condition:
            print("FAIL: %s" % message)
            failures += 1

    code, payload = run(BASE, BASE)
    check(code == 0, "identical captures compare equal (exit %d)" % code)
    check(payload["verdict"] == "IDENTICAL", "identical verdict")

    changed = BASE.replace("0x5a5a1234", "0x5a5a1235")
    code, payload = run(BASE, changed)
    check(code == 1, "a changed value must exit 1 (got %d)" % code)
    check(payload["verdict"] == "MISMATCH", "mismatch verdict")

    missing = BASE.replace("DIAG_CTR=0x84448004\n", "")
    code, payload = run(BASE, missing)
    check(code == 1, "a missing key must exit 1 (got %d)" % code)

    code, payload = run("no diagnostic lines here\n", BASE)
    check(code == 2, "nothing to compare must exit 2 (got %d)" % code)

    # Heartbeat indices are expected to differ between runs and are ignored.
    code, payload = run(BASE, BASE.replace("0x00000007", "0x0000002f"))
    check(code == 0, "heartbeat index is not part of the comparison")

    if failures:
        print("%d check(s) failed" % failures)
        return 1
    print("PASS: cold-boot comparison")
    return 0


if __name__ == "__main__":
    sys.exit(main())