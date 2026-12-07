#!/usr/bin/env python3
"""Unit tests for tools/parse-h700-meter-report.py."""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.normpath(os.path.join(HERE, "..", "tools",
                                     "parse-h700-meter-report.py"))

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def run(text, freq=None):
    tmpdir = tempfile.mkdtemp()
    report = os.path.join(tmpdir, "report.txt")
    out = os.path.join(tmpdir, "report.json")
    with open(report, "w", encoding="utf-8") as handle:
        handle.write(text)
    cmd = [sys.executable, TOOL, report, "--json-out", out]
    if freq is not None:
        cmd += ["--freq", freq]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    data = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else None
    return proc, data


GOOD = """\
H700_SHIM_SD_READY
SHIM_LOAD_TOTAL_CNT=3000000
SHIM_LOAD_READ_CNT=2000000
SHIM_LOAD_CRC_CNT=800000
SHIM_LOAD_OTHER_CNT=200000
SHIM_LOAD_BYTES=1048576
SHIM_LOAD_SECTORS=2048
"""


def main():
    proc, data = run(GOOD)
    check(proc.returncode == 0, "valid report accepted (rc=%d)" % proc.returncode)
    check(data["ms"]["total"] == 125.0, "total milliseconds")
    check(data["ms"]["read"] == 83.333, "read milliseconds")
    check(data["mbps"]["read"] == 12.583, "read MB/s")
    check(data["mbps"]["crc"] == 31.457, "CRC MB/s")

    proc, _ = run("SHIM_LOAD_TOTAL_CNT=1\n")
    check(proc.returncode == 2, "missing tags exit 2 (rc=%d)" % proc.returncode)

    proc, _ = run(GOOD.replace("SHIM_LOAD_OTHER_CNT=200000",
                                "SHIM_LOAD_OTHER_CNT=100000"))
    check(proc.returncode == 3, "phase sum mismatch exits 3 (rc=%d)"
          % proc.returncode)

    proc, _ = run(GOOD.replace("SHIM_LOAD_SECTORS=2048",
                                "SHIM_LOAD_SECTORS=1024"))
    check(proc.returncode == 3, "sector mismatch exits 3 (rc=%d)"
          % proc.returncode)

    proc, _ = run(GOOD.replace("SHIM_LOAD_READ_CNT=2000000",
                                "SHIM_LOAD_READ_CNT=0")
                   .replace("SHIM_LOAD_OTHER_CNT=200000",
                            "SHIM_LOAD_OTHER_CNT=2200000"))
    check(proc.returncode == 4, "zero phase exits 4 (rc=%d)" % proc.returncode)

    hexed = (GOOD.replace("SHIM_LOAD_TOTAL_CNT=3000000", "SHIM_LOAD_TOTAL_CNT=0x2dc6c0")
                 .replace("SHIM_LOAD_READ_CNT=2000000", "SHIM_LOAD_READ_CNT=0x1e8480")
                 .replace("SHIM_LOAD_CRC_CNT=800000", "SHIM_LOAD_CRC_CNT=0xc3500")
                 .replace("SHIM_LOAD_OTHER_CNT=200000", "SHIM_LOAD_OTHER_CNT=0x30d40"))
    proc, data = run(hexed)
    check(proc.returncode == 0, "hex values accepted (rc=%d)" % proc.returncode)
    check(data["counts"]["total"] == 3000000, "hex total decoded")

    proc, data = run(GOOD, freq="24000000")
    check(proc.returncode == 0 and data["freq_hz"] == 24000000,
          "explicit frequency accepted")

    proc, _ = run(GOOD, freq="0")
    check(proc.returncode == 2, "zero frequency exits 2 (rc=%d)" % proc.returncode)

    if failures:
        print("%d check(s) failed" % len(failures))
        return 1
    print("PASS: load meter report parser")
    return 0


if __name__ == "__main__":
    sys.exit(main())
