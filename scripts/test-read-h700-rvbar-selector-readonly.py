#!/usr/bin/env python3
"""Host regressions for the read-only H700 RVBAR selector probe."""
from __future__ import annotations
import importlib.util
from pathlib import Path

path = Path(__file__).with_name("read-h700-rvbar-selector-readonly.py")
spec = importlib.util.spec_from_file_location("rvbar_selector_readonly", path)
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load RVBAR selector collector")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def main() -> int:
    # Exhaustively exercise the full low byte. The current direct-SPL hook
    # tests all eight bits; the historical native SPL and matched BL31 rules
    # test only the low three bits.
    for value in range(256):
        low3 = value & 7
        got = module.classify(value)
        direct = "0x08100040" if value != 0 else "0x09010040"
        native = "0x08100040" if low3 == 2 else "0x09010040"
        bl31 = "0x09010040" if low3 == 0 else "0x08100040"
        assert got["ver_reg_low8"] == value
        assert got["ver_reg_low3"] == low3
        assert got["direct_rmr_spl_rvbar_base"] == direct
        assert got["native_spl_rvbar_base"] == native
        assert got["bl31_psci_rvbar_base"] == bl31
        assert got["direct_rmr_vs_bl31_match"] == (direct == bl31)
        assert got["native_spl_vs_bl31_match"] == (native == bl31)
    for value in (-1, 256):
        try:
            module.classify(value)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted invalid selector %d" % value)
    print("PASS: RVBAR selection rules across all 256 VER_REG[7:0] values")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
