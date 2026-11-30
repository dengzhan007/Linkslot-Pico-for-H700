#!/usr/bin/env python3
"""Audit the pinned BaseOS SPL/capsule side effects relevant to M1 one-shot.

This is a host-only source contract audit. It does not build, run, flash, or
access a device. It deliberately distinguishes the ordinary, raw-capsule, and
native-handoff code paths; a source grep is not a substitute for final ELF
instruction-level auditing of any future M1 implementation.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

BASEOS_PIN = "cbe253a43f46cf551cc9a6c79a84015bde3686cf"

EARLY_MMC = Path("experiments/h700-boot-speed/spl/early-mmc.c")
SPL_BUILDER = Path("experiments/h700-boot-speed/spl/build-early-mmc.py")
NATIVE_BOOT = Path("experiments/h700-boot-speed/spl/native-boot.c")
CAPSULE = Path("experiments/h700-boot-speed/native/capsule/capsule.c")
CAPSULE_BUILDER = Path("experiments/h700-boot-speed/native/capsule/build.py")
RELEASE_DRIVER = Path("experiments/h700-boot-speed/native/build-release.py")
NATIVE_HEALTH = Path("src/native-health.c")
ATTEMPT_HEADER = Path("src/native-attempt.h")
RC_S = Path("overlay/etc/init.d/rcS")
HEALTH_TEST = Path("tests/native-health-test.c")


def git_head(root: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def source(root: Path, path: Path) -> str:
    full = root / path
    if not full.is_file():
        raise RuntimeError(f"pinned BaseOS source is missing: {path}")
    return full.read_text(encoding="utf-8")


def require(text: str, token: str, label: str) -> None:
    if token not in text:
        raise RuntimeError(f"pinned BaseOS source contract changed: missing {label}: {token}")


def reject(text: str, token: str, label: str) -> None:
    if token in text:
        raise RuntimeError(f"unexpected {label} in source section: {token}")


def require_order(text: str, tokens: tuple[str, ...], label: str) -> None:
    positions = []
    cursor = 0
    for token in tokens:
        position = text.find(token, cursor)
        if position < 0:
            raise RuntimeError(f"pinned BaseOS source order changed: {label}; missing/out-of-order token: {token}")
        positions.append(position)
        cursor = position + len(token)


def audit(root: Path) -> dict:
    head = git_head(root)
    if head != BASEOS_PIN:
        raise RuntimeError(f"BaseOS source must be pinned at {BASEOS_PIN}; found {head}")

    early = source(root, EARLY_MMC)
    builder = source(root, SPL_BUILDER)
    native = source(root, NATIVE_BOOT)
    capsule = source(root, CAPSULE)
    capsule_builder = source(root, CAPSULE_BUILDER)
    release_driver = source(root, RELEASE_DRIVER)
    native_health = source(root, NATIVE_HEALTH)
    attempt_header = source(root, ATTEMPT_HEADER)
    rc_s = source(root, RC_S)
    health_test = source(root, HEALTH_TEST)

    if "#if defined(BASEOS_RAW_CAPSULE)" not in early or "#else" not in early:
        raise RuntimeError("early-mmc.c no longer has the audited raw/ordinary split")
    raw = early.split("#if defined(BASEOS_RAW_CAPSULE)", 1)[1].split("#else", 1)[0]
    ordinary = early.split("#else", 1)[1].split("#endif /* BASEOS_RAW_CAPSULE */", 1)[0]

    for token, label in (
        ("#define RESULT_SECTOR 0x56000", "ordinary result-sector definition"),
        ("#define SOURCE_SECTOR (RESULT_SECTOR + 1)", "ordinary stock-source sector"),
        ("#define MIRROR_SECTOR 0x56200", "ordinary Boot0 mirror sector"),
        ("blk_dwrite(card, RESULT_SECTOR", "ordinary result-sector write"),
        ("blk_dwrite(card, destination", "ordinary Boot0 mirror write"),
        ("writel(1, (void *)0x030090b4)", "ordinary watchdog configuration write"),
        ("writel(0x31, (void *)0x030090b8)", "ordinary watchdog mode write"),
        ("writel(0x14af, (void *)0x030090b0)", "ordinary watchdog control write"),
    ):
        require(ordinary, token, label)

    for token, label in (
        ("baseos_raw_adopt();", "raw SPL adoption call"),
        ("0x07000138ul", "raw GP14 read address"),
        ("0x0700013cul", "raw GP15 read address"),
        ("0x030090b4ul", "raw watchdog CFG read address"),
        ("0x030090b8ul", "raw watchdog MODE read address"),
        ("mmc_initialize(NULL)", "raw MMC initialization"),
    ):
        require(raw, token, label)
    reject(raw, "blk_dwrite(", "raw SPL block-device write")
    reject(raw, "attempt_commit(", "raw SPL persistent attempt commit")
    raw_adopt = raw.split("void baseos_raw_adopt(void)", 1)[1].split(
        "void baseos_checkpoint", 1
    )[0]
    require_order(
        raw_adopt,
        (
            "for (unsigned int pass=0;pass<2;pass++)",
            "readl((void *)0x07000138ul)",
            "readl((void *)0x0700013cul)",
            "readl((void *)0x030090b4ul)",
            "readl((void *)0x030090b8ul)",
        ),
        "two-pass read-only RTC/WDT adoption verification",
    )

    for token, label in (
        ('"--disable SPL_MMC_WRITE"', "raw SPL MMC-write disable"),
        ('"--raw-capsule"', "raw-capsule builder option"),
    ):
        require(builder, token, label)

    stop_watchdog = capsule.split("static int stop_new_watchdog(void)", 1)[1].split(
        "static int arm_watchdog(void)", 1
    )[0]
    require_order(
        stop_watchdog,
        ("write32(WDT_MODE, 0)", "return !(read32(WDT_MODE) & 1u)"),
        "new watchdog stop and readback",
    )
    arm_watchdog = capsule.split("static int arm_watchdog(void)", 1)[1].split("#endif", 1)[0]
    require_order(
        arm_watchdog,
        (
            "write32(WDT_CFG, 1)",
            "if (read32(WDT_CFG) != 1u)",
            "write32(WDT_MODE, UINT32_C(0xb1))",
            "(read32(WDT_MODE) & UINT32_C(0xf1)) != UINT32_C(0xb1)",
            "write32(WDT_CTRL, UINT32_C(0x14af))",
            "return read32(WDT_CFG) == 1u",
        ),
        "watchdog config/mode/control arm sequence",
    )
    capsule_main = capsule.split("uint32_t capsule_main(void)", 1)[1]
    require_order(
        capsule_main,
        (
            "if (read32(WDT_MODE) & 1u) return prepare_copy(STOCK);",
            "if (!arm_watchdog())",
            "if (attempt_commit(&io, CAPSULE_COOKIE) != IO_COMPLETE)",
        ),
        "refuse active watchdog, arm new watchdog, then commit attempt pair",
    )

    for token, label in (
        ("#define GP14", "outer GP14 address"),
        ("#define GP15", "outer GP15 address"),
        ("#define RETENTION", "outer retention address"),
        ("#define WDT_CTRL", "outer watchdog control address"),
        ("#define WDT_CFG", "outer watchdog config address"),
        ("#define WDT_MODE", "outer watchdog mode address"),
        ("attempt_commit(&io, CAPSULE_COOKIE)", "outer RTC attempt-pair commit"),
        ("arm_watchdog()", "outer watchdog arm"),
        ("read32(RETENTION)", "outer retention read"),
    ):
        require(capsule, token, label)

    for token, label in (
        ("pmic_bus_read(0xf0", "native PMIC scratch read"),
        ("pmic_bus_write(0xf0, 0)", "conditional native PMIC scratch write"),
        ("writel(readl(reg) | BIT(31), reg)", "native CCU PLL gate writes"),
        ("0x0300b124", "native PI15/PIO access"),
        ("0x0300b130", "native PI14/PIO access"),
        ("0x0300b090", "native PE6/PIO access"),
        ("writel(0x14af, (void *)0x030090b0)", "native watchdog reload"),
        ("msr rmr_el3", "native EL3 reset handoff"),
    ):
        require(native, token, label)

    native_handoff = native.split("int baseos_vendor_handoff", 1)[1]
    require_order(
        native_handoff,
        ("baseos_raw_adopt();", "writel(0x14af, (void *)0x030090b0);"),
        "native watchdog reload occurs after raw adoption",
    )

    # The standard release driver deliberately wires the existing raw-capsule v2
    # protocol through all three layers. Matching generation metadata does not
    # make this a no-RTC/no-WDT M1 one-shot capsule.
    for token, label in (
        ('module("release_native", HERE / "build.py").build(target, inv, native, raw_capsule=True)',
         "release driver raw-capsule native build"),
        ('builder.main(output, inv / "boot0.bin", True, package, False, native, raw_capsule=True)',
         "release driver raw-capsule SPL build"),
        ('module("release_capsule", HERE / "capsule/build.py").build(inner, inv / "boot0.bin", native, out / "capsule")',
         "release driver outer capsule build"),
        ('c["generation"] == n["generation"]', "release driver generation-pair assertion"),
    ):
        require(release_driver, token, label)

    # The dedicated raw-capsule test-TF protocol also requires one serialized
    # Linux health supervisor. Verify the actual pinned implementation and its
    # rcS placement; a protocol state-machine test alone does not prove this.
    require(native_health, '#define ACK_LOCK "/run/baseos-native-health.lock"',
            "native-health shared supervisor lock path")
    require(native_health, "flock(lock, LOCK_EX | LOCK_NB)",
            "nonblocking exclusive health-supervisor lock")
    if native_health.count("flock(lock, LOCK_EX | LOCK_NB)") < 2:
        raise RuntimeError("accept and stock-latch writers must share the supervisor lock")
    accept_boot = native_health.split("static int accept_boot", 1)[1].split(
        "/* Stock latch", 1
    )[0]
    require_order(
        accept_boot,
        (
            "map_registers(&registers, 0)",
            "pair_read(&io)",
            "if (!pair_equal(before, pending) || !owns_watchdog(&registers))",
            "if (platform_ready(mode)) break;",
            "map_registers(&registers, 1)",
            "attempt_ack(&io, 1, running, installed)",
            "registers.timer[WDT_MODE] = 0;",
            "result = registers.timer[WDT_MODE] == 0 &&",
        ),
        "health-first, write-remap, ack, then watchdog-stop ordering",
    )
    require(native_health, "#define READY_TIMEOUT_MS 6000",
            "bounded readiness window")
    require(native_health, "if (attempt_ack(&io, 1, running, installed) != IO_COMPLETE)",
            "exact-generation attempt acknowledgement")
    require(native_health, "registers.timer[WDT_MODE] = 0;",
            "watchdog stop only after successful acknowledgement")
    require(native_health, "if (now < 0 || now - started >= READY_TIMEOUT_MS)",
            "health timeout without watchdog reload")
    ack = attempt_header.split("static inline enum io_result attempt_ack", 1)[1].split(
        "#endif", 1
    )[0]
    ack_clear = ack.split("io->write(io->context, ATTEMPT_COOKIE, 0)", 1)[1]
    require_order(
        ack_clear,
        (
            "io->fence(io->context)",
            "pair_equal(pair_read(io), clearing)",
            "io->write(io->context, ATTEMPT_MARKER, 0)",
            "io->fence(io->context)",
            "pair_equal(pair_read(io), empty)",
        ),
        "cookie-first, marker-last verified attempt-pair clear",
    )
    require_order(
        rc_s,
        (
            "native-health --accept-charger",
            "while ! /usr/sbin/baseos-charger",
            "native-health --accept 2>&1",
            "baseos-update boot-check",
            "baseos-update apply",
        ),
        "charger and normal health acceptance before blocking/updater paths",
    )
    require(rc_s, "while :; do /bin/sleep 60; done",
            "health refusal waits without reloading the watchdog")
    require(health_test, '#include "../src/native-health.c"',
            "host test includes the actual health supervisor source")
    require(health_test, "enum fault { NONE, DROP_COOKIE, DROP_MARKER",
            "health test injects dropped attempt-pair writes")
    require(health_test, "CHANGE_PAIR_DURING_DISARM",
            "health test injects concurrent pair changes")
    require(health_test, "CHANGE_WDT_DURING_DISARM",
            "health test injects watchdog mutation during stop")
    require(health_test, "native-health behavior passed: file/MMIO model only",
            "health test reports fake-MMIO-only scope")

    # The current pinned tree has no separate no-state M1 mode. Fail if a future
    # edit introduces one without updating this audit and its contract.
    m1_mode_sources = {
        str(EARLY_MMC): early,
        str(SPL_BUILDER): builder,
        str(NATIVE_BOOT): native,
        str(CAPSULE): capsule,
        str(CAPSULE_BUILDER): capsule_builder,
        str(RELEASE_DRIVER): release_driver,
    }
    unexpected = [path for path, body in m1_mode_sources.items() if "BASEOS_M1_ONESHOT" in body]
    if unexpected:
        raise RuntimeError(
            "BASEOS_M1_ONESHOT appeared in the pinned baseline; review and update "
            "this audit before treating it as a supported implementation: " + ", ".join(unexpected)
        )

    return {
        "audit": "M1 BaseOS one-shot baseline side-effect audit",
        "baseos_commit": head,
        "host_only": True,
        "device_io_performed": False,
        "hardware_qualified": False,
        "durable_install_eligible": False,
        "ordinary_spl": {
            "block_device_writes": True,
            "result_sector_lba": "0x56000",
            "stock_boot0_source_lba": "0x56001",
            "default_boot0_mirror_lba": "0x56200",
            "watchdog_programming": True,
        },
        "raw_capsule_spl": {
            "block_device_writes_in_early_mmc": False,
            "requires_outer_rtc_gp14_gp15": True,
            "requires_outer_watchdog_cfg_mode": True,
            "watchdog_reads": True,
            "persistent_attempt_commit_in_spl": False,
            "builder_disables_spl_mmc_write": True,
        },
        "raw_capsule_outer": {
            "rtc_attempt_pair_commit": True,
            "watchdog_arm": True,
            "retention_read": True,
        },
        "native_handoff": {
            "pmic_access": True,
            "conditional_pmic_write": True,
            "ccu_pll_gate_writes": True,
            "display_pio_writes": True,
            "watchdog_reload": True,
            "el3_reset_handoff": True,
        },
        "m1_one_shot_mode_present": False,
        "dedicated_test_tf_health_supervisor": {
            "exclusive_lock_shared_by_accept_and_latch": True,
            "read_only_until_ready": True,
            "generation_and_watchdog_checked": True,
            "cookie_then_marker_ack_with_readback": True,
            "watchdog_stopped_only_after_ack": True,
            "rcs_accept_before_updater_and_charger_wait": True,
            "actual_health_source_host_fixture_present": True,
            "scope": "source contract plus fake-MMIO regression; no hardware qualification",
        },
        "standard_release_driver": {
            "native_builder_raw_capsule": True,
            "spl_builder_raw_capsule": True,
            "outer_capsule_builder": True,
            "generation_pair_assertion": True,
            "m1_one_shot_eligible": False,
        },
        "disposition": "Do not reuse ordinary or raw-capsule v2 unchanged for M1. A separate outer/SPL/native-handoff implementation is required.",
        "limits": [
            "The pinned build-release.py composes the raw-capsule v2 native/SPL/outer-capsule path; generation equality is not M1 protocol approval.",
            "Raw-capsule v2 may only be considered under the separately approved dedicated test-TF protocol, not as a stateless one-shot design or ordinary release path.",
            "The native-health flock serializes its own Linux accept/latch callers; it does not independently prove exclusive ownership against unrelated firmware or hardware writers.",
            "Watchdog retention across the inner RMR3 handoff and recovery from every outer early-refusal branch remain unqualified.",
            "Source contract audit only; not an instruction-level audit of a newly linked M1 ELF.",
            "Does not prove a given conditional branch executes on the target device.",
            "Does not approve MMIO, DRAM, RTC, watchdog, PMIC, SD writes, or hardware execution.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseos-root", type=Path, required=True,
                        help="clean BaseOS-MultiFrontend checkout at the pinned commit")
    args = parser.parse_args()
    try:
        result = audit(args.baseos_root.resolve())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
