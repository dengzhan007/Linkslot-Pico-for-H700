# H700 SPL runtime stack / malloc memory map（2026-12-08）

**结论：** 当前 direct-SPL 实际使用的是 pre-DRAM `board_init_f` early GD/malloc 与 SRAM early stack。8 KiB early malloc pool 与 Boot0 saved-state `[0x52000,0x52048)` 重叠，但 Boot0 trampoline 在跳转 SPL 前已消费该 helper，因此是可证明的顺序复用。之前记录的 DRAM relocated GD `[0x4fcffec0,0x4fd00000)`、1 MiB simple malloc `[0x4fd00000,0x4fe00000)` 和 relocated stack top `0x4fcffec0`，虽然存在于 SPL config/ELF 的标准 `board_init_r` 代码中，但**当前 direct-SPL 控制流不可达**：`board_init_f` 无条件调用 non-returning `baseos_early_mmc`，该函数没有 `ret`，只进入 WFI loop 或 vendor handoff 后的 WFI；因此不会返回到 crt0 触发 `spl_relocate_stack_gd`。这三项保留为 `standard-spl-board-init-r` 备用 profile，`active_in_direct_spl=false`。当前 early stack 只有 top anchor，没有固定 extent/guard；下一段已知 live SPL range 是 BSS `[0x30000,0x306c0)`，不是已经消费的 Boot0 trampoline.

## 1. 固定构建身份

- H700 direct SPL build audit #122 / run [47989330259](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47989330259) @ 68fa64b07d1506c77df6ac8627cd23d9266347b7 success。
- Artifact h700-spl-direct-audit ID 16136086717。
- Pinned U-Boot tag v2026.10 resolves to commit 5508406582f6f7120dce0c4b3059819a41788db2；archive SHA remains f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739。
- spl.config SHA-256 18ae725b6aa2ff46466fec6cd55e594bb8052e6975ea802e28ed01440c43d855。
- final SPL ELF SHA-256 357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460。
- Key config:
  - CONFIG_SPL_STACK=0x52a00
  - CONFIG_SPL_SYS_MALLOC_F_LEN=0x2000
  - CONFIG_SPL_STACK_R=y
  - CONFIG_SPL_STACK_R_ADDR=0x4fe00000
  - CONFIG_SPL_STACK_R_MALLOC_SIMPLE_LEN=0x100000
  - CONFIG_SPL_SYS_MALLOC_SIMPLE=y
  - CONFIG_SPL_SYS_MALLOC is not set.

## 2. Pre-DRAM SRAM: early GD, malloc and stack

The linked SPL ELF confirms SYS_INIT_SP_ADDR=0x52a00 (literal at VMA 0x23fc8). board_init_f_alloc_reserve at VMA 0x250d8 subtracts 0x2138 (= 8 KiB malloc-f + sizeof(gd_t) 0x138), then aligns down to 16 bytes:

    initial SP top       0x52a00
    early malloc-f       [0x50a00, 0x52a00)   0x2000 bytes
    early GD             [0x508c0, 0x50a00)   0x0140 bytes
    early stack SP       0x508c0              grows downward; extent unknown
    SPL BSS              [0x30000, 0x306c0)   0x06c0 bytes; next mapped live range below stack

