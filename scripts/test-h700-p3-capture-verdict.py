#!/usr/bin/env python3
"""Host regression for scripts/parse-h700-p3-capture.py.

Captures are synthetic. The CID vector is the repository's own test vector A,
so the CRC7 check is exercised against a value that was validated against SD
command check points, not against this parser's output.
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARSER = os.path.join(ROOT, "scripts", "parse-h700-p3-capture.py")

CID = ["0x03534453", "0x43313647", "0x80123456", "0x780136ff"]
SECTORS = 30375936


def capture(stage=0, stage_name="ok", cid=None, sectors=SECTORS,
            begin=True, end=True):
    cid = cid or CID
    lines = []
    if begin:
        lines.append("H700_P3_SD_BEGIN")
    for stage_tag in ("PIO_CLOCK", "BUS", "PINS", "IDENTIFY"):
        lines.append("H700_P3_STAGE_%s?" % stage_tag)
    if stage == 0:
        for index, word in enumerate(cid):
            lines.append("CID%d=%s" % (index, word))
        for index in range(4):
            lines.append("CSD%d=0x%08x" % (index, index))
        lines.append("SD_RCA=0x00000001")
        lines.append("SD_OCR=0xc0ff8000")
        lines.append("SD_SECTORS_HI=0x%08x" % (sectors >> 32))
        lines.append("SD_SECTORS_LO=0x%08x" % (sectors & 0xffffffff))
    if end:
        lines.append("H700_P3_SD_END")
    lines.append("DIAG_P3_SD_STAGE=0x%08x" % stage)
    lines.append("DIAG_P3_SD_STAGE_NAME=%s" % stage_name)
    lines.append("H700_DIAG_END")
    return "\n".join(lines) + "\n"


def run(text, extra=()):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "capture.log")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        out = os.path.join(tmp, "verdict.json")
        process = subprocess.run(
            [sys.executable, PARSER, "--capture", path, "--json-out", out]
            + list(extra),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        payload = json.loads(open(out, encoding="utf-8").read())
        return process.returncode, payload


def main():
    failures = 0

    def check(condition, message):
        nonlocal failures
        if not condition:
            print("FAIL: %s" % message)
            failures += 1

    code, payload = run(capture(), ["--expect-sectors", str(SECTORS)])
    check(code == 0, "complete capture must pass (exit %d)" % code)
    check(payload["verdict"] == "PASS_P3_SD_IDENTIFIED", "pass verdict")
    check(payload["crc7_ok"] is True, "CRC7 must verify")

    code, payload = run(capture())
    check(code == 0, "capacity is optional when not requested")

    code, payload = run(capture(stage=5, stage_name="identify"))
    check(code == 2, "a failing stage must exit 2 (got %d)" % code)
    check(payload["verdict"] == "FAIL_AT_STAGE", "stage verdict")

    bad = list(CID)
    bad[0] = "0x03534452"
    code, payload = run(capture(cid=bad))
    check(code == 3, "a wrong CID must exit 3 (got %d)" % code)
    check(payload["verdict"] == "FAIL_CRC7", "crc verdict")

    code, payload = run(capture(), ["--expect-sectors", "1000"])
    check(code == 4, "a capacity mismatch must exit 4 (got %d)" % code)

    code, payload = run(capture(begin=False))
    check(code == 5, "a capture without BEGIN must exit 5 (got %d)" % code)

    code, payload = run(capture(end=False))
    check(code == 5, "a capture without END must exit 5 (got %d)" % code)

    if failures:
        print("%d check(s) failed" % failures)
        return 1
    print("PASS: P3 capture verdict")
    return 0


if __name__ == "__main__":
    sys.exit(main())