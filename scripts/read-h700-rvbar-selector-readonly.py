#!/usr/bin/env python3
"""Read SYS_CFG VER_REG once and compare all known H700 RVBAR selection rules."""
from __future__ import annotations
import argparse
import json
import os
import struct
import sys

REGISTER = 0x03000024
PRIMARY = 0x09010040
ALTERNATE = 0x08100040
SOURCE_COMMIT = "cbe253a43f46cf551cc9a6c79a84015bde3686cf"
DIRECT_SPL_U_BOOT_TAG = "v2026.10"


def classify(selector: int) -> dict:
    """Classify a masked VER_REG[7:0] value under each pinned boot rule."""
    if not 0 <= selector <= 0xff:
        raise ValueError("selector must be in range 0..255")
    low3 = selector & 7
    direct_rmr = ALTERNATE if selector != 0 else PRIMARY
    native_spl = ALTERNATE if low3 == 2 else PRIMARY
    bl31 = PRIMARY if low3 == 0 else ALTERNATE
    return {
        "ver_reg_low8": selector,
        "ver_reg_low3": low3,
        "direct_rmr_spl_rvbar_base": "0x%08x" % direct_rmr,
        "native_spl_rvbar_base": "0x%08x" % native_spl,
        "bl31_psci_rvbar_base": "0x%08x" % bl31,
        "direct_rmr_vs_bl31_match": direct_rmr == bl31,
        "native_spl_vs_bl31_match": native_spl == bl31,
    }


def read_selector(device: str = "/dev/mem") -> int:
    if not hasattr(os, "pread"):
        raise OSError("os.pread unavailable; this probe requires Linux/Android")
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        raise PermissionError("root required to read /dev/mem")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    fd = os.open(device, flags)
    try:
        raw = os.pread(fd, 4, REGISTER)
    finally:
        os.close(fd)
    if len(raw) != 4:
        raise OSError("short read at SYS_CFG VER_REG")
    # Return only the low byte used by the current direct-SPL hook.
    # The low three bits are derived from this masked value; the raw word is
    # never printed or persisted.
    return struct.unpack("<I", raw)[0] & 0xff


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--device", default="/dev/mem")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        selector = read_selector(args.device)
    except (OSError, PermissionError) as exc:
        print("ERROR: read-only VER_REG[7:0] read failed: %s" % exc, file=sys.stderr)
        return 2
    result = classify(selector)
    result.update({
        "register": "SYS_CFG_VER_REG",
        "register_address": "0x03000024",
        "read_method": "single 32-bit pread using O_RDONLY",
        "direct_spl_u_boot_tag": DIRECT_SPL_U_BOOT_TAG,
        "baseos_native_spl_source_commit": SOURCE_COMMIT,
        "matched_bl31_monitor_sha256": "676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31",
        "raw_register_word_emitted": False,
        "mmio_writes_performed": False,
        "scope_note": "sample taken after Linux boot; does not prove pre-BL33 CPU reset/status state",
    })
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print("H700 RVBAR selector (read-only; one 32-bit register read)")
        print("VER_REG[7:0] = %d (low3 = %d)" %
              (result["ver_reg_low8"], result["ver_reg_low3"]))
        print("direct-SPL RMR bank = %s" % result["direct_rmr_spl_rvbar_base"])
        print("native SPL bank     = %s" % result["native_spl_rvbar_base"])
        print("BL31 PSCI bank      = %s" % result["bl31_psci_rvbar_base"])
        print("direct-SPL / BL31   = %s" %
              ("MATCH" if result["direct_rmr_vs_bl31_match"] else "MISMATCH"))
        print("native SPL / BL31   = %s" %
              ("MATCH" if result["native_spl_vs_bl31_match"] else "MISMATCH"))
        print("raw word output = no; MMIO writes = no")
        print("NOTE: running-Linux sample, not a pre-BL33 CPU-state snapshot")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
