#!/usr/bin/env python3
"""Host regressions for BL31 whole-payload CPU/MMIO candidate scanner."""
from __future__ import annotations
import importlib.util
import struct
from pathlib import Path

root = Path(__file__).resolve().parents[1]
path = root / "scripts/audit-rg34xx-bl31-full-image-cpu-mmio.py"
spec = importlib.util.spec_from_file_location("bl31_full_image_mmio", path)
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load whole-image MMIO scanner")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def main() -> int:
    # MOVZ X1,#0x901,LSL#16; MOVK X1,#0x10; LDR W0,[X1]; RET
    raw = b"".join(struct.pack("<I", x) for x in (
        0xD2A12021, 0xF2800201, 0xB9400020, 0xD65F03C0
    ))
    hits = module.instruction_hits(raw)
    assert any(
        item["mnemonic"] == "ldr" and item["address"] == "0x09010010"
        for item in hits
    ), hits

    # Matched BL31 startup pattern: MOV X0,#0x2020; MOVK X0,#0x300,LSL#16;
    # MOV W1,#0xfff; STR W1,[X0]; RET. This is DMA_SEC, not a channel transfer.
    dma_raw = b"".join(struct.pack("<I", x) for x in (
        0xD2840400, 0xF2A06000, 0x5281FFE1, 0xB9000001, 0xD65F03C0
    ))
    dma_hits = module.instruction_hits(dma_raw)
    dma_hit = next(item for item in dma_hits if item["address"] == "0x03002020")
    assert dma_hit["window"] == "DMA", dma_hit
    assert dma_hit["dma_register"] == "DMA_SEC", dma_hit
    assert dma_hit["dma_register_semantics"] == "per-channel security attribution", dma_hit

    reachable = module.reachable_instruction_addresses(
        "48002cc0: 01 00 00 b9 str w1, [x0]\n48002cc4: 00 1c 90 d2 mov x0, #0x80e0\\n"
    )
    assert 0x48002CC0 in reachable and 0x48002CC4 in reachable, reachable

    literal_data = struct.pack("<II", 0x58000040, 0x090100C4)
    words = module.raw_word_value_hits(literal_data)
    assert len(words) == 1 and words[0]["value"] == "0x090100c4", words

    # Some AArch64 instruction encodings numerically fall inside the BL33 DRAM
    # address range. They must be reported as raw-word candidates with decode
    # metadata, never mistaken for load/store references.
    eor_words = module.raw_word_value_hits(struct.pack("<II", 0x4A010000, 0x4A060106))
    assert len(eor_words) == 2, eor_words
    assert all(item["single_word_decode"]["mnemonic"] == "eor" for item in eor_words), eor_words
    assert [item["value"] for item in eor_words] == ["0x4a010000", "0x4a060106"], eor_words

    assert module.label(0x03001000) == "CPUX_CCU"
    assert module.label(0x03001520) == "CPUX_CCU"
    assert module.label(0x03001FFF) == "CPUX_CCU"
    assert module.label(0x03002000) == "DMA"
    assert module.label(0x03002020) == "DMA"
    assert module.label(0x03002FFF) == "DMA"
    assert module.label(0x03003000) == "SID_SYS"
    assert module.dma_register(0x03002020) == ("DMA_SEC", "per-channel security attribution")
    assert module.dma_register(0x0300201C) is None
    assert module.dma_register(0x03002100) == (
        "DMA_CH0_ENABLE", "channel enable/control"
    )
    assert module.dma_register(0x03002108) == (
        "DMA_CH0_LLI_ADDR", "linked-list descriptor address"
    )
    assert module.dma_register(0x030024C8) == (
        "DMA_CH15_LLI_ADDR", "linked-list descriptor address"
    )
    assert module.dma_register(0x03002500) is None
    assert module.label(0x0300B000) == "PIO"
    assert module.label(0x0300B124) == "PIO"
    assert module.label(0x0300B130) == "PIO"
    assert module.label(0x0300B3FF) == "PIO"
    assert module.label(0x0300B400) == "SID_SYS"
    assert module.label(0x09010000) == "C0_CPUX_CFG"
    assert module.label(0x090100C4) == "C0_CPUX_CFG"
    assert module.label(0x09020000) is None
    assert module.label(0x4A000000) == "BL33_ACTIVE_32K_LOADER_EXTENT"
    assert module.label(0x4A007FFF) == "BL33_ACTIVE_32K_LOADER_EXTENT"
    assert module.label(0x4A008000) == "BL33_NOMINAL_SLOT_REMAINDER"
    assert module.label(0x4A0FFFFF) == "BL33_NOMINAL_SLOT_REMAINDER"
    assert module.label(0x4A100000) is None
    assert module.label(0x030F0000) == "IOMMU"
    assert module.label(0x030F0FFF) == "IOMMU"
    assert module.label(0x03100000) is None
    assert module.iommu_register(0x030F0010) == (
        "IOMMU_RESET", "IOMMU reset control"
    )
    assert module.iommu_register(0x030F0020) == (
        "IOMMU_ENABLE", "IOMMU enable"
    )
    assert module.iommu_register(0x030F0030) == (
        "IOMMU_BYPASS", "per-master IOMMU bypass mask"
    )
    assert module.iommu_register(0x030F0050) == (
        "IOMMU_TTB", "translation-table base"
    )
    assert module.iommu_register(0x030F00F0) is None
    assert module.pio_register(0x0300B100) == ("PH_CFG1", "PH8-PH15 mux fields")
    assert module.pio_register(0x0300B110) == ("PH_DRV0", "PH0-PH7 drive fields")
    assert module.pio_register(0x0300B118) == ("PH_PUL0", "PH0-PH7 pull fields")
    assert module.pio_register(0x0300B124) == ("PI_CFG1", "PI8-PI15 mux fields")
    assert module.pio_register(0x0300B130) == ("PI_DAT0", "PI0-PI15 data bits")
    assert module.pio_register(0x0300B134) == ("PI_DRV0", "PI0-PI7 drive fields")
    assert module.pio_register(0x0300B13C) == ("PI_PUL0", "PI0-PI7 pull fields")
    assert module.pio_register(0x0300B400) is None

    # The address seed and high half may be separated by more than the old
    # 16-instruction window. Keep this regression to prevent missing such
    # PIO/CCU accesses in long register-setup sequences.
    long_sequence = [
        0xD2962004, 0xD2962203, 0xD2962302,  # x4/x3/x2 low address seeds
        *([0xD503201F] * 24),                 # force >16-instruction tracking
        0xF2A06004, 0xF2A06003, 0xF2A06002,  # add 0x0300 high halves
        0xB9400080, 0xB9000080,              # load/store [x4] -> PIO+0x100
        0xB9400060, 0xB9000060,              # load/store [x3] -> PIO+0x110
        0xB9400040, 0xB9000040,              # load/store [x2] -> PIO+0x118
        0xD65F03C0
    ]
    long_raw = b"".join(struct.pack("<I", word) for word in long_sequence)
    long_hits = module.instruction_hits(long_raw)
    expected_pio_ops = {
        ("ldr", "0x0300b100"), ("str", "0x0300b100"),
        ("ldr", "0x0300b110"), ("str", "0x0300b110"),
        ("ldr", "0x0300b118"), ("str", "0x0300b118"),
    }
    actual_pio_ops = {
        (item["mnemonic"], item["address"]) for item in long_hits
        if item["window"] == "PIO"
    }
    assert expected_pio_ops <= actual_pio_ops, (expected_pio_ops, actual_pio_ops, long_hits)
    long_context = next(
        item["context"] for item in long_hits
        if item["mnemonic"] == "ldr" and item["address"] == "0x0300b100"
    )
    assert any("mov x4, #0xb100" in row for row in long_context), long_context

    # sun50iw9p1-family IOMMU source-map regression. The exact RG34XX
    # kernel/BL31 build is not claimed to match this sibling driver.
    iommu_raw = b"".join(struct.pack("<I", word) for word in (
        0xD2800000,  # movz x0, #0
        0xF2A061E0,  # movk x0, #0x30f, lsl #16 -> 0x030f0000
        0x52800021,  # movz w1, #1
        0xB9002001,  # str w1, [x0, #0x20] -> IOMMU_ENABLE
        0xB9003001,  # str w1, [x0, #0x30] -> IOMMU_BYPASS
        0xB9405002,  # ldr w2, [x0, #0x50] -> IOMMU_TTB
        0xD65F03C0,  # ret
    ))
    iommu_hits = module.instruction_hits(iommu_raw)
    identities = {
        (item["mnemonic"], item.get("iommu_register"))
        for item in iommu_hits
    }
    assert ("str", "IOMMU_ENABLE") in identities, iommu_hits
    assert ("str", "IOMMU_BYPASS") in identities, iommu_hits
    assert ("ldr", "IOMMU_TTB") in identities, iommu_hits
    assert all(item["window"] == "IOMMU" for item in iommu_hits), iommu_hits

    # BL33 loader-extent candidate scan: one direct store into the active
    # 32 KiB extent and one into the nominal slot remainder. This is a synthetic
    # host test of address tracking, not evidence of a real monitor access.
    bl33_raw = b"".join(struct.pack("<I", word) for word in (
        0xD2A94001,  # movz x1, #0x4a00, lsl #16 -> 0x4a000000
        0xB9001020,  # str w0, [x1, #0x10] -> active loader extent
        0x91404021,  # add x1, x1, #0x10000 -> 0x4a010000
        0xB9000020,  # str w0, [x1] -> nominal slot remainder
        0xD65F03C0,
    ))
    bl33_hits = module.instruction_hits(bl33_raw)
    active_hit = next(
        item for item in bl33_hits
        if item["address"] == "0x4a000010"
        and item["window"] == "BL33_ACTIVE_32K_LOADER_EXTENT"
    )
    remainder_hit = next(
        item for item in bl33_hits
        if item["address"] == "0x4a010000"
        and item["window"] == "BL33_NOMINAL_SLOT_REMAINDER"
    )
    assert active_hit["mnemonic"] == "str", active_hit
    assert remainder_hit["mnemonic"] == "str", remainder_hit
    bl33_literals = module.raw_word_value_hits(struct.pack("<II", 0x4A000040, 0x4A009000))
    assert {item["window"] for item in bl33_literals} == {
        "BL33_ACTIVE_32K_LOADER_EXTENT", "BL33_NOMINAL_SLOT_REMAINDER"
    }, bl33_literals

    print("PASS: whole-payload BL31 DMA/IOMMU/BL33 reference candidate tests")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
