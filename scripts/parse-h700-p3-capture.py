#!/usr/bin/env python3
"""Verdict for the P3 SD identification capture.

The tool reads a receive-only UART capture and decides whether the P3 block
finished, without a human counting lines. It re-derives the CID CRC7 instead
of trusting the firmware's own verdict, so a truncated or misparsed CID cannot
pass silently.

Exit codes: 0 PASS, 2 FAIL_AT_STAGE, 3 FAIL_CRC7, 4 FAIL_CAPACITY,
5 INCOMPLETE.
"""
import argparse
import json
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*m")
EMIT = re.compile(r"([A-Z][A-Z0-9_]*)=(0x[0-9a-fA-F]{8})\b")
STAGE = re.compile(r"H700_P3_STAGE_([A-Z0-9_]+)\?")

EXIT_PASS = 0
EXIT_STAGE = 2
EXIT_CRC = 3
EXIT_CAPACITY = 4
EXIT_INCOMPLETE = 5
EXIT_IDENTITY = 6


def cid_bytes(words):
    """CID bytes in on-wire order: byte 0 is bits 127..120."""
    out = []
    for index in range(16):
        word = words[index // 4]
        out.append((word >> (24 - 8 * (index % 4))) & 0xFF)
    return out


def identity_from_cid(words):
    """Field view used by sunxi_sd_cid_parse(): MID, OID, PNM."""
    raw = cid_bytes(words)
    product = bytes(raw[3:8]).decode("ascii", "replace")
    return {
        "manufacturer_id": raw[0],
        "oem_id": (raw[1] << 8) | raw[2],
        "product_name": product,
    }


def compare_profile(identity, sectors, profile):
    """Field-wise comparison; only fields the profile states are enforced."""
    problems = []
    if "manufacturer_id" in profile and identity["manufacturer_id"] != profile["manufacturer_id"]:
        problems.append("manufacturer_id %d != %d" % (identity["manufacturer_id"], profile["manufacturer_id"]))
    if "oem_id" in profile and identity["oem_id"] != profile["oem_id"]:
        problems.append("oem_id %d != %d" % (identity["oem_id"], profile["oem_id"]))
    if "product_name" in profile and identity["product_name"] != profile["product_name"]:
        problems.append("product_name %r != %r" % (identity["product_name"], profile["product_name"]))
    if "sectors" in profile and sectors != profile["sectors"]:
        problems.append("sectors %s != %s" % (sectors, profile["sectors"]))
    return problems


def crc7(words):
    """CRC7 over CID bits 127..8, polynomial x^7+x^3+1 (0x09), MSB first."""
    crc = 0
    for index in range(15):
        word = words[index // 4]
        byte = (word >> (24 - 8 * (index % 4))) & 0xFF
        for bit in range(8):
            incoming = (byte >> (7 - bit)) & 1
            top = (crc >> 6) & 1
            crc = (crc << 1) & 0x7F
            if top ^ incoming:
                crc ^= 0x09
    return crc & 0x7F


def parse(text):
    text = ANSI.sub("", text)
    values = {}
    stage_lines = []
    for raw in text.splitlines():
        line = raw.strip()
        for name, value in EMIT.findall(line):
            values[name] = int(value, 16)
        match = STAGE.search(line)
        if match:
            stage_lines.append(match.group(1).lower())

    fields = {}
    for index in range(4):
        fields["CID%d" % index] = values.get("CID%d" % index)
        fields["CSD%d" % index] = values.get("CSD%d" % index)
    fields["SD_RCA"] = values.get("SD_RCA")
    fields["SD_OCR"] = values.get("SD_OCR")
    fields["sectors"] = None
    hi = values.get("SD_SECTORS_HI")
    lo = values.get("SD_SECTORS_LO")
    if hi is not None and lo is not None:
        fields["sectors"] = (hi << 32) | lo

    return {
        "values": values,
        "fields": fields,
        "stages": stage_lines,
        "has_begin": "H700_P3_SD_BEGIN" in text,
        "has_end": "H700_P3_SD_END" in text,
        "diag_stage": values.get("DIAG_P3_SD_STAGE"),
        "diag_name": None,
    }


def diag_name(text):
    match = re.search(r"DIAG_P3_SD_STAGE_NAME=([A-Za-z0-9_-]+)", ANSI.sub("", text))
    return match.group(1) if match else None


def verdict(parsed, text, expect_sectors):
    name = diag_name(text)
    result = {
        "verdict": None,
        "stage": parsed["diag_stage"],
        "stage_name": name,
        "stages_seen": parsed["stages"],
        "cid": [parsed["fields"]["CID%d" % i] for i in range(4)],
        "csd": [parsed["fields"]["CSD%d" % i] for i in range(4)],
        "rca": parsed["fields"]["SD_RCA"],
        "ocr": parsed["fields"]["SD_OCR"],
        "sectors": parsed["fields"]["sectors"],
        "expected_sectors": expect_sectors,
        "crc7_ok": None,
        "has_begin": parsed["has_begin"],
        "has_end": parsed["has_end"],
    }

    if not parsed["has_begin"]:
        result["verdict"] = "INCOMPLETE"
        result["reason"] = "no H700_P3_SD_BEGIN marker"
        return result, EXIT_INCOMPLETE
    if parsed["diag_stage"] is None:
        last = parsed["stages"][-1] if parsed["stages"] else "unknown"
        result["verdict"] = "FAIL_AT_STAGE"
        result["reason"] = "capture ended before DIAG_P3_SD_STAGE (last stage: %s)" % last
        return result, EXIT_STAGE
    if parsed["diag_stage"] != 0:
        result["verdict"] = "FAIL_AT_STAGE"
        result["reason"] = "stage %d (%s)" % (
            parsed["diag_stage"], name or "unnamed")
        return result, EXIT_STAGE
    if not parsed["has_end"]:
        result["verdict"] = "INCOMPLETE"
        result["reason"] = "no H700_P3_SD_END marker"
        return result, EXIT_INCOMPLETE

    cid = result["cid"]
    if any(word is None for word in cid):
        result["verdict"] = "INCOMPLETE"
        result["reason"] = "CID words missing"
        return result, EXIT_INCOMPLETE
    if (cid[3] & 1) != 1:
        result["verdict"] = "FAIL_CRC7"
        result["reason"] = "CID end bit is clear"
        return result, EXIT_CRC

    computed = crc7(cid)
    encoded = (cid[3] >> 1) & 0x7F
    result["identity"] = identity_from_cid(cid)
    result["crc7_computed"] = computed
    result["crc7_encoded"] = encoded
    result["crc7_ok"] = computed == encoded
    if computed != encoded:
        result["verdict"] = "FAIL_CRC7"
        result["reason"] = "CRC7 %02x != %02x" % (computed, encoded)
        return result, EXIT_CRC

    if expect_sectors is not None:
        if result["sectors"] != expect_sectors:
            result["verdict"] = "FAIL_CAPACITY"
            result["reason"] = "sectors %s != %s" % (
                result["sectors"], expect_sectors)
            return result, EXIT_CAPACITY

    result["verdict"] = "PASS_P3_SD_IDENTIFIED"
    result["reason"] = "stage 0, CRC7 verified, capacity accepted"
    return result, EXIT_PASS


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", required=True)
    parser.add_argument("--expect-sectors", type=int, default=None)
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--emit-profile", default=None)
    parser.add_argument("--expect-profile", default=None)
    args = parser.parse_args(argv)

    with open(args.capture, "r", encoding="utf-8", errors="replace") as handle:
        text = handle.read()

    parsed = parse(text)
    result, code = verdict(parsed, text, args.expect_sectors)

    if args.emit_profile and result.get("identity"):
        profile = dict(result["identity"])
        profile["sectors"] = result["sectors"]
        with open(args.emit_profile, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(profile, indent=2) + "\n")

    if args.expect_profile and result.get("identity"):
        with open(args.expect_profile, "r", encoding="utf-8") as handle:
            profile = json.load(handle)
        problems = compare_profile(result["identity"], result["sectors"], profile)
        result["profile_problems"] = problems
        if problems and code == EXIT_PASS:
            result["verdict"] = "FAIL_IDENTITY"
            result["reason"] = "; ".join(problems)
            code = EXIT_IDENTITY

    payload = json.dumps(result, indent=2) + "\n"
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            handle.write(payload)
    sys.stdout.write(payload)
    print("verdict: %s (exit %d)" % (result["verdict"], code))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
