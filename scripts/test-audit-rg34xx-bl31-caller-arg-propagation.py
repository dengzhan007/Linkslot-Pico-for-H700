#!/usr/bin/env python3
"""Host regressions for BL31 one-level caller-argument propagation."""
from __future__ import annotations

import importlib.util
import struct
from pathlib import Path

root = Path(__file__).resolve().parents[1]
path = root / "scripts/audit-rg34xx-bl31-caller-arg-propagation.py"
spec = importlib.util.spec_from_file_location("bl31_caller_arg_propagation", path)
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load caller-argument propagation audit")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def encode(words) -> bytes:
    return b"".join(struct.pack("<I", word) for word in words)


def main() -> int:
    assert module.label(0x03002000) == "DMA"
    assert module.label(0x030F0000) == "IOMMU"
    assert module.label(0x030F0FFF) == "IOMMU"
    assert module.label(0x03100000) is None
    assert module.label(0x03000400) == "SYS_CFG"
    assert module.label(0x03009000) is None
    assert module.register_name(0x03002000) == "DMA_IRQ_EN0"
    assert module.register_name(0x03002004) == "DMA_IRQ_EN1"
    assert module.register_name(0x03002108) == "DMA_CH0_LLI_ADDR"
    assert module.register_name(0x030024C8) == "DMA_CH15_LLI_ADDR"
    assert module.register_name(0x03002500) is None

    # Positive control 1: the caller builds the DMA base and passes it in x0.
    # The callee performs an IRQ_EN read-modify-write, exactly the shape the
    # CI #624 hand audit found at 0x48002a04.
    dma_raw = encode((
        0x52840000,  # movz w0, #0x2000
        0x72A06000,  # movk w0, #0x0300, lsl #16 -> 0x03002000
        0x94000002,  # bl 0x48000010
        0xD65F03C0,  # ret
        0xB9400001,  # ldr w1, [x0]  -> DMA_IRQ_EN0
        0xB9000001,  # str w1, [x0]  -> DMA_IRQ_EN0
        0xD65F03C0,  # ret
    ))
    dma_result = module.analyze(dma_raw)
    assert len(dma_result["seeds"]) == 1, dma_result["seeds"]
    seed = dma_result["seeds"][0]
    assert seed["argument"] == "x0", seed
    assert seed["value"] == "0x03002000", seed
    assert seed["window"] == "DMA", seed
    assert seed["caller_pc"] == "0x48000008", seed
    assert seed["callee"] == "0x48000010", seed
    dma_accesses = dma_result["accesses"]
    assert {item["address"] for item in dma_accesses} == {"0x03002000"}, dma_accesses
    assert {item["register"] for item in dma_accesses} == {"DMA_IRQ_EN0"}, dma_accesses
    assert {item["kind"] for item in dma_accesses} == {"load", "store"}, dma_accesses
    assert all(item["via_argument"] == "x0" for item in dma_accesses), dma_accesses
    assert all(item["via_caller"] == "0x48000008" for item in dma_accesses), dma_accesses

    # Positive control 2: the same mechanism must fire for an IOMMU-aperture
    # argument. Without this control a zero result on the real monitor would be
    # indistinguishable from a detector that never fires.
    iommu_raw = encode((
        0x52A061E0,  # movz w0, #0x30f, lsl #16 -> 0x030f0000
        0x94000002,  # bl 0x4800000c
        0xD65F03C0,  # ret
        0xB9002001,  # str w1, [x0, #0x20] -> IOMMU + 0x20
        0xD65F03C0,  # ret
    ))
    iommu_result = module.analyze(iommu_raw)
    assert len(iommu_result["seeds"]) == 1, iommu_result["seeds"]
    assert iommu_result["seeds"][0]["window"] == "IOMMU", iommu_result["seeds"]
    iommu_accesses = iommu_result["accesses"]
    assert {item["address"] for item in iommu_accesses} == {"0x030f0020"}, iommu_accesses
    assert {item["window"] for item in iommu_accesses} == {"IOMMU"}, iommu_accesses
    assert {item["kind"] for item in iommu_accesses} == {"store"}, iommu_accesses

    # Negative control: an unlabelled argument must not produce an access.
    plain_raw = encode((
        0x52A24680,  # movz w0, #0x1234, lsl #16 -> 0x12340000
        0x94000002,  # bl 0x4800000c
        0xD65F03C0,
        0xB9000001,  # str w1, [x0]
        0xD65F03C0,
    ))
    plain_result = module.analyze(plain_raw)
    assert plain_result["seeds"] == [], plain_result["seeds"]
    assert plain_result["accesses"] == [], plain_result["accesses"]

    # A base advanced by an immediate offset inside the callee must be tracked.
    offset_raw = encode((
        0x52840000,
        0x72A06000,
        0x94000002,
        0xD65F03C0,
        0x91040000,  # add x0, x0, #0x100 -> 0x03002100
        0xB9000001,  # str w1, [x0] -> DMA_CH0_ENABLE
        0xD65F03C0,
    ))
    offset_result = module.analyze(offset_raw)
    assert {item["address"] for item in offset_result["accesses"]} == {"0x03002100"}, offset_result["accesses"]
    assert {item["register"] for item in offset_result["accesses"]} == {"DMA_CH0_ENABLE"}, offset_result["accesses"]

    # A call boundary must clear argument state so a clobbered register is not
    # reused as a stale base.
    stale_raw = encode((
        0x52840000,
        0x72A06000,
        0x94000002,  # bl -> callee does nothing but ret
        0xB9000001,  # str w1, [x0] after the call: base must be unknown
        0xD65F03C0,
        0xD65F03C0,  # callee body: ret only
    ))
    stale_result = module.analyze(stale_raw)
    assert all(item["pc"] != "0x4800000c" for item in stale_result["accesses"]), stale_result["accesses"]

    # Branch decoding used for call discovery.
    assert module.call_target(0x48000008, 0x94000002) == 0x48000010
    assert module.branch_kind(0x94000002) == "call"
    assert module.branch_kind(0xD65F03C0) == "return"
    assert module.branch_kind(0xB9000001) is None

    print("PASS: BL31 caller-argument propagation (DMA and IOMMU controls)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())