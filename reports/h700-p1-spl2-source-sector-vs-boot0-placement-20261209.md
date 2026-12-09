# H700 SPL2 candidate source-sector vs captured Boot0 media placement (2026-12-09)

## Executive result

The archived SPL2 disassembly, read-only inventory and user-confirmed RG34XX hardware baseline establish a strong FIT-source contradiction: the clean-cold SDHC/no-eMMC source calculation yields sector 80, which is inside the primary Boot0 image at LBA16–271; the stable primary bytes at that location contain no FDT or legacy U-Boot header. The declared raw fallback reads 768 KiB from LBA80. Of this extent, 160 KiB is stable, hash-corroborated primary/declared-secondary Boot0 data; the base itself maps to VMA `0x28000`, inside the inner Boot0 component rather than at a known image entry. The remaining 608 KiB is not verified from matching raw bytes, so raw fallback is structurally implausible but not conclusively excluded. The historical outer Boot0 branch remains unknown.

## 1. Source-sector candidate

The pinned SPL2 helper at `0x203f8`:

- Reads the eGON field at VMA `0x20010`; the captured value is `0xc000`.
- Shifts by 9 to convert bytes to 512-byte sectors: `0xc000 / 512 = 96`.
- Caps the result at the caller's `64`-sector limit, yielding sector 64.
- Reads the boot-state byte at `0x20028`; captured value is zero, so the conditional `+0x1f0` adjustment is not taken.

The separate MMC EXT_CSD helper reads bits [5:3] of the `PARTITION_CONFIG` field. The field is initialized to `0xff` and is only replaced from an EXT_CSD response; the SPL2 initialization path uses SD CMD8/ACMD41, not an eMMC EXT_CSD path. The sentinel's encoded value 7 is mapped to zero, causing the conditional `+16`-sector adjustment. Under these captured inputs the candidate is therefore sector 80.

## 2. Addressing mode and command path

The SD initialization path sends CMD8 and ACMD41 (`0x29`), stores the OCR response at device-object `+0x4c`, extracts OCR CCS bit 30, and stores it in the address-scaling field at `+0x2c`. The read path uses CCS=1 as block addressing (command argument = sector) and CCS=0 as byte addressing (command argument = sector × block size). The Linux inventory identifies the card as SDHC, consistent with CCS=1; the historic SPL2 OCR response itself was not captured.

The start block retained by `0x28470` is placed into CMD17/CMD18 descriptor `+8`; `0x29d1c` writes it to controller argument register `base+0x1c` and starts the command at `base+0x18`. The block driver does not add a GPT partition-start value in this path.

## 3. Controller and block-device construction

The SPL2 main initialization calls the host constructor at `0x2a0a4` from `0x24c9c` with index 0. The constructed host record is based at `0x30000368`, uses controller base `0x04020000`, and creates the MMC object with its embedded block descriptor at object `+0xd8`. The loader obtains that descriptor and invokes its block-read method. No GPT partition enumeration or partition-specific block descriptor construction appears in this captured SPL2 initialization path. The controller base matches Linux `sdc0`; the SD CMD8/ACMD41 path, RG34XX no-eMMC board baseline, and TF boot make TF1 the likely medium, although exact board pin mapping remains unproven.

## 4. Independent media-location evidence

The inventory collector `scripts/collect-rg34xx-readonly-inventory.sh` explicitly captures:

- Primary Boot0: `dd if=$DISK bs=512 skip=16 count=256` — whole-card LBA 16 through 271.
- Secondary Boot0: `dd if=$DISK bs=512 skip=512 count=256` — whole-card LBA 512 through 767.

The committed `boot0-primary.bin` is 131,072 bytes and hashes to `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`. Therefore whole-card LBA 80 corresponds to file offset `(80-16) × 512 = 0x8000` in that exact primary Boot0 capture. The 2026-11-28 secondary Boot0 capture is 131,072 bytes at LBA 512–767; its full-capture hash is `5f143679e0d2c5293d22fee47a47ea6c17120c7a19e6007247c8b13710aa5ef9`. The parser reports the actual declared Boot0 image length as 65,536 bytes, whose SHA-256 is `4701a85e4db7e8339b91b92f691a83cc954ec63a09369087c2e41d80eafa9f5d`. The 2026-12-02 inventory's `boot0-secondary.json` has the same declared image length and the same `sha256_full`, `sha256_body_after_first_sector`, and `sha256_first_512_bytes`; the 64 KiB declared Boot0 image is therefore byte-identical. The differing 128 KiB full-capture hash comes from the extra 64 KiB beyond the declared image, not from a Boot0 image change.

