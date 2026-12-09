# H700 SPL2 `gd->fdt_blob` fallback pointer provenance audit (2026-12-09)

## Scope and pinned input

Read-only disassembly audit of the same captured stock SPL2 image:

- Size: 49,152 B.
- SHA-256: `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- Runtime VMA base: `0x20000`.
- Disassembly artifact: #16180363655, `boot0-primary-spl2-rg35xx-2024.aarch64.disasm`.

No device access, MMIO, media operation, firmware modification, image build/write, or payload execution occurred.

## 1. Context base and initialization boundary

The SPL2 continuation at `0x24ad8` loads stack top `0x52a00`, then calls `0x25c50`. That helper subtracts `0x2138` and aligns down to 16 bytes, yielding context base `0x508c0`. The caller sets both `sp` and `x18` to this address.

The initialization helper `0x25c60` is called with the initial context base `x18=0x508c0`. It computes `x18+0x140` and zeroes `0x138` bytes, i.e. `[0x50a00,0x50b38)`. It does **not** clear the first 0x140 bytes, including the old-context field at `0x508d0`.

The subsequent allocator/GD setup at `0x251a4` sets allocator fields in the old context, chooses new GD base `0x4fcffec0` (arena base `0x4fd00000 - 0x140`), and calls `0x26c08` as a copy with destination `0x4fcffec0`, source `0x508c0`, length `0x138`. It returns the new base; the caller then switches `x18` to `0x4fcffec0`. Consequently the FIT fallback's later `[x18,#0x10]` load reads `0x4fcffed0`, whose value was copied from the pre-existing old-context word at `0x508d0`.

## 2. `gd->fdt_blob` access

The FIT/FDT component fallback at `0x25548` first attempts the selected FDT image-node path. On a negative result from helper `0x251e4`, it:
- loads the pointer from the new `gd->fdt_blob` field `[x18,#0x10]` at `0x2559c` (field address `0x4fcffed0`);
- checks only whether that pointer is zero at `0x255a0`;
- if nonzero, reads the FDT totalsize word at pointer+4 at `0x255a4`;
- reloads the same pointer at `0x255b4` and passes it with the totalsize to memory-copy helper `0x26c08` at `0x255b8`.

The value is not produced by the new-context initialization: it is copied from the old context word `0x508d0` by the 0x138-byte bulk copy in `0x251a4`. No direct assignment to old-context `+0x10` was found in the SPL2 image. Thus the SPL2 binary **propagates an inherited pointer value** into the new GD; it does not establish who first populated `0x508d0`.

## 3. Provenance and validation limits

The captured SPL2 therefore **copies and consumes but does not establish the original producer** of `gd->fdt_blob`. The pointer value originates in the pre-existing old-context word at `0x508d0`, is copied to `0x4fcffed0`, and is then consumed by the FDT fallback. Whether outer Boot0, an earlier loader, or stale DRAM first populated `0x508d0` remains UNKNOWN. The copy and context setup are not proof that the pointer is valid.

The fallback has a null check and reads totalsize from the supplied pointer. This trace did not find a pointer-range check against a known DRAM interval or an independent bound on the copied totalsize before `0x26c08`. Do not infer that a non-null pointer is valid, that the fallback is reached on stock cold boot, or that a copy actually occurs. The helper `0x251e4` can return negative for more than one parse/lookup failure, so the trigger is broader than a proven absent-`fdt` property.

This is a bounded static finding for the captured SPL2 image. The upstream source layout identifies the field, but the exact producer in outer Boot0, prior loader context, or any runtime initialization remains unresolved.

## 4. P1 disposition

- The FIT source-buffer last-use result remains as documented in the companion [pointer-lifetime report](h700-p1-spl2-fit-source-pointer-lifetime-20261209.md).
- `gd->fdt_blob` fallback provenance remains UNKNOWN; no new stage-map range or owner declaration follows.
- This is stock SPL2 profile evidence only. The current project direct-SPL candidate does not execute this SPL2 fallback path.
- Do not synthesize, seed, clear or probe this pointer; do not add an MMIO probe or alter the image to test it.

`H700_MEMORY_LAYOUT_APPROVED=false`; `NO_SAFE_PAINT_RANGE_PROVEN`; DMA and allocator expansion remain disabled. No hardware or safety gate changes.
