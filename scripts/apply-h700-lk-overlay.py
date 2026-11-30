#!/usr/bin/env python3
"""Generate a non-invasive H700 BL33 source overlay for the pinned GammaOS LK."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import subprocess
from pathlib import Path

LK_PIN = "9bf1419a49e0af6dba8b05916df382c9c9c6d0a8"
FILES = (
    Path("makefile"),
    Path("dev/rules.mk"),
    Path("target/rules.mk"),
    Path("arch/arm/crt0.S"),
    Path("arch/arm/arch.c"),
    Path("arch/arm/exceptions.S"),
    Path("arch/arm/faults.c"),
    Path("arch/arm/rules.mk"),
    Path("kernel/main.c"),
    Path("lib/debug/debug.c"),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_pinned_source(source: Path) -> tuple[str, dict[Path, str]]:
    revision = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != LK_PIN:
        raise RuntimeError(f"GammaOS LK pin mismatch: expected {LK_PIN}, got {revision}")
    texts: dict[Path, str] = {}
    for rel in FILES:
        path = source / rel
        if not path.is_file():
            raise RuntimeError(f"required pinned LK source is missing: {path}")
        texts[rel] = path.read_text(encoding="utf-8")
    return revision, texts


def patch_makefile(original: str) -> str:
    project_include = "include project/$(PROJECT).mk"
    if original.count(project_include) != 1:
        raise RuntimeError("expected one project make include")
    early_toolchain = (
        project_include + "\n"
        "ifeq ($(H700_BUILD),yes)\n"
        "TOOLCHAIN_PREFIX ?= arm-none-eabi-\n"
        "endif"
    )
    original = original.replace(project_include, early_toolchain, 1)

    old_pal = "include platform/pal/rules.mk"
    if original.count(old_pal) != 1:
        raise RuntimeError("expected one platform/pal make include")
    new_pal = (
        "ifneq ($(H700_BUILD),yes)\n"
        "# The MediaTek PAL uses MTK GPT timing and a placeholder mutex implementation.\n"
        + old_pal + "\n"
        "endif"
    )
    patched = original.replace(old_pal, new_pal, 1)

    old = "include platform/common/rules.mk"
    if patched.count(old) != 1:
        raise RuntimeError("expected one platform/common make include")
    new = (
        "ifneq ($(H700_BUILD),yes)\n"
        "# The MediaTek common platform stack is not an H700 HAL.\n"
        + old + "\n"
        "endif"
    )
    patched = patched.replace(old, new, 1)

    old_tools = "\n".join((
        "# default to no ccache",
        "CCACHE ?=",
        "TOOLCHAIN_PREFIX =gcc/bin/arm-linux-androideabi-",
        "CC := $(CCACHE) $(TOOLCHAIN_PREFIX)gcc",
        "#LD := $(TOOLCHAIN_PREFIX)ld",
        "LD := $(TOOLCHAIN_PREFIX)ld.bfd",
        "OBJDUMP := $(TOOLCHAIN_PREFIX)objdump",
        "OBJCOPY := $(TOOLCHAIN_PREFIX)objcopy",
        "CPPFILT := $(TOOLCHAIN_PREFIX)c++filt",
        "SIZE := $(TOOLCHAIN_PREFIX)size",
        "NM := $(TOOLCHAIN_PREFIX)nm",
    ))
    if patched.count(old_tools) != 1:
        raise RuntimeError("unexpected pinned LK toolchain selection block")
    new_tools = "\n".join((
        "# default to no ccache",
        "CCACHE ?=",
        "ifeq ($(H700_BUILD),yes)",
        "TOOLCHAIN_PREFIX ?= arm-none-eabi-",
        "LD := $(TOOLCHAIN_PREFIX)ld",
        "else",
        "TOOLCHAIN_PREFIX =gcc/bin/arm-linux-androideabi-",
        "LD := $(TOOLCHAIN_PREFIX)ld.bfd",
        "endif",
        "CC := $(CCACHE) $(TOOLCHAIN_PREFIX)gcc",
        "OBJDUMP := $(TOOLCHAIN_PREFIX)objdump",
        "OBJCOPY := $(TOOLCHAIN_PREFIX)objcopy",
        "CPPFILT := $(TOOLCHAIN_PREFIX)c++filt",
        "SIZE := $(TOOLCHAIN_PREFIX)size",
        "NM := $(TOOLCHAIN_PREFIX)nm",
    ))
    return patched.replace(old_tools, new_tools, 1)


def patch_dev_rules(original: str) -> str:
    old_modules = "\n".join((
        "MODULES += \\",
        "\t$(LOCAL_DIR)/video \\",
        "\t$(LOCAL_DIR)/lcm \\",
        "\t$(LOCAL_DIR)/gic \\",
        "\t$(LOCAL_DIR)/md_com",
    ))
    if original.count(old_modules) != 1:
        raise RuntimeError("unexpected dev/rules.mk MTK module list")
    new_modules = "ifneq ($(H700_BUILD),yes)\n" + old_modules + "\nendif"
    patched = original.replace(old_modules, new_modules, 1)

    old_logo = "include $(LOCAL_DIR)/logo/rules.mk"
    if patched.count(old_logo) != 1:
        raise RuntimeError("expected one dev logo rules include")
    new_logo = "ifneq ($(H700_BUILD),yes)\n" + old_logo + "\nendif"
    return patched.replace(old_logo, new_logo, 1)


def patch_target_rules(original: str) -> str:
    old = "\n".join((
        "OBJS += \\",
        "\t$(LOCAL_DIR)/init.o \\",
        "\t$(LOCAL_DIR)/target_display.o",
    ))
    if original.count(old) != 1:
        raise RuntimeError("unexpected generic target object list")
    new = (
        "ifneq ($(H700_BUILD),yes)\n"
        "OBJS += $(LOCAL_DIR)/init.o\n"
        "endif\n"
        "OBJS += $(LOCAL_DIR)/target_display.o"
    )
    return original.replace(old, new, 1)


def patch_crt0(original: str) -> str:
    start_marker = ".globl _start\n_start:"
    reset_marker = "reset:\n"
    start = original.find(start_marker)
    reset = original.find(reset_marker, start)
    if start < 0 or reset < 0:
        raise RuntimeError("unexpected crt0.S shape; refusing to guess the startup layout")

    # The first branch is the vendor-loader entry. Bytes +4..+0x63f are
    # reserved for the opaque vendor header; vectors live at +0x1000.
    prefix = """ .global _start