I independently scanned the primary Boot0 bytes from file offset `0x8000` to EOF and the declared 64 KiB secondary Boot0 image. Neither contains FDT magic (`d00dfeed` in either byte order) or U-Boot legacy image magic (`27051956` in either byte order). The raw fallback extent is candidate LBA 80–1615 (1,536 sectors / 768 KiB). Stable, hash-corroborated coverage is primary LBA 80–271 (192 sectors / 96 KiB) plus declared secondary image LBA 512–639 (128 sectors / 64 KiB): 160 KiB total. The extra 64 KiB captured after the secondary image (LBA 640–767) has no magic in the 11-28 bytes but is not separately hash-corroborated by the 12-02 inventory. Gaps LBA 272–511 (120 KiB) and 768–1615 (424 KiB) are uncaptured. Thus 608 KiB of the candidate raw extent is not verified from matching raw bytes.



The Linux inventory reports whole-card `/dev/mmcblk0` capacity `30,375,936` sectors; its first GPT partition begins at LBA `73,728`. The project hardware baseline is user-confirmed: RG34XX has no eMMC and boots from TF1. Controller 0 (base `0x04020000`) matches Linux `sdc0/mmcblk0`, which enumerates an SDHC card and hosts the root filesystem. SPL2's only captured host-constructor call creates the embedded card-level descriptor; no partition enumeration or GPT start adjustment appears in this path. These facts strongly support whole-TF1 user-area LBA semantics; the exact historical selector outcome and successful transfer remain unobserved.

## 5. Consequence and bounded hypotheses

**Confirmed:** candidate source sector calculation from the captured eGON/boot-state/EXT_CSD-sentinel values; SD OCR CCS producer; sector-to-command-argument propagation; primary Boot0 capture's whole-card LBA placement.

**Strong contradiction for FIT/legacy-header loading under the strongly supported TF1 user-area mapping:** sector 80 points into primary Boot0 bytes and cannot provide an FDT or legacy U-Boot header. The board baseline (no eMMC, TF1 boot), SDHC inventory, controller-base match to Linux `mmcblk0`, and card-level descriptor/no-partition-offset path all support this mapping. A successful FIT/legacy-header load from this source is contradicted under this mapping, though the historical SPL2 branch and actual read completion remain unobserved. The raw fallback declares a 768 KiB read; 160 KiB of that extent is stable, hash-corroborated primary/declared-secondary Boot0 data, while 608 KiB is not verified from matching raw bytes. At the raw fallback base, sector 80 maps to primary Boot0 file offset `0x8000`, VMA `0x28000`, inside the inner Boot0 component (VMA `0x21000`–`0x30fff`) rather than at a documented image entry. The fallback would copy this mid-component byte stream to `0x4a000000` and use it as entry; this is structurally implausible as a standalone raw U-Boot image, but not a formal exclusion because the full source extent and relocation assumptions are unavailable.

**Still unknown:** actual historical outer-selector branch; whether SPL2 was attempted and failed before a reset into inner Boot0; the exact runtime OCR/CCS value (inventory identifies SDHC, but no historical OCR capture exists); the uncaptured 608 KiB of raw fallback source; whether any undocumented non-user-area namespace exists; and whether any different header/source path was selected. A watchdog-reset-to-inner-Boot0 explanation is plausible because the outer selector commits the GP14/GP15 attempt pair before SPL2, but it is not proven by the available capture. Do not state that this reset occurred.

## 6. Remaining static work

1. GP14/GP15 direct-clear tracing across captured inner Boot0, TOC1 monitor and packaged U-Boot is complete; no direct clear path was found. The exact vendor kernel source/config and any BL33/non-standard clear path remain unavailable. See [GP14/GP15 marker clear-path audit](h700-p1-outer-boot0-gp14-gp15-marker-clear-audit-20261209.md).
2. Controller identity and card-level descriptor construction are traced: SPL2 uses controller index 0 at `0x04020000`, matching Linux `sdc0`/`mmcblk0`; RG34XX has no eMMC and boots from TF1, and Linux reports SDHC. This strongly supports TF1 user-area LBA semantics. Runtime CSD-derived capacity equality and the exact historical read remain unobserved.
3. Keep historical outer-selector outcome UNKNOWN. A FIT load from sector 80 is contradicted under the same-card mapping; the raw fallback's 768 KiB extent is only partially verified. Do not claim the WDT-reset/inner-Boot0 sequence occurred without historical runtime evidence. No device action is required.

## 7. Safety disposition

Host-only disassembly and already archived read-only inventory analysis. No device access, MMIO, register write, DMA, SRAM-C paint/canary, memory expansion, firmware change, boot configuration change, image write, or payload execution. No hardware gate is opened.
