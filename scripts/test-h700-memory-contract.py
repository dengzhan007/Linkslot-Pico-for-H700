#!/usr/bin/env python3
"""Unit tests for tools/h700-memory-contract.py."""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.normpath(os.path.join(HERE, "..", "tools",
                                     "h700-memory-contract.py"))

failures = []

MANIFEST = {
    "load": {"base": "0x50000000", "end": "0x50001000"},
    "bss": {"base": "0x50001000", "end": "0x50001200"},
    "sections": [{"name": ".stack", "addr": "0x50002000", "size": 0x1000}],
    "window": {"base": "0x50000000", "bytes": 0x200000},
}

CONTRACT = {
    "schema": "h700-memory-ranges/v1",
    "ranges": [
        {"name": "bl33", "base": "0x4a000000", "bytes": "0x8000", "owner": "bl33"},
        {"name": "staging", "base": "0x50200000", "bytes": "0x10000",
         "owner": "unknown"},
        {"name": "descriptor", "base": "0x50300000", "bytes": "0x1000",
         "owner": "unknown"},
    ],
}


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def run(manifest=None, contract=None, extra=()):
    tmpdir = tempfile.mkdtemp()
    mpath = os.path.join(tmpdir, "manifest.json")
    cpath = os.path.join(tmpdir, "contract.json")
    out = os.path.join(tmpdir, "result.json")
    with open(mpath, "w", encoding="utf-8") as handle:
        json.dump(MANIFEST if manifest is None else manifest, handle)
    with open(cpath, "w", encoding="utf-8") as handle:
        json.dump(CONTRACT if contract is None else contract, handle)
    proc = subprocess.run([sys.executable, TOOL, "--manifest", mpath,
                           "--contract", cpath, "--json-out", out] + list(extra),
                          capture_output=True, text=True)
    data = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else None
    return proc, data


def main():
    proc, data = run()
    check(proc.returncode == 0, "valid contract accepted (rc=%d)" % proc.returncode)
    check(data["memory_layout_approved"] is False,
          "contract never claims approval")
    check(data["unknown"] == ["staging", "descriptor"],
          "unknown owners are listed")

    overlapping = json.loads(json.dumps(CONTRACT))
    overlapping["ranges"].append({"name": "bad", "base": "0x50000800",
                                  "bytes": "0x1000", "owner": "stage"})
    proc, _ = run(contract=overlapping)
    check(proc.returncode == 3, "overlap exits 3 (rc=%d)" % proc.returncode)

    outside = json.loads(json.dumps(MANIFEST))
    outside["sections"][0]["addr"] = "0x50400000"
    proc, _ = run(manifest=outside)
    check(proc.returncode == 4, "stack outside the window exits 4 (rc=%d)"
          % proc.returncode)

    wrong_bl33 = json.loads(json.dumps(CONTRACT))
    wrong_bl33["ranges"][0]["bytes"] = "0x10000"
    proc, _ = run(contract=wrong_bl33)
    check(proc.returncode == 5, "wrong BL33 extent exits 5 (rc=%d)"
          % proc.returncode)

    proc, _ = run(extra=["--require-known"])
    check(proc.returncode == 5, "--require-known exits 5 (rc=%d)"
          % proc.returncode)

    broken = json.loads(json.dumps(MANIFEST))
    del broken["window"]
    proc, _ = run(manifest=broken)
    check(proc.returncode == 2, "broken manifest exits 2 (rc=%d)" % proc.returncode)

    if failures:
        print("%d check(s) failed" % len(failures))
        return 1
    print("PASS: memory contract checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