_start:
    b lk_bl33_entry
    .space 0xffc, 0

    .balign 32
.global __lk_vectors_start
__lk_vectors_start:
    b reset
    b arm_undefined
    b arm_syscall
    b arm_prefetch_abort
    b arm_data_abort
    b arm_reserved
    b arm_irq
    b arm_fiq

.global BOOT_ARGUMENT_LOCATION
BOOT_ARGUMENT_LOCATION:
    .word 0

.global lk_bl33_entry
lk_bl33_entry:
    /* Capture BL31 entry state before touching VBAR or changing mode/stack. */
    mrs r5, cpsr
    mov r6, sp
    mov r7, lr
    /* Use PC-relative ADR: no literal-pool data read before VBAR is live. */
    adr r0, __lk_vectors_start
    mcr p15, 0, r0, c12, c0, 0
    isb
"""
    prefix = prefix.lstrip()
    patched = original[:start] + prefix + original[reset:]

    # The pinned LK source aligns the 8 KiB abort/initial stack to only
    # 4 bytes (.align 2). Its top is then 4 mod 8, violating AAPCS at the
    # first C call. Raise alignment for this stack object only; retain its
    # exact 8192-byte size and leave all other BSS layout untouched.
    stack_alignment = ".bss\\n.align 2\\n\\t/* the abort stack is for unrecoverable errors."
    if patched.count(stack_alignment) != 1:
        raise RuntimeError("unexpected pinned abort-stack definition; refusing to alter unrelated BSS alignment")
    patched = patched.replace(
        stack_alignment,
        ".bss\\n.align 3\\n\\t/* the abort stack is for unrecoverable errors.",
        1,
    )

    # r4-r7 are shared between FIQ and the other AArch32 modes. Preserve the
    # original r4 loader argument, and keep CRT0's optional scratch references
    # from overwriting the captured r6/r7 stack and link registers.
    boot_argument_save = "  ldr     r6, =BOOT_ARGUMENT_LOCATION \n  str     r4, [r6] \n"
    if patched.count(boot_argument_save) != 1:
        raise RuntimeError("unexpected pinned boot-argument save; refusing to clobber the entry snapshot")
    patched = patched.replace(
        boot_argument_save,
        "  ldr     r0, =BOOT_ARGUMENT_LOCATION \n  str     r4, [r0] \n",
        1,
    )
    trustzone_ref = "\tldr r7, =_binary_tzbsp_tzbsp_bin_start\n"
    if patched.count(trustzone_ref) != 1:
        raise RuntimeError("unexpected pinned TrustZone symbol reference; refusing to clobber the entry snapshot")
    patched = patched.replace(
        trustzone_ref,
        "\tldr r0, =_binary_tzbsp_tzbsp_bin_start\n",
        1,
    )

    relocation = "sub\t\tr0, r0, #(.Laddr - _start)"
    if patched.count(relocation) != 1:
        raise RuntimeError("unexpected crt0 self-relocation instruction; refusing to patch")
    patched = patched.replace(
        relocation,
        "adr\t\tr0, .Laddr\n\tldr\t\tr1, =(.Laddr - _start)\n\tsub\t\tr0, r0, r1",
        1,
    )

    # Preserve the incoming register values across the startup mode/stack
    # setup, then publish them only after the CRT0 BSS clear has completed.
    kmain_call = "\tbl\t\tkmain"
    if patched.count(kmain_call) != 1:
        raise RuntimeError("unexpected pinned crt0.S kmain call; refusing unsafe entry-state publication")
    publish = (
        "    /* BSS is now clear; publish the entry snapshot before entering C. */\n"
        "    ldr r0, =h700_bl33_entry_snapshot\n"
        "    str r6, [r0, #0]\n"
        "    str r7, [r0, #4]\n"
        "    str r4, [r0, #8]\n"
        "    str r5, [r0, #12]\n"
        "    ldr r1, =0x48374553\n"
        "    str r1, [r0, #16]\n"
    )
    patched = patched.replace(kmain_call, publish + kmain_call, 1)
    return patched


def patch_arch_c(original: str) -> str:
    # Upstream spells FPEXC accesses as raw MRC/MCR p10 encodings. Clang
    # rejects that spelling for Cortex-A53; VMRS/VMSR are the architectural
    # mnemonics for accesses to the same FPEXC system register.
    old_mrc = '__asm__ volatile("mrc  p10, 7, %0, c8, c0, 0" : "=r" (val));'
    old_mcr = '__asm__ volatile("mcr  p10, 7, %0, c8, c0, 0" :: "r" (val));'
    if original.count(old_mrc) != 2 or original.count(old_mcr) != 2:
        raise RuntimeError("pinned arch.c FPEXC access count changed; refusing unreviewed rewrite")
    original = original.replace(old_mrc, '__asm__ volatile("vmrs %0, fpexc" : "=r" (val));')
    original = original.replace(old_mcr, '__asm__ volatile("vmsr fpexc, %0" :: "r" (val));')
    if "p10, 7" in original or original.count("vmrs %0, fpexc") != 2 or original.count("vmsr fpexc, %0") != 2:
        raise RuntimeError("FPEXC VMRS/VMSR compatibility rewrite did not fully apply")

    old = "set_vector_base(MEMBASE);"
    if original.count(old) != 1:
        raise RuntimeError("expected exactly one arch_early_init VBAR assignment")
    new = (
        "extern char __lk_vectors_start[];\n"
        "\tset_vector_base((addr_t)__lk_vectors_start);"
    )
    return original.replace(old, new, 1)



def patch_exceptions(original: str) -> str:
    abort_entry = "FUNCTION(arm_data_abort)\n\tstmfd "
    abort_entry_patched = "FUNCTION(arm_data_abort)\n\tcpsid if\n\tstmfd "
    if original.count(abort_entry) != 1:
        raise RuntimeError("unexpected pinned arm_data_abort entry; cannot safely mask nested interrupts")
    original = original.replace(abort_entry, abort_entry_patched, 1)

    old = "\tb\t\tarm_data_abort_handler\n\tb\t\t.\n\nFUNCTION(arm_reserved)"
    new = (
        "\tmov\tr4, sp\n"
        "\tbic\tsp, sp, #7\n"
        "\tmov\tr0, r4\n"
        "\tbl\t\tarm_data_abort_handler\n"
        "\tcmp\tr0, #0\n"
        "\tbne\th700_arm_data_abort_exception_return\n"
        "\tb\t\t.\n\n"
        "/* H700-only return path; r4 preserves the frame across the C call. */\n"
        "FUNCTION(h700_arm_data_abort_exception_return)\n"
        "\tmov\tsp, r4\n"
        "\tldr\tr1, [sp, #0]\n"
        "\tmsr\tspsr_cxsf, r1\n"
        "\tadd\tsp, sp, #12\n"
        "\tldmia\tsp!, { r0-r12, pc }^\n\n"
        "FUNCTION(arm_reserved)"
    )
    if original.count(old) != 1:
        raise RuntimeError("unexpected pinned arm_data_abort vector; refusing to patch by guess")
    patched = original.replace(old, new, 1)
    if patched.count("FUNCTION(h700_arm_data_abort_exception_return)") != 1:
        raise RuntimeError("probe-scoped Data Abort return trampoline was not emitted")
    return patched


def patch_faults(original: str) -> str:
    marker = "void arm_data_abort_handler(struct arm_fault_frame *frame)"
    if original.count(marker) != 1:
        raise RuntimeError("unexpected pinned arm_data_abort_handler; refusing to weaken fatal handling")
    start = original.index(marker)
    open_brace = original.index("{", start)
    close_brace = original.index("}", open_brace) + 1
    old_body = original[start:close_brace]
    if "exception_die(frame, -8," not in old_body or "data abort, halting" not in old_body:
        raise RuntimeError("pinned Data Abort handler is not the audited fatal implementation")
    new_body = (
        "/* H700 recovers only the exact, armed SYS_CFG read; all other faults halt. */\n"
        "extern int h700_data_abort_try_recover(void *frame);\n\n"
        "int arm_data_abort_handler(struct arm_fault_frame *frame)\n"
        "{\n"
        "\tif (h700_data_abort_try_recover((void *)frame))\n"
        "\t\treturn 1;\n\n"
        "\texception_die(frame, -8, \"data abort, halting\n\");\n"
        "\treturn 0;\n"
        "}"
    )
    return original[:start] + new_body + original[close_brace:]


def patch_kernel_main(original: str) -> str:
    old_include = "#include <platform/mt_gpt.h>"
    if original.count(old_include) != 1:
        raise RuntimeError("unexpected pinned kernel/main.c MTK GPT include")
    patched = original.replace(
        old_include,
        "#ifndef H700_BUILD\n" + old_include + "\n#endif",
        1,
    )
    old_calls = "boot_time = get_timer(0);"
    if patched.count(old_calls) != 2:
        raise RuntimeError("unexpected pinned kmain boot-time call count")
    patched = patched.replace(
        old_calls,
        "#ifndef H700_BUILD\n\tboot_time = get_timer(0);\n#endif",
    )
    # Milestone A can exercise BL33 entry without bringing up the full LK
    # scheduler. Keep the normal path byte-for-byte when H700_MINIMAL_BOOT is
    # not selected; the minimal path calls only the board's bounded halt hook.
    kmain_start = "void kmain(void)\n{\n"
    if patched.count(kmain_start) != 1:
        raise RuntimeError("unexpected pinned kmain definition")
    minimal = (
        "void kmain(void)\n{\n"
        "#if defined(H700_BUILD) && defined(H700_MINIMAL_BOOT)\n"
        "    extern void h700_minimal_boot(void);\n"
        "    h700_minimal_boot();\n"
        "    for (;;) { __asm__ volatile(\"wfi\" ::: \"memory\"); }\n"
        "#else\n"
    )
    patched = patched.replace(kmain_start, minimal, 1)
    end_marker = "\n}\n\n\nstatic int bootstrap2(void *arg)"
    if patched.count(end_marker) != 1:
        raise RuntimeError("unexpected end of pinned kmain body")
    patched = patched.replace(
        end_marker,
        "\n#endif /* H700_BUILD && H700_MINIMAL_BOOT */\n}\n\n\nstatic int bootstrap2(void *arg)",
        1,
    )
    return patched


def patch_generic_debug(original: str) -> str:
    includes = (
        "#include <platform/mt_gpt.h>        // for get_timer()\n"
        "#include <platform/mt_rtc.h>\t\t// for rtc_get_time()\n"
        "#include <platform/ram_console.h>"
    )
    if original.count(includes) != 1:
        raise RuntimeError("unexpected pinned generic debug MTK include block")
    patched = original.replace(
        includes,
        "#ifndef H700_BUILD\n" + includes + "\n#endif",
        1,
    )
    rtc = (
        "\tif (!print_once) {\n"
        "\t\tstruct rtc_time tm;\n"
        "\t\tchar rtc_time_str[64];\n"
        "\t\tprint_once = 1;\n"
        "\t\trtc_get_time(&tm);\n"
        "\t\tmemset(rtc_time_str, 0x0, sizeof(rtc_time_str));\n"
        "\t\tsnprintf(rtc_time_str, sizeof(rtc_time_str), \"Current RTC time:[%d/%d/%d %d:%d:%d]\\n\",\n"
        "\t\t\t\ttm.tm_year, tm.tm_mon, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec);\n"
        "\t\t_dputc('\\n');//let log store do init first\n"
        "\t\t_dputs(rtc_time_str);\n"
        "\t}\n"
    )
    if original.count(rtc) != 1:
        raise RuntimeError("unexpected pinned generic debug first-log RTC block")
    patched = patched.replace(
        rtc,
        "#ifndef H700_BUILD\n" + rtc + "#else\n\tprint_once = 1;\n#endif\n",
        1,
    )
    timestamp = '\tsnprintf(ts_buf, sizeof(ts_buf), "[%u] ", (unsigned int)get_timer(boot_time));\n\tdputs(ALWAYS, ts_buf);'
    if patched.count(timestamp) != 1:
        raise RuntimeError("unexpected pinned generic debug GPT timestamp")
    patched = patched.replace(
        timestamp,
        "#ifndef H700_BUILD\n" + timestamp + "\n#endif",
        1,
    )
    panic = "\tram_console_set_exp_type(AEE_EXP_TYPE_LK_CRASH);"
    if patched.count(panic) != 1:
        raise RuntimeError("unexpected pinned generic debug ram-console panic call")
    patched = patched.replace(panic, "#ifndef H700_BUILD\n" + panic + "\n#endif", 1)
    return patched


def patch_arm_rules(original: str) -> str:
    # Do not change other CPU branches. Only correct the pinned cortex-a53
    # branch, which currently selects cortex-a9 code generation.
    pattern = re.compile(
        r"(^ifeq \(\$\(ARM_CPU\),cortex-a53\)\n.*?^CFLAGS \+= )"
        r"-mcpu=cortex-a9(\n.*?^HANDLED_CORE := true)",
        re.MULTILINE | re.DOTALL,
    )
    patched, count = pattern.subn(r"\g<1>-mcpu=cortex-a53 -mfpu=neon-vfpv4 -mfloat-abi=softfp\g<2>", original)
    if count != 1:
        raise RuntimeError(
            f"expected one cortex-a53 branch with -mcpu=cortex-a9, found {count}"
        )
    return patched


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lk-source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    source = args.lk_source.resolve()
    out = args.out.resolve()
    revision, originals = read_pinned_source(source)
    patched = {
        Path("makefile"): patch_makefile(originals[Path("makefile")]),
        Path("dev/rules.mk"): patch_dev_rules(originals[Path("dev/rules.mk")]),
        Path("target/rules.mk"): patch_target_rules(originals[Path("target/rules.mk")]),
        Path("arch/arm/crt0.S"): patch_crt0(originals[Path("arch/arm/crt0.S")]),
        Path("arch/arm/arch.c"): patch_arch_c(originals[Path("arch/arm/arch.c")]),
        Path("arch/arm/exceptions.S"): patch_exceptions(originals[Path("arch/arm/exceptions.S")]),
        Path("arch/arm/faults.c"): patch_faults(originals[Path("arch/arm/faults.c")]),
        Path("arch/arm/rules.mk"): patch_arm_rules(originals[Path("arch/arm/rules.mk")]),
        Path("kernel/main.c"): patch_kernel_main(originals[Path("kernel/main.c")]),
        Path("lib/debug/debug.c"): patch_generic_debug(originals[Path("lib/debug/debug.c")]),
    }

    overlay_root = out / "files"
    overlay_root.mkdir(parents=True, exist_ok=True)
    diff_parts: list[str] = []
    records = []
    for rel in FILES:
        payload = patched[rel].encode("utf-8")
        dest = overlay_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)

        diff_parts.append(f"diff --git a/{rel.as_posix()} b/{rel.as_posix()}\n")
        diff_parts.extend(
            difflib.unified_diff(
                originals[rel].splitlines(keepends=True),
                patched[rel].splitlines(keepends=True),
                fromfile=f"a/{rel.as_posix()}",
                tofile=f"b/{rel.as_posix()}",
                lineterm="\n",
            )
        )
        records.append(
            {
                "path": rel.as_posix(),
                "original_sha256": sha256(originals[rel].encode("utf-8")),
                "overlay_sha256": sha256(payload),
                "changed": originals[rel] != patched[rel],
            }
        )

    patch_path = out / "h700-bl33-overlay.patch"
    patch_path.write_text("".join(diff_parts), encoding="utf-8")
    check = subprocess.run(
        ["git", "-C", str(source), "apply", "--check", str(patch_path)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if check.returncode:
        raise RuntimeError("generated overlay patch failed git apply --check:\n" + check.stdout)
    manifest = {
        "schema": "gammaos-lk-h700-overlay-v1",
        "source_repository": "TheGammaSqueeze/lk-mt6785",
        "source_commit": revision,
        "status": "host-generated-source-overlay-only",
        "source_tree_modified": False,
        "git_apply_check": "pass",
        "files": records,
        "data_abort_recovery": {
            "scope": "one exact A32 LDR at SYS_CFG VER_REG 0x03000024",
            "match": ["active cookie", "exact A32 LR_abt", "DFAR equals 0x03000024", "short-descriptor synchronous DFSR with WnR=0", "SVC origin mode", "ARM state"],
            "exception_return": "align Abort stack for AAPCS C call, preserve frame in callee-saved r4, restore SPSR and r0-r12, then LDM^ to validated recovery label",
            "fallback": "all non-matching Data Aborts retain exception_die() -> halt()",
            "probe_call_site": "none; startup, timer and input hooks do not invoke the diagnostic",
            "hardware_execution": "not performed",
        },
        "entry_snapshot": {
            "register_order": ["SP", "LR", "r4", "CPSR"],
            "capture_registers": {"CPSR": "r5", "SP": "r6", "LR": "r7", "r4": "r4"},
            "preserved_across_fiq_bank_switch": True,
            "captured_at": "first_instruction_of_lk_bl33_entry",
            "published_at": "after_bss_clear_before_kmain",
            "magic": "0x48374553",
            "hardware_access": "none",
        },
        "patch_sha256": sha256(patch_path.read_bytes()),
        "explicitly_not_changed": [
            "ACTLR.SMP / Cortex-A53 coherency setup",
            "secondary-core parking or PSCI",
            "platform MMU mappings or memory reservations",
            "MEMBASE, MEMSIZE, heap or stack addresses",
            "H700 project/target/platform rules or a physical memory map",
            "H700 MMIO, clocks, GPIO, PMIC, UART or display drivers",
            "newlib syscall providers and LK heap initialization",
        ],
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    readme = """# GammaOS LK H700 BL33 source overlay

