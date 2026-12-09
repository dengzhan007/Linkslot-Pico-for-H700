# H700 SPL2 FIT source-offset attribution (2026-12-09)

## Scope and pinned inputs

Host-only re-analysis of the archived SPL2 disassembly and Boot0 capture; no device access, MMIO, block I/O, writes, payload execution, or image modification.

- SPL2: 49,152 B, SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`, VMA `0x20000`.
- Boot0 primary capture: 131,072 B, captured from whole-disk LBA 16; SHA-256 `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`.
- SPL2 bytes are embedded at Boot0-file offset `0x11000`.
- Disassembly source: archived workflow artifact `16180363655`.

## 1. FIT source offset calculation

The FIT loader wrapper at `0x25c40` sets `x4=0x40`, `x3=0`, `x2=0`, then tail-branches to `0x259a0`. In the FIT-loading path, `0x25b14` calls `0x25984` with `x1=x24`; `0x25984` is a direct branch to `0x203f8`.

### Header-derived base

`0x203f8` calls `0x20390`, shifts the returned value right by 9 (bytes to 512-byte sectors), and clamps it to the caller-supplied maximum `x1` (here 64). It then calls `0x202ac`; if the returned boot-mode byte, after clearing bit 1, equals `0x10`, it adds `0x1f0` sectors.

The helper inputs are read from the SPL2 eGON header in memory:

- `0x20390`: reads the 32-bit word at `0x20010` (fallback read at `0x20018` if the first read fails).
- `0x202ac`: reads the byte at `0x20028` (fallback byte at `0x2001c` if the first read fails).

The pinned SPL2 header bytes give:

| Address | Captured value | Meaning supported by code |
|---|---:|---|
| `0x20010` | `0x0000c000` | input byte length divided by 512 |
| `0x20028` | `0x00` | boot-mode discriminator tested by `0x202ac` |

Thus, for this captured SPL2 header, the header-derived base is `min(0xc000 / 512, 64) = 64` sectors; the conditional `+0x1f0` adjustment is not taken because the observed discriminator is zero.

### Device-state adjustment

After the `0x25984` result returns, `0x25b18–0x25b24` adds either zero or 16 sectors:

- `0x25ad4` obtains a device-state value through `0x2599c` on one status path; another status path explicitly sets it to zero.
- `0x2599c` extracts bits [5:3] from byte `device_object+0x85` and maps encoded value 7 to zero.
- The field is strongly identified as the MMC EXT_CSD `PARTITION_CONFIG` byte (EXT_CSD index 179): initialization at `0x29030` sets the byte to `0xff` as a sentinel; `0x2889c` conditionally replaces it with `controller_state+0xb3`; and partition-selection helper `0x28a00` preserves the upper bits while replacing the low three `PARTITION_ACCESS` bits. This matches EXT_CSD[179] `PARTITION_CONFIG` semantics. The extracted [5:3] bits are therefore `BOOT_PARTITION_ENABLE`.
- When EXT_CSD is unavailable and the sentinel remains `0xff`, bits [5:3] are 7 and `0x25988` maps that value to zero. A zero boot-partition-enable value also yields zero. In either case, `0x25b18` sets the adjustment flag and `0x25b20` adds 16 sectors. A nonzero supported boot-partition-enable value can leave the base at 64 sectors.
- The existing Linux inventory identifies controller 0's medium as SDHC, not eMMC. If the SPL2 controller path sees the same SDHC medium and retains the no-EXT_CSD sentinel, the expected candidate is **LBA 80**. This remains conditional because the SPL2 stage's actual selection and live card-state value were not captured.

Therefore the computed FIT source offset is:

```
source_sector = 64 + (device_state_bits_5_3 == 0 ? 16 : 0)
source_byte_offset = source_sector << log2(block_size)
```

For a 512-byte block size, the candidates are **LBA 64 (byte offset 0x8000)** or **LBA 80 (byte offset 0xa000)** in the block descriptor's address space.

### Conversion into the read callback

At `0x25b48`, the selected sector offset is shifted left by the block descriptor's `log2blksz`, producing a byte offset. The FIT parser at `0x25728` passes that offset to `spl_load_info.read`. The adapter at `0x25948` shifts the byte offset right by `log2blksz` and invokes `priv+0x88` (the established block-read adapter `0x28470`).

`0x28470` checks `start_sector + count <= block_device_capacity`. However, its subsequent dispatch at `0x28450` passes the destination pointer and count to a lower function pointer; the saved start-sector register is not visibly included in the standard argument registers at that dispatch. The exact mechanism by which the start sector reaches the MMC command path is therefore **not closed by this trace**. No GPT partition-start addition is visible in `0x28470`, but that absence alone is insufficient to prove absolute-user-area LBA semantics or exclude a lower-layer namespace/offset mechanism. LBA 64/80 must therefore be read as the candidate sector input presented to `0x28470`, not as a proven physical card LBA.

## 2. Mapping against the existing RG34XX inventory

The 2026-12-02 read-only inventory records:

- Controller base `0x04020000` maps to Linux `sdc0` / `mmc_host0` / `mmcblk0`.
- The live kernel enumerated that medium as an SDHC card.
- GPT partitions begin at LBA 73,728 (`p1=special`); p2 starts at 204,800, p3 at 270,336, p4 at 303,104. Therefore LBA 64/80 is before the first GPT partition and is not inside p1–p7.

The project hardware baseline is user-confirmed: RG34XX has no eMMC and boots from TF1. The Linux inventory maps controller base `0x04020000` to `sdc0/mmcblk0`, identifies the medium as SDHC, and shows `/dev/mmcblk0` as the root device. SPL2's only registered block-device object is the card-level descriptor for controller 0; the captured path shows no partition descriptor construction or GPT start addition. These facts make the descriptor's namespace **STRONGLY SUPPORTED** as the whole TF1 SD-card user area, rather than an eMMC hardware boot partition. The exact historical connector/runtime branch is still not directly observed.

As a source-level cross-check, upstream U-Boot v2026.10 `struct blk_desc` has no partition-start field; its MMC card descriptor carries `hwpart`, which `mmc_init` initializes to 0. `mmc_bread` checks the requested range against descriptor capacity and passes `start` unchanged to `mmc_read_blocks`; GPT partition devices are separate `blk_partition` devices. The captured SPL2 identifies itself as U-Boot SPL 2026.10, but vendor patches are not fully source-matched, so this is corroboration rather than a replacement for the binary trace.

Under the strongly supported whole-user-area mapping, LBA 64/80 falls in the raw pre-GPT boot region. The Boot0 primary capture is recorded at LBA 16 and spans 256 sectors (LBA 16–271); candidate LBA 64 and 80 correspond to Boot0-file offsets `0x6000` and `0x8000`. Neither location, nor the remainder of that Boot0 capture from either offset onward, contains an FDT magic `d00dfeed`. This is strong negative evidence against those sectors being a valid FIT source. It does not prove the historical SPL2 branch or successful transfer occurred.

The GPT map and Boot0 capture are sourced from `reports/rg34xx-inventory-20261202/{gpt-fdisk.txt,README.md}` and the pinned artifact above.

## 3. Findings and confidence

| Claim | Status | Basis |
|---|---|---|
| SPL2 FIT loader computes a source offset from its own eGON header and a device-state byte | **CONFIRMED** | Instruction-level dataflow at `0x20390`, `0x203f8`, `0x202ac`, `0x25984`, `0x25b14–0x25b24` |
| Captured header contributes a base of 64 sectors; its boot-mode adjustment is zero | **CONFIRMED** | Header values `0x20010=0xc000`, `0x20028=0` |
| `device_object+0x85` represents EXT_CSD[179] `PARTITION_CONFIG`; bits [5:3] are `BOOT_PARTITION_ENABLE` | **STRONGLY SUPPORTED** | Sentinel initialization, conditional copy from 512-byte EXT_CSD buffer offset 179, and low-bit partition-access mutation at `0x28a00` |
| Final offset is LBA 64 or LBA 80 for 512-byte blocks | **CONDITIONAL** | eMMC boot-partition enable state and block size; no-EXT_CSD sentinel maps to the +16 case |
| The sector input is passed to `0x28470` in block units | **CONFIRMED** | `0x25948` shifts byte offset/length by `log2blksz` before invoking the callback |
| The sector input is an absolute TF1 user-area LBA with no hidden partition offset | **STRONGLY SUPPORTED** | User-confirmed no-eMMC/TF1 board baseline; controller base matches Linux `sdc0/mmcblk0` SDHC; card-level descriptor, no partition/GPT offset path; upstream v2026.10 corroborates direct `start` forwarding |
| A GPT partition-start addition occurs in `0x28470` | **NOT OBSERVED** | No such addition appears in this function; lower-layer transfer semantics remain unresolved |
| Under the RG34XX SDHC/no-eMMC baseline, candidate is LBA 80 | **STRONGLY SUPPORTED** | SDHC has no eMMC EXT_CSD boot-partition selector; the no-EXT_CSD sentinel selects the +16 path; controller 0 maps to the TF1 root medium |
| Block descriptor namespace is the whole TF1 user area / Linux `mmcblk0` | **STRONGLY SUPPORTED** | Board topology, SDHC identity, controller-base match, card-level descriptor and absence of partition offset; vendor source revision/physical runtime not directly captured |
| The candidate LBA 64/80 contains a FIT in the whole-disk user-area interpretation | **NOT SUPPORTED** | Both candidates map inside captured Boot0 bytes; no FDT magic occurs from either location onward |
| The actual stock runtime successfully parsed a FIT from this source | **UNKNOWN** | Captured artifact is a clean-cold SPL2 candidate; outer Boot0 branch selection and runtime device-state values were not sampled |
| Stock `0x2559c` fallback is reached | **UNKNOWN** | Requires a successfully parsed FIT and a negative selected-configuration `fdt` lookup; neither runtime condition is proven |

## 4. Consequence for p4 and next bounded host-only work

The p4 audit remains valid: p4 is Android boot image v2 and contains no FIT. This report narrows the SPL2 source calculation to raw sectors 64/80 in its block descriptor address space; it does **not** identify a FIT-bearing GPT partition. The strongly supported whole-user-area interpretation points back into the Boot0 capture, where no FIT is present. Do not label p4, p1, p2, or p3 as the FIT source based on current evidence.

The immediate SPL2 block-read dispatch is now closed to controller 0's operation table and concrete CPU/FIFO PIO routine `0x29d1c` (see section 7 and the dedicated MMC0 trace). Remaining questions are (1) the runtime header/offset/device-selection values and successful transfer result, and (2) whether the outer selector actually chooses SPL2 on the stock boot. The whole-TF1 user-area mapping is strongly supported but remains a static inference, not a record of the historical transfer. Do not claim that the stock boot actually parsed a FIT or completed the read.

## 5. Safety disposition

No stage-map range changes. No device reads, writes, MMIO, DMA, SRAM paint/canary, memory expansion, boot configuration changes, firmware modification, or payload execution. This report does not prove runtime FIT reachability and does not open any hardware authorization gate.


## 6. Callback registration and runtime selection boundary

The generic loader loop at `0x24fd4` walks 24-byte loader records and invokes the function pointer at record offset `+0x10` when the candidate boot-device code matches record offset `+0x08`. The records at `0x2b710`, `0x2b728`, and `0x2b740` each point to `0x25c40`, with device codes 1, 2, and 3 respectively. This confirms that `0x25c40` is a registered MMC loader callback for those boot-device classes; it does not prove that the current device's runtime candidate list selects one of them. The candidate list at `0x2a7b0` is initialized with `0xdeadbeef` sentinels and populated/consumed through runtime setup, so the selected device code remains runtime-dependent.

This is consistent with the key distinction: **callback presence and a statically derived source offset do not prove that the callback ran on the stock boot that produced the captured Linux system**. The outer Boot0 selector algorithm is now statically understood: both inner Boot0 and SPL2 candidate components pass their embedded FNV-1a checks, and an explicit hardware-status handshake selects SPL2; failure/default paths retain inner Boot0. The actual runtime predicate values and branch outcome remain unobserved. See [outer Boot0 inner/SPL2 selection-path audit](h700-p1-outer-boot0-spl2-selection-path-20261209.md). Therefore the sector-80/no-FIT discrepancy remains conditional on SPL2 branch selection and on controller 0 using the same whole-user-area namespace as Linux `mmcblk0`; the PIO transfer implementation is now identified, but physical-media mapping and stock runtime use remain unproven.


## 7. Superseding correction — concrete MMC0 PIO transfer path

The separate complete controller-registration/operation-table trace in [SPL2 MMC0 controller read-path trace](h700-p1-spl2-mmc0-controller-read-trace-20261209.md) closes the immediate indirect-dispatch uncertainty described in earlier drafts:

- `0x25948` is the U-Boot-compatible `spl_load_info.read` adapter. It converts byte offset/count to block units using the descriptor's `log2blksz`, then calls the descriptor's `priv+0x88` block-read method at `0x28470`.
- `0x28470` resolves registered block-device ID 0 and performs request-range checks. The only reviewed constructor registers ID 0 against the controller host record at `0x30000368`; an ID-1 lookup does not resolve through this registration.
- The registered host record has controller base `0x04020000` and operations table `0x2a770`. The controller operation dispatch at `0x27f34` loads the first method pointer, `0x29d1c`, and invokes the concrete transfer routine.
- `0x29d1c` accesses the controller's data FIFO at base+`0x200` and moves data with CPU load/store operations. This is a PIO path, not a DMA descriptor submission.
- This proves the block-read path reaches controller instance 0 and a concrete PIO transfer implementation. It does not identify the physical connector/card, nor does it by itself prove that the historical stock boot selected this loader callback or successfully loaded a FIT.

The previous draft's claim that the lower target pointer at `0x03001860` was the unresolved final transfer dispatch is **superseded** by the operation-table trace above; do not use that earlier hypothesis as the current blocker. The unresolved items are now the runtime loader/device selection, the actual runtime header/offset inputs and transfer success, and the physical-media mapping of controller 0. The inventory's SDHC/controller evidence must not be relabelled eMMC solely from Linux `removable=0`.


## 8. Superseding correction — source sector reaches the MMC command argument

The dedicated [sector-to-MMC-command argument trace](h700-p1-spl2-sector-to-mmc-command-argument-20261209.md) closes the earlier concern that the sector stopped at the `0x28470` capacity check. The chunk loop retains the sector in `x22`; at `0x28548–0x2858c` it constructs CMD18 (or CMD17 for the one-block path), and stores the command argument derived from `x22` at command descriptor `+8`. The MMC device-object field at `+0x2c` controls address scaling: nonzero selects the sector number directly; zero selects `block_size × sector`. The command operation table dispatches to `0x29d1c`, which loads descriptor `+8` and writes the value to controller register `base+0x1c` before starting the command at `base+0x18`.

Therefore **sector-to-command-argument propagation and the `+0x2c` field's SD OCR CCS meaning/producer are CONFIRMED**. The historical ACMD41 OCR value itself is not captured; actual source-sector inputs, exact physical connector mapping, runtime loader selection, and successful stock FIT read remain UNKNOWN/CONDITIONAL. Do not treat the candidate sector 80 as a proven physical-card LBA.


### Address-scaling field producer

A further pass over SD-card initialization resolves the field's producer. The SPL2 path issues CMD8 and ACMD41 (`0x29`), stores the OCR response at device-object `+0x4c`, extracts OCR bit 30 at `0x28cd0` / `0x29158`, and stores it at `+0x2c`. This is SD OCR CCS: CCS=1 selects block addressing (command argument is the sector number); CCS=0 selects byte addressing (command argument is sector × block size). The Linux inventory identifies the card as SDHC, consistent with CCS=1, but the historical SPL2 OCR response was not captured. The SD protocol path plus the RG34XX no-eMMC/TF-boot board baseline makes TF1 the likely medium for controller 0; exact board pin/connector mapping remains unproven. Do not promote likely TF1 mapping or the inventory's SDHC state into a captured SPL2 runtime read.


## 9. Cross-report media contradiction

The companion [SPL2 source-sector vs primary Boot0 placement report](h700-p1-spl2-source-sector-vs-boot0-placement-20261209.md) now ties the candidate source to the archived whole-card capture. The inventory collector reads primary Boot0 from LBA 16 for 256 sectors, so candidate sector 80 is byte offset `0x8000` inside that image. The primary Boot0 bytes from that offset to EOF contain neither FDT magic nor U-Boot legacy image magic. The only captured SPL2 host-init call passes controller index 0; it creates the MMC object's embedded block descriptor for controller base `0x04020000`, with no partition descriptor construction or GPT start addition observed in this path.

Under the same whole-card namespace, a FIT load from sector 80 is contradicted because the primary Boot0 bytes at that offset contain no FDT or legacy U-Boot header. The raw fallback declares a 768 KiB read from LBA80–1615. Stable, hash-corroborated coverage is 160 KiB: primary LBA80–271 (96 KiB) plus the declared 64 KiB secondary Boot0 image at LBA512–639. The extra 64 KiB secondary capture tail is not separately hash-corroborated; 544 KiB of remaining gaps are uncaptured, leaving 608 KiB not verified from matching raw bytes. The raw fallback base maps to primary Boot0 file offset `0x8000` / VMA `0x28000`, inside the inner Boot0 component rather than a documented image entry; this is structurally implausible as a standalone raw U-Boot entry, but not a formal exclusion. A prior SPL2 attempt followed by WDT reset and inner-Boot0 recovery is plausible given the GP14/GP15 attempt-pair handshake, but remains unobserved. Keep historical SPL2 branch outcome UNKNOWN.


Upstream v2026.10 cross-check sources (corroboration only; exact vendor source revision is not recovered):
- `struct blk_desc` has card-level capacity/ops fields and no partition-start member: https://github.com/u-boot/u-boot/blob/v2026.10/include/blk.h#L55-L103
- `mmc_bread()` validates `start + blkcnt` against `block_dev->lba`, selects `block_dev->hwpart`, then passes `start` directly to `mmc_read_blocks()`: https://github.com/u-boot/u-boot/blob/v2026.10/drivers/mmc/mmc.c#L513-L568
- MMC initialization sets the card descriptor `hwpart=0`: https://github.com/u-boot/u-boot/blob/v2026.10/drivers/mmc/mmc.c#L2750-L2810
- GPT partition devices are created separately as `blk_partition` devices: https://github.com/u-boot/u-boot/blob/v2026.10/drivers/block/blk-uclass.c#L781-L832
