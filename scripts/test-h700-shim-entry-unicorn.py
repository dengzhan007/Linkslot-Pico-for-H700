#!/usr/bin/env python3
"""Execute the standalone P4 shim image in Unicorn with a synthetic UART0.

Two modes:

  entry  - the plain image has no payload source yet: it must print
           H700_SHIM_ENTRY then H700_SHIM_NO_SOURCE and never jump.
  demo   - the --demo image links the synthetic source, so it must print the
           entry marker, verify the container and transfer control to the
           payload window at 0x50000000.

The UART is a register model (USR reports TFNF, THR captures bytes); nothing
here touches a device. Exit codes: 0 pass, 1 assertion failure, 2 input/tooling.
"""
import argparse
import json
import sys

LOAD_BASE = 0x4A000000
SLOT_BYTES = 0x8000
WINDOW_BASE = 0x50000000
UART_BASE = 0x05000000
UART_THR = 0x05000000
UART_USR = 0x0500007C
UART_USR_TFNF = 0x2

EXPECTED = {
    "entry": b"H700_SHIM_ENTRY\nH700_SHIM_NO_SOURCE\n",
    "demo": b"H700_SHIM_ENTRY\n",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", required=True)
    parser.add_argument("--mode", choices=sorted(EXPECTED), default="entry")
    parser.add_argument("--output")
    args = parser.parse_args()
    expected = EXPECTED[args.mode]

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
    emulator.mem_map(WINDOW_BASE, 0x1000)
    emulator.mem_map(UART_BASE, 0x1000)
    emulator.mem_write(UART_USR, UART_USR_TFNF.to_bytes(4, "little"))

    captured = bytearray()
    unexpected_writes = []
    ram_writes = []
    state = {"jumped": False, "park": 0}

    def on_write(uc, access, address, size, value, user):
        if address == UART_THR:
            captured.append(value & 0xFF)
        elif UART_BASE <= address < UART_BASE + 0x1000:
            unexpected_writes.append(address)
        elif len(ram_writes) < 8:
            ram_writes.append([hex(address), value])
        return True

    def on_code(uc, address, size, user):
        if address == WINDOW_BASE:
            state["jumped"] = True
            uc.emu_stop()
        elif len(captured) > len(expected) + 16:
            uc.emu_stop()

    emulator.hook_add(UC_HOOK_MEM_WRITE, on_write)
    emulator.hook_add(
        UC_HOOK_CODE, on_code, begin=min(LOAD_BASE, WINDOW_BASE),
        end=max(LOAD_BASE + SLOT_BYTES, WINDOW_BASE + 0x1000)
    )

    emulator_error = None
    try:
        emulator.emu_start(LOAD_BASE, 0, 0, 400000)
    except Exception as exc:  # unicorn raises UcError on unmapped/invalid access
        emulator_error = str(exc)

    failures = []
    if emulator_error:
        failures.append(f"emulator error: {emulator_error}")
    if bytes(captured) != expected:
        failures.append(f"marker mismatch: {bytes(captured)!r}")
    if args.mode == "demo" and not state["jumped"]:
        failures.append("payload entry 0x50000000 was never reached")
    if args.mode == "entry" and state["jumped"]:
        failures.append("plain image jumped without a source")
    if unexpected_writes:
        failures.append(f"unexpected UART register writes: {unexpected_writes[:4]}")

    summary = {
        "mode": args.mode,
        "image_bytes": len(image),
        "entry": "0x4a000000",
        "captured": bytes(captured).decode("ascii", "replace"),
        "jumped_to_payload": state["jumped"],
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
    print(f"PASS: shim {args.mode} mode emitted {expected!r}"
          + (" and jumped to 0x50000000" if state["jumped"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())