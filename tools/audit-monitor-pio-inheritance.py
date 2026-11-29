#!/usr/bin/env python3
"""Audit matched BL31 CCU/APB1/PIO accesses before the first ERET."""
import json
import sys
from pathlib import Path

EXPECTED_PACKAGE_SHA256 = "e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604"
EXPECTED_BOOT0_SHA256 = "bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f"
EXPECTED_ENTRY = "0x4a000000"
EXPECTED_SPSR = "0x1d3"
APB1_CFG = 0x03001520
PI12_MUX1 = 0x0300B124
PI12_DATA = 0x0300B130
PIO_WINDOW_START = 0x0300B000
PIO_WINDOW_END = 0x0300C000


def main(source: Path, destination: Path) -> None:
    state = json.loads(source.read_text())
    assert state["package_sha256"] == EXPECTED_PACKAGE_SHA256, state["package_sha256"]
    assert state["boot0_sha256"] == EXPECTED_BOOT0_SHA256, state["boot0_sha256"]
    assert not state["errors"], state["errors"]
    assert len(state["eret"]) == 1, state["eret"]
    eret = state["eret"][0]
    assert eret["entry"] == EXPECTED_ENTRY, eret
    assert eret["spsr"] == EXPECTED_SPSR, eret

    trace = state.get("ccu_pio_access_trace")
    assert isinstance(trace, list), "CCU/PIO access trace missing; instrumentation must be updated"
    assert all(0x03000000 <= int(item["address"], 16) < 0x03020000 for item in trace)

    apb1 = [item for item in trace if int(item["address"], 16) == APB1_CFG]
    apb1_writes = [item for item in apb1 if item["operation"] == "write"]
    pi12 = [
        item for item in trace
        if int(item["address"], 16) in (PI12_MUX1, PI12_DATA)
    ]
    pio_window = [
        item for item in trace
        if PIO_WINDOW_START <= int(item["address"], 16) < PIO_WINDOW_END
    ]
    pi12_writes = [item for item in pi12 if item["operation"] == "write"]

    # The matched monitor may configure other CCU blocks (e.g. UART0/GIC).
    # It must not rewrite APB1 or touch the PI12 mux/data registers as part
    # of this BL31 -> BL33 path. No synthetic PIO reads are injected.
    assert not apb1_writes, f"BL31 wrote APB1_CFG: {apb1_writes}"
    assert not pi12, f"BL31 accessed PI12 MUX1/DATA: {pi12}"
    assert not pi12_writes

    report = {
        "result": "PASS",
        "evidence_class": "matched Boot0/TOC1/BL31 binary executed in Unicorn to first ERET",
        "package_sha256": state["package_sha256"],
        "boot0_sha256": state["boot0_sha256"],
        "eret": eret,
        "ccu_pio_trace_events": len(trace),
        "apb1_cfg": {
            "address": hex(APB1_CFG),
            "read_events": sum(item["operation"] == "read" for item in apb1),
            "write_events": len(apb1_writes),
            "events": apb1,
            "interpretation": "no BL31 write observed; this does not establish the live APB1 register value at ERET",
        },
        "pio_window": {
            "start": hex(PIO_WINDOW_START),
            "end_exclusive": hex(PIO_WINDOW_END),
            "access_event_count": len(pio_window),
            "pi12_mux1_address": hex(PI12_MUX1),
            "pi12_data_address": hex(PI12_DATA),
            "pi12_accesses": pi12,
            "interpretation": "no PI12 MUX1/DATA read or write observed in the matched BL31 trace",
        },
        "ccu_write_addresses": sorted({
            item["address"] for item in trace if item["operation"] == "write"
        }),
        "limits": [
            "Unicorn trace covers the matched BL31 execution only through its first ERET",
            "No physical H700 register readback or SPC/fuse access test was performed",
            "No inference is made about the actual APB1 value at ERET; the trace only reports BL31 accesses",
            "The trace does not prove PI12 pad routing, board test-point mapping, or electrical behavior",
            "The trace does not qualify BL33 memory ownership or authorize payload execution",
        ],
    }
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: audit-monitor-pio-inheritance.py INPUT.json OUTPUT.json")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
