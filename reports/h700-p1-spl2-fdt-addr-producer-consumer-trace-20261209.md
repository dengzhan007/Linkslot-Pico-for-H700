# H700 SPL2 FDT address producer/consumer trace (2026-12-09)

## Scope and pinned input

Read-only analysis of the captured SPL2 AArch64 disassembly:

- Payload: 49,152 bytes.
- SHA-256: `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- VMA base: `0x20000`.
- Disassembly: `boot0-primary-spl2-rg35xx-2024.aarch64.disasm` from artifact #16180363655.

No hardware access, MMIO, register writes, firmware modification, image build/write, or payload execution occurred.

## 1. `spl_image_info.fdt_addr` is produced by `0x25548`

The FIT configuration path at `0x257b4–0x25830` first loads the selected primary image with `0x25304`, then calls `0x25548` to resolve/load the FDT associated with the selected configuration.

At entry to `0x25548`:

- `x0` is the outer `spl_image_info`.
- `x1` is the `spl_load_info`.
- `x2` is the selected FIT configuration-node context.
- `x3` is the FDT/FIT parsing context.

The function computes an 8-byte-aligned address immediately after the primary image's declared load range:

`fdt_candidate = (image_info.load_addr + image_info.size + 7) & ~7`

Instruction sequence `0x25574–0x25590` reads `load_addr` at `+0x10`, reads `size` at `+0x30`, adds 7, aligns down with mask `~7`, and saves the result at local `sp+0x50`. The local output `spl_image_info` passed to the FDT component loader has its `load_addr` preseeded with this candidate address (local structure begins at `sp+0x40`, so its `load_addr` is at `sp+0x50`).

The selected configuration's `fdt` property is looked up by `0x251e4` using the literal string at VMA `0x2b0c9` (the NUL-terminated property name `fdt`). If the property is present, the routine resolves the referenced FDT image node and calls `0x25304` to load it, passing the local image-info structure whose fallback `load_addr` is the candidate above. If the `fdt` property lookup fails, the alternate branch copies a blob from the context pointer at `[x18,#0x10]` to the candidate address; its byte count is read from the blob header at `+4`. The precise identity/ownership of this context pointer and the runtime branch are not established by this static trace.

On either successful path, `0x255f0–0x255f8` stores the candidate address into the outer image-info field at `+0x20`. In the pinned U-Boot FIT-enabled layout, this is `spl_image_info.fdt_addr`.

**Static conclusion:** the outer `fdt_addr` is assigned the 8-byte-aligned end of the primary image's declared `load_addr + size` range. The selected FDT component is loaded using that candidate as its default destination when its own `load` property does not override it. The fallback branch copies a context-provided blob to the same candidate. No runtime address is known.

## 2. What this says about the SPL2 arena

The FIT source/parser blob is separately allocated from the SPL2 bump arena `[0x4fd00000,0x4fe00000)`. The FDT candidate is derived from the primary image's load address and declared size, not from the FIT source-buffer pointer or the allocator cursor.

Therefore:

- It is not justified to say that `fdt_addr` necessarily points into the SPL2 arena.
- It is also not justified to say it necessarily points outside the arena; FIT metadata could theoretically place the primary image there, and no runtime values are available.
- The normal expected relationship is adjacent placement: FDT candidate follows the primary image range with 8-byte alignment. Whether that is a safe/non-overlapping arrangement depends on actual FIT load/size values and the component's effective `load` property.

The loader does not store the FIT source-buffer pointer into `spl_image_info.fdt_addr`. This narrows the known handoff pointer relationship, but does not prove that no global/context reference to the source FIT blob survives.

## 3. Handoff consumer and limits

The generic success path invokes `0x24f50`, which loads `entry_point` from image-info `+0x18` and calls it with `blr`. The post-load helpers `0x24e20`, `0x24e24`, and `0x24e90` are single-instruction RET stubs in this captured SPL2.

No function in this generic handoff sequence dereferences `fdt_addr` directly. The value is populated for the next-stage entry to consume. The exact next-stage consumer is outside this SPL2 control-flow segment and requires tracing the loaded image's own startup code/runtime arguments.

## 4. Remaining unknowns

- Actual FIT configuration selected at runtime.
- Primary image's actual `load`, `size`, and `entry` values.
- Whether the selected configuration contains an `fdt` property and whether the referenced FDT image has its own `load` property.
- Identity and lifetime of the alternate-branch source pointer `[x18,#0x10]).
- Whether the computed candidate overlaps another image, SPL2 arena, stack, or reserved region on the actual device.
- Whether any global parser context retains the FIT source-buffer pointer after the loader returns.
- Exact next-stage code that consumes `fdt_addr`.

## 5. Safety disposition

No stage-map update or range approval. The formula is now known, but all operands are runtime metadata. The SPL2 arena, image destination, FDT destination, and other stage memory must remain excluded from reuse until actual values and lifetimes are proven. All P1 memory-layout/ownership/cache/security/safe-paint gates remain closed. No SRAM-C paint/canary, DMA, allocator expansion, MMIO, register write, firmware modification, image build/write, hardware test, or payload execution occurred.


## Additional finding — alternate FDT source pointer is not initialized in the captured SPL2 path

The SPL2 entry stack setup at `0x24ad8–0x24aec` derives `x18 from the fixed initial stack value `0x52a00` by subtracting `0x2138 and aligning to 16 bytes. The stack/context clear helper `0x25c60` clears only the region beginning at `x18+0x140` for `0x138` bytes. A full-image scan of the captured SPL2 disassembly finds no store to `[x18,#0x10]`; its value is read at `0x2559c/0x255b4` only on the alternate branch where the selected configuration's `fdt` property lookup fails. That branch treats the value as a pointer to a blob, reads its header size at `+4`, and copies it to the computed FDT candidate.

This does **not** prove the pointer is uninitialized at runtime: earlier Boot0 code or inherited stack contents could have populated that address before SPL2 entry. It does establish that the pinned SPL2 image itself does not initialize or validate that pointer in the reviewed path. The no-`fdt` fallback is therefore an unresolved input-provenance and bounds-validation issue, not a proven safe copy. Do not treat it as a confirmed valid source buffer or infer its extent beyond the size field read from the pointed-to blob.

Also, when a referenced FDT image is loaded, the local `spl_image_info` passed to `0x25304` has `load_addr` preseeded at local `sp+0x50`; the component loader may replace that field with the FIT node's explicit `load` property. The caller then copies this resulting field into the outer `fdt_addr`. Thus the stored `fdt_addr` reflects the actual selected component load address when that property overrides the candidate, rather than unconditionally retaining the original candidate.


## Superseding correction — fallback trigger is any negative FDT-node lookup

The fallback is not limited to an absent `fdt` property. The binary at `0x25598` tests bit 31 of the `0x251e4` helper return: non-negative goes to FIT FDT load at `0x255d4`; negative falls through to `gd->fdt_blob` at `0x2559c`. Matching U-Boot v2026.10 `spl_fit.c` shows negative results can include missing property, malformed property, no string for the requested index, or unresolved named image node. If inherited `gd->fdt_blob` is non-NULL, SPL2 reads its totalsize and copies it without visible pointer/range/magic/length/overlap validation. This widens the potential fallback trigger set. The actual FIT payload/configuration from boot partition p4 is not present in the reports artifacts, so stock reachability remains unknown. See [FDT fallback trigger semantics](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-fdt-fallback-trigger-semantics-20261209.md).