This directory is generated from the exact pinned GammaOS LK source commit in
manifest.json. It is an overlay for source review and a future H700-specific
build; it is not a firmware image.

## Changes

- arch/arm/crt0.S: branch from image offset +0 into a BL33 wrapper, reserve
  the opaque vendor header window [+4,+0x640), put the A32 vector table at
  +0x1000, and capture the first-entry SP/LR/r4/CPSR before VBAR or stack/mode
  changes. CPSR/SP/LR are held in shared AAPCS callee-saved r5/r6/r7 registers;
  r4 remains untouched for the existing boot-argument handoff. These registers
  are not banked in FIQ mode. The overlay also changes the boot-argument scratch
  and optional TrustZone linker-retention load to r0 so neither overwrites the
  captured r6/r7. The values are written to the H700 BSS snapshot only after
  LK clears BSS and before kmain.
- Packaging: the normal GammaOS lk.img includes an MTK image header. Use
  the raw lk-no-mtk-header.bin intermediate and run
  scripts/package-h700-bl33.py with the SHA-pinned active RG34XX loader.bin
  as the vendor-header source. Do not install without firmware pairing,
  memory approval and hardware handoff checks.
- arch/arm/arch.c: keep arch_early_init() VBAR pointed at
  __lk_vectors_start instead of resetting it to MEMBASE.
