# H700 Boot0 → SPL2 FDT fallback stack-slot provenance (2026-12-09)

## Scope and pinned inputs

Read-only cross-stage trace using the stock RG34XX Boot0/SPL2 capture bundle:

- Boot0/SPL2 artifact: #16180363655, `rg34xx-stock-boot0-spl2-toc1-disassembly`.
- SPL2 raw: 49,152 bytes, SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`, VMA `0x20000`.
- Inner Boot0 AArch32 ARM/Thumb disassembly from the same capture.
- SPL2 AArch64 disassembly from the same capture.

No device access, MMIO, writes, firmware modification, image build/write, or payload execution occurred.

## 1. SPL2 stack and suspect slot: exact arithmetic

SPL2 entry setup at `0x24ad8–0x24aec`:

- Loads stack anchor `0x52a00` from literal at `0x24b40`.
- Calls `0x25c50`, which subtracts `0x2138` (8504 bytes) and aligns down to 16 bytes.
- Sets both `sp` and `x18` to the returned value.

Therefore:

- `x18 = (0x52a00 - 0x2138) & ~0xf = 0x508c0` (the final 16-byte alignment is material).
- The alternate FDT source slot `[x18,#0x10]` is address `0x508d0`.

At `0x25c60`, SPL2 clears only `[x18+0x140, x18+0x278)` (0x138 bytes) and stores the allocator metadata pointer at `[x18+0x110]`. This does not clear `[x18+0x10]`. A scan of the complete pinned SPL2 disassembly found no store to `[x18,#0x10]`; the slot is read only in the no-`fdt` fallback at `0x2559c/0x255b4`.

## 2. Inner Boot0 stack evidence

The inner Boot0 AArch32 entry at `0x21304` switches to SVC mode and sets `sp=0x58000` at `0x21334`, before calling its Thumb main routine at `0x2addc`.

The FDT fallback slot `0x508d0` is therefore `0x58000 - 0x508d0 = 0x7730` (30,512 bytes) below that initial Boot0 stack pointer. The reviewed Thumb disassembly's largest single explicit stack subtraction is 980 bytes (at `0x255b4`); other visible frame allocations are smaller. This is only per-function frame evidence, not a proven whole-call-chain stack high-water mark.

The Boot0 startup clears its own BSS range `[0x2e1a8,0x2e810)` at `0x21340–0x21358`; that range does not include `0x508d0`. A literal/address scan of the reviewed inner Boot0 ARM/Thumb disassembly found no direct reference to `0x508d0` or `0x508c0`.

## 3. What can and cannot be concluded

Supported:

- SPL2 does not initialize or clear the no-`fdt` source slot itself.
- The slot is in SPL2's newly selected stack/context area at `0x508d0`.
- Inner Boot0's initial SVC stack pointer is `0x58000`; the slot is 30,512 bytes below it.
- Boot0's identified BSS clear does not initialize this slot.
- No direct absolute reference to this slot was found in the reviewed Boot0 disassembly.

Not proven:

- That Boot0 never writes the slot indirectly, through a deep/nested stack path, dynamic pointer, DMA, or a memory-clear/copy range.
- The full Boot0 stack high-water mark and whether any exceptional path could reach this address.
- The exact Boot0-to-SPL2 transfer call and whether intervening code writes or preserves this area.
- The runtime contents of `0x508d0`, whether the no-`fdt` fallback is selected, or whether the pointer/size pair is valid.

Thus the earlier possibility that Boot0 or inherited memory could have populated the pointer remains logically possible, but this capture provides no positive evidence that it did. The 30.5 KiB separation from Boot0's initial stack and absence of direct references make ordinary Boot0 stack reuse an unsupported explanation unless a deeper call-chain high-water or dynamic write is demonstrated.

## 4. Next bounded static work

1. Trace the exact inner-Boot0 image-load/entry handoff and identify any memory clear/copy ranges that could include `0x508d0`.
2. Bound the Boot0 call-chain stack high-water on paths leading to the next-stage transfer, rather than relying on single-frame sizes.
3. Inspect the primary/secondary Boot0 selection and confirm which inner image executes on the captured cold-boot path.
4. If no producer is found, classify the no-`fdt` path as consuming an unproven inherited pointer. Do not infer a valid FDT source.

## 5. Safety disposition

No stage-map change or range approval. The alternate FDT source remains untrusted/unproven. All P1 memory-layout, ownership, cacheability, security, and safe-paint gates remain closed. No SRAM-C paint/canary, DMA, allocator expansion, MMIO, register write, firmware modification, image build/write, hardware test, or payload execution occurred.


## Superseding correction — this is `gd->fdt_blob`, not a stack slot

The prior “stack slot” terminology is incorrect. SPL2 uses `x18` as U-Boot AArch64 global-data pointer (`gd`); the pinned U-Boot v2026.10 `struct global_data` layout has `bd` at +0x00, `new_gd` at +0x08, and `fdt_blob` at +0x10. Thus `x18=0x508c0) is the gd base and `0x508d0` is `gd->fdt_blob`. `sp` happens to be initialized to the same numeric base, but this does not make the field a stack local. SPL2 reads `[x18,#0x10]` at `0x2559c/0x255b4` and no store to that field appears in the captured SPL2 image. The fallback interprets it as an FDT pointer, reads totalsize at +4, and copies that many bytes. Its producer and validation remain unresolved. See [SPL2 gd->fdt_blob field identification](h700-p1-spl2-gd-fdt-blob-field-identification-20261209.md). This supersedes the report's earlier stack-slot wording and the cross-image inner-Boot0 stack-distance interpretation.


## Further correction — do not treat the +0x10 field name as proven

The previous note correctly superseded the “stack slot” label, but it overstated the exact structure field identity. Upstream U-Boot v2026.10 has `global_data.fdt_blob` at +0x10; upstream v2024.10 has `baudrate` at +0x10 and `fdt_blob` later. The vendor source revision/layout is not recovered. The instruction-level fact is that `x18+0x10` is consumed as an FDT-blob pointer in the fallback and has no in-image SPL2 store. Call it the **context FDT-pointer field** until the vendor global_data layout is established. The address is not a normal stack-local variable merely because SP shares the base value.


## Superseding startup-relocation correction (2026-12-09)

The earlier statement that the pointer field was “not initialized in SPL2” needs a precise qualification. SPL2 does not directly write `[x18,#0x10]`, but it relocates global data by copying the initial 0x138-byte context block from `0x508c0` to `0x4fcffec0` via `0x26c08` (memcpy). The earlier memset at `0x25c60` clears `[0x50a00,0x50b38)`, not the old context or its +0x10 field. Thus the later FDT fallback reads the inherited copy of old address `0x508d0` at `0x4fcffed0`. Its initial value/producer remains unresolved. See [SPL2 global-data relocation and FDT-pointer provenance](h700-p1-spl2-gd-relocation-copy-provenance-20261209.md). This explicitly withdraws the intermediate claim that the field was cleared to NULL.
