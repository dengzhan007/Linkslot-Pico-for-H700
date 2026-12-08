#!/usr/bin/env python3
"""Regression test for the opt-in pre-BL33 snapshot logger patch."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCHER = ROOT / "scripts/patch-h700-spl-direct.py"

MONITOR = '        else if (!strcmp((char *)item, "monitor")) { destination = (void *)0x48000000; found |= 2; }\n'
SOURCE = (
    '#include <mmc.h>\n'
    'int baseos_vendor_handoff(struct blk_desc *card, u32 *result, const u8 *stock)\n'
    '{\n'
    '    baseos_checkpoint(card, 31);\n'
    '    u8 *package = (void *)0x42e00000;\n'
    '    if (blk_dread(card, 32800, 0xa00, package) != 0xa00 || fnv(package, 0x140000) != BASEOS_TOC_FNV)\n'
    '        return -1;\n'
    '    baseos_checkpoint(card, 32);\n'
    '    unsigned int found = 0;\n'
    '    for (unsigned int i = 0; i < 1; ++i) {\n'
    '        u8 *item = package + 64;\n'
    '        u32 offset = *(u32 *)(item + 64), size = *(u32 *)(item + 68);\n'
    '        void *destination;\n'
    '        if (!strcmp((char *)item, "u-boot")) { destination = (void *)0x4a000000; found |= 1; }\n'
    + MONITOR +
    '        else if (!strcmp((char *)item, "dtbo")) { destination = (void *)0x4a100000; found |= 4; }\n'
    '        else if (!strcmp((char *)item, "dtb")) { destination = (void *)0x4a200000; found |= 8; }\n'
    '        memcpy(destination, package + offset, size);\n'
    '    }\n'
    '    if (found != 15) return -1;\n'
    '    return -1;\n'
    '}\n'
)


def make_tree(root: Path) -> Path:
    uboot = root / "uboot"
    arch = uboot / "arch/arm/mach-sunxi"
    arch.mkdir(parents=True)
    (arch / "Makefile").write_text("# test makefile\n", encoding="utf-8")
    (arch / "baseos_vendor_handoff.c").write_text(SOURCE, encoding="utf-8")
    return uboot


def run_patcher(uboot: Path, *extra: str) -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(PATCHER),
            "--uboot",
            str(uboot),
            "--repo",
            str(ROOT),
            *extra,
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise AssertionError(
            "patcher failed (%d) with %r\nstdout:\n%s\nstderr:\n%s"
            % (result.returncode, extra, result.stdout, result.stderr)
        )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="h700-entry-snapshot-patch-") as temp:
        root = Path(temp)

        # The default patch must remain logger-free and keep the current direct
        # handoff path unchanged.
        default_tree = make_tree(root / "default")
        run_patcher(default_tree)
        run_patcher(default_tree, "--check")
        default_source = (default_tree / "arch/arm/mach-sunxi/baseos_vendor_handoff.c").read_text()
        default_make = (default_tree / "arch/arm/mach-sunxi/Makefile").read_text()
        assert "BASEOS_ENTRY_SNAPSHOT_DIAGNOSTIC" not in default_source
        assert "h700_spl_print_el1_entry_snapshot" not in default_source
        assert "h700_entry_snapshot_printf.o" not in default_make
        assert not (default_tree / "arch/arm/mach-sunxi/h700_entry_snapshot_printf.c").exists()

        # The opt-in path adds one call immediately before the direct ERET,
        # declares and compiles the helper, and remains idempotent.
        diag_tree = make_tree(root / "diagnostic")
        run_patcher(diag_tree, "--snapshot-diagnostic")
        run_patcher(diag_tree, "--check", "--snapshot-diagnostic")
        run_patcher(diag_tree, "--snapshot-diagnostic")

        diag_source = (diag_tree / "arch/arm/mach-sunxi/baseos_vendor_handoff.c").read_text()
        diag_make = (diag_tree / "arch/arm/mach-sunxi/Makefile").read_text()
        direct_call = "    baseos_direct_handoff(0x4a000000ul, 0x4a001000ul);"
        snapshot_call = "    h700_spl_print_el1_entry_snapshot();"
        assert diag_source.count(snapshot_call) == 1
        guard = "if ((found & 1) != 1) return -1;"
        checkpoint = "baseos_checkpoint(card, 34);"
        assert (
            diag_source.index(guard)
            < diag_source.index(snapshot_call)
            < diag_source.index(checkpoint)
            < diag_source.index(direct_call)
        )
        assert diag_source.count("extern void h700_spl_print_el1_entry_snapshot(void);") == 1
        assert diag_source.count("#define BASEOS_ENTRY_SNAPSHOT_DIAGNOSTIC 1") == 1
        assert diag_make.count("h700_entry_snapshot_printf.o") == 1
        assert (diag_tree / "arch/arm/mach-sunxi/h700_entry_snapshot_printf.c").is_file()
        # The read-only observation build must stop in EL3 after logging.
        halt_tree = make_tree(root / "halt")
        run_patcher(halt_tree, "--snapshot-halt")
        run_patcher(halt_tree, "--check", "--snapshot-halt")
        run_patcher(halt_tree, "--snapshot-halt")
        halt_source = (halt_tree / "arch/arm/mach-sunxi/baseos_vendor_handoff.c").read_text()
        halt_block = (
            "#ifdef BASEOS_ENTRY_SNAPSHOT_HALT\n"
            "    h700_spl_print_el1_entry_snapshot();\n"
            "    for (;;)\n"
            "        __asm__ volatile (\"nop\");\n"
            "#else\n"
        )
        assert halt_source.count("h700_spl_print_el1_entry_snapshot();") == 1
        assert halt_source.count(halt_block) == 1
        assert halt_source.count("#define BASEOS_ENTRY_SNAPSHOT_HALT 1") == 1
        assert halt_source.index("baseos_checkpoint(card, 31);") < halt_source.index(halt_block)
        assert halt_source.index(halt_block) < halt_source.index("u8 *package")
        assert halt_source.index("    return -1;\n#endif\n}") > halt_source.index("u8 *package")
        print("PASS: default stays unchanged; opt-in logger and EL3 halt patches are ordered and idempotent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
