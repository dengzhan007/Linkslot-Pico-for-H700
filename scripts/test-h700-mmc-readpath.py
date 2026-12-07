#!/usr/bin/env python3
"""Mutation tests for tools/check-h700-mmc-readpath.py (T1)."""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
TOOL = os.path.join(ROOT, "tools", "check-h700-mmc-readpath.py")
RECORD = os.path.join(ROOT, "config", "h700-mmc-readpath.json")

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def run(record):
    fd, path = tempfile.mkstemp(prefix="mmc-readpath-", suffix=".json")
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

    check(run(base).returncode == 0, "the recorded path passes")

    incomplete = json.loads(json.dumps(base))
    incomplete["status"] = "audited-host-partial"
    check(run(incomplete).returncode == 5, "a partial record exits 5")

    dma = json.loads(json.dumps(base))
    dma["dma_enabled"] = True
    check(run(dma).returncode == 2, "enabling DMA in the record exits 2")

    dma_site = json.loads(json.dumps(base))
    dma_site["sites"].append({"id": "S99", "fn": "mmc_trans_data_by_cpu",
                              "line": 1, "reg": "dlba", "dir": "w",
                              "semantics": "descriptor list"})
    check(run(dma_site).returncode == 2, "an IDMAC register site exits 2")

    bad_offset = json.loads(json.dumps(base))
    bad_offset["registers"]["blksz"] = 18
    check(run(bad_offset).returncode == 2, "an unaligned offset exits 2")

    no_semantics = json.loads(json.dumps(base))
    no_semantics["sites"][0]["semantics"] = ""
    check(run(no_semantics).returncode == 2, "a site without semantics exits 2")

    indirect = json.loads(json.dumps(base))
    indirect["indirect_calls_in_path"] = ["ops->foo"]
    check(run(indirect).returncode == 2, "an unresolved indirect call exits 2")

    duplicate = json.loads(json.dumps(base))
    duplicate["sites"][1]["id"] = duplicate["sites"][0]["id"]
    check(run(duplicate).returncode == 2, "a duplicate site id exits 2")

    dropped = json.loads(json.dumps(base))
    dropped["sites"] = [s for s in dropped["sites"]
                        if s["fn"] != "mmc_trans_data_by_cpu"]
    check(run(dropped).returncode == 2, "dropping a chain function exits 2")

    if failures:
        print("%d failure(s)" % len(failures))
        return 1
    print("h700-mmc-readpath: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
