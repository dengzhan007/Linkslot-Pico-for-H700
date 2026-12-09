# H700 SPL2 FIT source-buffer and image-destination trace (2026-12-09)

## Scope and input

Read-only trace of the pinned captured SPL2 AArch64 disassembly:

- SPL2 payload: 49,152 bytes.
- SHA-256: `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- Runtime VMA base: `0x20000`.
- Disassembly source: `boot0-primary-spl2-rg35xx-2024.aarch64.disasm` from artifact #16180363655.

No device I/O, MMIO, register writes, firmware modification, image build/write, or payload execution occurred.

## 1. FIT source buffer is allocated from the SPL2 arena

The FDT/FIT path starts at `0x25670` after the header magic check at `0x25b94`.

- `0x25698–0x256a4` reads and byte-swaps FDT header `totalsize` at offset `+4), then rounds it to a 4-byte boundary.
- `0x256b8–0x256dc` rounds the required read length up to the block size from the SPL block descriptor.
- `0x256e4` calls `0x25600` with the block-aligned byte count and element size 1.
- `0x25600` rounds the allocation request up to 64 bytes and calls the normal bump allocator through `0x26088` / `0x26018`.
- `0x25714–0x2572c` passes the returned pointer as the read destination and the FIT source offset/length to `spl_load_info.read`.

Therefore the FIT source blob occupies a 64-byte-rounded allocation in the normal SPL2 arena `[0x4fd00000,0x4fe00000)`. Its exact address and size depend on preceding arena allocations and runtime FDT `totalsize`/block size. This allocation is not zero-filled by `0x25600`; the block-read callback populates it.

At `0x2572c`, the FIT source read result is tested for zero/nonzero, not compared at that call site against the requested length. Parsing proceeds only for a nonzero return. This is distinct from the component-read path below, which explicitly checks the returned byte count against its requested length.

## 2. FIT component destinations are separate from the FIT source blob

The FIT parser processes image-node properties and calls `0x25304` for a selected component. The property-name strings in the pinned SPL2 image identify the fields read by the helper chain: `load` (`0x25d18`), `entry` (`0x25d28`), `data-offset` (`0x25d88`), `data-position` (`0x25dd0`), and `data-size` (`0x25e18`). The component routine:

- Parses the image-node metadata through helpers including `0x25d18`, `0x25dd0`, `0x25d88`, and `0x25e18`.
- Reads the FIT-node `load` property into its local destination field. If that property is absent, it falls back to an already-populated image-info `load_addr` at `image_info+0x10`; if neither is available, it reports that there is no load address/buffer. It also reads the FIT-node `entry` property and stores the selected entry point at `image_info+0x18`.
- Validates arithmetic/overflow and caps the aligned component size at `0x08000000` (128 MiB).
- Rounds the working destination up to the next 64-byte boundary to support aligned block reads, then calls the block-read callback with the component source offset, aligned length, and that working destination.
- Checks that the callback return is at least the requested component length. It then uses the memory-move helper `0x26c74` to place the component at the exact image address, accounting for the leading alignment displacement.

Thus the FIT blob buffer is a parser/source buffer in the SPL2 arena; component payload reads are directed to distinct FIT/image-info-derived destinations. The component destination is not inherently `0x4fd00000` and is not inherently `0x4a000000`. Its concrete runtime address depends on the selected FIT node and its metadata.

## 3. Image-info fields and handoff relationship

The component path writes image-info fields including:

- `+0x10`: load address used by the component loader.
- `+0x18`: entry point derived from image metadata.
- `+0x20`: `fdt_addr` in the pinned U-Boot `spl_image_info` layout when FIT loading is enabled; this field is written by the SPL2 FIT/OS loader path. It is not a generic image-pointer field.

The generic loader success path later passes this image-info object through the post-load helpers and invokes the 64-bit entry point loaded from `+0x18` at `0x24f50` using `blr`.

The static code proves the pointer fields are populated and consumed, but the exact values for a particular device boot cannot be recovered without the runtime FIT blob and branch-selection evidence. In particular, no claim is made that the FIT payloads land in the 1 MiB SPL2 arena, or that they land at `0x4a000000`.

## 4. Lifetime implications

The FIT source buffer is allocated from the monotonic SPL2 arena and no individual free is visible in this loader path. The final handoff path has no allocator teardown/reset. This means the arena is not automatically reclaimed at the handoff boundary.

However, the source FIT blob is used as parser input, and this trace does not establish that the final entry point or any retained image metadata still references the FIT blob after parsing. Conversely, FIT payloads may be loaded to external addresses specified by metadata and are not evidence that the source blob itself is retained. Exact post-parse reachability requires tracing every stored image-info pointer and the final entry's use of them.

## 5. Corrections and remaining unknowns

- Confirms `0x25600` is non-zeroing and distinct from calloc-like helper `0x26098`.
- Separates the FIT source allocation in the SPL2 arena from FIT component destination addresses.
- FIT source read call site checks nonzero return; component read checks returned bytes against requested length.
- Runtime FIT contents, selected configuration/image nodes, actual `load`/entry values, exact source offsets, and final pointer reachability remain unknown.
- The raw fallback path remains separate: it constructs `load_addr=entry_point=0x4a000000`, `size=0xc0000`, with zero-initialized `offset=0` if selected.

No stage-map change. The FIT source allocation is a proven SPL2 arena actor, but no exact live interval beyond the loader/handoff boundary is inferred. All P1 memory layout/ownership/cache/security/safe-paint gates remain closed. No SRAM-C paint/canary, DMA, allocator expansion, MMIO, register write, firmware modification, image build/write, hardware test, or payload execution was authorized or performed.


## Correction — component working destination alignment (2026-12-09)

The prior wording said the working destination was rounded down. That was incorrect. Instructions `0x2549c–0x254a8` load the FIT-derived destination, add `0x3f`, and mask with `~0x3f`, which rounds the working read destination **up** to a 64-byte boundary. After the aligned read, `0x26c74` moves the component bytes to the exact image address, accounting for the leading displacement. No runtime destination value is inferred. This correction changes no ownership or safety conclusion.


## Correction — `spl_image_info+0x20` field identity (2026-12-09)

The earlier label “image pointer” for offset `+0x20` was incorrect. In the pinned U-Boot v2026.10 `include/spl.h` layout at commit `5508406582f6f7120dce0c4b3059819a41788db2`, when FIT loading is enabled, `+0x20` is `fdt_addr`. The following fields are `boot_device` at `+0x28`, `offset` at `+0x2c`, and `size` at `+0x30`. The report now names `+0x20` as `fdt_addr`; its concrete runtime value and use remain to be established. This correction changes no ownership or safety conclusion.
