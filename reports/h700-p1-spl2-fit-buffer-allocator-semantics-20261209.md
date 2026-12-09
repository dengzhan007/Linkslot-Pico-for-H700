# H700 SPL2 FIT-buffer allocator semantics correction (2026-12-09)

## Scope and pinned input

Read-only analysis of SPL2 (49,152 bytes; SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`; VMA `0x20000`). This report corrects the earlier statement that helper `0x25600` zero-fills allocations.

## 1. `0x25600` is a non-zeroing aligned allocation wrapper

The instructions at `0x25600–0x25660`:

- Multiply `w1 * w2` to obtain the requested byte count.
- Round that count up to a 64-byte multiple.
- Call `0x26088`, which rearranges arguments and tail-calls the bump allocator `0x26018`.
- Return the allocation pointer directly on success.

There is no memset/zero-fill call on the successful path. At the FIT loader call site `0x256e4`, the arguments are `count = aligned FIT totalsize`, `element_size = 1`; this allocates a 64-byte-rounded buffer from the normal SPL2 arena. The loader then calls the `spl_load_info.read` callback at `0x25728` with that buffer as destination and the FIT source offset/length. The returned value is checked only for zero at `0x2572c`; this call site does not explicitly compare a positive returned byte count with the requested length.

## 2. Zeroing is performed by a separate helper, `0x26098`

The distinct helper at `0x26098` multiplies its two size arguments, calls `0x26080` (which requests allocation through `0x26018`), and, if allocation succeeds, calls `0x26ba0` with fill value zero and the exact byte count. This is the calloc-like path. It is not called by `0x25600`.

Therefore the previous statement that `0x25600` zero-fills its result was incorrect. The distinction matters: the FIT blob buffer is expected to be populated by the block-read callback, not pre-zeroed by the allocator.

## 3. Lifetime and safety implications

The normal SPL2 bump allocator remains `[0x4fd00000,0x4fe00000)`. `0x25600` advances this allocator and has no individual free path. The final image handoff at `0x24f50` contains no allocator reset/teardown. This proves the arena is not automatically reclaimed at handoff, but does not prove the FIT blob remains referenced after parsing or that every allocation remains live. FIT payload destinations and retained metadata pointers require a separate reachability trace.

No stage-map change. No SRAM-C paint/canary, DMA, allocator expansion, MMIO, register write, firmware modification, image build/write, hardware test, or payload execution occurred. All P1 memory-ownership gates remain closed.
