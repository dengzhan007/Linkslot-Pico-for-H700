#!/usr/bin/env python3
"""Unit tests for scripts/audit-rg34xx-bl31-extent-cfg.py.

Synthetic AArch64 words are encoded here by hand, so the test does not need an
assembler. The cases pin reachability (a skipped reference is not a finding),
memory-operand detection, and the fail-closed verdicts for indirect branches
and materialised addresses.
"""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "audit-rg34xx-bl31-extent-cfg.py")

RET = 0xD65F03C0
NOP = 0xD503201F
BR_X2 = 0xD61F0040
MOVZ_X0_4A00_LSL16 = 0xD2A94000
MOVZ_X0_5000_LSL16 = 0xD2AA0000     # 0x50000000: outside the extent
ADD_X0_X0_0X800 = 0x91200000     # 0x4a00000 + 0x800: inside the extent
ADD_X0_X0_0X1000 = 0x91400400    # 0x4a00000 + 0x1000: outside the 32 KiB extent
LDR_W1_X0 = 0xB9400001
B_12 = 0x14000003

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def image(words):
    return b"".join(w.to_bytes(4, "little") for w in words)


def run(words, extra=()):
    tmpdir = tempfile.mkdtemp()
    path = os.path.join(tmpdir, "monitor.bin")
    out = os.path.join(tmpdir, "result.json")
    with open(path, "wb") as handle:
        handle.write(image(words))
    proc = subprocess.run([sys.executable, TOOL, "--monitor", path,
                           "--base", "0x48000000", "--json-out", out] + list(extra),
                          capture_output=True, text=True)
    data = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else None
    return proc, data


def main():
    proc, data = run([MOVZ_X0_5000_LSL16, ADD_X0_X0_0X1000, LDR_W1_X0, RET])
    check(proc.returncode == 0, "address outside the extent is accepted (rc=%d)"
          % proc.returncode)
    check(data["verdict"] == "no_reference", "verdict is no_reference")

    proc, data = run([MOVZ_X0_4A00_LSL16, ADD_X0_X0_0X800, LDR_W1_X0, RET])
    check(proc.returncode == 1, "reachable access exits 1 (rc=%d)" % proc.returncode)
    check(data["findings"] and data["findings"][0]["address"] == "0x4a000800",
          "the access address is reported")

    proc, data = run([NOP, BR_X2])
    check(proc.returncode == 2, "indirect branch exits 2 (rc=%d)" % proc.returncode)
    check(data["indirect"], "the indirect branch is named")

    # The reference sits at words 1-3 and is skipped by the entry branch.
    proc, data = run([B_12, MOVZ_X0_4A00_LSL16, ADD_X0_X0_0X800, LDR_W1_X0, RET])
    check(proc.returncode == 0, "skipped reference is not a finding (rc=%d)"
          % proc.returncode)
    check(not data["findings"], "no finding is recorded for unreachable code")

    # A literal pool word inside the extent is materialised but not yet used.
    # The high half is zero so the 8-byte literal value is 0x000000004a000000.
    proc, data = run([0x58000040, RET, 0x4A000000, 0x00000000])  # ldr x0, #8
    check(proc.returncode == 2, "materialised address exits 2 (rc=%d)"
          % proc.returncode)
    check(data["materialized"], "the materialised address is listed")

    # Indirect target resolved from a literal pool: ldr x3,#8; br x3; data
    # points at code at 0x48000010, which is a RET.
    proc, data = run([0x58000043, 0xD61F0060, 0x48000010, 0x00000000, RET])
    check(proc.returncode == 0, "literal-resolved branch is followed (rc=%d)"
          % proc.returncode)
    check(data["resolved"] and data["resolved"][0]["target"] == "0x48000010",
          "the resolved target is reported")

    # Indirect target resolved through a one-entry table:
    # mov x3,#0x48000000; ldr x3,[x3,#0x20]; br x3; table[0]=0x48000040; RET there.
    table_image = [0xD2A90003, 0xF9401063, 0xD61F0060] + [NOP] * 5 + \
                  [0x48000040, 0x00000000] + [NOP] * 7 + [RET]
    proc, data = run(table_image)
    check(proc.returncode == 0, "table-resolved branch is followed (rc=%d)"
          % proc.returncode)
    check(data["resolved"] and data["resolved"][0]["via"] == "table",
          "the table provenance is reported")

    # Register copied from an unknown source stays unresolved.
    proc, data = run([0xAA0003E3, 0xD61F0060])  # mov x3, x0; br x3
    check(proc.returncode == 2, "unknown register stays unresolved (rc=%d)"
          % proc.returncode)
    check(data["indirect"] and data["indirect"][0]["why"] == "unresolved",
          "the unresolved reason is reported")

    proc, _ = run([RET], extra=["--sha256", "00" * 32])
    check(proc.returncode == 3, "wrong monitor SHA exits 3 (rc=%d)"
          % proc.returncode)

    proc, _ = run([0x00000000])
    check(proc.returncode == 2, "undecodable word exits 2 (rc=%d)"
          % proc.returncode)

    if failures:
        print("%d check(s) failed" % len(failures))
        return 1
    print("PASS: BL31 extent CFG walk")
    return 0


if __name__ == "__main__":
    sys.exit(main())
