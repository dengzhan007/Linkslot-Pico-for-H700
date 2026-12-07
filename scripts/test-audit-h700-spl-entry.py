#!/usr/bin/env python3
"""Unit tests for scripts/audit-h700-spl-entry.py."""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "audit-h700-spl-entry.py")

failures = []

VIA_MONITOR = """\
static void enter(void) {
    writel(0x14af, (void *)0x030090b0);
    baseos_native_cache_off();
    memcpy((void *)0x4a000000, item, size);
    writel(0x48000000, (void *)rvbar);
    asm volatile("msr rmr_el3, x2; isb; 1: wfi; b 1b");
}
"""

DIRECT = """\
static void enter(void) {
    ((void (*)(void))0x4a000000)();
}
"""

NO_ENTRY = """\
static void idle(void) { for (;;) { } }
"""


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def run(files):
    root = tempfile.mkdtemp()
    spl = os.path.join(root, "spl")
    os.makedirs(spl)
    for name, text in files.items():
        with open(os.path.join(spl, name), "w", encoding="utf-8") as handle:
            handle.write(text)
    out = os.path.join(root, "result.json")
    proc = subprocess.run([sys.executable, TOOL, "--spl-dir", spl,
                           "--json-out", out], capture_output=True, text=True)
    data = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else None
    return proc, data


def main():
    proc, data = run({"native-boot.c": VIA_MONITOR})
    check(proc.returncode == 0, "RMR entry is accepted (rc=%d)" % proc.returncode)
    check(data["verdict"] == "via_monitor", "verdict is via_monitor")
    check(any(site["kind"] == "write" for site in data["rmr_sites"]),
          "the RMR write is recorded")
    check(data["watchdog_writes"] and data["cache_disable"],
          "watchdog and cache-disable facts are recorded")

    proc, data = run({"spl.c": DIRECT})
    check(proc.returncode == 1, "direct branch exits 1 (rc=%d)" % proc.returncode)
    check(data["verdict"] == "direct_branch_present", "direct branch is named")

    proc, data = run({"spl.c": NO_ENTRY})
    check(proc.returncode == 1, "missing entry exits 1 (rc=%d)" % proc.returncode)
    check(data["verdict"] == "no_entry_found", "missing entry is named")

    root = tempfile.mkdtemp()
    proc = subprocess.run([sys.executable, TOOL, "--spl-dir", root],
                          capture_output=True, text=True)
    check(proc.returncode == 2, "empty directory exits 2 (rc=%d)" % proc.returncode)

    if failures:
        print("%d check(s) failed" % len(failures))
        return 1
    print("PASS: SPL entry audit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
