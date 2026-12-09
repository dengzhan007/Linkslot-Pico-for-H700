#!/usr/bin/env python3
"""Mutation tests for the P3 boot and watchdog checkers."""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MEMORY = os.path.join(ROOT, "config", "h700-boot-memory.json")
WATCHDOG = os.path.join(ROOT, "config", "h700-watchdog-ownership.json")
MEMORY_TOOL = os.path.join(ROOT, "tools", "check-h700-boot-memory.py")
WATCHDOG_TOOL = os.path.join(ROOT, "tools", "check-h700-watchdog-ownership.py")


def run(command):
    return subprocess.run(command, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT)


def mutate(path, change):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    change(data)
    fd, name = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    with open(name, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    return name


def expect(label, command, code):
    result = run(command)
    if result.returncode != code:
        print("FAIL: %s (exit %d, expected %d)\n%s"
              % (label, result.returncode, code, result.stdout))
        return 1
    print("ok: %s" % label)
    return 0


def main():
    failures = 0

    failures += expect(
        "manifest is honestly incomplete",
        [sys.executable, MEMORY_TOOL, "--manifest", MEMORY], 5)

    wrong_payload_container = mutate(
        MEMORY, lambda d: d["ranges"][1].update({"container": "bl33-slot"}))
    failures += expect(
        "image-relative payload must be contained by the second-stage window",
        [sys.executable, MEMORY_TOOL, "--manifest", wrong_payload_container], 3)
    os.unlink(wrong_payload_container)

    overlapping = mutate(
        MEMORY, lambda d: d["ranges"][6].update({"base": "0x50200000"}))
    failures += expect(
        "overlapping siblings are rejected",
        [sys.executable, MEMORY_TOOL, "--manifest", overlapping], 3)
    os.unlink(overlapping)

    approved = mutate(
        MEMORY, lambda d: d["ranges"][0].update({"approved": True}))
    failures += expect(
        "an approved range is rejected",
        [sys.executable, MEMORY_TOOL, "--manifest", approved], 3)
    os.unlink(approved)

    missing = mutate(MEMORY, lambda d: d["ranges"][0].pop("owner"))
    failures += expect(
        "missing owner is rejected",
        [sys.executable, MEMORY_TOOL, "--manifest", missing], 3)
    os.unlink(missing)

    failures += expect(
        "watchdog contract passes",
        [sys.executable, WATCHDOG_TOOL, "--contract", WATCHDOG], 0)

    measured = mutate(
        WATCHDOG, lambda d: d.update({"measured": True}))
    failures += expect(
        "a claimed measurement is rejected",
        [sys.executable, WATCHDOG_TOOL, "--contract", measured], 3)
    os.unlink(measured)

    gap = mutate(
        WATCHDOG, lambda d: d["phases"][1].update({"start_ms": 6500}))
    failures += expect(
        "a phase gap is rejected",
        [sys.executable, WATCHDOG_TOOL, "--contract", gap], 3)
    os.unlink(gap)

    unknown = mutate(
        WATCHDOG, lambda d: d["phases"][2].update({"owner": "someone"}))
    failures += expect(
        "an undeclared owner is rejected",
        [sys.executable, WATCHDOG_TOOL, "--contract", unknown], 3)
    os.unlink(unknown)

    slow = mutate(
        WATCHDOG, lambda d: d["phases"][0].update({"reload_period_ms": 5000}))
    failures += expect(
        "a reload longer than half the budget is rejected",
        [sys.executable, WATCHDOG_TOOL, "--contract", slow], 3)
    os.unlink(slow)

    if failures:
        return 1
    print("PASS: P3 contract mutations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
