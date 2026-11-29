#!/usr/bin/env python3
"""Assert the matched RG34XX BL31 ERET path's explicit AArch32 EL1 setup."""
import json
import sys
from pathlib import Path

EXPECTED_PACKAGE_SHA256 = "e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604"
EXPECTED_BOOT0_SHA256 = "bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f"
EXPECTED_ENTRY = "0x4a000000"
EXPECTED_SPSR = "0x1d3"
EXPECTED_WRITES = {
    "scr_el3": 0x31,
    "hcr_el2": 0,
    "cnthctl_el2": 3,
    "cntvoff_el2": 0,
    "spsr_el3": 0x1D3,
    "elr_el3": 0x4A000000,
    "sctlr_el1": 0x30C00820,
    "actlr_el1": 0,
    "cpacr_el1": 0,
    "ttbr0_el1": 0,
    "ttbr1_el1": 0,
    "tcr_el1": 0,
    "mair_el1": 0,
    "amair_el1": 0,
    "vbar_el1": 0,
}


def main(source: Path, destination: Path) -> None:
    state = json.loads(source.read_text())
    assert state["package_sha256"] == EXPECTED_PACKAGE_SHA256, state["package_sha256"]
    assert state["boot0_sha256"] == EXPECTED_BOOT0_SHA256, state["boot0_sha256"]
    assert not state["errors"], state["errors"]
    assert len(state["eret"]) == 1, state["eret"]
    eret = state["eret"][0]
    assert eret["entry"] == EXPECTED_ENTRY, eret
    assert eret["spsr"] == EXPECTED_SPSR, eret

    writes = {}
    for operation, register, value in state["system_register_accesses"]:
        if operation == "msr":
            writes[register] = value

    missing = sorted(set(EXPECTED_WRITES) - set(writes))
    assert not missing, f"EL1 registers lack explicit writes: {missing}"
    mismatches = {
        register: {"expected": hex(expected), "observed": hex(writes[register])}
        for register, expected in EXPECTED_WRITES.items()
        if writes[register] != expected
    }
    assert not mismatches, mismatches

    uart_registers = state["mmio_writes_except_gic_uart"]
    expected_uart_writes = {
        "0x5000004": "0x0",  # DLH while LCR.DLAB=1; IER is not written
        "0x5000008": "0x7",  # FCR
        "0x500000c": "0x3",  # LCR: 8 data bits, no parity, one stop bit
        "0x5000010": "0x3",  # MCR
    }
    uart_mismatches = {
        address: {"expected": value, "observed": uart_registers.get(address)}
        for address, value in expected_uart_writes.items()
        if uart_registers.get(address) != value
    }
    assert not uart_mismatches, uart_mismatches
    uart_trace = state["uart_write_trace"]
    mmio_writes = state["mmio_writes_except_gic_uart"]
    assert not state.get("uart0_seed"), "baseline audit expects unseeded CCU model"
    assert "0x300190c" in mmio_writes, "baseline monitor execution did not expose CCU UART gate/reset fallback write"
    divisor_writes = [item for item in uart_trace if item["register"] in ("DLL", "DLH")]
    ambiguous_divisor_writes = [
        item for item in uart_trace
        if item["register"] in ("DLL-or-THR-ambiguous", "DLH-or-IER-ambiguous")
    ]
    observed_divisor = [(item["register"], item["value"]) for item in divisor_writes]
    assert observed_divisor == [("DLH", "0x0"), ("DLL", "0xd")], observed_divisor
    assert not ambiguous_divisor_writes, ambiguous_divisor_writes
    lcr_values = [item["value"] for item in uart_trace if item["register"] == "LCR"]
    assert lcr_values[:3] == ["0x80", "0x0", "0x3"], lcr_values
    console = state.get("console", "")
    console_markers = (
        "Preparing for EL3 exit to normal world",
        "Next image address = 0x4a000000",
        "Next image spsr = 0x1d3",
    )
    missing_console = [marker for marker in console_markers if marker not in console]
    assert not missing_console, f"UART0 monitor console markers missing: {missing_console}"

    sctlr = writes["sctlr_el1"]
    controlled_bits = {"M": 1 << 0, "C": 1 << 2, "I": 1 << 12}
    assert all((sctlr & bit) == 0 for bit in controlled_bits.values())

    report = {
        "result": "PASS",
        "evidence_class": "matched vendor monitor binary executed in Unicorn",
        "package_sha256": state["package_sha256"],
        "boot0_sha256": state["boot0_sha256"],
        "eret": eret,
        "explicit_system_register_writes": {name: hex(writes[name]) for name in EXPECTED_WRITES},
        "sctlr_el1_mmu_dcache_icache": {
            name: "disabled" for name in controlled_bits
        },
        "explicit_write_check": "all required registers were written before ERET",
        "generic_timer_access": {
            "hcr_el2": "0x0",
            "cnthctl_el2": "0x3",
            "cntvoff_el2": "0x0",
            "interpretation": "matched monitor explicitly clears HCR_EL2, enables PL1 physical counter/timer access, and sets virtual counter offset to zero; AArch32 CNTVCT remains a virtual-counter read, not a periodic interrupt provider",
        },
        "uart0_monitor_path": {
            "base": "0x05000000",
            "emulation_path": "unseeded CCU MMIO; monitor fallback UART configuration",
            "fallback_ccu_uart_gate_reset_write": mmio_writes["0x300190c"],
            "fallback_apb2_clock_write_observed": "0x3001524" in mmio_writes,
            "console_markers": list(console_markers),
            "dlh": uart_registers["0x5000004"],
            "ier_write_observed": any(item["register"] == "IER" for item in uart_trace),
            "fcr": uart_registers["0x5000008"],
            "lcr": uart_registers["0x500000c"],
            "mcr": uart_registers["0x5000010"],
            "lcr_interpretation": "8N1",
            "baud_divisor": {
                "DLH": "0x0",
                "DLL": "0x0d",
                "divisor": 13,
                "uart_clock_at_BL33_entry": "not established by this trace",
                "nominal_baud_if_24MHz_clock": "115384.6 baud (close to 115200; clock assumption is post-boot Linux evidence only)",
            },
            "ordered_uart_write_count": len(uart_trace),
            "clock_and_pinmux_state_proven": False,
        },
        "limitations": [
            "Unicorn execution is not a physical H700 silicon observation",
            "cache-maintenance effects and cache topology are emulator-modeled",
            "UART0 console and register writes are emulator-observed; this does not prove physical pad/clock state at BL33 entry",
            "this is the unseeded emulator fallback branch, not the expected SPL-inherited UART0 reuse branch",
            "the fallback divisor does not prove the actual SPL-programmed divisor or physical UART input clock at BL33 entry",
            "this result does not qualify DRAM ownership, an LK image, or hardware application",
        ],
    }
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: audit-monitor-entry-state.py INPUT.json OUTPUT.json")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
