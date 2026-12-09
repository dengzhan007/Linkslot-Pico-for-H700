# H700 SPL2 early global-data initialization audit (2026-12-09)

## Executive result

The SPL2's embedded build string identifies it as U-Boot SPL 2026.10. The matching upstream v2026.10 layout confirms `x18+0x10` is `gd->fdt_blob`.

The startup/early-init path visible in the captured SPL2 disassembly does not directly initialize this field. The only direct accesses to `[x18,#0x10]` in the complete disassembly are the two fallback-path loads at `0x2559c` and `0x255b4`. No direct store was found. The normal global-data relocation copies the old value from `0x508d8` to `0x4fcffed0`.

This makes the current static conclusion: **the initial `gd->fdt_blob` value is inherited from pre-SPL2 memory unless an unrecognized aliased/indirect write exists.** Its actual value remains unknown.

## 1. Version and structure identity

The nested SPL2 payload is 49,152 bytes, SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`, and contains:

`U-Boot SPL 2026.10 (Oct 02 2026 - 00:00:00 +0000)`

Upstream v2026.10:
- AArch64 `DECLARE_GLOBAL_DATA_PTR` binds `gd` to `x18`.
- `struct global_data` first fields are `bd` +0x00, `new_gd` +0x08, `fdt_blob` +0x10, `cur_serial_dev` +0x18.
- Those first fields are unconditional and precede the `CONFIG_XPL_BUILD` conditional section.

Sources:
- https://github.com/u-boot/u-boot/blob/v2026.10/include/asm-generic/global_data.h
- https://github.com/u-boot/u-boot/blob/v2026.10/arch/arm/include/asm/global_data.h

## 2. Observed startup sequence

At `0x24ad8–0x24af0`:
- Load stack anchor `0x52a00`.
- `0x25c50` subtracts `0x2138` and aligns down to `0x508c8`.
- Set `sp=x18=0x508c8`.
- `0x25c60` clears `[0x50a08,0x50b40)`; it does not clear the global-data block or `gd->fdt_blob`.
- `0x20460` is then called as the early board-init routine.

The visible `0x20460` body:
1. Calls `0x23358` (a status/handshake polling helper).
2. Clears BSS `[0x30000,0x304f0)` via `0x26ba0`.
3. Calls `0x20440`, `0x26d34`, and early clock initialization `0x2095c`.
4. Performs GPIO/I2C setup through `0x2755c`, `0x2760c), `0x27634`, `0x2763c`.
5. Calls `0x24f78`, `0x25170`, `0x24c2c`, `0x2786c`, and `0x23440`, then branches into `0x24cb8`.

The identified global-data writes in this path target other members (for example `0x24f60` sets `gd->bd` at +0x00; `0x24f78` and `0x25170` set allocator/flag fields). No direct write to +0x10 appears.

The later allocator setup at `0x251a4` performs:
`memcpy(0x4fcffec0, 0x508c8, 0x138)`
so `gd->fdt_blob` at `0x508d8` is copied unchanged to `0x4fcffed0`.

## 3. Relation to upstream fdtdec_setup()

In upstream v2026.10, `spl_common_init()` calls `fdtdec_setup()` only when `CONFIG_IS_ENABLED(OF_REAL)` is enabled. Upstream `fdtdec_setup()` can set `gd->fdt_blob` from a bloblist, an embedded/separate DTB, or a board hook.

That source-level mechanism is not evidence that this vendor SPL2 has it enabled. In the captured SPL2:
- no direct store to `[x18,#0x10]` was found;
- the visible early board-init sequence above contains no identifiable call to `fdtdec_setup()`;
- the captured image has not yet been shown to include/reach the upstream `OF_REAL` setup path.

Do not claim `fdtdec_setup()` populated the field without a binary call-path proof.

Upstream source:
- https://github.com/u-boot/u-boot/blob/v2026.10/common/spl/spl.c
- https://github.com/u-boot/u-boot/blob/v2026.10/lib/fdtdec.c

## 4. Pre-SPL2 memory boundary

Outer Boot0's normal SPL2-selection/handoff path previously audited does not write `0x508d8`. Its temporary stack, explicit trampoline/context copies, SPL2 destination and state marker do not overlap the field.

The field is at an address within the SRAM-C interval described by H616 reference documentation (0x28000–0x57fff), if that map applies to H700. H616 documentation describes SRAM-C as shared/borrowed from VE and DE and switchable to CPU access; it does not establish H700's exact mux semantics or the power-on contents of this address. Outer Boot0's use of SP near `0x57000` shows that the relevant region must be CPU-accessible by that point in the observed path, but accessibility does not imply zero initialization.

The actual producer/value therefore remains at the Boot ROM → outer Boot0 boundary or an earlier unobserved initialization. Boot ROM's H700-specific behavior for clearing/preserving this SRAM-C region is not established by the available evidence.

## 5. Next steps

1. Continue checking whether the outer Boot0 image contains any pre-selector helper or alternate reachable path that can write SRAM-C; the entry stub itself has no generic SRAM clear.
2. Seek H700-specific BROM/SRAM initialization evidence rather than importing H616 behavior as fact.
3. Determine whether the shipped FIT configuration has an `fdt` property. If yes, the no-`fdt` fallback is not selected for that configuration, though the stale field remains an untrusted dormant input.
4. If static evidence cannot establish the field value, use only a narrowly scoped read-only capture at SPL2 entry or after relocation; do not alter the pointer or trigger fallback copying.

## Safety disposition

Read-only static analysis. No hardware access, MMIO, register write, firmware modification, image build/write, SRAM-C paint/canary, DMA, allocator expansion, or payload execution. All P1 memory ownership and safe-paint gates remain closed.
