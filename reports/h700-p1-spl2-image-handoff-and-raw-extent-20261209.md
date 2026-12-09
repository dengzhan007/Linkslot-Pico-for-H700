# H700 SPL2 image-info handoff and raw-fallback extent (2026-12-09)

## Scope and pinned input

Read-only analysis of the captured SPL2 image (49,152 bytes; SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`; VMA base `0x20000`). No hardware access, MMIO, writes, firmware changes, image build/write, or payload execution occurred.

## 1. The loader receives a zero-initialized `spl_image_info`

The generic loader loop begins at `0x24fd4`. Before invoking a loader callback:

- `0x25028–0x25034` calls the memory-zero helper `0x26ba0` on `sp+0x90`, length `0x50` (80 bytes).
- `0x250e0–0x250ec` passes this object as the first argument to the selected loader callback.
- The callback table entries are 24-byte records; the loop walks five loader-priority passes and calls each matching record's function pointer at record offset `+0x10`.

The object layout used by the raw fallback matches U-Boot `struct spl_image_info`: `load_addr` at `+0x10`, `entry_point` at `+0x18`, `offset` at `+0x2c`, and `size` at `+0x30`.

Because the complete 80-byte object is zeroed before the callback and `0x24ea0` does not assign `offset`, the raw fallback's `offset` remains zero unless another path changes it. No such write is present in the raw fallback constructor.

## 2. Raw fallback destination and requested size

When the header at `0x49ffffc0` is neither FDT magic nor legacy U-Boot image magic, `0x24f00` calls `0x24ea0`. That constructor writes:

- `load_addr = 0x4a000000`
- `entry_point = 0x4a000000`
- `size = 0x000c0000` (786,432 bytes)
- `os = 0x11` (`IH_OS_U_BOOT`)

The later `0x25c28` read call computes destination from `load_addr - offset + aligned_offset`. Since the image-info object is zeroed and the fallback leaves `offset=0`, the nominal raw image destination begins at `0x4a000000`. The read length is rounded according to the block size; the descriptor obtains block geometry from the card/CSD path, and the adapter at `0x25948` converts bytes to block units using `log2blksz`.

For a 512-byte block size, `0xc0000` is exactly 1,536 blocks and needs no tail padding, giving the conditional nominal destination range `[0x4a000000,0x4a0c0000)`. The caller checks the returned byte count against the declared `size`; a result smaller than 786,432 bytes follows the retry/error path. The static image does not reveal the historical runtime header bytes, so it does not prove that this raw fallback branch ran or that the read completed successfully. The exact source-sector base also remains dependent on runtime loader inputs.

## 3. Final image-info consumer / entry invocation

The generic loader success path at `0x2510c–0x25128` performs the final post-load sequence:

- `0x24e20` — RET stub.
- `0x24e24` — RET stub.
- `0x24e90` — RET stub.
- `0x24f50` — loads the 64-bit value at image-info offset `+0x18` (the `entry_point` field) and invokes it with `blr x0`.

Thus `0x24f50` is the final `spl_image_info` consumer and entry invocation. It is a call-style `blr`, not an unconditional tail branch; if the image entry returns, control falls through to `0x24f60` rather than proving that the new image remained resident or completed boot. No runtime trace establishes whether the raw fallback or FIT path supplied this entry point on the historical device capture.

## 4. Allocator lifetime boundary

The normal SPL2 allocator remains `[0x4fd00000,0x4fe00000)`, initialized at `0x251a4`. The final handoff sequence above contains no allocator teardown, free-list reset, or explicit reclamation of that arena before `blr entry_point`. This is sufficient to reject any claim that the arena is automatically released at the handoff boundary; it is not sufficient to claim every allocation remains live or is referenced by the new image. FIT allocation pointer reachability and exact retained objects still require a separate per-allocation trace.

The 1 MiB SPL2 arena and the conditional raw image destination `[0x4a000000,0x4a0c0000)` are distinct regions and distinct roles. Neither is approved for reuse.

## 5. Safety disposition and remaining work

- Raw fallback `spl_image_info` metadata and zero offset are now statically established.
- The 768 KiB destination range is conditional on the raw fallback branch and successful full read; it is not a historical observed write range.
- The final `entry_point` consumer is identified at `0x24f50`.
- FIT allocation reachability, runtime-selected header branch/source LBA, and post-entry behavior remain open.
- No stage-map change. All P1 memory layout, ownership, cacheability, security and safe-paint gates remain closed. No SRAM-C paint/canary, DMA, allocator expansion, MMIO, register write, firmware modification, image build/write, hardware test, or payload execution occurred.
