#!/usr/bin/env python3
"""Compile/link the generated GammaOS LK A32 BL33 overlay with minimal stubs."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

try:
    from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, UC_MODE_LITTLE_ENDIAN, Uc
    from unicorn.arm_const import (
        UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
        UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
        UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
        UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
        UC_ARM_REG_SP, UC_ARM_REG_SPSR,
    )
    HAVE_UNICORN = True
except ImportError:
    HAVE_UNICORN = False

LK_PIN = "9bf1419a49e0af6dba8b05916df382c9c9c6d0a8"
IMAGE_BASE = 0x4A000000
HEADER_END = 0x640
VECTOR_OFFSET = 0x1000
IMAGE_END = 0x4A0E0000
ACTIVE_LOADER_EXTENT_BYTES = 0x8000

# Silicon P0 variant. One step must stay far inside one capsule watchdog window
# (~16.7 s) while the whole sequence outlasts it. The loop rate is only known as
# an upper bound: 150,000,000 iterations still reset the SoC after one heartbeat
# on 2026-12-02, so the real rate is <= 8.94 M iterations/s. Budgeting from that
# bound, 4,000,000 iterations is <= ~0.45 s per step and 48 steps span ~21.6 s.
P0_HW_FEED_COUNT = 48
P0_HW_DELAY_ITERATIONS = 4000000


def run(command: list[str], log: Path | None = None) -> str:
    proc = subprocess.run(
        command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(proc.stdout, encoding="utf-8")
    if proc.returncode:
        print(proc.stdout[-16000:], file=sys.stderr)
        raise RuntimeError("command failed: " + " ".join(command))
    return proc.stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def symbol_address(text: str, symbol: str) -> int:
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[-1] == symbol:
            return int(fields[0], 16)
    raise RuntimeError("linked symbol missing: " + symbol)


def decode_arm_branch(word: int, pc: int) -> int:
    if (word & 0x0F000000) != 0x0A000000 or (word & 0x01000000):
        raise RuntimeError(f"expected A32 B instruction, got {word:#010x}")
    imm = word & 0x00FFFFFF
    if imm & 0x00800000:
        imm -= 1 << 24
    return pc + 8 + (imm << 2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lk-source", type=Path, required=True)
    parser.add_argument("--overlay", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    lk = args.lk_source.resolve()
    overlay = args.overlay.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    for tool in ("clang", "ld.lld", "llvm-nm", "llvm-objcopy", "llvm-objdump", "readelf", "git", "make"):
        if not shutil.which(tool):
            raise RuntimeError("required tool missing: " + tool)

    pin = run(["git", "-C", str(lk), "rev-parse", "HEAD"]).strip()
    if pin != LK_PIN:
        raise RuntimeError(f"pinned LK mismatch: expected {LK_PIN}, got {pin}")

    manifest_path = overlay / "manifest.json"
    patch_path = overlay / "h700-bl33-overlay.patch"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("source_commit") != LK_PIN or manifest.get("git_apply_check") != "pass":
        raise RuntimeError("overlay manifest does not identify a verified pinned-LK patch")
    if sha256(patch_path.read_bytes()) != manifest.get("patch_sha256"):
        raise RuntimeError("overlay patch SHA-256 does not match its manifest")

    overlay_makefile = overlay / "files/makefile"
    overlay_dev_rules = overlay / "files/dev/rules.mk"
    overlay_target_rules = overlay / "files/target/rules.mk"
    overlay_crt0 = overlay / "files/arch/arm/crt0.S"
    overlay_arch_c = overlay / "files/arch/arm/arch.c"
    overlay_exceptions = overlay / "files/arch/arm/exceptions.S"
    overlay_faults = overlay / "files/arch/arm/faults.c"
    overlay_rules = overlay / "files/arch/arm/rules.mk"
    overlay_kernel_main = overlay / "files/kernel/main.c"
    overlay_generic_debug = overlay / "files/lib/debug/debug.c"
    for path in (
        overlay_makefile,
        overlay_dev_rules,
        overlay_target_rules,
        overlay_crt0,
        overlay_arch_c,
        overlay_exceptions,
        overlay_faults,
        overlay_rules,
        overlay_kernel_main,
        overlay_generic_debug,
    ):
        if not path.is_file():
            raise RuntimeError("overlay replacement file missing: " + str(path))

    makefile_text = overlay_makefile.read_text(encoding="utf-8")
    if not re.search(
        r"ifneq \(\$\(H700_BUILD\),yes\)\s+.*?include platform/common/rules\.mk\s+endif",
        makefile_text,
        re.S,
    ):
        raise RuntimeError("top-level makefile does not isolate the MediaTek platform/common stack")

    if not re.search(
        r"ifneq \(\$\(H700_BUILD\),yes\)\s+.*?include platform/pal/rules\.mk\s+endif",
        makefile_text,
        re.S,
    ):
        raise RuntimeError("top-level makefile still includes MediaTek PAL timer/log/mutex objects for H700")

    if not all(
        item in makefile_text
        for item in (
            "TOOLCHAIN_PREFIX ?= arm-none-eabi-",
            "LD := $(TOOLCHAIN_PREFIX)ld",
            "TOOLCHAIN_PREFIX =gcc/bin/arm-linux-androideabi-",
        )
    ):
        raise RuntimeError("top-level makefile does not select a separate H700 ARM EABI toolchain")

    project_include = makefile_text.find("include project/$(PROJECT).mk")
    early_toolchain = makefile_text.find("TOOLCHAIN_PREFIX ?= arm-none-eabi-")
    arch_include = makefile_text.find("include arch/$(ARCH)/rules.mk")
    if not (0 <= project_include < early_toolchain < arch_include):
        raise RuntimeError("H700 ARM EABI toolchain is selected too late for arch/arm/rules.mk LIBGCC detection")

    dev_text = overlay_dev_rules.read_text(encoding="utf-8")
    if not re.search(
        r"ifneq \(\$\(H700_BUILD\),yes\)\s+MODULES \+=.*?\$\(LOCAL_DIR\)/md_com\s+endif",
        dev_text,
        re.S,
    ):
        raise RuntimeError("dev/rules.mk still adds MediaTek-only device modules to H700")
    if not re.search(
        r"ifneq \(\$\(H700_BUILD\),yes\)\s+include \$\(LOCAL_DIR\)/logo/rules\.mk\s+endif",
        dev_text,
        re.S,
    ):
        raise RuntimeError("dev/rules.mk still includes the MediaTek boot-logo builder for H700")

    target_text = overlay_target_rules.read_text(encoding="utf-8")
    if not re.search(
        r"ifneq \(\$\(H700_BUILD\),yes\)\s+OBJS \+= \$\(LOCAL_DIR\)/init\.o\s+endif\s+OBJS \+= \$\(LOCAL_DIR\)/target_display\.o",
        target_text,
        re.S,
    ):
        raise RuntimeError("target/rules.mk does not exclude MediaTek target/init.c for H700")

    arch_text = overlay_arch_c.read_text(encoding="utf-8")
    if "set_vector_base((addr_t)__lk_vectors_start);" not in arch_text:
        raise RuntimeError("arch.c does not preserve the relocated H700 vector base")
    if r"extern char __lk_vectors_start[];\n\tset_vector_base" in arch_text:
        raise RuntimeError("arch.c VBAR declaration was emitted with literal escape characters")
    if "\n\tset_vector_base((addr_t)__lk_vectors_start);" not in arch_text:
        raise RuntimeError("arch.c VBAR declaration and assignment must be split by a real newline and tab")
        raise RuntimeError("arch.c does not preserve the relocated H700 vector base")
    if "set_vector_base(MEMBASE);" in arch_text:
        raise RuntimeError("arch.c still resets VBAR to MEMBASE")

    if arch_text.count("vmrs %0, fpexc") != 2 or arch_text.count("vmsr fpexc, %0") != 2:
        raise RuntimeError("Cortex-A53 FPEXC initialization must use two VMRS and two VMSR operations")
    if "p10, 7" in arch_text:
        raise RuntimeError("legacy MRC/MCR p10 FPEXC syntax must not remain in the H700 Cortex-A53 overlay")

    kernel_main_text = overlay_kernel_main.read_text(encoding="utf-8")
    generic_debug_text = overlay_generic_debug.read_text(encoding="utf-8")
    if "#ifndef H700_BUILD\n#include <platform/mt_gpt.h>\n#endif" not in kernel_main_text:
        raise RuntimeError("H700 kmain must exclude the MTK GPT header without changing non-H700 builds")
    if kernel_main_text.count("#ifndef H700_BUILD\n\tboot_time = get_timer(0);\n#endif") != 2:
        raise RuntimeError("both early kmain GPT calls must be excluded only for H700")
    minimal_branch = (
        "#if defined(H700_BUILD) && defined(H700_MINIMAL_BOOT)\n"
        "    extern void h700_minimal_boot(void);\n"
        "    h700_minimal_boot();\n"
    )
    if minimal_branch not in kernel_main_text:
        raise RuntimeError("H700 minimal mode must branch before normal LK initialization")
    if "#else\n" not in kernel_main_text or "#endif /* H700_BUILD && H700_MINIMAL_BOOT */" not in kernel_main_text:
        raise RuntimeError("normal LK kmain must remain available outside minimal mode")
    target_init = (Path(__file__).resolve().parents[1] / "target/rg34xx_h700/init.c").read_text(encoding="utf-8")
    for required in ("void h700_minimal_boot(void)", "H700_MINIMAL_LK_ENTRY", "_dputs(", "platform_halt();"):
        if required not in target_init:
            raise RuntimeError("minimal LK board halt hook missing: " + required)
    target_rules = (Path(__file__).resolve().parents[1] / "target/rg34xx_h700/rules.mk").read_text(encoding="utf-8")
    if "ifeq ($(H700_MINIMAL_BOOT),yes)\nDEFINES += H700_MINIMAL_BOOT\nendif" not in target_rules:
        raise RuntimeError("minimal boot mode must be opt-in and disabled by default")

    # Compile the exact patched kmain body with the minimal-mode defines.
    # The previous CRT0/vector link used a replacement kmain stub, so it did
    # not exercise this branch. This bounded probe closes that source gap
    # without choosing a target memory map or linking a firmware image.
    kmain_match = re.search(r"void kmain\(void\)\s*\{", kernel_main_text)
    if not kmain_match:
        raise RuntimeError("patched kernel/main.c kmain definition is missing")
    kmain_start = kmain_match.start()
    kmain_end_match = re.search(
        r"\n}\n{2,}static int bootstrap2\(void \*arg\)",
        kernel_main_text[kmain_start:],
    )
    if not kmain_end_match:
        raise RuntimeError("patched kernel/main.c kmain boundary changed")
    kmain_end = kmain_start + kmain_end_match.start() + 2
    kmain_source = out / "h700-minimal-kmain.c"
    kmain_source.write_text(
        "#define H700_BUILD 1\n#define H700_MINIMAL_BOOT 1\n"
        "void h700_minimal_boot(void);\n"
        + kernel_main_text[kmain_start:kmain_end] + "\n",
        encoding="utf-8",
    )
    minimal_kmain_obj = out / "h700-minimal-kmain.o"
    run(
        ["clang", "--target=armv7a-none-eabi", "-mcpu=cortex-a53", "-marm",
         "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
         "-std=c11", "-Wall", "-Werror", "-c", str(kmain_source),
         "-o", str(minimal_kmain_obj)],
        out / "h700-minimal-kmain-compile.log",
    )
    minimal_undefined = run(["llvm-nm", "-u", str(minimal_kmain_obj)])
    undefined_names = {
        line.split()[-1] for line in minimal_undefined.splitlines() if line.split()
    }
    if undefined_names != {"h700_minimal_boot"}:
        raise RuntimeError(
            "minimal kmain must have exactly one board hook dependency; got "
            + repr(sorted(undefined_names))
        )
    minimal_stub = out / "h700-minimal-kmain-stub.c"
    minimal_stub.write_text("void h700_minimal_boot(void) { }\n", encoding="utf-8")
    minimal_stub_obj = out / "h700-minimal-kmain-stub.o"
    run(
        ["clang", "--target=armv7a-none-eabi", "-mcpu=cortex-a53", "-marm",
         "-ffreestanding", "-fno-builtin", "-c", str(minimal_stub),
         "-o", str(minimal_stub_obj)],
        out / "h700-minimal-kmain-stub-compile.log",
    )
    minimal_link = out / "h700-minimal-kmain-link.o"
    run(
        ["ld.lld", "-m", "armelf", "-r", "-o", str(minimal_link),
         str(minimal_kmain_obj), str(minimal_stub_obj)],
        out / "h700-minimal-kmain-link.log",
    )
    if run(["llvm-nm", "-u", str(minimal_link)]).strip():
        raise RuntimeError("minimal kmain board-hook closure has unresolved symbols")
    for mtk_header in ("<platform/mt_gpt.h>", "<platform/mt_rtc.h>", "<platform/ram_console.h>"):
        if "#ifndef H700_BUILD\n" not in generic_debug_text or mtk_header not in generic_debug_text:
            raise RuntimeError("generic logger MTK include is not retained behind H700 guard: " + mtk_header)
    if "rtc_get_time(&tm);" not in generic_debug_text or "get_timer(boot_time)" not in generic_debug_text:
        raise RuntimeError("non-H700 logger RTC/GPT behavior was unexpectedly removed")
    if "ram_console_set_exp_type(AEE_EXP_TYPE_LK_CRASH);" not in generic_debug_text:
        raise RuntimeError("non-H700 panic ram-console behavior was unexpectedly removed")
    if generic_debug_text.count("#ifndef H700_BUILD") < 4:
        raise RuntimeError("H700 logger must guard MTK headers, RTC, GPT timestamp and panic ram-console")
    rules_text = overlay_rules.read_text(encoding="utf-8")
    a53_branch = re.search(
        r"ifeq \(\$\(ARM_CPU\),cortex-a53\)(.*?)HANDLED_CORE := true",
        rules_text,
        re.S,
    )
    if not a53_branch or not all(flag in a53_branch.group(1) for flag in ("-mcpu=cortex-a53", "-mfpu=neon-vfpv4", "-mfloat-abi=softfp")):
        raise RuntimeError("Cortex-A53 rules branch lacks the Cortex-A53 + NEON/VFPv4 + softfp ABI flags")

    exception_text = overlay_exceptions.read_text(encoding="utf-8")
    faults_text = overlay_faults.read_text(encoding="utf-8")
    for token in (
        "cpsid if",
        "mov\tr4, sp",
        "bic\tsp, sp, #7",
        "mov\tr0, r4",
        "bl\t\tarm_data_abort_handler",
        "mov\tsp, r4",
        "cmp\tr0, #0",
        "bne\th700_arm_data_abort_exception_return",
        "ldmia\tsp!, { r0-r12, pc }^",
        "msr\tspsr_cxsf, r1",
    ):
        if token not in exception_text:
            raise RuntimeError("patched exception vector missing scoped recovery operation: " + repr(token))
    abort_entry_at = exception_text.find("FUNCTION(arm_data_abort)")
    first_push_at = exception_text.find("stmfd", abort_entry_at)
    if abort_entry_at < 0 or first_push_at < 0:
        raise RuntimeError("Data Abort vector entry cannot be located")
    if "cpsid if" not in exception_text[abort_entry_at:first_push_at]:
        raise RuntimeError("Data Abort vector must mask IRQ/FIQ before building the fault frame")
    if "h700_data_abort_try_recover((void *)frame)" not in faults_text:
        raise RuntimeError("patched LK Data Abort handler does not call the H700 exact matcher")
    if "exception_die(frame, -8," not in faults_text or "data abort, halting" not in faults_text:
        raise RuntimeError("patched LK fatal Data Abort fallback was not preserved")

    crt0_text = overlay_crt0.read_text(encoding="utf-8")
    if "ARM_CPU_CORTEX_A53" in crt0_text:
        raise RuntimeError("overlay unexpectedly guesses Cortex-A53 ACTLR.SMP setup")
    entry_match = re.search(r"lk_bl33_entry:\n(?P<body>.*?)\nreset:", crt0_text, re.S)
    if entry_match is None:
        raise RuntimeError("BL33 entry wrapper is missing")
    entry_body = entry_match.group("body")
    capture_ops = ("mrs r5, cpsr", "mov r6, sp", "mov r7, lr")
    capture_positions = [entry_body.find(op) for op in capture_ops]
    vector_adr_position = entry_body.find("adr r0, __lk_vectors_start")
    vector_literal_load = re.search(r"\bldr\s+r0,\s*=__lk_vectors_start", entry_body)
    vbar_position = entry_body.find("mcr p15, 0, r0, c12, c0, 0")
    if min(capture_positions) < 0 or capture_positions != sorted(capture_positions):
        raise RuntimeError("entry SP/LR/r4/CPSR must be captured in order at BL33 entry")
    if vector_adr_position < 0 or vector_literal_load:
        raise RuntimeError("BL33 must compute the vector address with ADR, not a pre-VBAR literal-pool load")
    if vbar_position < 0 or capture_positions[-1] > vector_adr_position or vector_adr_position > vbar_position:
        raise RuntimeError("entry capture and PC-relative vector address calculation must precede the VBAR write")
    publish_ops = (
        "str r6, [r0, #0]",
        "str r7, [r0, #4]",
        "str r4, [r0, #8]",
        "str r5, [r0, #12]",
        "str r1, [r0, #16]",
    )
    if not all(op in crt0_text for op in publish_ops):
        raise RuntimeError("CRT0 must publish the four unbanked entry values and write magic last")
    if "ldr     r0, =BOOT_ARGUMENT_LOCATION" not in crt0_text or "str     r4, [r0]" not in crt0_text:
        raise RuntimeError("CRT0 must preserve the original r4 boot-argument handoff without clobbering snapshot r6")
    if "ldr r0, =_binary_tzbsp_tzbsp_bin_start" not in crt0_text:
        raise RuntimeError("optional TrustZone reference must not clobber snapshot r7")
    if "adr\t\tr0, .Laddr" not in crt0_text:
        raise RuntimeError("self-relocation base must be computed from the exact .Laddr PC-relative label after inserting the offset load")
    if re.search(r"\b(?:r8|r9|r10|r11)\b", entry_body):
        raise RuntimeError("entry snapshot must use unbanked r4-r7, not FIQ-banked r8-r11")
    clear_loop = re.search(r"blt\s+\.L__bss_loop", crt0_text)
    publish_pos = crt0_text.find("ldr r0, =h700_bl33_entry_snapshot")
    kmain_match = re.search(r"\bbl\s+kmain\b", crt0_text)
    if clear_loop is None or publish_pos <= clear_loop.end():
        raise RuntimeError("entry snapshot must be published after the CRT0 BSS clear")
    if kmain_match is None or publish_pos > kmain_match.start():
        raise RuntimeError("entry snapshot must be published before kmain")

    stubs = r'''volatile int critical_section_count = 1;
volatile unsigned int h700_bl33_entry_snapshot[5];
void h700_lk_heap_service_mark_target_init_complete(void) { }
void arm_undefined_handler(void *frame) { (void)frame; for (;;) { __asm__ volatile("wfi"); } }
void arm_syscall_handler(void *frame) { (void)frame; for (;;) { __asm__ volatile("wfi"); } }
void arm_prefetch_abort_handler(void *frame) { (void)frame; for (;;) { __asm__ volatile("wfi"); } }

int platform_irq(void *frame) { (void)frame; return 0; }
void platform_fiq(void *frame) { (void)frame; }
void thread_preempt(void) { }
'''
    stubs_path = out / "lk-bl33-stubs.c"
    stubs_path.write_text(stubs, encoding="utf-8")

    # The modified LK C handler follows the normal H700 Thumb-2 C policy.
    # Linking it with the A32 exception vector must therefore interwork safely.
    thumb_fault_stub = (
        "extern int h700_data_abort_try_recover(void *frame);\n"
        "int arm_data_abort_handler(void *frame) { return h700_data_abort_try_recover(frame); }\n"
    )
    thumb_fault_path = out / "data-abort-handler-thumb.c"
    thumb_fault_path.write_text(thumb_fault_stub + chr(10), encoding="utf-8")

    flags = [
        "--target=armv7a-none-eabi",
        "-mcpu=cortex-a53",
        "-marm",
        "-mfpu=neon-vfpv4",
        "-mfloat-abi=softfp",
        "-ffreestanding",
        "-fno-builtin",
        "-fno-pic",
        "-fno-pie",
        "-fno-stack-protector",
        "-fno-unwind-tables",
        "-fno-asynchronous-unwind-tables",
        "-I",
        str(lk / "include"),
        "-I",
        str(lk / "arch/arm/include"),
        "-DARM_WITH_CP15=1",
        "-DARM_WITH_MMU=1",
        "-DARM_ISA_ARMv7=1",
        "-DARM_WITH_VFP=1",
        "-DARM_WITH_NEON=1",
        "-DARM_WITH_THUMB=1",
        "-DARM_WITH_THUMB2=1",
        "-DARM_WITH_CACHE=1",
        "-DARM_WITH_L2=1",
    ]

    crt_obj = out / "crt0-bl33-overlay.o"
    exc_obj = out / "exceptions.o"
    stubs_obj = out / "lk-bl33-stubs.o"
    target_init_obj = out / "rg34xx-h700-init.o"
    repo_root = Path(__file__).resolve().parents[1]
    target_init_c = repo_root / "target/rg34xx_h700/init.c"
    if not target_init_c.is_file():
        raise RuntimeError("real RG34XX H700 target init source is missing")
    run(
        ["clang", *flags, "-DH700_BUILD=1", "-DH700_MINIMAL_BOOT=1",
         "-std=c11", "-c", str(target_init_c), "-o", str(target_init_obj)],
        out / "target-init-compile.log",
    )

    # The optional first-boot LED signal is compiled and linked as a separate
    # opt-in variant only. The default minimal image must have no PI12 MMIO path.
    default_target_undefined = run(["llvm-nm", "-u", str(target_init_obj)])
    if "h700_rg34xx_power_led_early_init" in default_target_undefined:
        raise RuntimeError("default minimal LK path unexpectedly enables PI12 MMIO")
    if "h700_watchdog_p0_restart_once" in default_target_undefined:
        raise RuntimeError("default minimal LK path unexpectedly enables watchdog feeding")

    # P0 is compiled only in a separate opt-in variant with explicit tiny
    # bounds. This proves target C integration without executing MMIO.
    watchdog_dir = repo_root / "platform/h700/power"
    watchdog_source = watchdog_dir / "h700_watchdog_p0.c"
    watchdog_test = watchdog_dir / "tests/h700_watchdog_p0_test.c"
    if not watchdog_source.is_file() or not watchdog_test.is_file():
        raise RuntimeError("P0 watchdog source or host test is missing")

    target_init_wdt_p0_obj = out / "rg34xx-h700-init-wdt-p0-optin.o"
    run(
        ["clang", *flags, "-DH700_BUILD=1", "-DH700_MINIMAL_BOOT=1",
         "-DH700_UART0_DEBUG_ENABLE=1", "-DH700_WDT_P0_ENABLE=1",
         "-DH700_WDT_P0_FEED_COUNT=2", "-DH700_WDT_P0_DELAY_ITERATIONS=16",
         "-std=c11", "-c", str(target_init_c), "-o", str(target_init_wdt_p0_obj)],
        out / "target-init-wdt-p0-optin-compile.log",
    )

    # Separate silicon diagnostic variant. Two bounds matter and they pull in
    # opposite directions: one step must stay far inside the capsule window
    # (~16.7 s) so the next heartbeat can still be printed, while all steps
    # together must span beyond it, otherwise a complete sequence would prove
    # nothing about the strobe. The loop rate is only bounded from above
    # (150,000,000 iterations still ate a full window on 2026-12-02, so the real
    # rate is <= 8.94 M iterations/s), therefore 4,000,000 iterations keeps one
    # step at <= ~0.45 s and 48 steps span >= ~21.6 s. The loop count is not
    # treated as a time unit; physical UART timestamps decide the verdict.
    target_init_wdt_p0_hardware_obj = out / "rg34xx-h700-init-wdt-p0-hardware-optin.o"
    run(
        ["clang", *flags, "-DH700_BUILD=1", "-DH700_MINIMAL_BOOT=1",
         "-DH700_UART0_DEBUG_ENABLE=1", "-DH700_WDT_P0_ENABLE=1",
         f"-DH700_WDT_P0_FEED_COUNT={P0_HW_FEED_COUNT}",
         f"-DH700_WDT_P0_DELAY_ITERATIONS={P0_HW_DELAY_ITERATIONS}",
         "-DH700_SCRATCH_TEST_ENABLE=1", "-DH700_P2_SYSTEM_REG_ENABLE=1",
         "-DH700_P2_MMU_ENABLE=1", "-DH700_P2_COHERENCE_ENABLE=1",
         "-std=c11", "-c", str(target_init_c), "-o", str(target_init_wdt_p0_hardware_obj)],
        out / "target-init-wdt-p0-hardware-optin-compile.log",
    )
    wdt_p0_obj = out / "h700-watchdog-p0-a32.o"
    run(
        ["clang", *flags, "-I", str(watchdog_dir), "-std=c11",
         "-c", str(watchdog_source), "-o", str(wdt_p0_obj)],
        out / "h700-watchdog-p0-a32-compile.log",
    )
    wdt_p0_symbols = run(["llvm-nm", "-g", "--defined-only", str(wdt_p0_obj)])
    if not any(line.split() and line.split()[-1] == "h700_watchdog_p0_restart_once"
               for line in wdt_p0_symbols.splitlines()):
        raise RuntimeError("AArch32 P0 watchdog object does not export its restart primitive")
    wdt_p0_undefined = run(["llvm-nm", "-u", str(target_init_wdt_p0_obj)])
    if "h700_watchdog_p0_restart_once" not in wdt_p0_undefined:
        raise RuntimeError("opt-in P0 target path does not call the watchdog restart primitive")

    # P3 step 1 has its own opt-in variant: the target path must call the probe
    # seam and the seam must export its entry point for AArch32. This proves the
    # integration compiles; it does not link a card or enable the block in any
    # default image.
    p3_mmc_dir = repo_root / "platform/h700/storage/mmc"
    p3_probe_source = p3_mmc_dir / "h700_p3_sd_probe.c"
    if not p3_probe_source.is_file():
        raise RuntimeError("P3 SD probe source is missing")

    target_init_p3_obj = out / "rg34xx-h700-init-p3-sd-optin.o"
    run(
        ["clang", *flags, "-DH700_BUILD=1", "-DH700_MINIMAL_BOOT=1",
         "-DH700_UART0_DEBUG_ENABLE=1", "-DH700_P2_MMU_ENABLE=1",
         "-DH700_P3_SD_IDENTIFY_ENABLE=1", "-std=c11", "-c", str(target_init_c),
         "-o", str(target_init_p3_obj)],
        out / "target-init-p3-sd-optin-compile.log",
    )
    p3_init_undefined = run(["llvm-nm", "-u", str(target_init_p3_obj)])
    if "h700_p3_sd_probe_run" not in p3_init_undefined:
        raise RuntimeError("P3 opt-in target path does not call the SD probe seam")

    p3_probe_obj = out / "h700-p3-sd-probe-a32.o"
    run(
        ["clang", *flags, "-I", str(p3_mmc_dir), "-std=c11",
         "-c", str(p3_probe_source), "-o", str(p3_probe_obj)],
        out / "h700-p3-sd-probe-a32-compile.log",
    )
    p3_probe_symbols = run(["llvm-nm", "-g", "--defined-only", str(p3_probe_obj)])
    if not any(line.split() and line.split()[-1] == "h700_p3_sd_probe_run"
               for line in p3_probe_symbols.splitlines()):
        raise RuntimeError("AArch32 P3 SD probe object does not export its entry point")
    # Compile the primitive for AArch64 and run the host-only MMIO seam.
    wdt_p0_a64_obj = out / "h700-watchdog-p0-a64.o"
    run(
        ["clang", "--target=aarch64-none-elf", "-mcpu=cortex-a53",
         "-ffreestanding", "-fno-builtin", "-Wall", "-Werror",
         "-I", str(watchdog_dir), "-std=c11", "-c", str(watchdog_source),
         "-o", str(wdt_p0_a64_obj)],
        out / "h700-watchdog-p0-a64-compile.log",
    )
    wdt_p0_host_test = out / "h700-watchdog-p0-host-test"
    run(
        ["clang", "-Wall", "-Wextra", "-Werror", "-DH700_WATCHDOG_P0_HOST_TEST=1",
         "-I", str(watchdog_dir), "-std=c11", str(watchdog_source),
         str(watchdog_test), "-o", str(wdt_p0_host_test)],
        out / "h700-watchdog-p0-host-test-build.log",
    )
    run([str(wdt_p0_host_test)], out / "h700-watchdog-p0-host-test.log")

    target_init_pi12_obj = out / "rg34xx-h700-init-pi12-optin.o"
    run(
        ["clang", *flags, "-DH700_BUILD=1", "-DH700_MINIMAL_BOOT=1",
         "-DH700_RG34XX_PI12_EARLY_ACCESS_ENABLE=1", "-std=c11",
         "-c", str(target_init_c), "-o", str(target_init_pi12_obj)],
        out / "target-init-pi12-optin-compile.log",
    )
    power_led_source = repo_root / "platform/h700/power/h700_rg34xx_power_led.c"
    power_led_obj = out / "h700-rg34xx-power-led-pi12-optin.o"
    run(
        ["clang", *flags, "-DH700_RG34XX_PI12_EARLY_ACCESS_ENABLE=1",
         "-I", str(repo_root / "platform/h700/power"), "-std=c11",
         "-c", str(power_led_source), "-o", str(power_led_obj)],
        out / "power-led-pi12-optin-compile.log",
    )
    optin_undefined = run(["llvm-nm", "-u", str(target_init_pi12_obj)])
    if "h700_rg34xx_power_led_early_init" not in optin_undefined:
        raise RuntimeError("PI12 opt-in minimal LK path does not call the LED proof-of-entry service")
    optin_symbols = run(["llvm-nm", "-g", "--defined-only", str(power_led_obj)])
    if not any(line.split() and line.split()[-1] == "h700_rg34xx_power_led_early_init"
               for line in optin_symbols.splitlines()):
        raise RuntimeError("PI12 opt-in LED service object does not export its early-init ABI")
    run(
        ["clang", *flags, "-c", str(overlay_crt0), "-o", str(crt_obj)],
        out / "crt0-compile.log",
    )
    run(
        ["clang", *flags, "-c", str(overlay_exceptions), "-o", str(exc_obj)],
        out / "exceptions-compile.log",
    )
    run(
        ["clang", *flags, "-std=c11", "-c", str(stubs_path), "-o", str(stubs_obj)],
        out / "stubs-compile.log",
    )

    thumb_fault_obj = out / "data-abort-handler-thumb.o"
    thumb_flags = [flag for flag in flags if flag != "-marm"] + ["-mthumb"]
    run(
        ["clang", *thumb_flags, "-std=c11", "-c", str(thumb_fault_path), "-o", str(thumb_fault_obj)],
        out / "thumb-data-abort-handler-compile.log",
    )

    repo_root = Path(__file__).resolve().parents[1]
    h700_abort_c = repo_root / "platform/h700/arch/h700_data_abort_recovery.c"
    h700_probe_asm = repo_root / "platform/h700/arch/h700_syscfg_probe.S"
    if not h700_abort_c.is_file() or not h700_probe_asm.is_file():
        raise RuntimeError("H700 Data Abort recovery C/ASM sources are missing")

    h700_abort_obj = out / "h700-data-abort-recovery-thumb.o"
    h700_probe_obj = out / "h700-syscfg-probe-arm.o"
    run(
        ["clang", *thumb_flags, "-I", str(repo_root / "platform/h700/arch"),
         "-std=c11", "-c", str(h700_abort_c), "-o", str(h700_abort_obj)],
        out / "h700-data-abort-recovery-compile.log",
    )
    run(
        ["clang", *flags, "-c", str(h700_probe_asm), "-o", str(h700_probe_obj)],
        out / "h700-syscfg-probe-compile.log",
    )

    # Compile the real H700 silent debug backend and patched generic logger
    # against the pinned LK headers. No console/device backend is linked.
    h700_debug_source = repo_root / "platform/h700/debug.c"
    h700_debug_obj = out / "h700-debug-backend.o"
    run(
        ["clang", *flags, "-I", str(lk / "include"),
         "-I", str(lk / "arch/arm/include"),
         "-D_SIZE_T_DEFINED_=1", "-std=c11", "-c", str(h700_debug_source), "-o", str(h700_debug_obj)],
        out / "h700-debug-backend-compile.log",
    )
    # Compile a second, explicitly opt-in UART0 diagnostic backend. This is
    # link-only: the opt-in ELF is never executed, packaged or uploaded as a
    # device image. The default linked candidate above remains silent.
    h700_debug_uart0_obj = out / "h700-debug-backend-uart0-optin.o"
    run(
        ["clang", *flags, "-DH700_UART0_DEBUG_ENABLE=1",
         "-I", str(lk / "include"), "-I", str(lk / "arch/arm/include"),
         "-I", str(repo_root / "platform/h700"),
         "-D_SIZE_T_DEFINED_=1", "-std=c11", "-c", str(h700_debug_source),
         "-o", str(h700_debug_uart0_obj)],
        out / "h700-debug-backend-uart0-optin-compile.log",
    )
    uart0_source = repo_root / "platform/h700/uart0_inherited.c"
    uart0_obj = out / "h700-uart0-writer-optin.o"
    run(
        ["clang", *flags, "-DH700_UART0_DEBUG_ENABLE=1",
         "-I", str(repo_root / "platform/h700"),
         "-std=c11", "-c", str(uart0_source), "-o", str(uart0_obj)],
        out / "h700-uart0-writer-optin-compile.log",
    )
    uart0_obj_symbols = run(["llvm-nm", "-g", "--defined-only", str(uart0_obj)])
    if not any(line.split() and line.split()[-1] == "h700_uart0_putc_inherited"
               for line in uart0_obj_symbols.splitlines()):
        raise RuntimeError("opt-in UART0 writer object does not export its expected ABI")

    debug_symbols = run(["llvm-nm", "-g", "--defined-only", str(h700_debug_obj)])
    for required in ("_dputc", "dgetc", "platform_halt"):
        if not any(line.split() and line.split()[-1] == required for line in debug_symbols.splitlines()):
            raise RuntimeError("H700 debug backend object missing LK ABI symbol: " + required)

    arch_ops_source = lk / "arch/arm/ops.S"
    arch_ops_obj = out / "lk-arch-ops.o"
    run(
        ["clang", *flags, "-DARM_ISA_ARMV7=1", "-c", str(arch_ops_source), "-o", str(arch_ops_obj)],
        out / "lk-arch-ops-compile.log",
    )

    h700_generic_debug_obj = out / "h700-generic-debug.o"
    run(
        ["clang", *flags, "-DH700_BUILD=1", "-ffunction-sections", "-fdata-sections",
         "-I", str(lk / "include"), "-I", str(lk / "arch/arm/include"),
         "-D_SIZE_T_DEFINED_=1", "-DARCH_ARM=1", "-DARM_CPU_CORTEX_A53=1", "-std=c11", "-c", str(overlay_generic_debug), "-o", str(h700_generic_debug_obj)],
        out / "h700-generic-debug-compile.log",
    )
    generic_undefined = run(["llvm-nm", "-u", str(h700_generic_debug_obj)])
    for forbidden in ("get_timer", "rtc_get_time", "ram_console_set_exp_type"):
        if forbidden in generic_undefined:
            raise RuntimeError("H700 generic logger still has an MTK undefined symbol: " + forbidden)

    h700_debug_thumb_obj = out / "h700-debug-backend-thumb.o"
    run(
        ["clang", *thumb_flags, "-D_SIZE_T_DEFINED_=1",
         "-I", str(lk / "include"), "-I", str(lk / "arch/arm/include"),
         "-std=c11", "-c", str(h700_debug_source), "-o", str(h700_debug_thumb_obj)],
        out / "h700-debug-backend-thumb-compile.log",
    )
    h700_generic_debug_thumb_obj = out / "h700-generic-debug-thumb.o"
    run(
        ["clang", *thumb_flags, "-DH700_BUILD=1", "-D_SIZE_T_DEFINED_=1", "-DARCH_ARM=1", "-DARM_CPU_CORTEX_A53=1",
         "-I", str(lk / "include"), "-I", str(lk / "arch/arm/include"),
         "-std=c11", "-c", str(overlay_generic_debug), "-o", str(h700_generic_debug_thumb_obj)],
        out / "h700-generic-debug-thumb-compile.log",
    )


    crt_symbols = run(["llvm-nm", "-g", "--defined-only", str(crt_obj)])
    for required in ("_start", "lk_bl33_entry", "__lk_vectors_start", "BOOT_ARGUMENT_LOCATION"):
        if not any(line.split() and line.split()[-1] == required for line in crt_symbols.splitlines()):
            raise RuntimeError("patched CRT0 object missing symbol: " + required)

    exc_symbols = run(["llvm-nm", "-g", "--defined-only", str(exc_obj)])
    for required in (
        "arm_undefined",
        "arm_syscall",
        "arm_prefetch_abort",
        "arm_data_abort",
        "h700_arm_data_abort_exception_return",
        "arm_reserved",
        "arm_irq",
        "arm_fiq",
    ):
        if not any(line.split() and line.split()[-1] == required for line in exc_symbols.splitlines()):
            raise RuntimeError("exception object missing vector handler: " + required)

    linker_script = f'''\
OUTPUT_FORMAT("elf32-littlearm", "elf32-littlearm", "elf32-littlearm")
OUTPUT_ARCH(arm)
ENTRY(_start)
SECTIONS
{{
  . = 0x{IMAGE_BASE:08x};
  .text.boot : {{ KEEP(*(.text.boot)) }}
  .text : {{ *(.text .text.* .glue_7* .gnu.linkonce.t.*) }}
  .rodata : {{ *(.rodata .rodata.* .gnu.linkonce.r.*) }}
  __data_start_rom = .;
  __data_start = .;
  .data : {{ *(.data .data.* .gnu.linkonce.d.*) }}
  __data_end = .;
  . = ALIGN(8);
  .bss (NOLOAD) : {{ __bss_start = .; *(.bss .bss.*) *(COMMON) }}
  . = ALIGN(4);
  _end = .;
  _end_of_ram = 0x{IMAGE_END:08x};
  ASSERT(_end <= _end_of_ram, "LK BL33 stub link exceeds the researched image arena")
  /DISCARD/ : {{ *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.ARM.attributes) *(.note*) }}
}}
'''
    minimal_linker_script = linker_script.replace(
        '  ASSERT(_end <= _end_of_ram, "LK BL33 stub link exceeds the researched image arena")\n',
        '  ASSERT(_end <= _end_of_ram, "LK BL33 stub link exceeds the researched image arena")\n'
        f'  _active_loader_end = 0x{IMAGE_BASE + ACTIVE_LOADER_EXTENT_BYTES:08x};\n'
        '  ASSERT(_end <= _active_loader_end, "minimal LK runtime/BSS exceeds the active 32 KiB BL33 slot")\n',
        1,
    )
    if minimal_linker_script == linker_script:
        raise RuntimeError("failed to add the active 32 KiB slot assertion to the minimal-only linker script")
    if "_active_loader_end" in linker_script:
        raise RuntimeError("the extended MMU/PI12 layout must not inherit the minimal 32 KiB slot assertion")
    ld_script = out / "lk-bl33-overlay-layout.ld"
    ld_script.write_text(minimal_linker_script, encoding="utf-8")
    elf = out / "lk-bl33-overlay-layout.elf"
    map_path = out / "lk-bl33-overlay-layout.map"
    run(
        [
            "ld.lld",
            "-m",
            "armelf",
            "-static",
            "--no-undefined",
            "--gc-sections",
            "-T",
            str(ld_script),
            "-Map=" + str(map_path),
            "-o",
            str(elf),
            str(crt_obj),
            str(exc_obj),
            str(minimal_kmain_obj),
            str(target_init_obj),
            str(h700_debug_obj),
            str(arch_ops_obj),
            str(h700_generic_debug_obj),
            str(stubs_obj),
            str(thumb_fault_obj),
            str(h700_abort_obj),
            str(h700_probe_obj),
        ],
        out / "link.log",
    )

    header = run(["readelf", "-h", str(elf)])
    if "ELF32" not in header or "ARM" not in header:
        raise RuntimeError("linked overlay probe is not ELF32/ARM")
    nm = run(["llvm-nm", "-n", str(elf)])
    undefined = run(["llvm-nm", "-u", str(elf)])
    if undefined.strip():
        raise RuntimeError("overlay probe has unresolved symbols:\n" + undefined)
    linked_symbols = {line.split()[-1] for line in nm.splitlines() if line.split()}
    if "kmain" not in linked_symbols or "h700_minimal_boot" not in linked_symbols:
        raise RuntimeError("full CRT0/vector link must include the extracted minimal kmain and real H700 board hook")
    for required in ("_dputs", "_dputc", "dgetc", "platform_halt", "arch_disable_ints"):
        if required not in linked_symbols:
            raise RuntimeError("minimal path must link the real default-off H700 debug backend: " + required)
    if "h700_uart0_putc_inherited" in linked_symbols:
        raise RuntimeError("default minimal path unexpectedly linked the opt-in UART0 MMIO writer")
    # Link-only opt-in diagnostic variant. Do not execute this ELF: physical
    # UART routing, BL33 access/clock and SPC/fuse gates remain unqualified.
    uart0_optin_elf = out / "lk-bl33-overlay-uart0-optin-link-only.elf"
    uart0_optin_map = out / "lk-bl33-overlay-uart0-optin-link-only.map"
    run(
        [
            "ld.lld", "-m", "armelf", "-static", "--no-undefined", "--gc-sections",
            "-T", str(ld_script), "-Map=" + str(uart0_optin_map), "-o",
            str(uart0_optin_elf), str(crt_obj), str(exc_obj),
            str(minimal_kmain_obj), str(target_init_obj),
            str(h700_debug_uart0_obj), str(arch_ops_obj),
            str(h700_generic_debug_obj), str(stubs_obj),
            str(thumb_fault_obj), str(h700_abort_obj), str(h700_probe_obj),
            str(uart0_obj),
        ],
        out / "link-uart0-optin-link-only.log",
    )
    uart0_optin_nm = run(["llvm-nm", "-n", str(uart0_optin_elf)])
    uart0_optin_symbols = {line.split()[-1] for line in uart0_optin_nm.splitlines() if line.split()}
    if "h700_uart0_putc_inherited" not in uart0_optin_symbols:
        raise RuntimeError("UART0 opt-in diagnostic link omitted the writer symbol")
    if "_dputc" not in uart0_optin_symbols or "h700_minimal_boot" not in uart0_optin_symbols:
        raise RuntimeError("UART0 opt-in diagnostic link omitted the LK debug/entry path")
    uart0_optin_undefined = run(["llvm-nm", "-u", str(uart0_optin_elf)])
    if uart0_optin_undefined.strip():
        raise RuntimeError("UART0 opt-in diagnostic link has unresolved symbols:\n" + uart0_optin_undefined)
    uart0_optin_end = symbol_address(uart0_optin_nm, "_end")
    if uart0_optin_end >= IMAGE_BASE + ACTIVE_LOADER_EXTENT_BYTES:
        raise RuntimeError("UART0 opt-in link-only variant exceeds the active 32 KiB BL33 slot")
    uart0_optin_manifest = {
        "schema": "h700-uart0-optin-link-only-v1",
        "scope": "compile/link integration only; never a device payload",
        "pinned_lk_commit": LK_PIN,
        "uart0_debug_enable": True,
        "elf": {
            "name": uart0_optin_elf.name,
            "bytes": uart0_optin_elf.stat().st_size,
            "sha256": sha256(uart0_optin_elf.read_bytes()),
        },
        "map": {
            "name": uart0_optin_map.name,
            "bytes": uart0_optin_map.stat().st_size,
            "sha256": sha256(uart0_optin_map.read_bytes()),
        },
        "checks": {
            "writer_symbol_linked": True,
            "lk_debug_entry_linked": True,
            "no_undefined_symbols": True,
            "fits_active_32k_loader_extent": True,
        },
        "limits": {
            "executed": False,
            "packaged": False,
            "installable": False,
            "hardware_qualified": False,
            "device_io_performed": False,
            "payload_execution_authorized": False,
        },
        "runtime_end": f"0x{uart0_optin_end:08x}",
    }
    (out / "uart0-optin-link-only-manifest.json").write_text(
        json.dumps(uart0_optin_manifest, indent=2) + "\n", encoding="utf-8"
    )
    (out / "uart0-optin-link-only-status.txt").write_text(
        "linked=true\nexecuted=false\npackaged=false\ninstallable=false\n"
        "hardware_qualified=false\ndevice_io_performed=false\n"
        f"end=0x{uart0_optin_end:08x}\n",
        encoding="utf-8",
    )

    # P0 finite-watchdog path: link the actual opt-in target hook, UART writer
    # and keyed WDT writer together under the same 32 KiB slot linker assertion.
    # This is deliberately a non-executed link-only variant with tiny test bounds.
    p0_elf = out / "lk-bl33-overlay-wdt-p0-optin-link-only.elf"
    p0_map = out / "lk-bl33-overlay-wdt-p0-optin-link-only.map"
    run(
        [
            "ld.lld", "-m", "armelf", "-static", "--no-undefined", "--gc-sections",
            "-T", str(ld_script), "-Map=" + str(p0_map), "-o",
            str(p0_elf), str(crt_obj), str(exc_obj),
            str(minimal_kmain_obj), str(target_init_wdt_p0_obj),
            str(h700_debug_uart0_obj), str(arch_ops_obj),
            str(h700_generic_debug_obj), str(stubs_obj),
            str(thumb_fault_obj), str(h700_abort_obj), str(h700_probe_obj),
            str(uart0_obj), str(wdt_p0_obj),
        ],
        out / "link-wdt-p0-optin-link-only.log",
    )
    p0_nm = run(["llvm-nm", "-n", str(p0_elf)])
    p0_undefined = run(["llvm-nm", "-u", str(p0_elf)])
    if p0_undefined.strip():
        raise RuntimeError("P0 opt-in minimal LK link has unresolved symbols:\n" + p0_undefined)
    p0_symbols = {line.split()[-1] for line in p0_nm.splitlines() if line.split()}
    for required in ("h700_minimal_boot", "h700_watchdog_p0_restart_once",
                     "h700_uart0_putc_inherited", "_dputs", "platform_halt"):
        if required not in p0_symbols:
            raise RuntimeError("P0 opt-in link is missing required runtime symbol: " + required)
    p0_end = symbol_address(p0_nm, "_end")
    active_slot_end = IMAGE_BASE + ACTIVE_LOADER_EXTENT_BYTES
    if p0_end > active_slot_end:
        raise RuntimeError(
            f"P0 opt-in runtime/BSS exceeds active 32 KiB slot: "
            f"_end={p0_end:#x}, slot_end={active_slot_end:#x}"
        )
    p0_raw = out / "lk-bl33-overlay-wdt-p0-optin-link-only.bin"
    run(["llvm-objcopy", "-O", "binary", str(p0_elf), str(p0_raw)])
    if p0_raw.stat().st_size > ACTIVE_LOADER_EXTENT_BYTES:
        raise RuntimeError(
            f"P0 opt-in raw file exceeds active 32 KiB slot: "
            f"{p0_raw.stat().st_size} > {ACTIVE_LOADER_EXTENT_BYTES}"
        )
    p0_manifest = {
        "schema": "h700-wdt-p0-optin-link-only-v1",
        "scope": "A32 compile/link + extent checks only; never executed or packaged",
        "pinned_lk_commit": LK_PIN,
        "configuration": {
            "uart0_debug_enable": True,
            "wdt_p0_enable": True,
            "feed_count": 2,
            "delay_iterations": 16,
            "values_are_test_bounds_not_hardware_calibration": True,
        },
        "elf": {
            "name": p0_elf.name,
            "bytes": p0_elf.stat().st_size,
            "sha256": sha256(p0_elf.read_bytes()),
        },
        "map": {
            "name": p0_map.name,
            "bytes": p0_map.stat().st_size,
            "sha256": sha256(p0_map.read_bytes()),
        },
        "raw": {
            "name": p0_raw.name,
            "bytes": p0_raw.stat().st_size,
            "sha256": sha256(p0_raw.read_bytes()),
        },
        "runtime_end": f"0x{p0_end:08x}",
        "active_slot_end": f"0x{active_slot_end:08x}",
        "checks": {
            "uart_writer_linked": True,
            "watchdog_writer_linked": True,
            "no_undefined_symbols": True,
            "raw_fits_active_32k_loader_extent": True,
            "runtime_bss_fits_active_32k_loader_extent": True,
        },
        "limits": {
            "executed": False,
            "packaged": False,
            "installable": False,
            "hardware_qualified": False,
            "device_io_performed": False,
            "payload_execution_authorized": False,
        },
    }
    p0_manifest_path = out / "wdt-p0-optin-link-only-manifest.json"
    p0_manifest_path.write_text(
        json.dumps(p0_manifest, indent=2) + "\n", encoding="utf-8"
    )
    if json.loads(p0_manifest_path.read_text(encoding="utf-8")) != p0_manifest:
        raise RuntimeError("P0 opt-in link-only manifest did not round-trip as valid JSON")
    (out / "wdt-p0-optin-link-only-status.txt").write_text(
        "linked=true\nexecuted=false\npackaged=false\ninstallable=false\n"
        "hardware_qualified=false\ndevice_io_performed=false\n"
        f"raw_bytes={p0_raw.stat().st_size}\nruntime_end=0x{p0_end:08x}\n",
        encoding="utf-8",
    )

    # Hardware-only finite window candidate (8 feeds / 750M CPU iterations).
    # The fast 2/16 variant above remains the Unicorn control; this longer
    # variant is link-only here and is not run by Unicorn.
    # P2 step 2 objects: the reviewed section map and the existing branch/cache
    # decision helper. Both are linked only into the hardware variant above.
    p2_mmu_obj = out / "h700-p2-mmu.o"
    run(
        ["clang", *flags, "-I", str(repo_root / "platform/h700/arch"), "-std=c11",
         "-c", str(repo_root / "platform/h700/arch/h700_p2_mmu.c"), "-o", str(p2_mmu_obj)],
        out / "h700-p2-mmu-compile.log",
    )
    p2_coherence_obj = out / "h700-p2-coherence.o"
    run(
        ["clang", *flags, "-I", str(repo_root / "platform/h700/arch"), "-std=c11",
         "-c", str(repo_root / "platform/h700/arch/h700_p2_coherence.c"), "-o", str(p2_coherence_obj)],
        out / "h700-p2-coherence-compile.log",
    )

    p2_mmu_cache_obj = out / "h700-p2-mmu-cache.o"
    run(
        ["clang", *flags, "-I", str(repo_root / "platform/h700/arch"), "-std=c11",
         "-c", str(repo_root / "platform/h700/arch/h700_p2_mmu_cache.c"), "-o", str(p2_mmu_cache_obj)],
        out / "h700-p2-mmu-cache-compile.log",
    )

    p0_hw_elf = out / "lk-bl33-overlay-wdt-p0-hardware-optin.elf"
    p0_hw_map = out / "lk-bl33-overlay-wdt-p0-hardware-optin.map"
    run(
        [
            "ld.lld", "-m", "armelf", "-static", "--no-undefined", "--gc-sections",
            "-T", str(ld_script), "-Map=" + str(p0_hw_map), "-o",
            str(p0_hw_elf), str(crt_obj), str(exc_obj),
            str(minimal_kmain_obj), str(target_init_wdt_p0_hardware_obj),
            str(h700_debug_uart0_obj), str(arch_ops_obj),
            str(h700_generic_debug_obj), str(stubs_obj),
            str(thumb_fault_obj), str(h700_abort_obj), str(h700_probe_obj),
            str(uart0_obj), str(wdt_p0_obj),
            str(p2_mmu_obj), str(p2_mmu_cache_obj), str(p2_coherence_obj),
        ],
        out / "link-wdt-p0-hardware-optin-link-only.log",
    )
    p0_hw_nm = run(["llvm-nm", "-n", str(p0_hw_elf)])
    p0_hw_undefined = run(["llvm-nm", "-u", str(p0_hw_elf)])
    if p0_hw_undefined.strip():
        raise RuntimeError("P0 hardware opt-in minimal LK link has unresolved symbols:\n" + p0_hw_undefined)
    p0_hw_symbols = {line.split()[-1] for line in p0_hw_nm.splitlines() if line.split()}
    for required in ("h700_minimal_boot", "h700_watchdog_p0_restart_once",
                     "h700_uart0_putc_inherited", "_dputs", "platform_halt"):
        if required not in p0_hw_symbols:
            raise RuntimeError("P0 hardware opt-in link is missing runtime symbol: " + required)
    p0_hw_end = symbol_address(p0_hw_nm, "_end")
    if p0_hw_end > active_slot_end:
        raise RuntimeError(
            f"P0 hardware opt-in runtime/BSS exceeds active 32 KiB slot: "
            f"_end={p0_hw_end:#x}, slot_end={active_slot_end:#x}"
        )
    p0_hw_raw = out / "lk-bl33-overlay-wdt-p0-hardware-optin.bin"
    run(["llvm-objcopy", "-O", "binary", str(p0_hw_elf), str(p0_hw_raw)])
    if p0_hw_raw.stat().st_size > ACTIVE_LOADER_EXTENT_BYTES:
        raise RuntimeError("P0 hardware opt-in raw image exceeds the active 32 KiB slot")
    p0_hw_manifest = {
        "schema": "h700-wdt-p0-hardware-optin-link-only-v1",
        "scope": "A32 compile/link + extent checks only; never executed or packaged in CI",
        "pinned_lk_commit": LK_PIN,
        "configuration": {
            "uart0_debug_enable": True,
            "wdt_p0_enable": True,
            "feed_count": P0_HW_FEED_COUNT,
            "delay_iterations": P0_HW_DELAY_ITERATIONS,
            "values_are_test_bounds_not_hardware_time_calibration": True,
            "sequence_duration_target": "each step inside one capsule window, whole sequence beyond it; measured from the device capture only",
            "rate_bound_note": "loop rate bounded from above by the 2026-12-02 v2 run: 150,000,000 iterations >= 16.774 s, so <= 8.94 M iterations/s",
        },
        "elf": {"name": p0_hw_elf.name, "bytes": p0_hw_elf.stat().st_size,
                "sha256": sha256(p0_hw_elf.read_bytes())},
        "map": {"name": p0_hw_map.name, "bytes": p0_hw_map.stat().st_size,
                "sha256": sha256(p0_hw_map.read_bytes())},
        "raw": {"name": p0_hw_raw.name, "bytes": p0_hw_raw.stat().st_size,
                "sha256": sha256(p0_hw_raw.read_bytes())},
        "runtime_end": f"0x{p0_hw_end:08x}",
        "active_slot_end": f"0x{active_slot_end:08x}",
        "checks": {
            "uart_writer_linked": True,
            "watchdog_writer_linked": True,
            "no_undefined_symbols": True,
            "raw_fits_active_32k_loader_extent": True,
            "runtime_bss_fits_active_32k_loader_extent": True,
        },
        "limits": {
            "executed": False,
            "packaged": False,
            "installable": False,
            "hardware_qualified": False,
            "device_io_performed": False,
            "payload_execution_authorized": False,
        },
    }
    p0_hw_manifest_path = out / "wdt-p0-hardware-optin-link-only-manifest.json"
    p0_hw_manifest_path.write_text(
        json.dumps(p0_hw_manifest, indent=2) + "\n", encoding="utf-8"
    )
    if json.loads(p0_hw_manifest_path.read_text(encoding="utf-8")) != p0_hw_manifest:
        raise RuntimeError("P0 hardware opt-in link-only manifest did not round-trip as valid JSON")
    print("PASS: P0 hardware-only 8-feed variant links inside active 32 KiB slot")
    # P3 step 1 hardware variant: the same P0/P2 body plus the read-only SD
    # probe. It is a separate image on purpose - the artifacts that were already
    # executed must stay byte-identical, and nothing here is packaged or run by
    # CI. Card power, the regulator and the CCU parent mux remain platform
    # preconditions this build does not create.
    p3_sd_dir = repo_root / "platform/h700/storage/mmc"
    p3_sd_sources = {
        "h700_sd_card_expectation.o": p3_sd_dir / "h700_sd_card_expectation.c",
        "sunxi_sd_card_init.o": p3_sd_dir / "sunxi_sd_card_init.c",
        "sunxi_sd_cid.o": p3_sd_dir / "sunxi_sd_cid.c",
        "sunxi_sd_csd.o": p3_sd_dir / "sunxi_sd_csd.c",
        "sunxi_h616_sdc0_platform.o": p3_sd_dir / "sunxi_h616_sdc0_platform.c",
        "sunxi_h616_sdc0_pins.o": p3_sd_dir / "sunxi_h616_sdc0_pins.c",
        "sunxi_mmc_clock.o": p3_sd_dir / "sunxi_mmc_clock.c",
        "sunxi_mmc_module_clock.o": p3_sd_dir / "sunxi_mmc_module_clock.c",
    }
    # The SD sources include <string.h> and <stdbool.h>. LK's reference headers
    # typedef `int bool` and declare their own size_t, which collides with
    # clang's freestanding stdbool/stddef. Compile them with the LK include
    # pairs removed and the repository's freestanding string.h instead.
    p3_sd_flags = []
    skip_next = False
    for flag in flags:
        if skip_next:
            skip_next = False
            continue
        if flag == "-I":
            skip_next = True
            continue
        p3_sd_flags.append(flag)
    p3_freestanding_include = (
        repo_root / "platform/h700/storage/gpt/tests/freestanding_include"
    )
    p3_sd_objs = []
    for p3_name in p3_sd_sources:
        p3_obj = out / ("p3-" + p3_name)
        run(
            ["clang", *p3_sd_flags, "-I", str(p3_sd_dir),
             "-I", str(p3_freestanding_include), "-std=c11",
             "-c", str(p3_sd_sources[p3_name]), "-o", str(p3_obj)],
            out / ("p3-" + p3_name + "-compile.log"),
        )
        p3_sd_objs.append(str(p3_obj))

    target_init_p3_hardware_obj = out / "rg34xx-h700-init-p3-sd-hardware-optin.o"
    run(
        ["clang", *flags, "-DH700_BUILD=1", "-DH700_MINIMAL_BOOT=1",
         "-DH700_UART0_DEBUG_ENABLE=1", "-DH700_WDT_P0_ENABLE=1",
         f"-DH700_WDT_P0_FEED_COUNT={P0_HW_FEED_COUNT}",
         f"-DH700_WDT_P0_DELAY_ITERATIONS={P0_HW_DELAY_ITERATIONS}",
         "-DH700_P2_MMU_ENABLE=1", "-DH700_P3_SD_IDENTIFY_ENABLE=1",
         "-std=c11", "-c", str(target_init_c), "-o", str(target_init_p3_hardware_obj)],
        out / "target-init-p3-sd-hardware-optin-compile.log",
    )

    p3_mem_obj = out / "p3-h700-freestanding-mem.o"
    run(
        ["clang", *p3_sd_flags, "-I", str(repo_root / "platform/h700/runtime"),
         "-std=c11", "-c",
         str(repo_root / "platform/h700/runtime/h700_freestanding_mem.c"),
         "-o", str(p3_mem_obj)],
        out / "p3-h700-freestanding-mem-compile.log",
    )

    p3_hw_elf = out / "lk-bl33-overlay-p3-sd-hardware-optin.elf"
    p3_hw_map = out / "lk-bl33-overlay-p3-sd-hardware-optin.map"
    run(
        [
            "ld.lld", "-m", "armelf", "-static", "--no-undefined", "--gc-sections",
            "-T", str(ld_script), "-Map=" + str(p3_hw_map), "-o",
            str(p3_hw_elf), str(crt_obj), str(exc_obj),
            str(minimal_kmain_obj), str(target_init_p3_hardware_obj),
            str(h700_debug_uart0_obj), str(arch_ops_obj),
            str(h700_generic_debug_obj), str(stubs_obj),
            str(thumb_fault_obj), str(h700_abort_obj), str(h700_probe_obj),
            str(uart0_obj), str(wdt_p0_obj),
            str(p2_mmu_obj), str(p2_mmu_cache_obj),
            str(p3_probe_obj), str(p3_mem_obj), *p3_sd_objs,
        ],
        out / "link-p3-sd-hardware-optin-link-only.log",
    )
    p3_hw_nm = run(["llvm-nm", "-n", str(p3_hw_elf)])
    p3_hw_undefined = run(["llvm-nm", "-u", str(p3_hw_elf)])
    if p3_hw_undefined.strip():
        raise RuntimeError("P3 hardware opt-in link has unresolved symbols:\n" + p3_hw_undefined)
    p3_hw_symbols = {line.split()[-1] for line in p3_hw_nm.splitlines() if line.split()}
    for required in ("h700_minimal_boot", "h700_p3_sd_probe_run",
                     "sunxi_sd_card_identify", "sunxi_sd_cid_parse",
                     "h700_uart0_putc_inherited", "_dputs", "platform_halt"):
        if required not in p3_hw_symbols:
            raise RuntimeError("P3 hardware opt-in link is missing symbol: " + required)
    p3_hw_end = symbol_address(p3_hw_nm, "_end")
    if p3_hw_end > active_slot_end:
        raise RuntimeError(
            f"P3 hardware opt-in runtime/BSS exceeds active 32 KiB slot: "
            f"_end={p3_hw_end:#x}, slot_end={active_slot_end:#x}"
        )
    p3_hw_raw = out / "lk-bl33-overlay-p3-sd-hardware-optin.bin"
    run(["llvm-objcopy", "-O", "binary", str(p3_hw_elf), str(p3_hw_raw)])
    p3_hw_raw_bytes = p3_hw_raw.stat().st_size
    if p3_hw_raw_bytes > ACTIVE_LOADER_EXTENT_BYTES:
        raise RuntimeError("P3 hardware opt-in raw image exceeds the active 32 KiB slot")
    p3_hw_manifest = {
        "schema": "h700-p3-sd-hardware-optin-link-only-v1",
        "scope": "A32 compile/link + extent checks only; never executed or packaged in CI",
        "pinned_lk_commit": LK_PIN,
        "configuration": {
            "uart0_debug_enable": True,
            "wdt_p0_enable": True,
            "feed_count": P0_HW_FEED_COUNT,
            "delay_iterations": P0_HW_DELAY_ITERATIONS,
            "p2_mmu_enable": True,
            "p2_cache_coherence_in_this_image": False,
            "p3_sd_identify_enable": True,
            "p3_commands": ["CMD0", "CMD8", "CMD55", "ACMD41", "CMD2", "CMD3", "CMD9", "CMD7"],
            "p3_sdsc_only_command": "CMD16 (byte-addressed SDSC only)",
            "p3_writes_blocks": False,
        },
        "elf": {"name": p3_hw_elf.name, "bytes": p3_hw_elf.stat().st_size,
                "sha256": sha256(p3_hw_elf.read_bytes())},
        "map": {"name": p3_hw_map.name, "bytes": p3_hw_map.stat().st_size,
                "sha256": sha256(p3_hw_map.read_bytes())},
        "raw": {"name": p3_hw_raw.name, "bytes": p3_hw_raw_bytes,
                "sha256": sha256(p3_hw_raw.read_bytes())},
        "runtime_end": f"0x{p3_hw_end:08x}",
        "active_slot_end": f"0x{active_slot_end:08x}",
        "checks": {
            "sd_probe_linked": True,
            "sd_identify_linked": True,
            "no_undefined_symbols": True,
            "raw_fits_active_32k_loader_extent": True,
            "runtime_bss_fits_active_32k_loader_extent": True,
        },
        "limits": {
            "executed": False,
            "packaged": False,
            "installable": False,
            "hardware_qualified": False,
            "device_io_performed": False,
            "payload_execution_authorized": False,
        },
    }
    p3_hw_manifest_path = out / "p3-sd-hardware-optin-link-only-manifest.json"
    p3_hw_manifest_path.write_text(
        json.dumps(p3_hw_manifest, indent=2) + "\n", encoding="utf-8"
    )
    if json.loads(p3_hw_manifest_path.read_text(encoding="utf-8")) != p3_hw_manifest:
        raise RuntimeError("P3 hardware opt-in link-only manifest did not round-trip as valid JSON")
    print(f"PASS: P3 SD hardware variant links at {p3_hw_raw_bytes} B inside active 32 KiB slot")
    
    # Exercise the real LK make-rule guards without compiling or linking a target.
    rules_probe = out / "h700-wdt-p0-rules-probe.mk"
    rules_probe.write_text(
        "GET_LOCAL_DIR = .\n"
        f"include {repo_root / 'platform/h700/rules.mk'}\n"
        f"include {repo_root / 'target/rg34xx_h700/rules.mk'}\n"
        "all:\n"
        "\t@printf 'OBJS=%s\\n' '$(OBJS)'\n"
        "\t@printf 'DEFINES=%s\\n' '$(DEFINES)'\n",
        encoding="utf-8",
    )
    rules_base = [
        "make", "--no-print-directory", "-s", "-f", str(rules_probe), "all",
        "H700_MEMORY_LAYOUT_APPROVED=yes",
        "H700_MEMBASE=0x4a000000", "H700_MEMSIZE=0x8000",
    ]
    default_rules_output = run(rules_base, out / "wdt-p0-rules-default.log")
    if "h700_watchdog_p0.o" in default_rules_output or "H700_WDT_P0_ENABLE=1" in default_rules_output:
        raise RuntimeError("default LK make rules unexpectedly enable the P0 watchdog writer")
    p0_rules_args = rules_base + [
        "H700_MINIMAL_BOOT=yes", "H700_UART0_DEBUG_ENABLE=yes",
        "H700_WDT_P0_ENABLE=yes", "H700_WDT_P0_FEED_COUNT=2",
        "H700_WDT_P0_DELAY_ITERATIONS=16",
    ]
    p0_rules_output = run(p0_rules_args, out / "wdt-p0-rules-optin.log")
    if "h700_watchdog_p0.o" not in p0_rules_output or "H700_WDT_P0_ENABLE=1" not in p0_rules_output:
        raise RuntimeError("valid P0 make configuration did not add the writer and compile-time defines")

    def expect_p0_make_failure(extra_args, expected_text, label):
        proc = subprocess.run(
            rules_base + ["H700_WDT_P0_ENABLE=yes"] + extra_args,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        (out / ("wdt-p0-rules-" + label + ".log")).write_text(proc.stdout, encoding="utf-8")
        if proc.returncode == 0 or expected_text not in proc.stdout:
            raise RuntimeError("P0 make-rule guard did not reject " + label + " configuration")

    expect_p0_make_failure(["H700_MINIMAL_BOOT=yes", "H700_WDT_P0_FEED_COUNT=2",
                            "H700_WDT_P0_DELAY_ITERATIONS=16"],
                           "requires H700_UART0_DEBUG_ENABLE=yes", "missing-uart")
    expect_p0_make_failure(["H700_UART0_DEBUG_ENABLE=yes", "H700_WDT_P0_FEED_COUNT=2",
                            "H700_WDT_P0_DELAY_ITERATIONS=16"],
                           "requires H700_MINIMAL_BOOT=yes", "not-minimal")
    expect_p0_make_failure(["H700_MINIMAL_BOOT=yes", "H700_UART0_DEBUG_ENABLE=yes",
                            "H700_WDT_P0_FEED_COUNT=65", "H700_WDT_P0_DELAY_ITERATIONS=16"],
                           "FEED_COUNT must be an integer from 1 to 64", "feed-count-overflow")
    expect_p0_make_failure(["H700_MINIMAL_BOOT=yes", "H700_UART0_DEBUG_ENABLE=yes",
                            "H700_WDT_P0_FEED_COUNT=2"],
                           "DELAY_ITERATIONS must be an integer from 1 to 999999999", "missing-delay")
    print("PASS: default P0 make rules keep watchdog writer disabled")
    print("PASS: valid P0 make configuration adds bounded writer and defines")
    print("PASS: missing UART/minimal mode and invalid feed/delay values fail closed")

    for required in ("target_early_init", "target_init"):
        if required not in linked_symbols:
            raise RuntimeError("real H700 target lifecycle hook is missing: " + required)

    for required in (
        "h700_data_abort_try_recover",
        "h700_syscfg_ver_reg_low3",
        "h700_syscfg_ver_reg_low3_asm",
        "h700_syscfg_probe_active",
        "h700_syscfg_probe_fault_load",
        "h700_syscfg_probe_recovery",
    ):
        if not any(line.split() and line.split()[-1] == required for line in nm.splitlines()):
            raise RuntimeError("linked H700 abort recovery/probe symbol is missing: " + required)


    start = symbol_address(nm, "_start")
    entry = symbol_address(nm, "lk_bl33_entry")
    vectors = symbol_address(nm, "__lk_vectors_start")
    boot_argument = symbol_address(nm, "BOOT_ARGUMENT_LOCATION")
    end = symbol_address(nm, "_end")
    snapshot = symbol_address(nm, "h700_bl33_entry_snapshot")
    abort_stack = symbol_address(nm, "abort_stack")
    abort_stack_top = symbol_address(nm, "abort_stack_top")
    if start != IMAGE_BASE:
        raise RuntimeError(f"unexpected image entry: {start:#x}")
    if vectors != IMAGE_BASE + VECTOR_OFFSET:
        raise RuntimeError(f"unexpected VBAR/vector placement: {vectors:#x}")
    if boot_argument < vectors + 0x20 or entry < boot_argument + 4:
        raise RuntimeError("boot-argument scratch or BL33 entry overlaps the vector table")
    if end >= IMAGE_END:
        raise RuntimeError(f"linked stub exceeds image arena: _end={end:#x}")
    # Milestone A is intentionally self-contained in the already-owned
    # 32 KiB BL33 load slot; do not require the unapproved low-DRAM arena.
    slot_end = IMAGE_BASE + ACTIVE_LOADER_EXTENT_BYTES
    if end > slot_end:
        raise RuntimeError(
            f"minimal LK runtime/BSS exceeds active 32 KiB BL33 slot: _end={end:#x}, slot_end={slot_end:#x}"
        )
    if abort_stack_top - abort_stack != 0x2000:
        raise RuntimeError(
            f"minimal LK exception/SVC stack must remain exactly 8 KiB: "
            f"[{abort_stack:#x},{abort_stack_top:#x})"
        )
    if abort_stack < IMAGE_BASE or abort_stack_top > end or abort_stack_top > slot_end:
        raise RuntimeError("minimal LK exception/SVC stack must be contained in the active BL33 slot and linked BSS")
    if abort_stack_top & 7:
        raise RuntimeError("minimal LK exception/SVC stack top must satisfy the 8-byte AAPCS alignment")
    if snapshot < vectors or snapshot + 20 > end:
        raise RuntimeError("five-word BL33 entry snapshot must be contained in the linked post-vector BSS")

    binary = out / "lk-bl33-overlay-layout.bin"
    run(["llvm-objcopy", "-O", "binary", str(elf), str(binary)])
    data = bytearray(binary.read_bytes())
    if len(data) > ACTIVE_LOADER_EXTENT_BYTES:
        raise RuntimeError(
            f"minimal H700 BL33 test raw image exceeds active 32 KiB loader extent: "
            f"{len(data)} > {ACTIVE_LOADER_EXTENT_BYTES}"
        )
    if len(data) <= max(HEADER_END, VECTOR_OFFSET + 0x20):
        raise RuntimeError("flat overlay probe is too small to contain its header/vector layout")

    first_word = struct.unpack_from("<I", data, 0)[0]
    branch_target = decode_arm_branch(first_word, IMAGE_BASE)
    if branch_target != entry:
        raise RuntimeError(
            f"BL33 first branch targets {branch_target:#x}, expected {entry:#x}"
        )

    vector_words = struct.unpack_from("<8I", data, VECTOR_OFFSET)
    vector_symbols = (
        "reset",
        "arm_undefined",
        "arm_syscall",
        "arm_prefetch_abort",
        "arm_data_abort",
        "arm_reserved",
        "arm_irq",
        "arm_fiq",
    )
    for index, (word, symbol) in enumerate(zip(vector_words, vector_symbols, strict=True)):
        actual_target = decode_arm_branch(word, vectors + index * 4)
        expected_target = symbol_address(nm, symbol)
        if actual_target != expected_target:
            raise RuntimeError(
                f"vector {index} targets {actual_target:#x}, expected {symbol} at {expected_target:#x}"
            )

    # Exercise the vendor-header replacement contract with synthetic bytes.
    header_material = hashlib.sha256(b"GammaOS-LK-H700-BL33-header-layout-test").digest()
    synthetic_header = (header_material * ((HEADER_END - 4 + 31) // 32))[: HEADER_END - 4]
    original_entry = bytes(data[:4])
    data[4:HEADER_END] = synthetic_header
    if bytes(data[:4]) != original_entry or bytes(data[4:HEADER_END]) != synthetic_header:
        raise RuntimeError("synthetic vendor-header overlay changed the BL33 entry branch")
    overlay_bin = out / "lk-bl33-overlay-layout-synthetic-header.bin"
    overlay_bin.write_bytes(data)

    disassembly = run(
        [
            "llvm-objdump",
            "-d",
            str(elf),
        ]
    )
    (out / "lk-bl33-overlay-layout.disasm.txt").write_text(disassembly, encoding="utf-8")
    if not re.search(r"\bblx\b", disassembly):
        raise RuntimeError("A32 exception vector did not link an interworking BLX to the Thumb Data Abort C handler")
    # Verify the final linked Data Abort vector, not only source text.
    # The fault frame is built first; SP is then rounded down to 8-byte
    # alignment before the A32->Thumb C call while r4 retains the frame base.
    data_abort_block = re.search(
        r"<arm_data_abort>:\n(?P<body>.*?)(?=\n[0-9a-f]+ <[^>]+>:|\Z)",
        disassembly,
        re.S,
    )
    if data_abort_block is None:
        raise RuntimeError("linked disassembly does not expose the Data Abort vector")
    abort_body = data_abort_block.group("body")

    def require_linked_order(body, patterns, label):
        matches = [re.search(pattern, body) for pattern in patterns]
        if any(match is None for match in matches):
            raise RuntimeError(label + " is missing linked instruction pattern " + repr(patterns[matches.index(None)]) + "; block=" + body[:1800])
        offsets = [match.start() for match in matches]
        if offsets != sorted(offsets):
            raise RuntimeError(label + " linked instruction order is unsafe")

    require_linked_order(
        abort_body,
        [
            r"\bcpsid\s+if\b",
            r"\b(?:stmfd\s+sp!|push\s+\{)",
            r"\bsub\s+sp,\s*sp,\s*#(?:12|0xc)\b",
            r"\bmov\s+r4,\s*sp\b",
            r"\bbic\s+sp,\s*sp,\s*#(?:7|0x7)\b",
            r"\bmov\s+r0,\s*r4\b",
            r"\bblx\b",
            r"\bcmp\s+r0,\s*#0\b",
            r"\bbne\s+0x[0-9a-f]+\s+<h700_arm_data_abort_exception_return>",
            r"\bb\s+0x[0-9a-f]+\s+<arm_data_abort\+0x[0-9a-f]+>",
        ],
        "Data Abort vector",
    )
    fatal_loop = re.search(
        r"(?m)^\s*([0-9a-f]+):\s+[0-9a-f]+\s+b\s+0x([0-9a-f]+)\s+<arm_data_abort\+0x[0-9a-f]+>",
        abort_body,
    )
    if fatal_loop is None or int(fatal_loop.group(1), 16) != int(fatal_loop.group(2), 16):
        raise RuntimeError("unmatched Data Abort must branch to its own instruction and fail-stop")

    if HAVE_UNICORN:
        # Execute the linked A32 vector with seeded ABT-mode architectural state.
        # The handler is patched only in this disposable Unicorn address space to
        # isolate vector mechanics; the real H700 matcher is covered by C tests.
        abort_entry = symbol_address(nm, "arm_data_abort")
        handler_entry = symbol_address(nm, "arm_data_abort_handler") & ~1
        resume_pc = IMAGE_BASE + HEADER_END
        general_regs = [
            UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
            UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
            UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
            UC_ARM_REG_R12,
        ]
        original_gprs = [0x11000000 + index * 0x101 for index in range(13)]
        svc_sp = IMAGE_BASE + 0x700
        svc_lr = IMAGE_BASE + 0x720

        def run_abort_vector(handler_result):
            machine = Uc(UC_ARCH_ARM, UC_MODE_ARM | UC_MODE_LITTLE_ENDIAN)
            machine.mem_map(IMAGE_BASE, ACTIVE_LOADER_EXTENT_BYTES)
            machine.mem_write(IMAGE_BASE, bytes(data))
            machine.mem_write(
                handler_entry,
                b"\x01\x20\x70\x47" if handler_result else b"\x00\x20\x70\x47",
            )
            machine.reg_write(UC_ARM_REG_CPSR, 0x1D3)  # SVC, A/I/F masked, A32
            machine.reg_write(UC_ARM_REG_SP, svc_sp)
            machine.reg_write(UC_ARM_REG_LR, svc_lr)
            for register, value in zip(general_regs, original_gprs, strict=True):
                machine.reg_write(register, value)
            machine.reg_write(UC_ARM_REG_CPSR, 0x1D7)  # ABT mode
            machine.reg_write(UC_ARM_REG_SP, abort_stack_top)
            machine.reg_write(UC_ARM_REG_LR, resume_pc)
            machine.reg_write(UC_ARM_REG_SPSR, 0x1D3)
            handler_entries = []

            def observe_handler(emu, address, size, user_data):
                if address == handler_entry:
                    handler_entries.append((
                        emu.reg_read(UC_ARM_REG_SP),
                        emu.reg_read(UC_ARM_REG_R0),
                        emu.reg_read(UC_ARM_REG_CPSR),
                    ))

            machine.hook_add(UC_HOOK_CODE, observe_handler)
            machine.emu_start(
                abort_entry,
                resume_pc if handler_result else IMAGE_BASE + ACTIVE_LOADER_EXTENT_BYTES,
                count=300 if handler_result else 100,
            )
            if len(handler_entries) != 1:
                raise RuntimeError("Data Abort vector did not call its Thumb C handler exactly once")
            handler_sp, frame_pointer, handler_cpsr = handler_entries[0]
            expected_frame = abort_stack_top - 68
            if handler_sp & 7:
                raise RuntimeError("Data Abort C handler entry SP is not 8-byte aligned")
            if frame_pointer != expected_frame:
                raise RuntimeError("Data Abort C handler received the wrong 68-byte fault-frame base")
            frame = struct.unpack("<17I", bytes(machine.mem_read(frame_pointer, 68)))
            if frame[0] != 0x1D3 or frame[3:16] != tuple(original_gprs) or frame[16] != resume_pc:
                raise RuntimeError("Data Abort vector constructed an incorrect SPSR/GPR/PC frame")
            if handler_result:
                if machine.reg_read(UC_ARM_REG_PC) != resume_pc:
                    raise RuntimeError("recoverable Data Abort did not return to the frame PC")
                if (machine.reg_read(UC_ARM_REG_CPSR) & 0x1F) != 0x13:
                    raise RuntimeError("recoverable Data Abort did not restore the original SVC mode")
                if [machine.reg_read(register) for register in general_regs] != original_gprs:
                    raise RuntimeError("recoverable Data Abort did not restore r0-r12")
                if machine.reg_read(UC_ARM_REG_SP) != svc_sp or machine.reg_read(UC_ARM_REG_LR) != svc_lr:
                    raise RuntimeError("recoverable Data Abort changed the interrupted SVC SP/LR")
                machine.reg_write(UC_ARM_REG_CPSR, 0x1D7)
                abort_sp_after_return = machine.reg_read(UC_ARM_REG_SP)
                if abort_sp_after_return != abort_stack_top:
                    raise RuntimeError("recoverable Data Abort did not restore the shared abort stack")
                return "RECOVERED"
            if machine.reg_read(UC_ARM_REG_PC) != int(fatal_loop.group(1), 16):
                raise RuntimeError("unmatched Data Abort did not remain in the linked fail-stop loop")
            if (machine.reg_read(UC_ARM_REG_CPSR) & 0x1F) != 0x17:
                raise RuntimeError("unmatched Data Abort unexpectedly returned from ABT mode")
            fatal_sp = machine.reg_read(UC_ARM_REG_SP)
            expected_fatal_sp = expected_frame & ~7
            if fatal_sp != expected_fatal_sp or machine.reg_read(UC_ARM_REG_R4) != expected_frame:
                raise RuntimeError(
                    f"unmatched Data Abort retained SP/r4 {fatal_sp:#x}/{machine.reg_read(UC_ARM_REG_R4):#x}, "
                    f"expected aligned SP/frame {expected_fatal_sp:#x}/{expected_frame:#x}"
                )
            return "FAIL_STOP"

        if run_abort_vector(1) != "RECOVERED" or run_abort_vector(0) != "FAIL_STOP":
            raise RuntimeError("Data Abort vector Unicorn recovery/fail-stop regression failed")
        print("PASS: seeded-ABT Data Abort vector recover-return and fail-stop")

    else:
        print("SKIP seeded-ABT vector execution: Unicorn is absent in this compile-only workflow; dedicated minimal-link CI executes it.")
    return_block = re.search(
        r"<h700_arm_data_abort_exception_return>:\n(?P<body>.*?)(?=\n[0-9a-f]+ <[^>]+>:|\Z)",
        disassembly,
        re.S,
    )
    if return_block is None:
        raise RuntimeError("linked disassembly does not expose the scoped Data Abort return trampoline")
    require_linked_order(
        return_block.group("body"),
        [
            r"\bmov\s+sp,\s*r4\b",
            r"\bldr\s+r1,\s*\[sp",
            r"(?i)\bmsr\s+(?:spsr_cxsf|spsr_fsxc),\s*r1\b",
            r"\badd\s+sp,\s*sp,\s*#(?:12|0xc)\b",
            r"\bldm(?:ia)?\s+sp!,\s*\{[^}]*\br0\b[^}]*\br12\b[^}]*\bpc\b[^}]*\}\s*\^",
        ],
        "Data Abort recovery return",
    )

    entry_disassembly = re.search(
        r"<lk_bl33_entry>:\n(?P<body>.*?)(?=\n[0-9a-f]+ <[^>]+>:|\Z)",
        disassembly,
        re.S,
    )
    if entry_disassembly is None:
        raise RuntimeError("linked disassembly does not expose the BL33 entry wrapper")
    entry_instructions = re.findall(
        r"^\s*[0-9a-f]+:\s+(?:[0-9a-f]{2,8}\s+)+([a-z][a-z0-9.]*)\s*(.*)$",
        entry_disassembly.group("body"),
        re.M,
    )
    entry_mnemonics = [mnemonic for mnemonic, _ in entry_instructions]
    try:
        vbar_index = entry_mnemonics.index("mcr")
    except ValueError as exc:
        raise RuntimeError("linked BL33 entry is missing the VBAR MCR") from exc
    pc_relative_index = next(
        (
            index for index, (mnemonic, operands) in enumerate(entry_instructions[:vbar_index])
            if mnemonic in ("add", "sub")
            and re.match(r"r0,\s*pc,", operands)
        ),
        -1,
    )
    if pc_relative_index < 0 or "ldr" in entry_mnemonics[:vbar_index]:
        raise RuntimeError("linked BL33 entry must compute VBAR with a PC-relative ADD/SUB and no pre-VBAR data load")
    if len(entry_instructions) < 3 or not (
        entry_instructions[0][0] == "mrs"
        and entry_instructions[0][1].startswith("r5,")
        and entry_instructions[1] == ("mov", "r6, sp")
        and entry_instructions[2] == ("mov", "r7, lr")
    ):
        raise RuntimeError("linked BL33 entry must capture CPSR, SP and LR before changing VBAR or mode")

    # Verify the actual linked CRT0, not only source text: establish mode stacks,
    # clear BSS, resolve the snapshot pointer literal, publish SP/LR/r4/CPSR,
    # write the magic word last, and only then call kmain.
    reset_disassembly = re.search(
        r"<reset>:\n(?P<body>.*?)(?=\n[0-9a-f]+ <[^>]+>:|\Z)",
        disassembly,
        re.S,
    )
    if reset_disassembly is None:
        raise RuntimeError("linked disassembly does not expose the CRT0 reset path")
    reset_instructions = []
    for line in reset_disassembly.group("body").splitlines():
        match = re.match(
            r"\s*([0-9a-f]+):\s+(?:[0-9a-f]{2,8}\s+)+([a-z][a-z0-9.]*)\s*(.*)$",
            line,
        )
        if match:
            reset_instructions.append((
                int(match.group(1), 16),
                match.group(2),
                match.group(3).split("@", 1)[0].strip(),
            ))

    def literal_value(instruction):
        address, mnemonic, operands = instruction
        literal = re.match(
            r"r0,\s*\[pc,\s*#(0x[0-9a-f]+|[0-9]+)\]",
            operands,
        )
        if mnemonic != "ldr" or literal is None:
            return None
        literal_address = address + 8 + int(literal.group(1), 0)
        word = re.search(
            rf"(?m)^\s*{literal_address:08x}:\s+(?:[0-9a-f]{{2}}\s+){{4}}\.word\s+0x([0-9a-f]+)",
            disassembly,
        )
        return int(word.group(1), 16) if word else None

    bss_clear_index = next(
        (
            index for index, (_, mnemonic, operands) in enumerate(reset_instructions)
            if mnemonic == "strlt"
            and re.fullmatch(r"r2,\s*\[r0\],\s*#(?:0x)?4", operands)
        ),
        -1,
    )
    if bss_clear_index < 0 or bss_clear_index + 1 >= len(reset_instructions):
        raise RuntimeError("linked CRT0 BSS zeroing loop is missing")
    if reset_instructions[bss_clear_index + 1][1] != "blt":
        raise RuntimeError("linked CRT0 BSS zeroing store must remain inside its conditional loop")

    mode_switches = [
        index for index, (_, mnemonic, operands) in enumerate(reset_instructions)
        if mnemonic == "msr" and operands.startswith("CPSR_c,")
    ]
    stack_mode_writes = [
        index for index, (_, mnemonic, operands) in enumerate(reset_instructions)
        if mnemonic == "mov" and operands == "sp, r2"
    ]
    initial_stack_loads = [
        index for index, (_, mnemonic, operands) in enumerate(reset_instructions)
        if mnemonic == "ldr" and operands.startswith("sp, [pc,")
    ]
    if len(mode_switches) != 6 or len(stack_mode_writes) != 5 or len(initial_stack_loads) != 1:
        raise RuntimeError("linked CRT0 mode/stack setup no longer matches the audited AArch32 startup path")
    if max(mode_switches + stack_mode_writes + initial_stack_loads) >= bss_clear_index:
        raise RuntimeError("linked CRT0 must establish exception-mode stacks before clearing BSS")

    snapshot_load_index = next(
        (
            index for index, instruction in enumerate(reset_instructions)
            if literal_value(instruction) == snapshot
        ),
        -1,
    )
    kmain_index = next(
        (
            index for index, (_, mnemonic, operands) in enumerate(reset_instructions)
            if mnemonic == "bl" and "kmain" in operands
        ),
        -1,
    )
    if snapshot_load_index <= bss_clear_index or kmain_index <= snapshot_load_index:
        raise RuntimeError("linked snapshot pointer must be loaded after BSS clear and before kmain")

    snapshot_store_patterns = (
        r"r6,\s*\[r0\]",
        r"r7,\s*\[r0,\s*#(?:0x)?4\]",
        r"r4,\s*\[r0,\s*#(?:0x)?8\]",
        r"r5,\s*\[r0,\s*#(?:0x)?c\]",
        r"r1,\s*\[r0,\s*#(?:0x)?10\]",
    )
    snapshot_store_indices = []
    for pattern in snapshot_store_patterns:
        index = next(
            (
                candidate for candidate in range(snapshot_load_index + 1, kmain_index)
                if reset_instructions[candidate][1] == "str"
                and re.fullmatch(pattern, reset_instructions[candidate][2])
            ),
            -1,
        )
        if index < 0:
            raise RuntimeError("linked CRT0 is missing an ordered entry-snapshot field store: " + pattern)
        snapshot_store_indices.append(index)
    all_snapshot_stores = [
        index for index in range(snapshot_load_index + 1, kmain_index)
        if reset_instructions[index][1] == "str"
        and re.search(r"\[r0(?:,|\])", reset_instructions[index][2])
    ]
    if (
        snapshot_store_indices != sorted(snapshot_store_indices)
        or all_snapshot_stores != snapshot_store_indices
        or snapshot_store_indices[-1] >= kmain_index
    ):
        raise RuntimeError("linked CRT0 must publish SP/LR/r4/CPSR in order and write magic last before kmain")

    report = [
        "# GammaOS LK H700 BL33 overlay assembly/link validation\n\n",
        f"- Pinned source: {pin}\n",
        f"- Overlay patch SHA-256: {manifest['patch_sha256']}\n",
        "- Result: PASS for the real patched GammaOS LK CRT0 + original LK exception assembly linked with minimal stubs.\n",
        f"- ELF: ELF32/ARM; entry 0x{start:08x}; flat image bytes {len(data)}.\n",
        f"- Active native loader file extent: {ACTIVE_LOADER_EXTENT_BYTES} bytes; raw file headroom {ACTIVE_LOADER_EXTENT_BYTES - len(data)} bytes.\n",
        f"- Linked memory footprint: 0x{end - IMAGE_BASE:x} bytes through _end; BSS/runtime remains inside the active 32 KiB BL33 slot.\n",
        f"- 8 KiB exception/SVC stack: [0x{abort_stack:08x},0x{abort_stack_top:08x}); contained in linked BSS and the 32 KiB slot.\n",
        f"- BL33 branch target: 0x{branch_target:08x}.\n",
        f"- Exception vector table: 0x{vectors:08x} (+0x{vectors - IMAGE_BASE:x}).\n",
        f"- Boot-argument scratch: 0x{boot_argument:08x}.\n",
        f"- BL33 entry wrapper: 0x{entry:08x}.\n",
        f"- Linked _end: 0x{end:08x}; conservative runtime memory bound 0x{IMAGE_END:08x}.\n",
        "- All eight vector instructions decode as A32 branch instructions; all required exception symbols resolve.\n",
        "- The H700-only Data Abort trampoline is compiled and linked; unrelated aborts still use the original fatal C fallback.\n",
        "- The A32 exception vector links to the Thumb-2 C handler through an interworking BLX.\n",
        "- The real H700 matcher C object and fixed-address ARM probe assembly link into the same ELF; the Thumb helper-to-ARM probe call is resolved.\n",
        "- The generated LK make rules exclude MTK platform/common, platform/pal, MTK dev modules and MTK target/init.c when H700_BUILD=yes; H700 must provide its own platform/target module lists.\n",
        "- Synthetic bytes +4..+0x63f replace cleanly without changing the first BL33 branch; the synthetic bytes are not a vendor header.\n\n",
        "## Explicit limits\n\n",
        "- This links the actual modified GammaOS LK CRT0, original exception assembly, extracted minimal kmain, real target/rg34xx_h700/init.c board hook, and the real generic logger + H700 default-off debug backend. Only the unused heap-service lifecycle callback is stubbed; the real pinned LK arch_disable_ints is linked, and the opt-in UART0 MMIO writer is absent. It is not the full LK kernel/platform build and is not a bootable image.\n",
        "- The flat raw file is checked against the current 32 KiB native loader file extent; the test still uses stubs and does not construct a real vendor-header/firmware package.\n",
        "- The 0x4a000000..0x4a0e0000 boundary is only the previously researched BaseOS loader image bound; it is not an approved RAM allocation or payload arena.\n",
        "- The overlay intentionally does not set ACTLR.SMP, release or park secondary CPUs, choose H700 MMU/heap/stack ranges, initialize GIC/CCU/GPIO/SD, or implement console/RTC services.\n",
        "- No firmware is flashed, no SD/boot sector is written, and no payload is executed.\n",
    ]
    (out / "REPORT.md").write_text("".join(report), encoding="utf-8")
    print("".join(report))


    # Build a second, stricter layout image using the real pinned LK early
    # architecture/MMU code and the real H700 PI12 target early-init hook.
    # This intentionally does not link platform_early_init(), heap, timer,
    # GIC, storage, or the full kernel; it is a source/layout regression only.
    early_include = out / "early-include"
    (early_include / "platform").mkdir(parents=True, exist_ok=True)
    (early_include / "platform/mt_reg_base.h").write_text(
        "#ifndef H700_TEST_MT_REG_BASE_H\n"
        "#define H700_TEST_MT_REG_BASE_H\n"
        "/* Only the generic pinned LK mmu.c DRAM base dependency. */\n"
        "#define DRAM_PHY_ADDR 0x40000000u\n"
        "#endif\n",
        encoding="utf-8",
    )

    early_stubs_path = out / "h700-early-led-stubs.c"
    early_stubs_path.write_text(
        "volatile int critical_section_count = 1;\n"
        "volatile unsigned int h700_bl33_entry_snapshot[5];\n"
        "void arm_undefined_handler(void *frame) { (void)frame; for (;;) { __asm__ volatile(\"wfi\"); } }\n"
        "void arm_syscall_handler(void *frame) { (void)frame; for (;;) { __asm__ volatile(\"wfi\"); } }\n"
        "void arm_prefetch_abort_handler(void *frame) { (void)frame; for (;;) { __asm__ volatile(\"wfi\"); } }\n"
        "int platform_irq(void *frame) { (void)frame; return 0; }\n"
        "void platform_fiq(void *frame) { (void)frame; }\n"
        "void thread_preempt(void) { }\n",
        encoding="utf-8",
    )
    early_main_path = out / "h700-early-led-main.c"
    early_main_path.write_text(
        "#include <stdint.h>\n"
        "extern void arch_early_init(void);\n"
        "extern void target_early_init(void);\n"
        "extern int h700_rg34xx_power_led_is_ready(void);\n"
        "volatile uint32_t h700_led_diag_status;\n"
        "void kmain(void) {\n"
        "    arch_early_init();\n"
        "    target_early_init();\n"
        "    h700_led_diag_status = h700_rg34xx_power_led_is_ready() ? 0x50494f31u : 0x45525231u;\n"
        "    for (;;) { __asm__ volatile(\"wfi\"); }\n"
        "}\n",
        encoding="utf-8",
    )

    early_thumb_flags = [
        flag for flag in flags if flag != "-marm"
    ] + [
        "-mthumb",
        "-ffunction-sections",
        "-fdata-sections",
        "-DARM_CPU_CORTEX_A53=1",
        "-DARM_ISA_ARMV7=1",
        "-DARCH_ARM=1",
        "-D_SIZE_T_DEFINED_=1",
        "-DH700_RG34XX_PI12_EARLY_ACCESS_ENABLE=1",
    ]
    early_asm_flags = flags + [
        "-DARM_CPU_CORTEX_A53=1",
        "-DARM_ISA_ARMV7=1",
        "-DARCH_ARM=1",
        "-DASSEMBLY=1",
    ]
    # LK arch.c contains CP10/VFP MRC/MCR instructions, which are A32-only.
    # Compile this architecture object in ARM state; keep H700 services and
    # the generic MMU mapping objects in the normal Thumb-2 mode.
    early_common_includes = [
        "-I", str(early_include),
        "-I", str(repo_root / "platform/h700/arch"),
        "-I", str(repo_root / "platform/h700/power"),
    ]

    def compile_early_thumb(name: str, source: Path) -> Path:
        obj = out / (name + ".o")
        run(
            [
                "clang", *early_thumb_flags, *early_common_includes,
                "-std=c11", "-c", str(source), "-o", str(obj),
            ],
            out / (name + ".log"),
        )
        return obj

    early_arch_obj = compile_early_thumb("h700-real-lk-arch", overlay_arch_c)
    early_mmu_obj = compile_early_thumb("h700-real-lk-mmu", lk / "arch/arm/mmu.c")
    early_pio_map_obj = compile_early_thumb(
        "h700-real-pio-mmu-map",
        repo_root / "platform/h700/arch/h700_pio_mmu_mapping.c",
    )
    early_physical_obj = compile_early_thumb(
        "h700-real-physical-memory",
        repo_root / "platform/h700/arch/h700_physical_memory.c",
    )
    early_led_obj = compile_early_thumb(
        "h700-real-pi12-led",
        repo_root / "platform/h700/power/h700_rg34xx_power_led.c",
    )
    early_target_obj = compile_early_thumb(
        "h700-real-target-early-init",
        repo_root / "target/rg34xx_h700/init.c",
    )
    early_stubs_obj = compile_early_thumb("h700-early-led-stubs", early_stubs_path)
    early_main_obj = compile_early_thumb("h700-early-led-main", early_main_path)

    # In the PI12-enabled diagnostic layout only, make every unmatched
    # Data Abort an explicit fail-stop. The H700 matcher can return normally
    # only for its already-armed, exact SYS_CFG read; a PI12 fault therefore
    # cannot resume the caller or silently continue after a failed MMIO.
    early_fault_path = out / "h700-early-data-abort-fail-stop.c"
    early_fault_path.write_text(
        "extern int h700_data_abort_try_recover(void *frame);\n"
        "int arm_data_abort_handler(void *frame) {\n"
        "    if (h700_data_abort_try_recover(frame)) return 1;\n"
        "    for (;;) { __asm__ volatile(\"wfi\" ::: \"memory\"); }\n"
        "}\n",
        encoding="utf-8",
    )
    early_fault_obj = compile_early_thumb(
        "h700-early-data-abort-fail-stop",
        early_fault_path,
    )

    early_cache_ops_obj = out / "h700-real-lk-cache-ops.o"
    early_ops_obj = out / "h700-real-lk-cp15-ops.o"
    run(
        ["clang", *early_asm_flags, "-c", str(lk / "arch/arm/cache-ops.S"), "-o", str(early_cache_ops_obj)],
        out / "h700-real-lk-cache-ops.log",
    )
    run(
        ["clang", *early_asm_flags, "-c", str(lk / "arch/arm/ops.S"), "-o", str(early_ops_obj)],
        out / "h700-real-lk-cp15-ops.log",
    )

    early_ld_script = out / "h700-early-led-layout.ld"
    early_ld_script.write_text(linker_script, encoding="utf-8")
    early_elf = out / "h700-early-led-layout.elf"
    early_map = out / "h700-early-led-layout.map"
    run(
        [
            "ld.lld", "-m", "armelf", "-static", "--no-undefined", "--gc-sections",
            "-T", str(early_ld_script), "-Map=" + str(early_map), "-o", str(early_elf),
            str(crt_obj),
            str(exc_obj),
            str(early_stubs_obj),
            str(early_main_obj),
            str(early_fault_obj),
            str(h700_abort_obj),
            str(h700_probe_obj),
            str(early_arch_obj),
            str(early_mmu_obj),
            str(early_cache_ops_obj),
            str(early_ops_obj),
            str(early_pio_map_obj),
            str(early_physical_obj),
            str(early_led_obj),
            str(early_target_obj),
        ],
        out / "h700-early-led-link.log",
    )

    early_header = run(["readelf", "-h", str(early_elf)])
    if "ELF32" not in early_header or "ARM" not in early_header:
        raise RuntimeError("H700 early-MMU/PI12 diagnostic layout is not ELF32/ARM")
    early_nm = run(["llvm-nm", "-n", str(early_elf)])
    early_undefined = run(["llvm-nm", "-u", str(early_elf)])
    if early_undefined.strip():
        raise RuntimeError("H700 early-MMU/PI12 diagnostic has unresolved symbols:\n" + early_undefined)

    early_symbols = {}
    for required in (
        "_start",
        "kmain",
        "arch_early_init",
        "platform_init_mmu_mappings",
        "arm_mmu_init",
        "arm_mmu_map_section",
        "arch_enable_mmu",
        "target_early_init",
        "h700_rg34xx_power_led_early_init",
        "h700_rg34xx_power_led_is_ready",
        "physical_memory_size",
        "tt",
        "abort_stack",
        "abort_stack_top",
        "h700_led_diag_status",
        "arm_data_abort_handler",
        "_end",
    ):
        early_symbols[required] = symbol_address(early_nm, required)

    if early_symbols["_start"] != IMAGE_BASE:
        raise RuntimeError("H700 early-MMU/PI12 diagnostic entry is not at the expected BL33 base")
    if early_symbols["tt"] & 0x3FFF:
        raise RuntimeError(f"real LK 4096-entry section table is not 16 KiB aligned: {early_symbols['tt']:#x}")
    if early_symbols["_end"] >= IMAGE_END:
        raise RuntimeError(f"early-MMU/PI12 BSS exceeds the researched link bound: {early_symbols['_end']:#x}")


    # Explicitly qualify the two large early-runtime BSS objects. The pinned
    # LK CRT0 uses one 8 KiB shared early stack until threading starts; the
    # AArch32 section table is 4096 * 4 bytes. They must be disjoint and
    # contained in the candidate BL33 slot. This is a local layout check,
    # not approval of the slot against opaque BL31/Boot0 consumers.
    stack_begin = early_symbols["abort_stack"]
    stack_end = early_symbols["abort_stack_top"]
    tt_begin = early_symbols["tt"]
    tt_end = tt_begin + 4096 * 4
    if stack_end - stack_begin != 0x2000:
        raise RuntimeError(
            f"pinned LK early abort/initial stack must remain 8 KiB: "
            f"[{stack_begin:#x},{stack_end:#x})"
        )
    if stack_begin < IMAGE_BASE or stack_end > early_symbols["_end"]:
        raise RuntimeError("LK early stack must be fully contained in the linked BL33 BSS")
    if tt_begin < IMAGE_BASE or tt_end > early_symbols["_end"]:
        raise RuntimeError("LK 16 KiB translation table must be fully contained in the linked BL33 BSS")
    if stack_begin < tt_end and tt_begin < stack_end:
        raise RuntimeError(
            f"LK early stack [{stack_begin:#x},{stack_end:#x}) overlaps "
            f"translation table [{tt_begin:#x},{tt_end:#x})"
        )
    if stack_end & 7:
        raise RuntimeError("LK early stack top must satisfy the 8-byte AAPCS alignment")
    stack_tt_gap = max(tt_begin - stack_end, stack_begin - tt_end, 0)
    early_binary = out / "h700-early-led-layout.bin"
    run(["llvm-objcopy", "-O", "binary", str(early_elf), str(early_binary)])
    early_raw = early_binary.read_bytes()
    if len(early_raw) > ACTIVE_LOADER_EXTENT_BYTES:
        raise RuntimeError(
            f"early-MMU/PI12 diagnostic raw file exceeds the active 32 KiB loader extent: "
            f"{len(early_raw)} > {ACTIVE_LOADER_EXTENT_BYTES}"
        )

    early_disasm = run(["llvm-objdump", "-d", str(early_elf)])
    (out / "h700-early-led-layout.disasm.txt").write_text(early_disasm, encoding="utf-8")
    abort_at = early_disasm.find("<arm_data_abort_handler>:")
    if abort_at < 0:
        raise RuntimeError("PI12 diagnostic Data Abort fail-stop handler is missing from linked disassembly")
    abort_block = early_disasm[abort_at:abort_at + 700]
    if "h700_data_abort_try_recover" not in abort_block:
        raise RuntimeError("PI12 diagnostic Data Abort handler must call the exact scoped recovery matcher")
    # LLVM may disassemble Thumb-2 WFI (0xBF30) as "<unknown>" for this
    # target configuration. Verify the architectural encoding plus an
    # unconditional branch back to the same instruction, not its mnemonic.
    wfi_loop = re.search(
        r"(?m)^\s*([0-9a-fA-F]+):\s+bf30\b[^\n]*\n"
        r"\s*([0-9a-fA-F]+):\s+[0-9a-fA-F]{4}\s+b\s+0x([0-9a-fA-F]+)",
        abort_block,
    )
    if wfi_loop is None or int(wfi_loop.group(1), 16) != int(wfi_loop.group(3), 16):
        raise RuntimeError("unmatched PI12 Data Abort must enter a WFI instruction with a branch back to itself")
    kmain_at = early_disasm.find("<kmain>:")
    if kmain_at < 0:
        raise RuntimeError("early-MMU/PI12 diagnostic kmain is missing from disassembly")
    kmain_block = early_disasm[kmain_at:kmain_at + 1800]
    arch_call_at = kmain_block.find("arch_early_init")
    target_call_at = kmain_block.find("target_early_init")
    if arch_call_at < 0 or target_call_at < 0 or arch_call_at >= target_call_at:
        raise RuntimeError("diagnostic must call real LK arch_early_init before the H700 target early-init hook")

    early_report = [
        "\n## Real LK early-MMU + RG34XX PI12 target-hook layout test\n\n",
        "- Result: PASS for a minimal source/layout ELF linking the pinned LK AArch32 architecture/MMU/cache/CP15 code and the H700 PI12 service.\n",
        f"- Raw ELF image: {len(early_raw)} bytes; 32 KiB file headroom {ACTIVE_LOADER_EXTENT_BYTES - len(early_raw)} bytes.\n",
        f"- Linked _end: 0x{early_symbols['_end']:08x}; in-memory span 0x{early_symbols['_end'] - IMAGE_BASE:x} bytes.\n",
        f"- Actual LK section table tt: [0x{tt_begin:08x},0x{tt_end:08x}), 16 KiB aligned (16,384-byte table).\n",
        f"- Pinned LK early/abort stack: [0x{stack_begin:08x},0x{stack_end:08x}) ({stack_end - stack_begin} bytes); stack/table gap {stack_tt_gap} bytes; overlap check PASS.\n",
        f"- arch_early_init: 0x{early_symbols['arch_early_init']:08x}; platform_init_mmu_mappings: 0x{early_symbols['platform_init_mmu_mappings']:08x}.\n",
        f"- arm_mmu_init: 0x{early_symbols['arm_mmu_init']:08x}; arm_mmu_map_section: 0x{early_symbols['arm_mmu_map_section']:08x}; arch_enable_mmu: 0x{early_symbols['arch_enable_mmu']:08x}.\n",
        f"- target_early_init: 0x{early_symbols['target_early_init']:08x}; PI12 service: 0x{early_symbols['h700_rg34xx_power_led_early_init']:08x}.\n",
        f"- PI12 service-ready status word: 0x{early_symbols['h700_led_diag_status']:08x}.\n",
        "- Diagnostic kmain calls the real LK arch_early_init() first, then the real H700 target_early_init() hook; the latter calls the real PI12 service.\n",
        "- The diagnostic-only Thumb Data Abort handler attempts only the existing exact SYS_CFG probe matcher; any unmatched fault (including a PI12 read or write abort) enters a non-returning WFI fail-stop.\n",
        "- This adds no generic abort skip/retry and does not expand the matcher to PIO; the expected recovery from a failed PI12 access is operator power-off and test-card swap.\n",
        "- Pinned LK arch.c and H700 early-MMU/PIO/LED C services use Thumb-2; FPEXC uses VMRS/VMSR, while the exception vector and fixed SYS_CFG probe remain A32.\n",
        "- The H700 platform-header shim supplies only DRAM_PHY_ADDR=0x40000000 required by the generic pinned LK mmu.c; no MTK platform register implementation is linked.\n",
        "- This disposable layout ELF explicitly opts into PI12 MMIO for link validation; production H700 rules keep the physical access macro undefined/disabled.\n",
        "\n### Explicit limits\n\n",
        "- This is a minimal layout regression, not a bootable image or a full LK target. It deliberately omits thread_init_early(), the vendor-specific platform_early_init(), GIC/timer/console, heap, storage and the rest of kmain().\n",
        "- APB1/PIO clock state at the BL33 handoff is not proven by this link test. The LED service does not alter CCU/APB1; do not execute this payload until the early PIO bus-clock and physical memory ownership gates are separately closed.\n",
        "- The 32 KiB check is raw-file size only. _end/BSS, the 8 KiB early stack and 16 KiB translation table are runtime memory; automated non-overlap checks do not grant ownership of the [0x4a000000,0x4a0e0000) range against Boot0/BL31.\n",
        "- No vendor header or firmware/SPL pair was generated, no SD/Boot0/TOC1 was written, and no MMIO register was accessed on device.\n",
    ]
    (out / "H700_EARLY_LED_LAYOUT.md").write_text("".join(early_report), encoding="utf-8")
    with (out / "REPORT.md").open("a", encoding="utf-8") as report_file:
        report_file.write("".join(early_report))
    print("".join(early_report))



if __name__ == "__main__":
    main()
