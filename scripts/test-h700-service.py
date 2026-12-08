#!/usr/bin/env python3
"""Compile and run the H700 payload service host regression without MMIO."""
import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "platform/h700/boot/shim/h700_service.c"
TEST = ROOT / "platform/h700/boot/shim/tests/h700_service_host_test.c"
INCLUDE = ROOT / "platform/h700/boot/shim"
CC = os.environ.get("CC", "cc")

with tempfile.TemporaryDirectory(prefix="h700-service-test-") as temp:
    binary = pathlib.Path(temp) / "h700-service-test"
    subprocess.run(
        [CC, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
         "-I", str(INCLUDE), str(SOURCE), str(TEST), "-o", str(binary)],
        check=True,
    )
    subprocess.run([str(binary)], check=True)
