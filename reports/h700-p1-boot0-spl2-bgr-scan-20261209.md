# RG34XX Boot0 / clean-cold SPL2 DE/VE BGR address scan (2026-12-09)

## Scope and pinned capture

Read-only follow-up to the direct-SPL production ELF CCU audit. This checks the earlier stages that precede the project's SPL: the captured outer Boot0 selector, its embedded inner Boot0 recovery candidate, and its embedded clean-cold SPL2 candidate.

- Source artifact: Boot0 source-capture artifact #15578122281 from workflow #586.
- Outer Boot0 primary: 131,072 B; SHA-256 `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`.
- Inner Boot0: file offset `0x1000`, 65,536 B; SHA-256 `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b`.
- SPL2: file offset `0x11000`, 49,152 B; SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- All three execute from the post-trampoline load base `0x20000`; outer entry is `0x20400`, inner Boot0 entry `0x21300`, SPL2 entry `0x20060`.
- No device, MMIO, TF-card, firmware, or payload operation occurred.

## 1. Targeted address scan

The candidate addresses use H616-family offsets only:

- DE BGR candidate: `0x03001000 + 0x60c = 0x0300160c`.
- VE BGR candidate: `0x03001000 + 0x69c = 0x0300169c`.

Across the outer Boot0 capture, extracted inner Boot0, and extracted SPL2:

- No exact little-endian 32-bit absolute-address literal for either target was found.
- Direct immediate-form disassembly searches found no memory operand or address-construction operand for `0x60c`, `0x69c`, `0x160c`, or `0x169c`.
- The outer and inner Boot0 AArch32 images were decoded in both ARM and Thumb modes as a broad candidate scan; SPL2 was decoded as AArch64 at VMA `0x20000`.
- A substring hit in the ARM decode, `#0x69c1e8`, is an encoded branch displacement/target, not a BGR register offset.

This is a bounded negative scan, not a complete CFG, pointer-provenance analysis, or proof that the stages never access these registers through dynamic pointers or indirect helpers.

## 2. SPL2 clock-init path

The clean-cold SPL2 contains a reachable early clock-init call sequence in the disassembly:

- `0x20490` calls `0x2095c`.
- `0x2095c` calls `0x20790` (early clock/PLL setup), then `0x2087c` (UART clock setup); the two intervening helpers at `0x20958` and `0x20954` are `RET` stubs.
- `0x20790` accesses the PRCM word at `0x07010250`, its `+0xc0` word, and CCU addresses `0x03001020`, `0x03001500`, `0x03001510`, `0x0300151c`, `0x03001520`, and `0x03001540`.
- `0x2087c` writes `0x03001524`, then read-modify-writes `0x0300190c`.
- Neither identified clock-init routine accesses `0x0300160c` or `0x0300169c`.

The outer selector's RTC/WDT selection logic can choose SPL2 on its clean-cold branch or inner Boot0 on resume/recovery branches. The captured run's selector inputs were not read at selection time; the actual selected branch for that historic capture remains unobserved.

## 3. Combined P1 interpretation

The independent direct-SPL production ELF audit, this archived Boot0/SPL2 scan, and the stock BL33 descriptor-consumer audit have not identified a DE/VE BGR write on their reviewed early paths. The matched BL31 targeted scan likewise found no direct immediate-form reference to the two BGR addresses within its coverage.

This does **not** establish that DE/VE are gated, held in reset, or quiescent. Earlier Boot0 paths may contain indirect/data-driven access not detected by this scan; H700-specific BGR semantics and live values are unavailable. No CPU/VE/DE exclusivity or SRAM-C ownership follows from these negative results.

Keep `H700_MEMORY_LAYOUT_APPROVED=false` and `NO_SAFE_PAINT_RANGE_PROVEN`. No register write, SRAM-C paint/canary, DMA, allocator expansion, or payload execution is authorized.

## 4. Reproduction

- Capture artifact: [#15578122281](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46827522608/artifacts/15578122281).
- Outer Boot0 selection and load geometry: [primary Boot0 outer-selector audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/porting/linkslot-1.0.45-feasibility/docs/rg34xx-primary-boot0-outer-selector-audit-20261129.md).
- SPL2 CPU/FIFO MMC path: [SPL2 MMC audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/rg34xx-spl2-mmc-pio-20261202/README.md).
- Project-built current SPL: [direct-SPL CCU/BGR audit](h700-p1-direct-spl-ccu-bgr-audit-20261209.md).

All analysis was performed on archived host-side artifacts. No target interaction or modification occurred.
