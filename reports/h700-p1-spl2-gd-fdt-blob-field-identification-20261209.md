# H700 SPL2 x18+0x10 field identification: gd->fdt_blob (2026-12-09)

## Executive correction

The earlier reports called address `0x508d8` a “stack slot” because SPL2 sets both `sp` and `x18` to `0x508c8`. That description is inaccurate and is superseded here.

The code uses `x18` as the U-Boot global-data pointer (`gd`) on AArch64. Under the pinned U-Boot v2026.10 layout at commit `5508406582f6f7120dce0c4b3059819a41788db2`, the first fields of `struct global_data` are:

| Offset | Field | Type |
|---:|---|---|
| `+0x00` | `bd` | `struct bd_info *` |
| `+0x08` | `new_gd` | `struct global_data *` |
| `+0x10` | `fdt_blob` | `const void *` |
| `+0x18` | `cur_serial_dev` | `struct udevice *` |

The architecture header explicitly binds AArch64 `gd` to register `x18`. The first four fields remain in this order with or without `CONFIG_XPL_BUILD`; XPL only changes later fields. The observed SPL2 use of `x18` at offsets `+0x20`, `+0x30`, `+0x48`, and later global-data offsets is consistent with a global-data base, not an ordinary stack pointer.

Therefore:

- `x18 = 0x508c8` is the SPL2 global-data base.
- `x18+0x10 = 0x508d8` is the `gd->fdt_blob` field.
- It is **not** a stack-local variable or a normal stack slot.
- `sp` is also initialized to `0x508c8`, but that register alias does not change the semantic identity of `x18+0x10`.

## SPL2 producer/consumer evidence

The full pinned SPL2 AArch64 disassembly contains these references to `[x18,#0x10]`:

- `0x2559c`: load pointer from `gd->fdt_blob`.
- `0x255b4`: load the same pointer again on the fallback copy path.

No store to `[x18,#0x10]` appears anywhere in the captured SPL2 disassembly.

The SPL2 startup sequence at `0x24ad8–0x24af0` sets `sp=x18=0x508c8`, then calls `0x25c60`. That helper clears only `[x18+0x140, x18+0x278)` (0x138 bytes) and stores allocator metadata at `x18+0x110`; it does not initialize `gd->fdt_blob`. The following `0x20460` board-init call, the allocator setup at `0x251a4`, and the BSS zero loop `[0x30000,0x304f0)` also contain no store to `x18+0x10`.

The no-`fdt` FIT fallback at `0x2559c–0x255d8` treats `gd->fdt_blob` as an FDT pointer, reads the FDT totalsize field at pointer offset `+4`, and copies that many bytes to the computed FDT destination. The consumer is now identified as the U-Boot global-data FDT pointer field.

## What remains unresolved

The field identity is strongly supported by the register convention, exact initial global-data field offsets in the pinned U-Boot header, and its consumer semantics. The vendor SPL2 may be based on a different U-Boot revision/configuration, so this is a structure-layout match, not a claim that the exact vendor source revision has been recovered.

No producer for `gd->fdt_blob` has been found in the captured SPL2 image. The outer Boot0's normal SPL2 selection/copy/handoff path does not target `0x508d8`; it copies SPL2 to `0x20000), uses a trampoline at `0x50000), and context at `0x52000). This does not establish whether DRAM initialization, a prior boot-time memory fill, or an unobserved dynamic write populated the field before SPL2 starts.

The fallback's validity therefore remains unproven. Before dereferencing it, the code should ideally validate the pointer, FDT magic, totalsize bounds, source range and destination non-overlap. The current static trace does not establish that such validation is present on the fallback branch.

## Safety disposition

This correction does not approve the fallback path, any memory range, or any write. It removes an incorrect “stack slot” characterization and reclassifies the question as the initialization and validation of `gd->fdt_blob`. All P1 memory-layout, ownership, cache/security and safe-paint gates remain closed. No hardware access, MMIO, register write, firmware modification, image build/write, SRAM-C paint/canary, DMA, allocator expansion or payload execution occurred.
