# H700 SPL2 MMC0 controller read-path trace (2026-12-09)

## Scope and pinned input

Read-only disassembly of the captured SPL2 image:

- Size: 49,152 bytes.
- SHA-256: `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- Runtime VMA base: `0x20000`.
- Source: RG34XX stock Boot0/SPL2 capture, disassembly artifact #16180363655; SPL2 bytes re-extracted from primary Boot0 offset `0x11000` and hash-verified.

No device I/O, MMIO read/write, firmware modification, image build/write, or payload execution occurred.

## 1. Registered block-device identity

The SPL2 startup path at `0x24c9c–0x24ca0` calls `0x2a0a4` with `w0=0`.

The constructor at `0x2a0a4` uses index 0 and builds the first 0x60-byte host record at `0x30000368`. For this index:

- `0x2a160` stores controller MMIO base `0x04020000` at host-record offset `+0x30`.
- `0x2a0f4–0x2a0fc` stores the operations-table pointer `0x2a770` at host-record offset `+0x40`.
- `0x2a1c4–0x2a1dc` passes the block-descriptor subobject at host-record offset `+0x38` and the host record to `0x29988`.
- `0x29988` allocates/registers the device object and links it into the registry headed at `0x30000358` through `0x29968`.

The image-loader path chooses a block-device ID in `0x25a24–0x25a3c`; the successful branch for ID 0 resolves through `0x297fc`. That registry lookup walks the linked list at `0x30000358` and compares the requested ID with the registered object's field at `+0xdc`. The only constructor invocation found in the reviewed SPL2 image is the index-0 registration above. An ID-1 lookup would not resolve through this registration and follows the loader's error path.

**Static result:** the proven SPL2 block-device object for this path is device ID 0, backed by the controller record whose MMIO base is `0x04020000`. This identifies the controller instance, not the physical card/connector label.

## 2. Lower-level operation dispatch and PIO transfer

The corrected read adapter at `0x25948` calls `priv+0x88 = 0x28470`. That routine:

1. Looks up the registered block device by ID via `0x297fc`.
2. Performs request-range checks.
3. Uses `0x27f34` for the controller operation dispatch.

At `0x27f34`, the first operation pointer is loaded from the registered descriptor's operations table and invoked. The host record points to table `0x2a770`; its first entry is `0x29d1c`. Thus the concrete transfer routine is `0x29d1c`.

The `0x29d1c` routine uses the host record's MMIO base (the value initialized to `0x04020000`) and accesses controller registers, including the data FIFO at base+`0x200`. Its transfer loop reads FIFO words and stores them into the caller's destination buffer; the corresponding write path loads words from memory and writes the FIFO. This is CPU-driven PIO transfer in the reviewed function, not a DMA descriptor submission. The other operation-table entries include `0x29c1c` and `0x29a60` for controller stop/setup-related operations.

**Static result:** the SPL2 block read reaches an Allwinner SD/MMC controller instance at `0x04020000` and a CPU/FIFO PIO transfer routine at `0x29d1c`. This closes the immediate lower-level controller path; it does not establish which physical connector or card supplied the bytes.

## 3. Physical-media mapping remains deliberately unlabelled

The controller address matches the RG34XX Linux inventory's `sdc0` node address (`0x04020000`), and Linux identifies the root device as `/dev/mmcblk0`. The project hardware baseline is user-confirmed: RG34XX has no eMMC and boots from its TF1 card. The inventory's earlier interpretation of `sdc0` as eMMC was based only on `removable=0`; that kernel flag is not reliable evidence of the physical medium and must not override the board-level fact.

Combined, these facts make controller 0 the **strongly supported TF1 / Linux mmcblk0 path**, not an eMMC boot-area path. The SPL2 image itself still does not name a physical connector, so the exact historical connector identity remains an inference from the matching controller base and board topology, not a direct observation at SPL2 runtime.

## 4. Raw fallback read request: exact metadata, conditional transfer extent

The non-FDT, non-legacy-header fallback at `0x24f00` calls `0x24ea0`, which constructs U-Boot `spl_image_info` metadata:

- `load_addr = 0x4a000000`
- `entry_point = 0x4a000000`
- `size = 0x000c0000` (786,432 bytes)
- `os = 0x11` (`IH_OS_U_BOOT`)

The later `0x25c28` callback arguments are computed from the descriptor's `offset`, `size`, the selected source-sector base, and the block-size alignment. The adapter converts byte offsets/counts to block units using the descriptor's `log2blksz`, then converts the returned block count back to bytes. The caller compares the returned byte count with `spl_image_info.size` and treats a return smaller than the declared size as incomplete.

For the conditional case where `offset=0` and the runtime block size is 512 bytes, the declared 786,432-byte request is exactly 1,536 blocks and is already block-aligned; its nominal destination is `[0x4a000000, 0x4a0c0000)`. The constructor does not itself assign the `offset` field, and this historical capture does not contain the runtime header bytes or register snapshot needed to establish that field's value, the selected source-sector base, or that the raw fallback branch actually ran. Consequently the 768 KiB remains a **conditional requested image extent**, not a proven write extent.

The source-sector calculation also depends on runtime loader inputs and a helper at `0x203f8`; its exact LBA cannot be recovered from the static image alone.

## 5. What is now closed / still open

Closed by static code evidence:

- SPL2 loader callback `0x25948` → block-read adapter `0x28470`.
- Registered block-device ID 0 → controller record at `0x30000368`.
- Controller MMIO base `0x04020000`.
- Operation dispatch `0x27f34` → transfer routine `0x29d1c`.
- The reviewed transfer routine performs CPU/FIFO PIO, not DMA descriptor submission.

Still open:

- Physical connector/card mapping for controller 0 (do not infer eMMC).
- Runtime selected header branch and source-sector base.
- Runtime value of `spl_image_info.offset` and block-size fields.
- Whether the full 786,432-byte raw fallback request succeeds on the target.
- Final consumer of `spl_image_info`, final handoff, and FIT allocation lifetime.

## 6. Safety disposition

No stage-map change. Neither `[0x4a000000,0x4a0c0000)` nor the SPL2 allocator `[0x4fd00000,0x4fe00000)` is approved for reuse. All P1 ownership/cache/security gates remain closed. No SRAM-C paint/canary, DMA, allocator expansion, MMIO, register write, firmware modification, image build/write, hardware test, or payload execution is authorized or performed.
