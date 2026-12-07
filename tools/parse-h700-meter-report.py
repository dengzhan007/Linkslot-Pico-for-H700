#!/usr/bin/env python3
"""Parse the H700 shim's segmented load report.

The shim emits TAG=VALUE lines while loading a payload. This tool turns them
into one machine-checked record:

    bytes, sectors, total/read/CRC/other counts, milliseconds and MB/s

and refuses reports whose phases do not add up. A rate is only reported when
the corresponding phase actually ran, so a zero-length segment is an error,
not an infinite rate.
"""

import argparse
import json
import re
import sys

TAG = re.compile(r"^([A-Z][A-Z0-9_]*)=(\S+)\s*$")

REQUIRED = (
    "SHIM_LOAD_TOTAL_CNT",
    "SHIM_LOAD_READ_CNT",
    "SHIM_LOAD_CRC_CNT",
    "SHIM_LOAD_OTHER_CNT",
    "SHIM_LOAD_BYTES",
    "SHIM_LOAD_SECTORS",
)


def parse_tags(text):
    tags = {}
    for line in text.splitlines():
        match = TAG.match(line.strip())
        if not match:
            continue
        name, raw = match.groups()
        try:
            tags[name] = int(raw, 0)
        except ValueError:
            tags[name] = None
    return tags


def evaluate(tags, freq_hz):
    missing = [name for name in REQUIRED if tags.get(name) is None]
    if missing:
        return 2, {"errors": ["missing or malformed: " + ", ".join(missing)]}

    total = tags["SHIM_LOAD_TOTAL_CNT"]
    read = tags["SHIM_LOAD_READ_CNT"]
    crc = tags["SHIM_LOAD_CRC_CNT"]
    other = tags["SHIM_LOAD_OTHER_CNT"]
    nbytes = tags["SHIM_LOAD_BYTES"]
    sectors = tags["SHIM_LOAD_SECTORS"]

    errors = []
    if read + crc + other != total:
        errors.append("phases %d+%d+%d do not sum to %d"
                      % (read, crc, other, total))
    if nbytes % 512 or sectors != nbytes // 512:
        errors.append("sectors %d do not match %d bytes" % (sectors, nbytes))
    if errors:
        return 3, {"errors": errors}

    if total <= 0 or read <= 0 or crc <= 0:
        return 4, {"errors": ["a measured phase is zero; no rate is meaningful"]}

    seconds = {name: value / float(freq_hz)
               for name, value in (("total", total), ("read", read), ("crc", crc))}

    def mbps(counts):
        return round((nbytes / 1e6) / (counts / float(freq_hz)), 3)

    return 0, {
        "schema": "h700-load-meter/v1",
        "freq_hz": freq_hz,
        "bytes": nbytes,
        "sectors": sectors,
        "counts": {"total": total, "read": read, "crc": crc, "other": other},
        "ms": {name: round(value * 1000.0, 3) for name, value in seconds.items()},
        "mbps": {"read": mbps(read), "crc": mbps(crc), "overall": mbps(total)},
        "errors": [],
    }


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("report", nargs="?", help="capture text (default: stdin)")
    parser.add_argument("--freq", default="24000000",
                        help="CNTFRQ in Hz (default 24000000)")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    text = open(args.report, encoding="utf-8", errors="replace").read() \
        if args.report else sys.stdin.read()

    try:
        freq = int(args.freq, 0)
    except ValueError:
        print("error: bad --freq %r" % args.freq, file=sys.stderr)
        return 2
    if freq <= 0:
        print("error: --freq must be positive", file=sys.stderr)
        return 2

    code, result = evaluate(parse_tags(text), freq)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, sort_keys=True)
            handle.write("\n")
    if code != 0:
        for message in result.get("errors", []):
            print("FAIL: %s" % message, file=sys.stderr)
    else:
        print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
