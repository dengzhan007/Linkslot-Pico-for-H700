# H700 SPL2 FIT source-buffer pointer lifetime audit (2026-12-09)

## Scope and pinned input

Read-only control-flow and dataflow trace of the captured stock SPL2 AArch64 image:

- SPL2 size: 49,152 B.
- SHA-256: `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- Runtime VMA base: `0x20000`.
- Disassembly: artifact #16180363655, `boot0-primary-spl2-rg35xx-2024.aarch64.disasm`.
- Related prior traces: FIT source-buffer and image-destination trace; image-info/raw-extent trace; FIT allocator-semantics correction.

No device access, MMIO, media read/write, firmware modification, image build/write, or payload execution occurred.

## 1. FIT source pointer and parser lifetime

The FIT path allocates its source blob through `0x25670 → 0x25600 → 0x26088 → 0x26018`. The allocation is a 64-byte-rounded bump allocation in `[0x4fd00000,0x4fe00000)`; the block-read callback populates it. In `0x25670`, the source pointer is retained in callee-saved `x24` and in a local stack slot `[sp,#104]` while the FIT header, configuration, image nodes and properties are parsed.

The parser uses the source pointer for metadata lookup and passes it to component parsing. Component payload reads are separate: `0x25304` resolves FIT `load`/`entry`/data properties, reads component bytes through the block callback into a 64-byte-aligned working destination, checks the returned byte count, then moves bytes to the exact FIT load address. The FIT source allocation is therefore a parser/source buffer, not inherently a component destination.

Within the captured `0x25670` control flow, the FIT source pointer is not stored into the `spl_image_info` object or a global. The pointer save at `[sp,#104]` is local to the parser frame. The image-info fields populated by component loading are distinct:
- `+0x10`: component `load_addr`;
- `+0x18`: component `entry_point`;
- `+0x20`: `fdt_addr` in the pinned U-Boot v2026.10 `struct spl_image_info` layout, not the FIT source pointer.

The FDT-specific path may populate `fdt_addr` from a component destination or the SPL2 `gd->fdt_blob` fallback. No runtime value is established here.

## 2. Last software use and handoff

The caller at `0x25bb8` invokes the FIT parser `0x25670`; on success it resumes at `0x25bbc`. After that return, the generic loader uses the stack-local `spl_image_info` object for its post-load sequence. The only helpers called before entry are:
- `0x24e20`: RET stub;
- `0x24e24`: RET stub;
- `0x24e90`: RET stub;
- `0x24f50`: loads `image_info+0x18` and invokes that entry with `blr`.

The generic loader does not read `image_info+0x20` after the callback returns, and the FIT source pointer is not passed as an entry argument or retained in the image-info fields. Thus the captured SPL2 software path has a **bounded last known SPL2 reader** for the FIT source buffer: it is the FIT parser and its helpers, before the selected image entry is invoked.

This is a software pointer-reachability result for the captured SPL2 binary only. It does not prove that the destination image, another firmware stage, secure world, another CPU, a bus master, or the entered image cannot independently access the same physical address.

## 3. Allocation is not reclaimed

The arena is monotonic. The successful `0x25600` path does not zero-fill or free the allocation; `0x26018` advances the arena cursor. The final loader path contains no allocator teardown, cursor reset, free-list reconstruction or explicit owner-transfer before `blr entry_point`.

Therefore:
- the FIT source buffer has no surviving pointer found in the SPL2 loader's image-info handoff;
- the allocation remains consumed in the SPL2 bump-arena accounting at handoff;
- the physical bytes are not cleared or formally released;
- no safe reuse or ownership approval follows from the software last-use result.

This distinction is important: **last software read is not physical owner transfer**.

## 4. P1 disposition

- Stock SPL2's normal allocator remains `[0x4fd00000,0x4fe00000)`, profile `stock-spl2-clean-cold`.
- The current project direct-SPL profile does not execute this SPL2 allocator path; the stage map correctly keeps `spl2-malloc-simple` inactive in direct-SPL.
- No new stage-map range or overlap declaration is required: this report refines the existing SPL2 allocator's source-buffer reader/lifetime only.
- The conditional raw U-Boot fallback at `[0x4a000000,0x4a0c0000)` remains a separate path and is not evidence that the FIT source buffer is loaded there.

`H700_MEMORY_LAYOUT_APPROVED=false`; `NO_SAFE_PAINT_RANGE_PROVEN`; DMA and allocator expansion remain disabled. No SRAM-C paint/canary, MMIO, register write, media write, hardware test, firmware modification, or payload execution was performed.
