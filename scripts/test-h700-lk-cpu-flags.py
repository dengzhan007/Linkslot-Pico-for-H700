#!/usr/bin/env python3
"""Qualify the pinned GNU AArch32 toolchain's Cortex-A53 versus Cortex-A9 flags."""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path


SOURCE = r"""
unsigned int h700_cpu_flag_probe(volatile unsigned int value) {
    return (value << 3) ^ (value >> 2) ^ 0x5a5a1234u;
}
"""


def run(command: list[str], *, output: Path | None = None) -> str:
    result = subprocess.run(
        command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        check=False,
    )
    if output is not None:
        output.write_text("$ " + " ".join(command) + "\n" + result.stdout, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(command)}\n{result.stdout[-8000:]}"
        )
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    gcc = shutil.which("arm-none-eabi-gcc")
    readelf = shutil.which("arm-none-eabi-readelf")
    if not gcc or not readelf:
        raise RuntimeError("arm-none-eabi-gcc and arm-none-eabi-readelf are required")

    (out / "probe.c").write_text(SOURCE, encoding="utf-8")
    version = run([gcc, "--version"])
    machine = run([gcc, "-dumpmachine"])
    reports = [
        "# H700 AArch32 CPU flag qualification",
        "",
        f"- Compiler: `{gcc}`",
        f"- Target: `{machine.strip()}`",
        f"- Version: {version.splitlines()[0]}",
        "",
        "Both profiles are freestanding compile-only probes. No LK image is linked.",
        "",
    ]

    profiles = (
        ("cortex-a9", ["-mcpu=cortex-a9"], "cortex-a9"),
        ("cortex-a53", ["-mcpu=cortex-a53"], "cortex-a53"),
        # Candidate keeps the AArch32 ISA floor at ARMv7-A while applying
        # Cortex-A53 scheduling/tuning; do not assume it is equivalent to
        # -mcpu=cortex-a53 until the emitted attributes are inspected.
        ("armv7-a-mtune-cortex-a53",
         ["-march=armv7-a", "-mtune=cortex-a53"], None),
    )
    for profile, cpu_flags, expected_cpu_name in profiles:
        # GCC's Tag_CPU_name is descriptive ELF metadata, not a reliable
        # report of the -mcpu tuning selection. Capture GCC's effective
        # target-option report separately and validate the emitted ISA/state
        # attributes without equating Tag_CPU_name to the requested CPU.
        target_options = run([gcc, *cpu_flags, "-Q", "--help=target"])
        (out / f"{profile}.target-options.txt").write_text(
            target_options, encoding="utf-8"
        )
        for state, state_flags in (("arm", ["-marm"]), ("thumb", ["-mthumb"])):
            stem = f"{profile}-{state}"
            obj = out / f"{stem}.o"
            compile_log = out / f"{stem}.compile.log"
            command = [
                gcc, "-std=c11", "-O2", "-ffreestanding", "-fno-builtin",
                "-Wall", "-Wextra", "-Werror", *cpu_flags,
                *state_flags, "-c", str(out / "probe.c"), "-o", str(obj),
            ]
            run(command, output=compile_log)
            attributes = run([readelf, "-A", str(obj)])
            (out / f"{stem}.attributes.txt").write_text(attributes, encoding="utf-8")
            if "Tag_CPU_arch" not in attributes:
                raise RuntimeError(f"{stem}: ELF attributes do not report Tag_CPU_arch")
            cpu_name = next(
                (line.split(":", 1)[1].strip().strip('"')
                 for line in attributes.splitlines()
                 if line.strip().startswith("Tag_CPU_name:")),
                "",
            )
            # Tag_CPU_name may legitimately be the architecture label
            # (for example "7-A") even when -mcpu=cortex-a9 was selected.
            # It is retained in the report, but is not used as CPU identity.
            if state == "thumb" and "Tag_THUMB_ISA_use" not in attributes:
                raise RuntimeError(f"{stem}: Thumb object lacks Tag_THUMB_ISA_use")
            if state == "arm" and "Tag_ARM_ISA_use" not in attributes:
                raise RuntimeError(f"{stem}: ARM-state object lacks Tag_ARM_ISA_use")
            arch_line = next(
                (line.strip() for line in attributes.splitlines()
                 if line.strip().startswith("Tag_CPU_arch:")),
                "Tag_CPU_arch: unavailable",
            )
            reports.extend([
                f"## {profile} / {state}",
                "",
                f"- Compile: PASS (`{obj.name}`)",
                f"- ELF CPU name metadata: `{cpu_name or 'not emitted'}` (descriptive; not treated as -mcpu identity)",
                f"- {arch_line}",
                f"- Effective GCC target options: `{profile}.target-options.txt`",
                f"- ELF attributes: `{stem}.attributes.txt`",
                "",
            ])

    (out / "REPORT.md").write_text("\n".join(reports) + "\n", encoding="utf-8")
    print("\n".join(reports))


if __name__ == "__main__":
    main()
