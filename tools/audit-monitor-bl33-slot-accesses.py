#!/usr/bin/env python3
"""Audit matched BL31 data writes into the active RG34XX 32 KiB BL33 slot."""
import argparse
import json
from pathlib import Path

PACKAGE_SHA256 = "e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604"
BOOT0_SHA256 = "bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f"
TOC1_UBOOT_SHA256 = "4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127"
BL33_PREFIX_SHA256 = "51af85b2961efedda4d50a776bbe4b9fd797937d4685495d842b58d872e8e36e"
BL33_START, BL33_END = 0x4A000000, 0x4A008000


def audit(state: dict, loader_manifest: dict) -> dict:
    if state.get("package_sha256") != PACKAGE_SHA256:
        raise ValueError("matched TOC1 package pin mismatch")
    if state.get("boot0_sha256") != BOOT0_SHA256:
        raise ValueError("matched Boot0 pin mismatch")
    if state.get("errors"):
        raise ValueError("matched BL31 verifier reported execution errors")
    eret = state.get("eret", [])
    if len(eret) != 1 or eret[0].get("entry") != hex(BL33_START) or eret[0].get("spsr") != "0x1d3":
        raise ValueError("matched BL31 ERET target/SPSR mismatch")
    uboot_items = [item for item in loader_manifest.get("items", []) if item.get("name") == "u-boot"]
    if len(uboot_items) != 1:
        raise ValueError("TOC1 manifest must contain exactly one u-boot item")
    uboot_item = uboot_items[0]
    if uboot_item.get("sha256") != TOC1_UBOOT_SHA256:
        raise ValueError("TOC1 u-boot item manifest pin mismatch")
    if state.get("bl33_package_item_sha256") != uboot_item.get("sha256") or state.get("bl33_package_item_bytes") != uboot_item.get("size"):
        raise ValueError("executed BL33 package item does not match the exact TOC1 extraction manifest")
    if uboot_item.get("size", 0) < BL33_END - BL33_START:
        raise ValueError("TOC1 u-boot item is shorter than the active 32 KiB BL33 slot")
    if state.get("bl33_active_slot_sha256") != BL33_PREFIX_SHA256 or state.get("bl33_active_slot_bytes") != BL33_END - BL33_START:
        raise ValueError("active 32 KiB BL33 prefix does not match the pinned slot bytes")
    trace = state.get("dram_data_access_trace")
    if not isinstance(trace, list):
        raise ValueError("BL31 DRAM access trace missing")
    writes, reads = [], []
    for item in trace:
        first, last = int(item["first"], 16), int(item["last"], 16)
        if first >= BL33_END or last < BL33_START:
            continue
        if item["kind"] == "write":
            writes.append(item)
        elif item["kind"] == "read":
            reads.append(item)
        else:
            raise ValueError("unknown DRAM access kind: " + str(item["kind"]))
    if writes:
        raise ValueError("BL31 wrote to the active BL33 slot before ERET: " + json.dumps(writes, sort_keys=True))
    return {
        "format": "linkslot-rg34xx-bl31-bl33-slot-access-audit-v1",
        "result": "HOST_BL31_NO_WRITES_TO_BL33_SLOT_BEFORE_ERET",
        "package_sha256": state["package_sha256"],
        "boot0_sha256": state["boot0_sha256"],
        "eret": eret[0],
        "toc1_uboot_item_sha256": uboot_item["sha256"],
        "toc1_uboot_item_bytes": uboot_item["size"],
        "active_bl33_slot_sha256": BL33_PREFIX_SHA256,
        "active_bl33_slot_bytes": BL33_END - BL33_START,
        "bl33_slot": [hex(BL33_START), hex(BL33_END)],
        "bl31_data_reads_overlapping_bl33_slot": len(reads),
        "bl31_data_writes_overlapping_bl33_slot": len(writes),
        "read_trace": reads,
        "scope": "matched vendor BL31 binary in Unicorn, first entry through first ERET; not physical silicon or DMA/secure-world trace",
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
    report = audit(json.loads(args.input.read_text()), json.loads(args.loader_manifest.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
