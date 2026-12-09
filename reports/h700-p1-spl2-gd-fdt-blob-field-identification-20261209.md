# H700 SPL2 x18+0x10 context FDT-pointer field analysis (2026-12-09)

## Executive correction

The earlier reports called address `0x508d0` a “stack slot” because SPL2 sets both `sp` and `x18` to `0x508c0`. That description is inaccurate and is superseded here.

The code uses `x18` in the AArch64 U-Boot global-data register role (`gd`). However, the exact vendor `struct global_data` layout has not been recovered. The pinned U-Boot v2026.10 layout at commit `5508406582f6f7120dce0c4b3059819a41788db2` places `fdt_blob` at +0x10, but the older upstream v2024.10 layout does **not**: there +0x10 is `baudrate`, and `fdt_blob` occurs much later. Therefore the v2026.10 match is a candidate layout, not proof of the vendor field name/offset.

| Offset | Field | Type |
|---:|---|---|
| `+0x00` | `bd` | `struct bd_info *` |
| `+0x08` | `new_gd` | `struct global_data *` |
| `+0x10` | `fdt_blob` | `const void *` |
| `+0x18` | `cur_serial_dev` | `struct udevice *` |

The architecture header explicitly binds AArch64 `gd` to register `x18`. The first four fields remain in this order with or without `CONFIG_XPL_BUILD`; XPL only changes later fields. The observed SPL2 use of `x18` at offsets `+0x20`, `+0x30`, `+0x48`, and later global-data offsets is consistent with a global-data base, not an ordinary stack pointer.

Therefore the safe wording is:

- `x18 = 0x508c0` is used as the SPL2 `gd`/context base under the AArch64 U-Boot register convention.
- `x18+0x10 = 0x508d0` is a context field consumed as an FDT-blob pointer by the no-`fdt` fallback.
- Calling it specifically `gd->fdt_blob` is conditional on the vendor global-data layout matching the newer upstream layout; that has not yet been proven.
- It is not justified to call it a normal stack-local variable merely because `sp` is initialized to the same numeric base.

## SPL2 producer/consumer evidence

The full pinned SPL2 AArch64 disassembly contains these references to `[x18,#0x10]`:

- `0x2559c`: load pointer from `gd->fdt_blob`.
- `0x255b4`: load the same pointer again on the fallback copy path.

No store to `[x18,#0x10]` appears anywhere in the captured SPL2 disassembly.

The SPL2 startup sequence at `0x24ad8–0x24af0` sets `sp=x18=0x508c0`, then calls `0x25c60`. That helper clears only `[x18+0x140, x18+0x278)` (0x138 bytes) and stores allocator metadata at `x18+0x110`; it does not initialize `gd->fdt_blob`. The following `0x20460` board-init call, the allocator setup at `0x251a4`, and the BSS zero loop `[0x30000,0x304f0)` also contain no store to `x18+0x10`.

The no-`fdt` FIT fallback at `0x2559c–0x255d8` treats `gd->fdt_blob` as an FDT pointer, reads the FDT totalsize field at pointer offset `+4`, and copies that many bytes to the computed FDT destination. The consumer is now identified as the U-Boot global-data FDT pointer field.

## What remains unresolved

The FDT-pointer consumer semantics are directly visible in SPL2. The `gd` interpretation is supported by the AArch64 U-Boot register convention and the way `x18` is used throughout the image. But the exact field identity is unresolved: v2026.10 upstream places `fdt_blob` at +0x10, whereas v2024.10 upstream places it elsewhere. The vendor may use a custom/reordered structure or a later U-Boot baseline; neither is proven from this binary alone.

No producer for the context FDT pointer at `x18+0x10` has been found in the captured SPL2 image. The outer Boot0's normal SPL2 selection/copy/handoff path does not target `0x508d0`; it copies SPL2 to `0x20000), uses a trampoline at `0x50000), and context at `0x52000). This does not establish whether DRAM initialization, a prior boot-time memory fill, or an unobserved dynamic write populated the field before SPL2 starts.

The fallback's validity therefore remains unproven. Before dereferencing it, the code should ideally validate the pointer, FDT magic, totalsize bounds, source range and destination non-overlap. The current static trace does not establish that such validation is present on the fallback branch.

## Safety disposition

This correction does not approve the fallback path, any memory range, or any write. It removes an incorrect “stack slot” characterization and reclassifies the question as the initialization and validation of the context FDT pointer at `x18+0x10`; its exact structure field name remains unverified. All P1 memory-layout, ownership, cache/security and safe-paint gates remain closed. No hardware access, MMIO, register write, firmware modification, image build/write, SRAM-C paint/canary, DMA, allocator expansion or payload execution occurred.


## Additional correction — vendor global_data layout is not established

A version cross-check found an important limitation: upstream U-Boot v2026.10 places `fdt_blob` at `global_data+0x10` (after `bd` and `new_gd`), but upstream v2024.10 places `baudrate` at `+0x10` and `fdt_blob` later in the structure. The captured binary filename suggests a 2024-era SPL2, but that filename is not a source revision identifier and the vendor may have backported or reordered fields. Therefore this report no longer claims that `x18+0x10` is definitively named `gd->fdt_blob`. What is proven from the instructions is narrower: AArch64 `x18` is used as a global-data/context base; offset `+0x10` is loaded and consumed as an FDT blob pointer in the fallback; no store to that offset is present in the SPL2 image. The exact field name/layout and upstream vendor source revision remain unresolved.


## Superseding startup-relocation correction (2026-12-09)

The earlier statement that the pointer field was “not initialized in SPL2” needs a precise qualification. SPL2 does not directly write `[x18,#0x10]`, but it relocates global data by copying the initial 0x138-byte context block from `0x508c0` to `0x4fcffec0` via `0x26c08` (memcpy). The earlier memset at `0x25c60` clears `[0x50a00,0x50b38)`, not the old context or its +0x10 field. Thus the later FDT fallback reads the inherited copy of old address `0x508d0` at `0x4fcffed0`. Its initial value/producer remains unresolved. See [SPL2 global-data relocation and FDT-pointer provenance](h700-p1-spl2-gd-relocation-copy-provenance-20261209.md). This explicitly withdraws the intermediate claim that the field was cleared to NULL.


## Superseding field-layout confirmation — embedded SPL2 version is U-Boot 2026.10

The exact 49,152-byte SPL2 payload (SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`) contains the literal build string `U-Boot SPL 2026.10 (Oct 02 2026 - 00:00:00 +0000)`. Upstream U-Boot v2026.10 binds AArch64 `gd` to `x18`; its first four unconditional `global_data` fields are `bd` +0x00, `new_gd` +0x08, `fdt_blob` +0x10 and `cur_serial_dev` +0x18. These fields precede the `CONFIG_XPL_BUILD` conditional block. Therefore the best-supported field identity for this payload is now `gd->fdt_blob` at `x18+0x10`. This supersedes the prior uncertainty based on v2024.10/v2018.05 layouts. Vendor local modifications remain possible, but build identity, AArch64 register convention and the observed FDT-pointer consumer all agree.

The source pointer's producer/value is still unknown. The binary has only the two direct loads at `0x2559c/0x255b4` and no direct store to `[x18,#0x10]`. The normal outer Boot0 path does not target old address `0x508d0`; SPL2 relocates it unchanged. Upstream v2026.10 `fdtdec_setup()` can set `gd->fdt_blob`, but there is no current proof this function is linked or reached in the captured SPL2. See [version/layout confirmation](h700-p1-spl2-gd-fdt-blob-version-layout-confirmation-20261209.md).
