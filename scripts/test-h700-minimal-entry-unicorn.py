#!/usr/bin/env python3
"""Execute the linked H700 minimal BL33 path in Unicorn.

MMIO is forbidden by default. An optional synthetic UART0 model permits only
USR reads and THR writes, allowing the UART-enabled LK entry marker to be
captured without modeling physical peripheral behavior.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
from pathlib import Path

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_LITTLE_ENDIAN, UC_MEM_READ, UC_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP)
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_INVALID

BASE = 0x4A000000
SLOT_BYTES = 0x8000
UART0_BASE = 0x05000000
UART0_BYTES = 0x1000
UART0_THR = 0x000
UART0_USR = 0x07C
UART0_USR_TFNF = 1 << 1
INITIAL_CPSR = 0x1D3  # AArch32 SVC, IRQ/FIQ/async abort masked (matched BL31 tuple)

# Read-only diagnostic windows the minimal entry is allowed to touch. These
# mirror platform/h700/arch/h700_pio_mmu_mapping.c exactly: the board maps the
# SYS_CFG/PIO/CCU/GIC/timer section and 1 GiB of DRAM before this code runs.
# The RTC block at 0x07000000 is deliberately NOT mapped on the device either,
# so a read there must still count as a violation here.
SOC_MMIO_BASE = 0x03000000
# Mirror the board's 1 MiB Device section, not a 64 KiB excerpt: GICD at
# 0x03021000 lives inside that section and must be emulated as mapped.
SOC_MMIO_BYTES = 0x100000
CPUCFG_BASE = 0x09000000
# Same 1 MiB section as the board maps; the probed words start at 0x09010000,
# which is outside a 64 KiB excerpt of this section.
CPUCFG_BYTES = 0x100000
WDT_CTRL_ADDRESS = 0x030090B0
WDT_RESTART_VALUE = 0x000014AF
P0_EXPECTED_FEED_COUNT = 2
DRAM_BASE = 0x40000000
DRAM_PROBE_BYTES = 0x1000

ENTRY_MARKER = b"H700_MINIMAL_LK_ENTRY\n"
DIAG_BEGIN = b"H700_DIAG_BEGIN\n"
DIAG_END = b"H700_DIAG_END\n"
# Register announces are printed before the dereference, so every one of these
# tokens must appear; a missing '=' form means execution stopped mid-sequence.
DIAG_REQUIRED_TOKENS = (
    DIAG_BEGIN,
    b"DIAG_CPSR=",
    b"DIAG_SP=",
    b"DIAG_WDT_CTRL?",
    b"DIAG_WDT_CTRL=",
    b"DIAG_WDT_CFG?",
    b"DIAG_WDT_CFG=",
    b"DIAG_WDT_MODE?",
    b"DIAG_WDT_MODE=",
    b"DIAG_DRAM0=",
    b"DIAG_SELF0=",
    b"DIAG_CPUCFG0?",
    b"DIAG_CPUCFG0=",
    b"DIAG_CPUCFG40=",
    b"DIAG_CPUCFG60=",
    b"DIAG_CPUCFG64=",
    b"DIAG_CPUCFG68=",
    b"DIAG_CPUCFG6C=",
    b"DIAG_GICD_CTLR=",
    b"DIAG_GICD_TYPER=",
    b"DIAG_SYSCFG?",
    b"DIAG_SYSCFG=",
    DIAG_END,
)


def symbols(elf: Path) -> dict[str, int]:
    output = subprocess.check_output(["llvm-nm", "-n", str(elf)], text=True)
    result: dict[str, int] = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 3 and re.fullmatch(r"[0-9a-fA-F]+", fields[0]):
            result[fields[-1]] = int(fields[0], 16)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--uart0-model", action="store_true",
                        help="map synthetic UART0 MMIO; allow only USR reads and THR writes")
    parser.add_argument("--watchdog-p0-model", action="store_true",
                        help="allow only the synthetic keyed WDT_CTRL restart write and verify the finite P0 loop")
    args = parser.parse_args()
    if args.watchdog_p0_model and not args.uart0_model:
        raise RuntimeError("--watchdog-p0-model requires --uart0-model for observable heartbeats")

    image = args.raw.read_bytes()
    syms = symbols(args.elf)
    if not image or len(image) > SLOT_BYTES:
        raise RuntimeError(f"raw image size is outside the reserved loader extent: {len(image)}")
    required = ("_start", "lk_bl33_entry", "kmain", "h700_minimal_boot", "_dputs", "platform_halt", "abort_stack", "abort_stack_top", "_end")
    missing = [name for name in required if name not in syms]
    if missing:
        raise RuntimeError("linked ELF is missing execution symbols: " + ", ".join(missing))
    if syms["_start"] != BASE:
        raise RuntimeError(f"unexpected reset entry: {syms['_start']:#x}")
    stack_begin = syms["abort_stack"]
    stack_top = syms["abort_stack_top"]
    image_end = syms["_end"]
    if stack_top - stack_begin != 0x2000:
        raise RuntimeError(f"early exception/SVC stack must be 8 KiB: [{stack_begin:#x}, {stack_top:#x})")
    if not (BASE <= stack_begin < stack_top <= image_end <= BASE + SLOT_BYTES):
        raise RuntimeError("linked BSS/stack bounds escape the active 32 KiB BL33 slot")
    if stack_top & 7:
        raise RuntimeError("early exception/SVC stack top is not 8-byte aligned")

    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM | UC_MODE_LITTLE_ENDIAN)
    uc.mem_map(BASE, SLOT_BYTES)
    uc.mem_write(BASE, image)
    uc.mem_map(SOC_MMIO_BASE, SOC_MMIO_BYTES)
    uc.mem_map(DRAM_BASE, DRAM_PROBE_BYTES)
    uc.mem_map(CPUCFG_BASE, CPUCFG_BYTES)
    if args.uart0_model:
        uc.mem_map(UART0_BASE, UART0_BYTES)
        uc.mem_write(UART0_BASE + UART0_USR, UART0_USR_TFNF.to_bytes(4, "little"))
    uc.reg_write(UC_ARM_REG_CPSR, INITIAL_CPSR)
    uc.reg_write(UC_ARM_REG_SP, BASE + SLOT_BYTES - 0x100)
    uc.reg_write(UC_ARM_REG_R4, 0)  # no boot-argument dereference is expected on this path
    hits: dict[str, int] = {name: 0 for name in required}
    violations: list[str] = []
    invalid_accesses: list[str] = []
    last_pc = BASE
    stack_samples: list[int] = []
    uart_usr_reads: list[dict[str, int]] = []
    uart_thr_writes: list[int] = []
    watchdog_ctrl_writes: list[dict[str, int]] = []
    stack_boundary_hits: dict[str, int] = {name: 0 for name in ("kmain", "h700_minimal_boot", "_dputs", "platform_halt")}
    soc_mmio_reads: list[int] = []
    dram_reads: list[int] = []
    cpucfg_reads: list[int] = []

    by_address = {syms[name]: name for name in required}

    def on_code(machine: Uc, address: int, size: int, _data: object) -> None:
        nonlocal last_pc
        last_pc = address
        name = by_address.get(address)
        if name:
            hits[name] += 1
            if name in stack_boundary_hits:
                sp = machine.reg_read(UC_ARM_REG_SP)
                stack_samples.append(sp)
                stack_boundary_hits[name] += 1
                if not (stack_begin <= sp <= stack_top):
                    violations.append(f"SP outside linked early stack at {name}: {sp:#x}, bounds=[{stack_begin:#x},{stack_top:#x})")
                    machine.emu_stop()
                if sp & 7:
                    violations.append(f"AAPCS stack alignment violation at {name}: SP={sp:#x}")
                    machine.emu_stop()
                if name == "kmain" and sp != stack_top:
                    violations.append(f"kmain entry SP must equal abort_stack_top: {sp:#x} != {stack_top:#x}")
                    machine.emu_stop()
            if name == "platform_halt":
                machine.emu_stop()

    def on_memory(machine: Uc, access: int, address: int, size: int, value: int, _data: object) -> None:
        if BASE <= address and address + size <= BASE + SLOT_BYTES:
            return
        if SOC_MMIO_BASE <= address and address + size <= SOC_MMIO_BASE + SOC_MMIO_BYTES:
            if access == UC_MEM_READ:
                soc_mmio_reads.append(address)
                return
            if (args.watchdog_p0_model and access == UC_MEM_WRITE
                    and address == WDT_CTRL_ADDRESS and size == 4):
                watchdog_ctrl_writes.append({"address": address, "value": value & 0xFFFFFFFF})
                return
            violations.append(
                f"unapproved SoC MMIO access access={access} address={address:#x} size={size} value={value:#x}"
            )
            machine.emu_stop()
            return
        if DRAM_BASE <= address and address + size <= DRAM_BASE + DRAM_PROBE_BYTES and access == UC_MEM_READ:
            dram_reads.append(address)
            return
        if CPUCFG_BASE <= address and address + size <= CPUCFG_BASE + CPUCFG_BYTES:
            if access == UC_MEM_READ:
                cpucfg_reads.append(address)
                return
            violations.append(
                f"unapproved CPUCFG write access={access} address={address:#x} size={size} value={value:#x}"
            )
            machine.emu_stop()
            return
        if args.uart0_model and access == UC_MEM_READ and address == UART0_BASE + UART0_USR and size == 4:
            uart_usr_reads.append({"address": address, "size": size})
            return
        if args.uart0_model and access == UC_MEM_WRITE and address == UART0_BASE + UART0_THR and size == 4:
            uart_thr_writes.append(value & 0xFF)
            return
        violations.append(
            f"external memory/MMIO access access={access} address={address:#x} size={size} value={value:#x}"
        )
        machine.emu_stop()

    def on_invalid(machine: Uc, access: int, address: int, size: int, value: int, _data: object) -> bool:
        regs = {name: machine.reg_read(reg) for name, reg in (("cpsr", UC_ARM_REG_CPSR), ("sp", UC_ARM_REG_SP), ("r0", UC_ARM_REG_R0), ("r1", UC_ARM_REG_R1), ("r2", UC_ARM_REG_R2), ("r3", UC_ARM_REG_R3), ("r4", UC_ARM_REG_R4), ("pc", UC_ARM_REG_PC))}
        insn = bytes(machine.mem_read(last_pc, 4)).hex() if BASE <= last_pc <= BASE + SLOT_BYTES - 4 else "unmapped"
        invalid_accesses.append(f"unmapped access={access} address={address:#x} size={size} value={value:#x} insn@{last_pc:#x}={insn} regs={regs}")
        return False

    uc.hook_add(UC_HOOK_CODE, on_code)
    uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, on_memory)
    uc.hook_add(UC_HOOK_MEM_INVALID, on_invalid)

    try:
        uc.emu_start(BASE, BASE + SLOT_BYTES, count=250_000)
    except UcError as exc:
        raise RuntimeError(
            f"Unicorn execution fault at PC={last_pc:#x}: {exc}; invalid={invalid_accesses}; hits={hits}"
        ) from exc

    if violations:
        raise RuntimeError("; ".join(violations))
    if invalid_accesses:
        raise RuntimeError("; ".join(invalid_accesses))
    for name in ("lk_bl33_entry", "kmain", "h700_minimal_boot", "platform_halt"):
        if hits[name] != 1:
            raise RuntimeError(f"expected exactly one {name} call, got {hits[name]}; PC={last_pc:#x}; hits={hits}")
    # The diagnostic sequence emits several lines, so _dputs is entered many
    # times; the exact rendering is asserted byte-wise from the UART capture.
    if hits["_dputs"] < 2:
        raise RuntimeError(f"diagnostic path must emit the marker and at least one more line: {hits['_dputs']}")
    if hits["_start"] != 1:
        raise RuntimeError(f"reset entry did not execute exactly once: {hits['_start']}")
    if last_pc != syms["platform_halt"]:
        raise RuntimeError(f"execution did not terminate at platform_halt: PC={last_pc:#x}")
    if not stack_samples:
        raise RuntimeError("no early-stack samples were collected")
    uart_output = bytes(uart_thr_writes)
    if args.uart0_model:
        if not uart_output.startswith(ENTRY_MARKER):
            raise RuntimeError(
                f"UART0 output must begin with the milestone marker; got {uart_output[:48]!r}"
            )
        for token in DIAG_REQUIRED_TOKENS:
            if token not in uart_output:
                raise RuntimeError(f"UART0 output is missing {token!r}; got {uart_output!r}")
        if args.watchdog_p0_model:
            expected_heartbeats = [
                f"H700_WDT_HEARTBEAT=0x{sequence:08x}".encode("ascii")
                for sequence in range(1, P0_EXPECTED_FEED_COUNT + 1)
            ]
            observed_heartbeats = [
                line for line in uart_output.splitlines()
                if line.startswith(b"H700_WDT_HEARTBEAT=")
            ]
            if observed_heartbeats != expected_heartbeats:
                raise RuntimeError(
                    f"P0 heartbeat sequence mismatch: expected={expected_heartbeats!r}, "
                    f"observed={observed_heartbeats!r}"
                )
            if len(watchdog_ctrl_writes) != P0_EXPECTED_FEED_COUNT:
                raise RuntimeError(
                    f"P0 must issue exactly {P0_EXPECTED_FEED_COUNT} watchdog restart writes; "
                    f"observed={len(watchdog_ctrl_writes)}"
                )
            if any(
                item["address"] != WDT_CTRL_ADDRESS or item["value"] != WDT_RESTART_VALUE
                for item in watchdog_ctrl_writes
            ):
                raise RuntimeError(f"P0 watchdog writes were not the exact keyed CTRL restart: {watchdog_ctrl_writes!r}")
            if not uart_output.endswith(expected_heartbeats[-1] + b"\n"):
                raise RuntimeError(f"P0 UART output must end at the final bounded heartbeat; got {uart_output[-64:]!r}")
            print("PASS: finite P0 heartbeat sequence is exactly 1..2")
            print("PASS: P0 synthetic MMIO observes exactly two WDT_CTRL=0x14af writes and no other SoC writes")
        elif not uart_output.endswith(DIAG_END):
            raise RuntimeError(f"UART0 output must end with H700_DIAG_END; got {uart_output[-48:]!r}")
        if len(uart_usr_reads) != len(uart_thr_writes):
            raise RuntimeError(
                f"UART0 poll/write count mismatch: reads={len(uart_usr_reads)} writes={len(uart_thr_writes)}"
            )
    # Every MMIO read must land inside the four windows the board maps, and the
    # exact address set is part of the contract.
    expected_soc = {0x030090B0, 0x030090B4, 0x030090B8, 0x03000024, 0x03021000, 0x03021004}
    if set(soc_mmio_reads) != expected_soc:
        raise RuntimeError(
            "unexpected SoC MMIO read set: "
            + ", ".join(f"{address:#x}" for address in sorted(set(soc_mmio_reads)))
        )
    expected_cpucfg = {0x09010000, 0x09010040, 0x09010060, 0x09010064, 0x09010068, 0x0901006C}
    if set(cpucfg_reads) != expected_cpucfg:
        raise RuntimeError(
            "unexpected CPUCFG read set: "
            + ", ".join(f"{address:#x}" for address in sorted(set(cpucfg_reads)))
        )
    if set(dram_reads) != {DRAM_BASE}:
        raise RuntimeError(
            "unexpected DRAM probe address set: "
            + ", ".join(f"{address:#x}" for address in sorted(set(dram_reads)))
        )
    result = {
        "result": "HOST_UNICORN_MINIMAL_ENTRY_PASS",
        "execution": "reset->_start->lk_bl33_entry->kmain->h700_minimal_boot->_dputs->platform_halt",
        "entry_cpsr": hex(INITIAL_CPSR),
        "image_base": hex(BASE),
        "loader_slot_bytes": SLOT_BYTES,
        "raw_image_bytes": len(image),
        "raw_image_sha256": hashlib.sha256(image).hexdigest(),
        "linked_image_end": hex(image_end),
        "linked_runtime_span_bytes": image_end - BASE,
        "early_stack": {
            "begin": hex(stack_begin),
            "top": hex(stack_top),
            "bytes": stack_top - stack_begin,
            "min_observed_sp": hex(min(stack_samples)),
            "max_observed_sp": hex(max(stack_samples)),
            "sampled_function_entries": stack_boundary_hits,
        },
        "symbol_hits": hits,
        "external_memory_or_mmio_accesses": len(uart_usr_reads) + len(uart_thr_writes) + len(watchdog_ctrl_writes),
        "diagnostics": {
            "soc_mmio_reads": [hex(address) for address in sorted(set(soc_mmio_reads))],
            "soc_mmio_writes": watchdog_ctrl_writes,
            "dram_probe_reads": [hex(address) for address in sorted(set(dram_reads))],
            "mapped_windows": {
                "soc": [hex(SOC_MMIO_BASE), hex(SOC_MMIO_BASE + SOC_MMIO_BYTES)],
                "dram": [hex(DRAM_BASE), hex(DRAM_BASE + DRAM_PROBE_BYTES)],
        "cpucfg": [hex(CPUCFG_BASE), hex(CPUCFG_BASE + CPUCFG_BYTES)],
            },
            "rtc_block_reachable": False,
        },
        "uart0_model": ({
            "mode": "synthetic-mmio",
            "base": hex(UART0_BASE),
            "seeded_usr": hex(UART0_USR_TFNF),
            "usr_reads": len(uart_usr_reads),
            "thr_writes": len(uart_thr_writes),
            "captured_output": uart_output.decode("ascii", errors="replace"),
            "only_allowed_accesses": args.uart0_model,
        } if args.uart0_model else None),
        "watchdog_p0_model": ({
            "mode": "synthetic-mmio",
            "expected_feed_count": P0_EXPECTED_FEED_COUNT,
            "restart_value": hex(WDT_RESTART_VALUE),
            "ctrl_writes": watchdog_ctrl_writes,
            "finite_heartbeat_sequence": True,
            "no_other_soc_mmio_writes": True,
            "executed_on_hardware": False,
        } if args.watchdog_p0_model else None),
        "hardware_qualified": False,
        "installable": False,
        "bootable": False,
        "device_io_performed": False,
        "limitations": [
            "Unicorn execution is not physical silicon qualification",
            "No BL31-to-BL33 register handoff is executed; CPSR is seeded from the matched handoff audit",
            ("UART0 uses synthetic mapped MMIO with USR.TFNF forced ready; no physical clock, SPC/fuse, pad, FIFO or electrical behavior is modeled" if args.uart0_model else "The default H700 debug backend is silent; this proves control flow, not externally observable output"),
            "No DMA, cache coherency, SPC/fuse or pad/clock silicon behavior is modeled",
            "The RTC block at 0x07000000 (GP14/GP15, retention word) is outside every section the board maps, so BL33 cannot read the capsule attempt interlock; a physical read there would data-abort and it is not attempted",
            "Diagnostic MMIO reads are emulated from zeroed pages; the test asserts which addresses are touched, never what silicon returns",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    import json
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
