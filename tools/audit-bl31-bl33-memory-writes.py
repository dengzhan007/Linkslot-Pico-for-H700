#!/usr/bin/env python3
"""Audit BL31 writes to the active RG34XX A32 BL33 loader slot before ERET."""
import argparse
import json
from pathlib import Path

EXPECTED_PACKAGE_SHA256 = "e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604"
EXPECTED_BOOT0_SHA256 = "bf886995745a0eb9b5030296f9f6163035e164e247c81985d2516f695464049b"
BL33_BASE = 0x4A000000
BL33_BYTES = 0x8000


def audit(state: dict, expected_loader_sha256: str) -> dict:
    if state.get("package_sha256") != EXPECTED_PACKAGE_SHA256:
        raise ValueError("monitor verifier package pin mismatch")
    if state.get("boot0_sha256") != EXPECTED_BOOT0_SHA256:
        raise ValueError("monitor verifier Boot0 pin mismatch")
    if state.get("errors"):
        raise ValueError("monitor verifier reported execution errors")
    eret = state.get("eret", [])
    if len(eret) != 1 or eret[0].get("entry") != hex(BL33_BASE) or eret[0].get("spsr") != "0x1d3":
        raise ValueError("matched BL31 ERET target/SPSR mismatch")
    if state.get("bl33_candidate_sha256") != expected_loader_sha256:
        raise ValueError("candidate loader SHA-256 mismatch")
    if state.get("bl33_candidate_bytes") != BL33_BYTES:
        raise ValueError("candidate loader is not the active 32 KiB extent")
    writes = state.get("bl33_region_writes")
    if not isinstance(writes, list):
        raise ValueError("BL33 write trace missing; refusing to infer zero writes")
    if writes:
        raise ValueError("BL31 wrote into the active BL33 slot before ERET: " + json.dumps(writes, sort_keys=True))
    return {
        "format": "linkslot-rg34xx-bl31-bl33-write-audit-v1",
        "result": "HOST_BL31_NO_BL33_WRITES_BEFORE_ERET",
        "package_sha256": state["package_sha256"],
        "boot0_sha256": state["boot0_sha256"],
        "eret": eret[0],
        "bl33_base": hex(BL33_BASE),
        "bl33_bytes": BL33_BYTES,
        "bl33_candidate_sha256": expected_loader_sha256,
        "bl33_region_writes_before_eret": 0,
        "scope": "matched vendor BL31 Unicorn execution only; no physical memory ownership or silicon qualification",
        "hardware_qualified": False,
        "installable": False,
        "bootable": False,
        "device_io_performed": False,
        "payload_execution_performed": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--loader-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.loader_manifest.read_text())
    report = audit(json.loads(args.input.read_text()), manifest["loader_sha256"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
