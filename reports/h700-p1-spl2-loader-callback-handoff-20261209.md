# H700 SPL2 image-loader callback and handoff boundary (2026-12-09)

## Scope and pinned input

Read-only continuation of the SPL2 allocator / raw U-Boot fallback audit. Input is the captured SPL2 component:

- Size: 49,152 bytes.
- SHA-256: `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- Runtime VMA base: `0x20000`.
- eGON entry: `0x20060`.

No device execution, media access, MMIO, firmware write, image build/write, or payload execution was performed.

## 1. Image-processing path uses runtime indirect callbacks

The parser/loader sequence around `0x25b50` reads the candidate header from `0x49ffffc0`, tests FDT magic, and then dispatches through function pointers loaded from runtime objects:

- `0x25b2c` obtains an object through `0x29904` (which returns its input pointer plus `0xd8`), then reads the callback pointer at object offset `+0x20`.
- `0x25b78` invokes that callback with `blr x4`, passing a stack-resident request descriptor, computed alignment/length values, and the header pointer.
- In the non-FIT/header fallback continuation, `0x25c28` invokes the same callback slot again. Its arguments include a destination-like address calculated from fields in the runtime object and the parsed image offset/size.

The callback target is not a fixed direct call in the disassembly. The captured binary's strings include `load_simple_fit`, `spl_load_simple_fit`, `mmc_load_image_raw_sector`, and MMC block-read diagnostics, confirming FIT and MMC loader code is present. These strings do not by themselves identify the runtime callback target or prove which loader was selected.

## 2. What this does and does not prove about 0x4a000000

The previously identified raw-U-Boot fallback constructor at `0x24ea0` fills a `spl_image_info`-compatible descriptor with:

- `load_addr = entry_point = 0x4a000000`;
- `size = 0xc0000`;
- `os = IH_OS_U_BOOT`.

This is descriptor metadata. The callback dispatch above shows that subsequent loading is mediated by runtime function pointers, but the current static pass has not resolved their concrete target, its exact read/write loop, the actual byte count, or the selected runtime image branch. In particular, no instruction-level proof has yet been established that `0xc0000` bytes are copied to `0x4a000000`, nor that any specific smaller extent is copied there.

The FIT path enters `0x25670` after FDT magic matches. The legacy U-Boot magic path returns `-EINVAL` in this code path. Only when both FDT and legacy magic comparisons mismatch does the raw U-Boot descriptor get constructed. The actual bytes at `0x49ffffc0` in the historic device capture are not available as a runtime memory snapshot, so the selected branch remains unknown.

## 3. 0x4fd00000 allocator lifetime remains unresolved

The normal SPL2 allocator remains `[0x4fd00000, 0x4fe00000)`, initialized by `0x251a4`. FIT processing calls the allocator through `0x25600`, which zero-fills successful allocations. This proves allocations occur on the FIT processing path, but does not establish whether every allocation is temporary, whether any pointer is retained in the final image descriptor/handoff data, or whether those objects remain referenced after the next stage begins.

Do not mark the allocator arena reusable at handoff until its retained-pointer graph and cleanup/lifetime are resolved.

## 4. Next bounded host-only steps

1. Resolve the runtime callback object and its function pointer from the captured SPL2 data structures; identify whether the target is the MMC block-read adapter or another loader.
2. Trace the callback implementation's source offset, destination address, and exact byte count for both FIT and raw-U-Boot branches.
3. Find the caller that consumes the completed `spl_image_info` and identify the final branch/entry handoff.
4. Trace all FIT allocations from `0x25600` and determine which pointers remain reachable at handoff.
5. Keep `[0x4a000000, 0x4a0c0000)` and `[0x4fd00000, 0x4fe00000)` out of any safe-reuse claim until those steps are complete.

## 5. Safety disposition

No stage-map range was changed. No allocator expansion, SRAM-C paint/canary, DMA, MMIO, register write, firmware modification, image build/write, hardware test, or payload execution occurred.

`H700_MEMORY_LAYOUT_APPROVED=false`; `NO_SAFE_PAINT_RANGE_PROVEN`; all P1 memory-ownership safety gates remain closed.


## Correction — 2026-12-09 read callback resolution

The earlier wording that described the callback as being read from object offset `+0x20` was incorrect. `+0x20` supplies the block-length field. The actual `spl_load_info.read` callback is the fixed local function `0x25948`, paired with the block descriptor as `priv`. It converts byte offsets/counts to block units and invokes the descriptor's `block_read` pointer at `priv+0x88`; the descriptor-construction path initializes that pointer to `0x28470`. See [the corrected callback-chain report](h700-p1-spl2-read-callback-chain-correction-20261209.md). This resolves the immediate callback target as a block-device read path, but not the selected physical device, final controller implementation, historical header branch, or actual copied byte extent.
