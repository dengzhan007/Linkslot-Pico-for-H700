#!/usr/bin/env python3
"""Execute a standalone H700 image in Unicorn with synthetic peripherals.

Modes:
  entry   plain P4 shim image: prints the entry marker and reports that no
          payload source exists yet.
  demo    P4 demo image: verifies the synthetic container and jumps to
          0x50000000.
  b-demo  B-stage image: programs a timer deadline against a memory-mapped
          counter, reaches it, then serves one GICv2 round (ack -> handler ->
          EOI) and reports each step.

Exit codes: 0 pass, 1 assertion failure, 2 input/tooling.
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
DEMO_COUNTER = 0x05001000
GICD_BASE = 0x03021000
GICC_BASE = 0x03022000
GICC_IAR = GICC_BASE + 0x00C
GICC_EOIR = GICC_BASE + 0x010

# Every variant starts in h700_shim_start.S, which emits the four earliest
# markers (E, M, V, B) before anything else runs; the silicon capture shows the
# same prefix, so the expectation has to start with it too.
ENTRY_MARKERS = b"EMVB"

MODES = {
    "entry": {
        "expected": ENTRY_MARKERS + b"H700_SHIM_ENTRY\nH700_SHIM_NO_SOURCE\n",
        "expect_jump": False,
    },
    "demo": {
        "expected": ENTRY_MARKERS + b"H700_SHIM_ENTRY\n",
        "expect_jump": True,
    },
    "b-demo": {
        "expected": ENTRY_MARKERS + b"H700_B_ENTRY\nH700_B_MMU cached\nH700_B_DUE\nH700_B_TICK\n"
                    b"H700_B_SERVED\n"
                    b"H700_B_SPURIOUS\nH700_B_DONE\n",
        "expect_jump": False,
    },
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", required=True)
    parser.add_argument("--mode", choices=sorted(MODES), default="entry")
    parser.add_argument("--output")
    args = parser.parse_args()
    spec = MODES[args.mode]
    expected = spec["expected"]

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
        from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_ARM
    except ImportError:
        print("error: unicorn is not installed", file=sys.stderr)
        return 2

    emulator = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    emulator.mem_map(LOAD_BASE, SLOT_BYTES)
    emulator.mem_write(LOAD_BASE, image)
    emulator.mem_map(WINDOW_BASE, 0x1000)
    emulator.mem_map(UART_BASE, 0x1000)
    emulator.mem_write(UART_USR, UART_USR_TFNF.to_bytes(4, "little"))

    if args.mode == "b-demo":
        emulator.mem_map(DEMO_COUNTER, 0x1000)
        emulator.mem_map(GICD_BASE, 0x1000)
        emulator.mem_map(GICC_BASE, 0x1000)
        # TYPER says 1024 lines; one timer PPI is pending.
        emulator.mem_write(GICD_BASE + 0x004, (0x0000FC65).to_bytes(4, "little"))
        emulator.mem_write(GICC_IAR, (30).to_bytes(4, "little"))
        emulator.mem_write(DEMO_COUNTER + 8, (0x5).to_bytes(4, "little"))  # M|C: cached

    captured = bytearray()
    unexpected_writes = []
    ram_writes = []
    state = {"jumped": False, "pc": 0, "last_write": None}

    def on_write(uc, access, address, size, value, user):
        if address == UART_THR:
            captured.append(value & 0xFF)
        elif UART_BASE <= address < UART_BASE + 0x1000:
            unexpected_writes.append(address)
        elif len(ram_writes) < 8:
            ram_writes.append([hex(address), value])
        state["last_write"] = hex(address)
        return True

    def on_code(uc, address, size, user):
        state["pc"] = address
        if address == WINDOW_BASE:
            state["jumped"] = True
            uc.emu_stop()
            return
        if len(captured) > len(expected) + 16:
            uc.emu_stop()
            return
        if args.mode == "b-demo" and len(captured) >= len(expected):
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
        emulator_error = "%s at pc=0x%08x last_write=%s" % (
            exc, state["pc"], state["last_write"])

    failures = []
    if emulator_error:
        failures.append(f"emulator error: {emulator_error}")
    if bytes(captured) != expected:
        failures.append(f"output mismatch: {bytes(captured)!r}")
    if spec["expect_jump"] and not state["jumped"]:
        failures.append("payload entry 0x50000000 was never reached")
    if not spec["expect_jump"] and state["jumped"]:
        failures.append("image jumped without a payload source")
    if unexpected_writes:
        failures.append(f"unexpected UART register writes: {unexpected_writes[:4]}")

    eoir = None
    if args.mode == "b-demo":
        raw_eoir = bytes(emulator.mem_read(GICC_EOIR, 4))
        eoir = int.from_bytes(raw_eoir, "little")
        if eoir != 30:
            failures.append(f"EOIR is {eoir}, expected 30")

    summary = {
        "mode": args.mode,
        "image_bytes": len(image),
        "entry": "0x4a000000",
        "captured": bytes(captured).decode("ascii", "replace"),
        "jumped_to_payload": state["jumped"],
        "eoir": eoir,
        "unexpected_writes": unexpected_writes[:4],
        "ram_writes": ram_writes,
        "last_pc": "0x%08x" % state["pc"],
        "last_write": state["last_write"],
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
    print(f"PASS: shim {args.mode} mode produced the expected output")
    return 0


if __name__ == "__main__":
    sys.exit(main())