board_init_f_init_reserve at VMA 0x250e8 uses sizeof(gd_t)=0x138, rounds allocation to 0x140, and sets early malloc_base=0x50a00. [U-Boot board_init_f_alloc_reserve](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/common/init/board_init.c#L81-L92) and [board_init_f_init_reserve](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/common/init/board_init.c#L137-L175) define the layout; [malloc_simple](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/common/malloc_simple.c#L19-L36) allocates upward from gd->malloc_base.

### Boot0 sequential reuse

- Boot0 saved-state helper: [0x52000,0x52048).
- SPL early malloc-f pool: [0x50a00,0x52a00).
- The 0x48-byte Boot0 helper is wholly inside the later 8 KiB SPL pool (offset 0x1600 from pool base).
- The outer Boot0 trampoline at 0x50000 consumes the saved-state helper, restores state, then branches to 0x20000; only after that transfer does SPL crt0 enter board_init_f and reserve the early pool. See [outer Boot0 selector audit](rg34xx-primary-boot0-outer-selector-audit-20261129.md#L29-L31).
- Therefore the overlap is **sequential reuse**, not concurrent ownership. The stage map now records matching reuse_group, distinct phases and source evidence; mutation tests reject removal of that evidence.
- The early stack top `0x508c0` is `0x87c` (2,172 B) above the old trampoline end `0x50044`, but that trampoline has already been consumed before SPL stack use and is not a live collision boundary; it may be sequentially reused. Artifact #167 diagnostic companion (`16224223616`) contains the exact `spl.config` and GCC `.su` inventory: its CR-only snapshot logger path has 528 B of named nested frames. This diagnostic-only sum is not the production SPL maximum. Production audit #170 / run `48211193150` now provides exact production `.su` records and ELF/map: the largest currently quantified early SPL path is the 1,024 B SD/MMC timeout/recovery path. The production serial `printf` newline→schedule→MMC cyclic callback path is 464 B; DRAM udelay/cyclic, DRAM calc-size printf/cyclic, panic-format and conditional vendor-handoff checkpoint timeout paths are 544 B, 640 B, 672 B and 960 B respectively. At conditional direct ERET, live caller frames total 208 B and SP is `0x507f0`. The next currently mapped live SPL range below the stack is BSS `[0x30000,0x306c0)`, whose end is `0x20200` (131,584 B) below SP `0x508c0`; the SPL image text `[0x20060,0x2b288)` lies below that BSS. This is address geometry, not a formal stack budget: no fixed early stack extent/guard exists, and other SRAM reservations/call paths are not globally closed. The audit keeps `global_early_stack_maximum_proven=false`, `indirect_console_callback_paths_fully_accounted=false` (alternate mux/configurations and all potential indirect paths are not globally proven) and `silicon_early_stack_high_water_proven=false`.

### Direct-SPL audit #167: exact P4 and second-stage build geometry

- H700 direct SPL build audit #167 / run `48177444100` built the P4 BL33 and second-stage products in the same workflow/toolchain step. BL33: `_end=0x4a007f88`, padded raw 32,768 B, unpadded load 21,756 B; BSS `[0x4a0054fc,0x4a005c88)`; stack `[0x4a005c88,0x4a007f88)` = 8,960 B. The same run's production-LTO analyzer enumerates 3,140 B max among audited call paths, leaving 5,820 B nominal reserve; global max and silicon high-water remain false.
- Second-stage demo in that same step: raw load 3,912 B, `[0x50000000,0x50000f48)`; BSS `[0x50000f48,0x50000f88)` = 64 B; 4 KiB stack `[0x50000f88,0x50001f88)`; `_end=0x50001f88`, total static footprint 8,072 B. Loader's allowed window remains 2 MiB and accepts payloads up to that size; current demo's actual raw load is 3,912 B. The 2 MiB contract is not a reservation approval or allocator grant.
- A separate second-stage build-split run `48177045203` reported 3,636 B raw and `_end=0x50001e78`; it is not the same build provenance/toolchain invocation as #167. For cross-artifact P1 geometry, use the matched #167 build outputs above. The #167 artifact did not separately retain the second-stage raw file/hash, so these second-stage byte counts are CI log evidence, not a hash-pinned deployable image.


### Outer-capsule SPL2 candidate

The embedded SPL2 candidate occupies `[0x20000,0x2c000)`, overlapping H616-reference SRAM-C at `[0x28000,0x2c000)`. Its AArch64 startup at `0x24ad8` loads stack top `0x52a00`, aligns/reserves GD and early malloc, then clears BSS `[0x30000,0x304f0)` at `0x24b18–0x24b30`. This is the normal-cold candidate selected by the outer capsule only when its runtime RTC/attempt/WDT conditions permit; the exact captured branch is not known. It is not the standalone v2 diagnostic SPL and not the inner-Boot0 fallback.

### Inner Boot0 BSS and stack

The embedded inner Boot0 is loaded at `0x20000`; startup at `0x22300` sets SP=`0x58000` and clears BSS `[0x2e1a8,0x2e810)` via helper `0x22340`. This range is within the H616-reference SRAM-C window and is separate from direct-SPL BSS `[0x30000,0x306c0)`. The inner-Boot0 stack low-water remains unknown and the outer selector's inner-Boot0/SPL2 selection is unresolved.

### Direct v2 diagnostic access evidence

The v2 diagnostic SPL ELF (`d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326`) has text `[0x20060,0x2b140)`, BSS `[0x30000,0x306c0)`, and early-stack anchor `0x508c0`; its raw SPL SHA-256 is `3441213f60ea920cb6d3897ade78bbd00bcc4cbfbfde97a8f06f66ec1d2d73e7`. The actual RG34XX UART report confirms it reached checkpoint31 after BSS initialization, early stack use and UART output. The diagnostic snapshot call chain has 528 B of named nested frames; from SP anchor `0x508c0` its static span reaches `0x506b0`. Thus CPU access to BSS `[0x30000,0x306c0)` and stack subrange `[0x506b0,0x508c0)` was operational in this diagnostic boot; this is not a silicon high-water measurement. This is stronger than H616-only inference for those exact addresses, but does not prove exclusive ownership, all SRAM-C addresses, mux register values, VE/DE arbitration, or paint-range safety.

### H616 mux reference only

Mainline Linux `sunxi_sram.c` reuses the A64 SRAM-C descriptor for H616: SYS_CFG base `0x03000000`, offset `0x4`, bit 24; its mapping table is `SUNXI_SRAM_MAP(1, 0, "cpu")` and `SUNXI_SRAM_MAP(0, 1, "de2")`, so **bit 24 = 0 selects CPU and bit 24 = 1 selects DE2**. The earlier polarity stated in this document was reversed and is corrected here. The same driver maps H616 VE SRAM via SYS_CFG offset `0x0`, bit 0, with register value 0 for CPU and 1 for VE. H616 User Manual §3.5 states SRAM-C requires AHB1 clock selection and the relevant module bus gate.

A H700-targeted downstream display patch (Batocera H700 patch `0002-rg35xx-enable-HDMI-LCD.patch`, pinned commit `b02c0925f646394680717531c25bbe43b30b0dec`) adds a DE33 display bus with `allwinner,sram = <&sram_c 1>`; this is a concrete H700 software-stack declaration that the display engine claims the SRAM-C section. The node is inherited from the H616-family DTSI and uses the downstream H700 display integration; it is not an H700 silicon TRM or proof that DE is active during this project's SPL window. The KNULLI H700 RG34XX boot-package DTS at commit `57afa662009641d181f57241bcc480119b131530` separately declares `sram_ctrl` at `0x03000000`, SRAM A1 `[0x20000,0x28000)` and SRAM A2 `[0x100000,0x114000)`, but does not describe SRAM-C mux semantics.

A separate `sun50iw9p1` vendor U-Boot BSP reference (`BPI-M64-bsp-4.4`, commit `66bef0f2f30b367eb93b1cbad21ce85e0361f7ae`) has `board_init()` clear SYS_CFG+`0x4` bit 24 and clear VE/DE BGR bit 0 and bit 16 (the source comments call these VE/DE gating and bus reset). Its `platform.h` also labels SRAM-C base `0x38000`, which differs from the H616 reference `0x28000`; this is a warning that the shared `sun50iw9p1` platform label / generic BSP source cannot establish the RG34XX H700 physical map. Treat this as family/BSP precedent only, not a live RG34XX boot-chain observation. Do not read/write these registers as part of diagnostics until H700 semantics and the exact stage transition are independently established.


### H700 downstream display consumer and mux polarity cross-check

The H700 Batocera display patch assigns its DE33 display bus `allwinner,sram = <&sram_c 1>` (commit `b02c0925f646394680717531c25bbe43b30b0dec`). This confirms an H700-targeted Linux configuration treats SRAM-C as a DE resource; it does not show that the display engine is active during the early SPL window. The upstream Linux SRAM mapping table defines bit 24 polarity as CPU=0 / DE2=1, not the reverse. A `sun50iw9p1` vendor U-Boot reference clears bit 24 and disables VE/DE bus-gate/reset bits in `board_init()`, but the same BSP declares SRAM-C base `0x38000`; therefore it is not sufficient to establish the RG34XX H700 map. The H700-specific mux/current-state and early-stage gate status remain unknown.


### Exact RG34XX stock BL33 / matched BL31 SYS_CFG trace (2026-12-09)

The exact stock TOC1 U-Boot item (1 MiB, SHA-256 `4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127`) was independently disassembled in `reports/h700-p1-stock-uboot-sram-c-register-trace-20261209.md`. BL33 has no code reference to SYS_CFG `0x03000000/0x03000004`, and no direct stores to DE/VE BGR `0x0300160c/0x0300169c`. DE/VE clock descriptor tables exist, so a table-driven DE BGR write remains possible but unproven. BL33 is not the SRAM-C setup owner.

The matched vendor BL31 contains instruction-level SYS_CFG stores:
- `0x480018c4`: `[0x03000000] <- 1`
- `0x480018cc`: `[0x03000004] <- 0x01000000`
- `0x480018e8/0x480018ec`: clear both words
- `0x48001c2c/0x48001c30`: second set sequence

Under H616/Linux reference semantics only, bit0=1 selects VE SRAM and bit24=1 selects DE2 for SRAM-C; do not describe these values as CPU ownership. H700 silicon semantics are still not established by an H700 TRM or live readback. A later BL33 trace now identifies a normal post-relocation initcall path for the second selector-set sequence via SMC FID `0x8000ff14`; its U-Boot global gate and BL31 status checks make the actual selector writes conditional and unobserved. The first set/clear callback-like functions remain lifecycle-unclassified. Direct-SPL bypasses BL31 and therefore cannot inherit these writes; treat both SRAM selectors as unknown/unconfigured, not as default CPU mapping. No SRAM-C paint/canary range is approved.

## Boot0 / BL31 additional SRAM-C users

The exact primary outer Boot0 capture sets SP to `0x57000` at outer entry `0x20400`; it saves CPU state into helper data staged at `[0x52000,0x52048)`, then the `0x50000` trampoline restores that state and branches to `0x20000`. If inner Boot0 is selected, its `0x21300` entry body matches the standalone secondary Boot0 except for five data/checksum bytes; its startup stub sets SP to `0x58000`. Runtime selection is unresolved, and neither Boot0 stack extent is known.

The matched BL31 monitor's conditional SYSTEM_SUSPEND path stages `0x9410` bytes at `[0x20000,0x29410)`, overlapping the H616-reference SRAM-C range by `[0x28000,0x29410)` (0x1410 bytes). Its copied stack helper is at `0x27e80` and uses SP top `0x57ff0`. This is a later standby path, not evidence of concurrent SPL access, but establishes another intended runtime use of SRAM-C addresses. Boot0 and BL31 stack low-water extents and H700 mux/lifetime remain unknown; no additional interval is reserved for paint/canary.

## SRAM-C reference limitation for early-stack growth

The repository checker `scripts/audit-m1-spl-sram-layout.py` pins the H616-family DTSI SRAM-C node at `[0x28000,0x58000)`. This reference range contains the Boot0 trampoline `[0x50000,0x50044)`, early-stack top `0x508c0`, and the 1,248 B path low-SP `0x503e0`. The H616 User Manual describes SRAM C as borrowed from VE/DE and switched to system use only in special modes; upstream Linux H616 SRAM support notes the alias and that CPU reads/writes may be ineffective when CPU access is disabled. This is useful address geometry, not a verified H700 silicon ownership map or proof of the current H700 SRAM mux/gating state. The consumed Boot0 trampoline establishes sequential reuse only for its exact 0x44-byte extent. No adjacent SRAM-C bytes are approved for stack guard, canary, paint or scratch. H700 SRAM aliasing, security attribution, BootROM/secure reservations and other-master access remain unknown.

## 3. Standard U-Boot post-DRAM relocation profile (inactive in current direct-SPL)

**Control-flow correction from production audit #170:** `board_init_f` at VMA `0x20460` calls `baseos_early_mmc` at `0x23488`. The exact function has no `ret` instruction: all exits are WFI loops, or the conditional `baseos_vendor_handoff` call followed by WFI. The continuation in `board_init_f` after this call is therefore unreachable in the current candidate. The `spl_relocate_stack_gd` function exists in the ELF, but is not called from the `board_init_f` direct-call/tail-branch graph; `board_init_r` and the crt0 relocation sequence after `board_init_f` return are not reached. The standard relocated allocations below are retained as an alternate profile, not current direct-SPL runtime owners.

[U-Boot spl_relocate_stack_gd](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/common/spl/spl.c#L920-L953) starts from CONFIG_SPL_STACK_R_ADDR=0x4fe00000. The final ELF disassembly at VMA 0x2462c confirms:

1. subtract 0x100000 and set malloc_base=0x4fd00000, malloc_limit=0x100000;
2. subtract rounded gd_t allocation 0x140, while sizeof(gd_t)=0x138;
3. set gd->start_addr_sp=0x4fcffec0, copy GD and return that pointer.

[U-Boot crt0_64.S](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/arch/arm/lib/crt0_64.S#L141-L155) then sets x18 and SP to the returned pointer before BSS clear and board_init_r.

    SPL relocated stack SP  0x4fcffec0  grows downward; no fixed extent/guard proven
    SPL relocated GD        [0x4fcffec0, 0x4fd00000)  0x140 bytes
    SPL simple malloc       [0x4fd00000, 0x4fe00000)  0x100000 bytes, grows upward
    gap                     [0x4fe00000, 0x50000000)  0x200000 bytes
    second-stage             [0x50000000, 0x50200000)  0x200000 bytes

In that standard fallback profile, the SPL stack grows downward from 0x4fcffec0, away from the second-stage window. The relocated 1 MiB malloc pool ends at 0x4fe00000, leaving a 2 MiB gap before second-stage. Thus those alternate-profile SPL stack/GD/malloc allocations do not overlap the 2 MiB payload window; they are not allocations made by the current direct-SPL control flow.

### What this does not prove

- In the alternate standard `board_init_r` profile, the relocated stack has a known top but no fixed size/guard in the captured SPL config. Its downward growth is toward lower DRAM ranges: BL33 slot ends at 0x4a008000 (distance from SP 0x05cf7ec0); TOC package ends at 0x42f40000 (distance 0x0cdbfec0). These are large gaps, not a stack bound. Do not treat this as an active allocation in the current direct-SPL profile.
- No conclusion about CPU1–CPU3, secure-world, DMA/IOMMU, other bus masters, cacheability or permissions.
- CONFIG_SYS_MALLOC_LEN=0x4020000 is not the active SPL pool: this SPL config enables CONFIG_SPL_SYS_MALLOC_SIMPLE and does not set CONFIG_SPL_SYS_MALLOC; the linked SPL ELF contains malloc_simple and no mem_malloc_init / sbrk symbols. Do not misread the full U-Boot malloc length as a 64 MiB SPL reservation.
- Post-boot Linux memblock no-overlap evidence remains only a later OS snapshot, not a substitute for this pre-handoff source map.

## 4. Stage-map / CI changes

- config/h700-stage-map.json is now h700-stage-map/v7.
- Added exact runtime ranges for early GD, early malloc-f and SPL BSS; added the active early-stack top anchor with growth=down and extent=unknown. Standard post-DRAM relocated GD, simple malloc and stack-top remain in the map as `standard-spl-board-init-r` with `active_in_direct_spl=false`, enforced by checker profile expectations and mutation tests. `spl-bss` is cross-checked against the `spl` stage's ELF-derived `bss_base`/`bss_bytes` metadata.
- tools/check-h700-stage-map.py now checks overlap across both load and runtime ranges. Reuse metadata is accepted only for those range kinds and still requires matching group, distinct phases and non-empty evidence.
- H700 P3 boot contract #44 / run 47989330254 success; stage-map check and mutation suite pass. H700 direct SPL build audit #122 / run 47989330259 success; H700 payload binding #33 / run 47989330272 success.

## 5. Safety / remaining gate

This records the Boot0 saved-state → SPL early malloc sequential reuse and preserves the standard `board_init_r` relocated-allocation geometry as an inactive alternate profile. The current direct-SPL candidate does not execute that relocation path. This does **not** approve the BL33 slot, TOC package buffer, early-stack extent or overall second-stage physical ownership. The active early-stack anchor deliberately remains extent-unknown; stage-map result remains incomplete.

    H700_MEMORY_LAYOUT_APPROVED = false
    candidate_eligible          = false
    hardware_qualified          = false
    bootable                    = false
    installable                 = false
    payload_execution_authorized = false
    DMA                          = disabled

No device action was performed: no card write, power-on, MMIO, FEL, DMA or payload execution.


## 2026-12-09 matched BL31 DE/VE BGR address scan

A targeted word-aligned AArch64 scan of the matched 107,216-byte vendor `monitor.bin` (SHA-256 `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`) found no direct immediate construction or exact literal for DE BGR `0x0300160c` / VE BGR `0x0300169c`, and no unsigned-immediate LDR/STR or ADD-immediate directly expressing offsets `0x60c/0x69c`. The `0x69c` MOVZ hits at `0x4800d96c` and `0x4800db24` form `0x4800069c` image-RAM pointers after their paired MOVK, not peripheral addresses. This does not exclude table-driven or register-offset accesses, nor prove BL31 never programs these gates. Keep gate/reset state unknown; do not infer it from SYS_CFG SRAM selector writes. See [targeted BL31 BGR address scan](../reports/h700-p1-bl31-de-ve-bgr-address-scan-20261209.md).


## 2026-12-09 matched BL31 SYS_CFG selector callgraph trace

The follow-up report is [h700-p1-bl31-syscfg-selector-callgraph-20261209.md](../reports/h700-p1-bl31-syscfg-selector-callgraph-20261209.md).

- `0x48001790` selector-set helper is called at `0x48002998` from function `0x48002878`; that function pointer occurs at file offset `0x16610`.
- `0x480018d8` selector-clear helper is called at `0x48002858` from function `0x480026c4`; that function pointer occurs at file offset `0x16620`.
- Both callback-like functions occur in a pointer block at `0x480165f8`, adjacent to strings mentioning Sunxi System Reset. The block consumer is not closed; reset/PM table interpretation remains provisional, and neither path is classified as cold boot or PSCI suspend/resume.
- The second set helper `0x48001b74` is reached through registered `arm_svc` handler `0x480035d0`, SMC FID `0x8000ff14` → `0x48002438` → `0x48001b74`. BL33's normal post-relocation initcall list contains a client that issues this FID if global `0x4a0000e0` is zero. Its SMC arg1 comes from mutable global `0x4a09d05c`, populated by initcall entry `0x4a00f22c` from `[r9,#0x5c]`; runtime value is unknown. BL31 then performs status checks before the selector stores. This is a conditional cold-boot candidate, not hardware-observed.

A conditional normal cold-boot selector-set path is now identified through BL33's post-relocation initcall and SMC FID `0x8000ff14`; the U-Boot global gate, initcall completion and BL31 status checks prevent claiming the writes actually occurred. The separate first set/clear pointer-block paths remain unclassified. Direct-SPL selector state remains unknown. Do not copy these writes into direct-SPL or infer H700 mux ownership from H616 references.


**Evidence refinement:** the pointer cluster at `0x480165f8` contains values equal to code addresses `0x48002878` and `0x480026c4`, but a full-image exact-value scan found no pointer to the cluster base and no other exact references to those callback addresses; targeted ADRP/ADD scans also found no code reference to the cluster. It is therefore **not a proven dispatch table** and may be unconsumed metadata. Nearby reset strings are not a call edge. This further limits lifecycle classification; keep both paths unknown.


## 2026-12-09 BL33-side SMC FID 0x8000ff14 caller trace

The matched stock U-Boot BL33 contains a real SMC stub for FID `0x8000ff14`: Thumb stub `0x4a03a820` loads the FID and tail-branches through a veneer to A32 `SMC #0` at `0x4a000b5c`. Function `0x4a00f1bc` calls that stub through `0x4a006c48 -> 0x4a006c3c`; it is an entry in the 33-function pointer array at `0x4a09e5e4`. Wrapper `0x4a00f2fc` passes that array to generic initcall runner `0x4a064064`. The wrapper is reached from the normal post-relocation startup continuation: `0x4a000f40` sets LR to relocated `0x4a000f8c`, branches to copy/relocation helper `0x4a00136c`, then resumes at that continuation, which tail-calls `0x4a00f2fc`. Thus this is a normal U-Boot cold-boot initcall path. The individual SMC call is gated by global `0x4a0000e0`: the image-initialized value is zero, and the stub skips the SMC if the runtime value is nonzero. An identified setter writes `0x13`, but its caller reachability is not established. The SMC arg1 is loaded from mutable global `0x4a09d05c` (image-initialized zero); initcall entry `0x4a00f22c` copies `[r9,#0x5c]` into it, and additional setter/store sites exist, so the runtime argument is unknown. Earlier initcalls may also abort the sequence. Therefore the SMC is a statically reachable cold-boot candidate, but actual SMC issuance and the subsequent BL31 selector writes remain conditional and were not observed on hardware. Full report: [BL33 SMC FID 0x8000ff14 initcall trace](../reports/h700-p1-bl33-smc-ff14-initcall-trace-20261209.md).
