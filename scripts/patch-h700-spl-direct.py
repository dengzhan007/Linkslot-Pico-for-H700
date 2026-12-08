#!/usr/bin/env python3
"""Inject the direct-handoff call into the pinned BaseOS SPL tree.

The insertion point is deliberately before the vendor monitor and U-Boot header
writes: the direct path must not touch the 32 KiB BL33 slot or the monitor
extent at all. After the payload has been loaded and verified, the SPL calls
baseos_direct_handoff(entry, vbar) and never returns.

This script edits a checkout; it does not build, flash or execute anything.
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

ANCHOR_NATIVE = "    baseos_checkpoint(card, 32);\n"
READ_ANCHOR = (
    "    if (blk_dread(card, 32800, 0xa00, package) != 0xa00 || "
    "fnv(package, 0x140000) != BASEOS_TOC_FNV)\n")
READ_DIRECT = """\
#ifdef BASEOS_DIRECT_HANDOFF
    if (mmc_bread(card, 32800, 0xa00, package) != 0xa00 || fnv(package, 0x140000) != BASEOS_TOC_FNV)
#else
""" + READ_ANCHOR + "#endif\n"

COPY_ANCHOR = "        memcpy(destination, package + offset, size);\n"
COPY_DIRECT = """\
#ifdef BASEOS_DIRECT_HANDOFF
        if (strcmp((char *)item, "u-boot"))
            continue;
#endif
""" + COPY_ANCHOR

COPY_DIRECT_OLD = """\
#ifdef BASEOS_DIRECT_HANDOFF
        if ((unsigned long)destination != 0x4a000000ul)
            continue;
#endif
"""

ANCHOR_VENDOR = "    if (found != 15) return -1;\n"
MONITOR_BRANCH = (
    '        else if (!strcmp((char *)item, "monitor")) '
    '{ destination = (void *)0x48000000; found |= 2; }\n')
MARK = "BASEOS_DIRECT_HANDOFF"

DIRECT_CALL = """\
#ifdef {mark}
    baseos_direct_handoff({entry}ul, {vbar}ul);
    for (;;)
        ;
#endif
"""

FUNC_ANCHOR = "int baseos_vendor_handoff(struct blk_desc *card, u32 *result, const u8 *stock)\n"

DIRECT_DECL = """\
#ifdef BASEOS_DIRECT_HANDOFF
extern void baseos_direct_handoff(unsigned long entry, unsigned long vbar);
extern unsigned long mmc_bread(struct blk_desc *block_dev, unsigned long start,
                               unsigned long blkcnt, void *dst);
#endif

"""

INSERT = """\
#ifdef {mark}
    baseos_direct_handoff({entry}ul, {vbar}ul);
    for (;;)
        ;
#endif
""".format(mark=MARK, entry="{entry}", vbar="{vbar}")

MAKEFILE_LINE = (
    "\nifdef CONFIG_XPL_BUILD\n"
    "obj-y += h700_direct_handoff.o h700_direct_entry.o\n"
    "endif\n"
)

SNAPSHOT_MARK = "BASEOS_ENTRY_SNAPSHOT_DIAGNOSTIC"
SNAPSHOT_HALT_MARK = "BASEOS_ENTRY_SNAPSHOT_HALT"
SNAPSHOT_FUNC = "h700_spl_print_el1_entry_snapshot"
SNAPSHOT_EXTERN = """#ifdef BASEOS_ENTRY_SNAPSHOT_DIAGNOSTIC
extern void h700_spl_print_el1_entry_snapshot(void);
#endif

"""
SNAPSHOT_CALL = """#ifdef BASEOS_ENTRY_SNAPSHOT_DIAGNOSTIC
    h700_spl_print_el1_entry_snapshot();
