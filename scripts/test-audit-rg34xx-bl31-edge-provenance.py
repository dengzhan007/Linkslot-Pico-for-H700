#!/usr/bin/env python3
"""Unit tests for scripts/audit-rg34xx-bl31-edge-provenance.py."""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "audit-rg34xx-bl31-edge-provenance.py")

RET = 0xD65F03C0
BR_X0 = 0xD61F0000
BR_X14 = 0xD61F01C0
LDR_X0_X1_0X10 = 0xF9400820
LDR_X0_LIT_8 = 0x58000040
MOVZ_X0_4803 = 0xD2A90060      # movz x0, #0x4803, lsl #16
ADRP_X0_4803C000 = 0x900001E0  # adrp x0, 0x4803c000
LDR_X0_X0_0X48 = 0xF9402400
NOP = 0xD503201F

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def run(words, site, reg, extra=()):
    root = tempfile.mkdtemp()
    monitor = os.path.join(root, "monitor.bin")
    cfg = os.path.join(root, "cfg.json")
    out = os.path.join(root, "prov.json")
    with open(monitor, "wb") as handle:
        handle.write(b"".join(word.to_bytes(4, "little") for word in words))
    with open(cfg, "w", encoding="utf-8") as handle:
        json.dump({"indirect": [{"pc": "0x%08x" % site, "reg": reg}]}, handle)
    proc = subprocess.run([sys.executable, TOOL, "--monitor", monitor,
                           "--cfg", cfg, "--json-out", out] + list(extra),
                          capture_output=True, text=True)
    data = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else None
    return proc, data


def main():
    proc, data = run([LDR_X0_X1_0X10, BR_X0], 0x48000004, "x0")
    check(proc.returncode == 2, "struct load stays incomplete (rc=%d)"
          % proc.returncode)
    check(data["edges"][0]["origin"] == "struct", "struct origin is named")

    proc, data = run([NOP, BR_X14], 0x48000004, "x14")
    check(proc.returncode == 2, "context register stays incomplete (rc=%d)"
          % proc.returncode)
    check(data["edges"][0]["origin"] == "context", "context origin is named")

    proc, data = run([LDR_X0_LIT_8, BR_X0, 0x48000020, 0x00000000],
                     0x48000004, "x0")
    check(proc.returncode == 0, "literal target outside the extent is closed (rc=%d)"
          % proc.returncode)
    check(data["edges"][0]["verdict"] == "bounded", "literal is bounded")

    # A global pointer in BSS with no store in the image: the origin is known,
    # the value is not, so it must stay incomplete.
    proc, data = run([ADRP_X0_4803C000, LDR_X0_X0_0X48, BR_X0],
                     0x48000008, "x0")
    check(proc.returncode == 2, "BSS pointer without writer stays incomplete (rc=%d)"
          % proc.returncode)
    check(data["edges"][0]["origin"] == "global", "global origin is named")
    check(data["edges"][0]["verdict"] in ("unknown", "global_without_writer"),
          "a BSS pointer without a resident value stays unknown")
    check(data["edges"][0]["address"] == 0x4803C048,
          "the global address is recorded")

    proc, _ = run([NOP, BR_X14], 0x48000004, "x14",
                  extra=["--sha256", "00" * 32])
    check(proc.returncode == 3, "wrong monitor SHA exits 3 (rc=%d)"
          % proc.returncode)

    if failures:
        print("%d check(s) failed" % len(failures))
        return 1
    print("PASS: BL31 edge provenance")
    return 0


if __name__ == "__main__":
    sys.exit(main())