- arch/arm/rules.mk: correct the Cortex-A53 branch compiler target from
  -mcpu=cortex-a9 to -mcpu=cortex-a53 with NEON/VFPv4 and softfp ABI flags.
- makefile: use the arm-none-eabi toolchain by default for H700 while preserving the MTK Android EABI prefix for all non-H700 projects.
- makefile: skip the MediaTek platform/pal objects for H700; its timer is tied to MTK GPT and its PAL mutex is a no-op placeholder.
- makefile: do not include the MediaTek platform/common stack when H700_BUILD=yes.
- dev/rules.mk: do not pull in MediaTek video, LCM, GIC, modem communication or logo modules for H700.
- target/rules.mk: do not compile the MediaTek-specific target/init.c for H700; keep only the generic weak display stubs.
- kernel/main.c: remove the pre-platform MTK GPT boot-time call from H700 while preserving the original non-H700 path.
- lib/debug/debug.c: remove MTK RTC/GPT/ram-console dependencies from H700 early logging/panic paths; omit timestamps until an independently qualified H700 clock is available.

The H700 project must set H700_BUILD=yes before the top-level makefile loads
these rules. It may override TOOLCHAIN_PREFIX, and must add its own
target/platform modules explicitly.

h700-bl33-overlay.patch can be applied to a fresh checkout of the pinned
source. files/ contains the resulting replacement files. The generator never
modifies --lk-source.

## Required work not included

This overlay does not configure A53 coherency, park secondary CPUs, make LK's
scheduler or heap SMP-safe, choose H700 RAM/heap/stack addresses, implement
the H700 project/target/platform, or supply any H700 device drivers. In
particular, no ACTLR.SMP write is guessed. The H700 project must separately
select and verify its ARM/Thumb interworking and Thumb-2 policy.

Do not flash, write to an SD card, or execute this source overlay. It has not
been built as a complete LK image or booted on RG34XX.
"""
    (out / "README.md").write_text(readme, encoding="utf-8")
    print(
        f"Generated H700 BL33 overlay from {revision}: "
        f"{len(records)} files, patch SHA-256 {manifest['patch_sha256']}"
    )


if __name__ == "__main__":
    main()
