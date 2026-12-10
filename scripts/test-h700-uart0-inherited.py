#!/usr/bin/env python3
"""Host-only regression for the opt-in H700 inherited UART0 writer."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    compiler = "cc"
    with tempfile.TemporaryDirectory(prefix="h700-uart0-test-") as tmp:
        out = Path(tmp)
        source = ROOT / "platform/h700/uart0_inherited.c"
        test = ROOT / "tests/test_h700_uart0_inherited.c"
        header = ROOT / "platform/h700"
        for enabled in (0, 1):
            exe = out / f"uart0-{enabled}"
            command = [
                compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
                "-DH700_UART0_HOST_TEST=1",
                f"-DH700_UART0_DEBUG_ENABLE={enabled}",
                "-DH700_UART0_POLL_LIMIT=300",
                "-I", str(header), str(source), str(test), "-o", str(exe),
            ]
            subprocess.run(command, check=True)
            subprocess.run([str(exe)], check=True)
            print(f"UART0 host regression: debug_enable={enabled}: PASS")


if __name__ == "__main__":
    main()
