#!/usr/bin/env python3
"""Compare two cold-boot captures for reproducibility.

P2's repeatability criterion is "the same values on two independent cold
boots". Doing that by eye is how a mismatch gets missed, so this compares the
diagnostic key/value set mechanically. Timestamps, heartbeat indices and UART
chunk boundaries are deliberately not part of the comparison.

Exit codes: 0 equal, 1 mismatch, 2 nothing to compare.
"""
import argparse
import json
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*m")
PAIR = re.compile(r"\b([A-Z][A-Z0-9_]*)=(0x[0-9a-fA-F]+|\d+)\b")

DEFAULT_PREFIXES = ("DIAG_", "MMU_", "SCRATCH_", "H700_P3_")
IGNORED_KEYS = ("H700_WDT_HEARTBEAT",)


def extract(text, prefixes):
    text = ANSI.sub("", text)
    values = {}
    for line in text.splitlines():
        for key, value in PAIR.findall(line):
            if key in IGNORED_KEYS:
                continue
            if not any(key.startswith(prefix) for prefix in prefixes):
                continue
            values[key] = value.lower()
    return values


def compare(first, second):
    problems = []
    for key in sorted(first):
        if key not in second:
            problems.append("missing in B: %s=%s" % (key, first[key]))
        elif first[key] != second[key]:
            problems.append("%s: %s != %s" % (key, first[key], second[key]))
    for key in sorted(second):
        if key not in first:
            problems.append("missing in A: %s=%s" % (key, second[key]))
    return problems


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--a", required=True)
    parser.add_argument("--b", required=True)
    parser.add_argument("--prefix", action="append", default=None,
                        help="key prefix to compare; repeatable")
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args(argv)

    prefixes = tuple(args.prefix) if args.prefix else DEFAULT_PREFIXES
    with open(args.a, "r", encoding="utf-8", errors="replace") as handle:
        first = extract(handle.read(), prefixes)
    with open(args.b, "r", encoding="utf-8", errors="replace") as handle:
        second = extract(handle.read(), prefixes)

    if not first or not second:
        result = {"verdict": "NOTHING_TO_COMPARE",
                  "keys_a": len(first), "keys_b": len(second)}
        print(json.dumps(result, indent=2))
        return 2

    problems = compare(first, second)
    result = {
        "verdict": "IDENTICAL" if not problems else "MISMATCH",
        "keys": len(first),
        "problems": problems,
        "values": first,
    }
    payload = json.dumps(result, indent=2) + "\n"
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            handle.write(payload)
    sys.stdout.write(payload)
    print("verdict: %s (%d problem(s))" % (result["verdict"], len(problems)), file=sys.stderr)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))