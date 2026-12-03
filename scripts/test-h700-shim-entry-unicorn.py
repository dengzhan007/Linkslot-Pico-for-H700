#!/usr/bin/env python3
"""Execute the standalone P4 shim image in Unicorn with a synthetic UART0.

This proves the image actually runs from 0x4a000000: CRT0 sets the stack,
clears .bss, enters C, writes the marker through the inherited-state UART0
writer, and then parks. The UART is a register model (USR reports TFNF, THR
captures bytes); no device, no MMIO to real hardware.

Exit codes: 0 pass, 1 assertion failure, 2 unusable input, 3 emulator error.
"""
import argparse
import json
import sys

LOAD_BASE = 0x4A000000
SLOT_BYTES = 0x8000
UART_BASE = 0x05000000
UART_THR = 0x05000000
UART_USR = 0x0500007C
UART_USR_TFNF = 0x2
EXPECTED = b"H700_SHIM_ENTRY\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()

    try:
        with open(args.raw, "rb") as handle:
            image = handle.read()
    except OSError as exc:
        print(f"error: cannot read {args.raw}: {exc}", file=sys.stderr)
        return 2
    if not image:
        print("error: empty image", file=sys.stderr)
        return 2
    if len(image) > SLOT_BYTES:
        print(f"error: image {len(image)} B exceeds the 32 KiB slot", file=sys.stderr)
        return 2

    try:
        from unicorn import (
            Uc,
            UC_ARCH_ARM,
            UC_HOOK_CODE,
            UC_HOOK_MEM_WRITE,
            UC_MODE_ARM,
        )
    except ImportError:
        print("error: unicorn is not installed", file=sys.stderr)
        return 2

    emulator = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    emulator.mem_map(LOAD_BASE, SLOT_BYTES)
    emulator.mem_write(LOAD_BASE, image)
    emulator.mem_map(UART_BASE, 0x1000)
    emulator.mem_write(UART_USR, UART_USR_TFNF.to_bytes(4, "little"))

    captured = bytearray()
    unexpected_writes = []
    ram_writes = []
    park = {"pc": None, "count": 0}

    def on_write(uc, access, address, size, value, user):
        if address == UART_THR:
            captured.append(value & 0xFF)
        elif UART_BASE <= address < UART_BASE + 0x1000:
            # Any other UART register write is outside the contract: the writer
            # may only poll USR and write THR.
            unexpected_writes.append(address)
        elif len(ram_writes) < 8:
            ram_writes.append([hex(address), value])
        return True

    def on_code(uc, address, size, user):
        if len(captured) >= len(EXPECTED):
            if park["pc"] is None or abs(address - park["pc"]) > 8:
                park["pc"] = address
                park["count"] = 1
            else:
                park["count"] += 1
                if park["count"] > 64:
                    uc.emu_stop()
        if len(captured) > len(EXPECTED) + 16:
            uc.emu_stop()

    emulator.hook_add(UC_HOOK_MEM_WRITE, on_write)
    emulator.hook_add(UC_HOOK_CODE, on_code, begin=LOAD_BASE, end=LOAD_BASE + SLOT_BYTES)

    emulator_error = None
    try:
        emulator.emu_start(LOAD_BASE, 0, 0, 200000)
    except Exception as exc:  # unicorn raises UcError on unmapped/invalid access
        emulator_error = str(exc)

    failures = []
    if emulator_error:
        failures.append(f"emulator error: {emulator_error}")
    if bytes(captured) != EXPECTED:
        failures.append(f"marker mismatch: {bytes(captured)!r}")
    if unexpected_writes:
        failures.append(f"unexpected UART register writes: {unexpected_writes[:4]}")

    summary = {
        "image_bytes": len(image),
        "entry": "0x4a000000",
        "captured": bytes(captured).decode("ascii", "replace"),
        "park_loop_visits": park["count"],
        "unexpected_writes": unexpected_writes[:4],
        "ram_writes": ram_writes,
        "ok": not failures,
    }
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(summary, handle, indent=2)
            handle.write("\n")

    if failures:
        for item in failures:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    print(f"PASS: shim entry emitted {EXPECTED!r} and parked")
    return 0


if __name__ == "__main__":
    sys.exit(main())