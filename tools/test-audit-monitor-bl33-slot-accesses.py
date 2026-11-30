#!/usr/bin/env python3
"""Regression tests for the matched BL31 → BL33 slot access auditor."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).with_name("audit-monitor-bl33-slot-accesses.py")
spec = importlib.util.spec_from_file_location("bl31_bl33_slot_audit", MODULE)
audit_module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(audit_module)


def fixture():
    item_sha256 = audit_module.TOC1_UBOOT_SHA256
    loader = {"items": [{"name": "u-boot", "sha256": item_sha256, "size": 1048576}]}}
    state = {
        "package_sha256": audit_module.PACKAGE_SHA256,
        "boot0_sha256": audit_module.BOOT0_SHA256,
        "errors": [],
        "eret": [{"entry": "0x4a000000", "spsr": "0x1d3"}],
        "bl33_package_item_sha256": item_sha256,
        "bl33_package_item_bytes": 1048576,
        "bl33_active_slot_sha256": audit_module.BL33_PREFIX_SHA256,
        "bl33_active_slot_bytes": 32768,
        "dram_data_access_trace": [
            {"kind": "read", "first": "0x4a000100", "last": "0x4a000103", "count": 1},
            {"kind": "write", "first": "0x48001000", "last": "0x48001003", "count": 1},
            {"kind": "read", "first": "0x4a007ffc", "last": "0x4a008003", "count": 1},
        ],
    }
    return state, loader


def main():
    state, loader = fixture()
    report = audit_module.audit(state, loader)
    assert report["result"] == "HOST_BL31_NO_WRITES_TO_BL33_SLOT_BEFORE_ERET"
    assert report["bl31_data_reads_overlapping_bl33_slot"] == 2
    assert report["bl31_data_writes_overlapping_bl33_slot"] == 0

    dirty, dirty_loader = fixture()
    dirty["dram_data_access_trace"].append({
        "kind": "write", "first": "0x4a001000", "last": "0x4a001003", "count": 1
    })
    try:
        audit_module.audit(dirty, dirty_loader)
    except ValueError as exc:
        assert "BL31 wrote to the active BL33 slot" in str(exc)
    else:
        raise AssertionError("BL31 writes into BL33 must fail closed")

    missing, missing_loader = fixture()
    del missing["dram_data_access_trace"]
    try:
        audit_module.audit(missing, missing_loader)
    except ValueError as exc:
        assert "trace missing" in str(exc)
    else:
        raise AssertionError("missing trace must not be treated as zero writes")

    wrong, wrong_loader = fixture()
    wrong["eret"][0]["spsr"] = "0x3c5"
    try:
        audit_module.audit(wrong, wrong_loader)
    except ValueError as exc:
        assert "ERET target/SPSR mismatch" in str(exc)
    else:
        raise AssertionError("wrong ERET state must fail closed")

    print("BL31 BL33 slot access audit: all tests passed")


if __name__ == "__main__":
    main()