#endif
"""
SNAPSHOT_MAKEFILE_LINE = (
    "\nifdef CONFIG_XPL_BUILD\n"
    "obj-y += h700_entry_snapshot_printf.o\n"
    "endif\n"
)
SNAPSHOT_SOURCE = "platform/h700/boot/diag/h700_spl_entry_snapshot_printf.c"


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--uboot", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--entry", default="0x4a000000")
    parser.add_argument("--vbar", default="0x4a001000")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--snapshot-diagnostic", action="store_true",
                        help="add the opt-in pre-ERET EL1 register logger to a diagnostic-only SPL build")
    parser.add_argument("--snapshot-halt", action="store_true",
                        help="after logging, park in EL3 instead of handing off to AArch32")
    args = parser.parse_args(argv)
    if args.snapshot_halt:
        args.snapshot_diagnostic = True

    root = Path(args.uboot).resolve()
    repo = Path(args.repo).resolve()
    arch = root / "arch/arm/mach-sunxi"
    source = arch / "baseos_vendor_handoff.c"

    for path in (arch, source):
        if not path.exists():
            print("error: missing %s" % path, file=sys.stderr)
            return 2

    if args.check:
        text = source.read_text(encoding="utf-8")
        wrapped_monitor = "#ifndef BASEOS_DIRECT_HANDOFF\n" + MONITOR_BRANCH + "#endif\n"
        skip_guard = 'if (strcmp((char *)item, "u-boot"))\n            continue;'
        ok = (MARK in text
              and "extern void baseos_direct_handoff" in text
              and "baseos_direct_handoff(" in text
              and MONITOR_BRANCH in text
              and text.count(MONITOR_BRANCH) == 1
              and skip_guard in text
              and wrapped_monitor not in text
              and COPY_DIRECT_OLD not in text)
        if args.snapshot_diagnostic:
            direct_call = "    baseos_direct_handoff(0x4a000000ul, 0x4a001000ul);"
            makefile_text = (arch / "Makefile").read_text(encoding="utf-8")
            helper = arch / "h700_entry_snapshot_printf.c"
            ok = (ok
                  and SNAPSHOT_MARK in text
                  and text.count(SNAPSHOT_CALL.strip()) == 1
                  and SNAPSHOT_EXTERN.strip() in text
                  and len(re.findall(
                      r"(?m)^\s*baseos_direct_handoff\(0x4a000000ul,\s*0x4a001000ul\);\s*$",
                      text)) == 1
                  and text.count("h700_spl_print_el1_entry_snapshot();") == 1
                  and text.index("if ((found & 1) != 1) return -1;") <
                      text.index("h700_spl_print_el1_entry_snapshot();") <
                      text.index("baseos_checkpoint(card, 34);") <
                      text.index("baseos_direct_handoff(0x4a000000ul, 0x4a001000ul);")
                  and "h700_entry_snapshot_printf.o" in makefile_text
                  and helper.is_file())
            if args.snapshot_halt:
                halt_block = ("#ifdef BASEOS_ENTRY_SNAPSHOT_HALT\n"
                              "    for (;;)\n"
                              "        __asm__ volatile (\"nop\");\n"
                              "#else\n"
                              "    baseos_checkpoint(card, 34);\n"
                              "    writel(0x14af, (void *)0x030090b0);\n"
                              "    baseos_direct_handoff(0x4a000000ul, 0x4a001000ul);\n"
                              "    for (;;)\n        ;\n"
                              "#endif")
                ok = (ok and SNAPSHOT_HALT_MARK in text and halt_block in text)
            else:
                ok = ok and SNAPSHOT_HALT_MARK not in text
        else:
            ok = (ok
                  and SNAPSHOT_MARK not in text
                  and SNAPSHOT_FUNC not in text
                  and "h700_entry_snapshot_printf.o" not in (arch / "Makefile").read_text(encoding="utf-8"))
        print("direct patch present; snapshot diagnostic=%s; TOC traversal safe: %s" %
              (args.snapshot_diagnostic, ok))
        return 0 if ok else 5

    text = source.read_text(encoding="utf-8")
    if args.snapshot_halt and SNAPSHOT_HALT_MARK not in text:
        text = "#define %s 1\n" % SNAPSHOT_HALT_MARK + text
    if args.snapshot_diagnostic:
        if SNAPSHOT_MARK not in text:
            text = "#define %s 1\n" % SNAPSHOT_MARK + text
        if SNAPSHOT_EXTERN.strip() not in text:
            if text.count(FUNC_ANCHOR) != 1:
                print("error: snapshot declaration anchor is not unique", file=sys.stderr)
                return 6
            text = text.replace(FUNC_ANCHOR, SNAPSHOT_EXTERN + FUNC_ANCHOR, 1)
        source.write_text(text, encoding="utf-8")
    wrapped_monitor = "#ifndef BASEOS_DIRECT_HANDOFF\n" + MONITOR_BRANCH + "#endif\n"
    if wrapped_monitor in text:
        text = text.replace(wrapped_monitor, MONITOR_BRANCH, 1)
        source.write_text(text, encoding="utf-8")
        text = source.read_text(encoding="utf-8")
    if "#define BASEOS_DIRECT_HANDOFF" not in text:
        text = "#define BASEOS_DIRECT_HANDOFF 1\n" + text
        source.write_text(text, encoding="utf-8")
    if "extern void baseos_direct_handoff" not in text:
        if text.count(FUNC_ANCHOR) != 1:
            print("error: function anchor is not unique", file=sys.stderr)
            return 3
        text = text.replace(FUNC_ANCHOR, DIRECT_DECL + FUNC_ANCHOR, 1)
        source.write_text(text, encoding="utf-8")
        text = source.read_text(encoding="utf-8")

    if "mmc_bread(card" not in text:
        if text.count(READ_ANCHOR) != 1:
            print("error: TOC read anchor is not unique", file=sys.stderr)
            return 3
        text = text.replace(READ_ANCHOR, READ_DIRECT, 1)
        source.write_text(text, encoding="utf-8")
        text = source.read_text(encoding="utf-8")

    if COPY_DIRECT_OLD in text:
        text = text.replace(COPY_DIRECT_OLD, COPY_DIRECT.split(COPY_ANCHOR)[0], 1)
        source.write_text(text, encoding="utf-8")
        text = source.read_text(encoding="utf-8")
    if 'if (strcmp((char *)item, "u-boot"))\n            continue;' not in text:
        if text.count(COPY_ANCHOR) != 1:
            print("error: TOC copy anchor is not unique", file=sys.stderr)
            return 3
        text = text.replace(COPY_ANCHOR, COPY_DIRECT, 1)
        source.write_text(text, encoding="utf-8")
        text = source.read_text(encoding="utf-8")

    if ANCHOR_VENDOR in text:
        if text.count(ANCHOR_VENDOR) != 1 or text.count(MONITOR_BRANCH) != 1:
            print("error: vendor anchors are not unique", file=sys.stderr)
            return 3
        if "baseos_direct_handoff(0x4a000000ul" not in text:
            replacement = (
                "#ifdef {m}\n"
                "    if ((found & 1) != 1) return -1;\n"
                "    baseos_checkpoint(card, 34);\n"
                "    writel(0x14af, (void *)0x030090b0);\n"
                "    baseos_direct_handoff(0x4a000000ul, 0x4a001000ul);\n"
                "    for (;;)\n        ;\n"
                "#else\n" + ANCHOR_VENDOR + "#endif\n"
            ).replace("{m}", MARK)
            text = text.replace(ANCHOR_VENDOR, replacement, 1)
            source.write_text(text, encoding="utf-8")
    else:
        if text.count(ANCHOR_NATIVE) != 1:
            print("error: native anchor count is %d" % text.count(ANCHOR_NATIVE),
                  file=sys.stderr)
            return 3
        if "baseos_direct_handoff(0x4a000000ul" not in text:
            block = INSERT.replace("{entry}", args.entry).replace(
                "{vbar}", args.vbar)
            text = text.replace(ANCHOR_NATIVE, ANCHOR_NATIVE + block, 1)
            source.write_text(text, encoding="utf-8")

    if args.snapshot_diagnostic:
        found_guard = "    if ((found & 1) != 1) return -1;\n"
        if text.count(SNAPSHOT_CALL.strip()) > 1:
            print("error: duplicate snapshot logger call in source", file=sys.stderr)
            return 6
        if SNAPSHOT_CALL.strip() in text:
            text = text.replace(SNAPSHOT_CALL, "", 1)
        if text.count(found_guard) != 1:
            print("error: cannot uniquely locate successful u-boot item guard for snapshot logger", file=sys.stderr)
            return 6
        text = text.replace(found_guard, found_guard + SNAPSHOT_CALL, 1)
        checkpoint = "    baseos_checkpoint(card, 34);"
        direct_call = "    baseos_direct_handoff(0x4a000000ul, 0x4a001000ul);"
        if not (text.index(found_guard) < text.index(SNAPSHOT_CALL.strip())
                < text.index(checkpoint) < text.index(direct_call)):
            print("error: snapshot logger is not inside the checked direct-handoff block", file=sys.stderr)
            return 6
        if args.snapshot_halt:
            original_handoff = ("    baseos_checkpoint(card, 34);\n"
                                "    writel(0x14af, (void *)0x030090b0);\n"
                                "    baseos_direct_handoff(0x4a000000ul, 0x4a001000ul);\n"
                                "    for (;;)\n        ;\n")
            halt_handoff = ("#ifdef BASEOS_ENTRY_SNAPSHOT_HALT\n"
                            "    for (;;)\n"
                            "        __asm__ volatile (\"nop\");\n"
                            "#else\n"
                            + original_handoff + "#endif\n")
            if "#ifdef BASEOS_ENTRY_SNAPSHOT_HALT\n    for (;;)\n" not in text:
                if text.count(original_handoff) != 1:
                    print("error: cannot uniquely locate direct handoff block for snapshot halt", file=sys.stderr)
                    return 6
                text = text.replace(original_handoff, halt_handoff, 1)
        source.write_text(text, encoding="utf-8")
        shutil.copyfile(repo / SNAPSHOT_SOURCE, arch / "h700_entry_snapshot_printf.c")

    shutil.copyfile(repo / "platform/h700/boot/shim/h700_a32_entry.S",
                    arch / "h700_direct_entry.S")
    shutil.copyfile(repo / "platform/h700/boot/shim/h700_spl_direct_handoff.c",
                    arch / "h700_direct_handoff.c")

    makefile = arch / "Makefile"
    body = makefile.read_text(encoding="utf-8")
    if "h700_direct_handoff.o" not in body:
        body += MAKEFILE_LINE
    if args.snapshot_diagnostic and "h700_entry_snapshot_printf.o" not in body:
        body += SNAPSHOT_MAKEFILE_LINE
    makefile.write_text(body, encoding="utf-8")

    print("patched %s (entry=%s vbar=%s)" % (source, args.entry, args.vbar))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
