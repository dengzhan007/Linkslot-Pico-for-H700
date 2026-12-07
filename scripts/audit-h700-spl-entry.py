#!/usr/bin/env python3
"""Check how the pinned BaseOS SPL reaches the payload (BL33).

The alternative-handoff option B wants to jump straight from SPL to the
payload. Before designing that, the existing contract has to be pinned:

  * which addresses receive the u-boot/monitor/DTBO/DTB items,
  * whether SPL branches to BL33 directly or resets into BL31,
  * whether the watchdog is armed and caches are off before entry.

This tool reads the pinned SPL sources and reports those facts. It fails when
it finds a direct branch to the payload (which would mean option B is partly
implemented) or when the expected RMR-based entry disappears.
"""

import argparse
import json
import pathlib
import re
import sys

PAYLOAD = 0x4A000000
MONITOR = 0x48000000
WATCHDOG_VALUE = "0x14af"

RMR = re.compile(r"\brmr_el3\b")
DIRECT_JUMP = re.compile(
    r"\(\s*void\s*\(\s*\*\s*\)\s*\([^)]*\)\s*\)\s*0x0?4a000000|"
    r"bx\s+.*4a000000|\bb\s+0x0?4a000000\b", re.IGNORECASE)


def read_sources(root):
    seen = set()
    files = []
    for pattern in ("*.c", "*.h", "*.S", "*.s"):
        for path in sorted(pathlib.Path(root).rglob(pattern)):
            key = str(path.resolve()).lower()
            if key in seen:
                continue
            seen.add(key)
            files.append(path)
    return [(path, path.read_text(encoding="utf-8", errors="replace"))
            for path in files]


def scan(root):
    sources = read_sources(root)
    if not sources:
        return None

    rmr_sites = []
    direct = []
    watchdog = []
    cache_off = []
    payload_hits = []
    monitor_hits = []

    for path, text in sources:
        name = str(path.relative_to(root)).replace("\\", "/")
        for lineno, line in enumerate(text.splitlines(), 1):
            if RMR.search(line):
                kind = "write" if "msr" in line else "read"
                rmr_sites.append({"file": name, "line": lineno,
                                  "kind": kind, "text": line.strip()})
            if DIRECT_JUMP.search(line):
                direct.append({"file": name, "line": lineno,
                               "text": line.strip()})
            if WATCHDOG_VALUE in line:
                watchdog.append({"file": name, "line": lineno})
            if "cache_off" in line or "disable_caches" in line:
                cache_off.append({"file": name, "line": lineno})
            if "0x4a000000" in line.lower():
                payload_hits.append({"file": name, "line": lineno,
                                     "text": line.strip()})
            if "0x48000000" in line.lower():
                monitor_hits.append({"file": name, "line": lineno,
                                     "text": line.strip()})

    if direct:
        verdict = "direct_branch_present"
    elif rmr_sites:
        verdict = "via_monitor"
    else:
        verdict = "no_entry_found"

    return {
        "schema": "h700-spl-entry-audit/v1",
        "payload_destination": "0x%08x" % PAYLOAD,
        "monitor_entry": "0x%08x" % MONITOR,
        "payload_mentions": payload_hits,
        "monitor_mentions": monitor_hits,
        "rmr_sites": rmr_sites,
        "direct_branch": direct,
        "watchdog_writes": watchdog,
        "cache_disable": cache_off,
        "verdict": verdict,
    }


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--spl-dir", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    result = scan(args.spl_dir)
    if result is None:
        print("error: no SPL sources under %s" % args.spl_dir, file=sys.stderr)
        return 2

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, sort_keys=True)
            handle.write("\n")

    summary = {key: result[key] for key in
               ("verdict", "rmr_sites", "direct_branch",
                "watchdog_writes", "cache_disable")}
    print(json.dumps(summary, sort_keys=True))
    return 0 if result["verdict"] == "via_monitor" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
