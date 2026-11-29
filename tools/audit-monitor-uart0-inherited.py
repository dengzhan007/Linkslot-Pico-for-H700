#!/usr/bin/env python3
"""Assert the matched monitor takes the SPL-inherited UART0 reuse path in a seeded model."""
import json, sys
from pathlib import Path

PACKAGE = "e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604"
BOOT0 = "bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f"
MARKERS = ("Preparing for EL3 exit to normal world", "Next image address = 0x4a000000", "Next image spsr = 0x1d3")

def main(source: Path, destination: Path) -> None:
    state = json.loads(source.read_text())
    assert state["package_sha256"] == PACKAGE
    assert state["boot0_sha256"] == BOOT0
    assert not state["errors"], state["errors"]
    assert len(state["eret"]) == 1
    assert state["eret"][0]["entry"] == "0x4a000000"
    assert state["eret"][0]["spsr"] == "0x1d3"
    seed = state["uart0_seed"]
    assert seed["ccu_gate_reset"] == "0x00010001", seed
    assert seed["dll"] == 13 and seed["dlh"] == 0 and seed["lcr"] == "0x03", seed
    assert seed["input_clock_hz"] == 24000000 and seed["baud"] == 115200, seed

    writes = state["mmio_writes_except_gic_uart"]
    assert "0x300190c" not in writes, "monitor unexpectedly rewrote inherited UART gate/reset"
    assert "0x3001524" not in writes, "monitor unexpectedly rewrote inherited APB2 clock"
    trace = state["uart_write_trace"]
    divisor = [x for x in trace if x["register"] in ("DLL", "DLH")]
    assert not divisor, divisor
    assert not [x for x in trace if x["register"] in ("DLL-or-THR-ambiguous", "DLH-or-IER-ambiguous")]
    assert all(x["register"] != "LCR" or x["value"] != "0x80" for x in trace), trace
    for item in trace:
        if item["register"] == "THR":
            assert item["lcr_before"] == "0x3", item
    assert any(x["register"] == "THR" for x in trace), "monitor did not emit UART0 console data"
    console = state.get("console", "")
    missing = [x for x in MARKERS if x not in console]
    assert not missing, missing

    report = {
        "result": "PASS",
        "evidence_class": "matched monitor binary in Unicorn with synthetic SPL-inherited UART0 MMIO seed",
        "firmware": {"package_sha256": PACKAGE, "boot0_sha256": BOOT0, "eret": state["eret"][0]},
        "synthetic_uart0_seed": seed,
        "reuse_path_assertions": {
            "ccu_gate_reset_rewritten_by_monitor": False,
            "apb2_clock_rewritten_by_monitor": False,
            "dll_dlh_rewritten_by_monitor": False,
            "dlab_enabled_by_monitor": False,
            "console_output_observed": True,
        },
        "uart_write_trace": trace,
        "console_markers": list(MARKERS),
        "limitations": [
            "The CCU/UART seed is synthetic and derived from pinned U-Boot source/config, not a physical register readback",
            "This validates the monitor reuse branch under the modeled SPL state; it does not prove the target device actually has that state",
            "Physical PH0/PH1 pad routing, SPC/fuse access and UART clock at BL33 entry remain unqualified",
        ],
    }
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 3: raise SystemExit("usage: audit-monitor-uart0-inherited.py INPUT.json OUTPUT.json")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
