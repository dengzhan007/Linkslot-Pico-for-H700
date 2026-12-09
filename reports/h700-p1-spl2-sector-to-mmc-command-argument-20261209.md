# H700 SPL2 sector-to-MMC-command argument trace (2026-12-09)

## Scope and pinned input

Read-only instruction-level trace of the archived stock SPL2 disassembly:

- Artifact: workflow artifact #16180363655, \`rg34xx-stock-boot0-spl2-toc1-disassembly.zip\`.
- SPL2 payload: 49,152 bytes; SHA-256 \`cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570\`.
- Runtime VMA: \`0x20000\`.
- Relevant source: \`boot0-primary-spl2-rg35xx-2024.aarch64.disasm\`.

No device access, MMIO read/write, image write, firmware modification, or payload execution occurred.

## 1. Block-read adapter and request state

The SPL loader's \`spl_load_info.read\` adapter at \`0x25948\` converts byte offset/length into block units using the descriptor's \`log2blksz\`, then calls \`priv+0x88 = 0x28470\`.

At \`0x28470\`:

- \`x1\` (start sector) is saved in \`x22\`.
- \`x2\` (block count) is saved in \`x21\`.
- \`x3\` (destination buffer) is saved in \`x23\`.
- The function resolves the registered device and checks \`start_sector + count\` against its capacity.
- It then enters a chunked transfer loop; after each completed chunk, \`x22\` advances by the completed block count and \`x23\` advances by \`block_size × completed_blocks\`.

This establishes that the adapter's sector input is retained as the logical starting block throughout the loop, not discarded at the range check.

## 2. Sector is encoded into the MMC command argument

The command construction is visible at \`0x28548–0x2858c\`:

- The command opcode is selected as CMD18 (\`0x12\`) for the multi-block path; the one-block path at \`0x285c4\` selects CMD17 (\`0x11\`).
- The command response selector is stored as \`21\` at command-descriptor offset \`+4\`.
- The command argument at descriptor offset \`+8\` is derived from \`x22\`:
  - \`0x28550\` loads the per-device address-scaling field at object offset \`+0x2c\`.
  - \`0x28560\` computes \`block_size × x22\`.
  - \`0x28570\` selects \`x22\` when the field is zero, or \`block_size × x22\` when the field is nonzero.
  - \`0x28574\` stores that result at command descriptor \`[sp+0x78]\`, i.e. descriptor \`+8\`.
- The command descriptor is passed to \`0x27f34\` with the data descriptor pointer. \`0x27f34\` dispatches through the registered controller operation table; the first entry is \`0x29d1c\`.

Thus the start-sector value is carried into the actual MMC command argument. The binary proves the conditional address-scaling behavior; the runtime value and precise source-level name of the per-device field at \`+0x2c\` are not captured. Do not label it as a specific U-Boot structure member without a matching vendor source/layout.

## 3. Controller command and PIO data path

The operation table at \`0x2a770\` begins with \`0x29d1c\`. In that routine:

- \`x21\` is the command descriptor and \`x20\` is the data descriptor.
- The command argument is loaded from \`[x21,#8]\` at \`0x29de4\`.
- The controller register-base pointer is loaded from the controller host context.
- \`0x29dec\` writes the command argument to controller register offset \`+0x1c\`.
- \`0x29df4–0x2a00c\` writes command/control and data setup registers, including the command opcode to offset \`+0x18\`.
- The data path accesses the FIFO at controller base + \`0x200\`; the transfer loop uses CPU loads/stores between the FIFO and the supplied buffer.

For controller instance 0, the registered host record is \`0x30000368\` and the initialized controller base is \`0x04020000\`. The implementation is CPU/FIFO PIO, not a DMA descriptor submission.

## 4. What this closes — and what it does not

**CONFIRMED by static instruction flow:**

- \`spl_load_info.read\` block offset reaches \`0x28470\` as a sector number.
- The sector is retained across capacity checking and chunk iteration.
- The sector is encoded into the CMD17/CMD18 command argument at command descriptor \`+8\`.
- The command routine writes that argument to controller register \`base+0x1c\`, then starts the command through \`base+0x18\`.
- Controller instance 0 uses the PIO FIFO path.

**Still UNKNOWN / CONDITIONAL:**

- Runtime value of the address-scaling field at descriptor \`+0x2c\`; therefore whether the command argument equals the block number directly or is multiplied by block size.
- Runtime-selected source base and actual FIT/raw branch.
- Whether this callback ran on the historical stock boot and whether the read completed successfully.
- Physical connector/media namespace behind controller 0. Its base matches Linux \`sdc0\`; do not infer eMMC from \`removable=0\`, and do not assert TF-slot identity solely from this controller address.
- Whether the controller's command argument is relative to the expected whole-user-area namespace or another hardware-selected media namespace.

For the earlier conditional source candidate of sector 80, the sector reaches the SD command argument. If the runtime card is the inventory-identified SDHC card (CCS=1), the command argument is sector 80, not `80 × 512`. This still does **not** prove that the historical boot actually issued that command or that the controller namespace maps to physical TF1 LBA 80.

## 5. Impact on previous reports

This report supersedes the remaining uncertainty in the earlier FIT-offset report that the sector was not visibly propagated beyond \`0x28470\`. The older \`0x03001860\` hypothesis was already superseded by the MMC0 operation-table trace; this report closes the next link by showing the sector in the command descriptor and the controller argument register write.

Update the single-source state to classify:
- source-sector-to-command-argument propagation: **CONFIRMED**;
- controller command argument address-scaling mode: **CONDITIONAL**;
- physical-media namespace and stock runtime FIT source: **UNKNOWN**.

## 6. Safety disposition

Static disassembly only. No hardware operation, MMIO read/write, DMA, SRAM-C paint/canary, memory expansion, firmware change, image write, or payload execution. All P1 ownership and hardware-application gates remain closed.
