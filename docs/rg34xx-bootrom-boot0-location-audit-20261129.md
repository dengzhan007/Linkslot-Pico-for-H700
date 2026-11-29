# RG34XX BootROM / Boot0 media-location audit — 2026-11-29

## Result

The two captured 128 KiB Boot0 images are not merely anonymous duplicate blobs. The read-only collector obtains them from two distinct raw-media locations:

| Capture | LBA | Byte offset | Captured bytes | eGON entry |
|---|---:|---:|---:|---:|
| primary | 16 | 8 KiB | 128 KiB | 0x20400 |
| secondary | 512 | 256 KiB | 128 KiB | 0x21300 |

The collector source is `scripts/collect-rg34xx-readonly-inventory.sh`:
`read_exact "boot0-primary" 16 256 ...` and
`read_exact "boot0-secondary" 512 256 ...`.
The exact live captures are preserved in reports branch
`reports/rg34xx-inventory-20261126-timer/`; their JSON records identify valid eGON.BT0 images and the full hashes are recorded in the Boot0 CPUCFG cross-check.

## External H700-family location evidence

KNULLI's H700 firmware-extraction guide says Boot0 is typically located at either 8 KiB or 256 KiB, and specifically says stock firmware uses the 8 KiB position:
https://knulli.org/guides/firmware-extraction/h700-firmware-extract/

This independently matches the two locations used by our collector. It supports classifying LBA 16 / 8 KiB as the stock-position candidate and LBA 512 / 256 KiB as the alternate-position candidate. Scope caveat: that guide's explicit device list names RG35XX Plus, RG35XX H and RG35XX 2024, not RG34XX. Treat it as H700-family corroboration, not an RG34XX-specific BootROM specification.

Generic Allwinner documentation also describes the common 8 KiB location and, on many newer implementations, an alternate location. The exact alternate offset is not uniform across all documentation or SoC generations:
- U-Boot Allwinner board documentation: https://docs.u-boot.org/en/latest/board/allwinner/sunxi.html
- SyterKit boot-media documentation: https://github.com/YuzukiHD/SyterKit/blob/main/docs/README.md

These are corroborating boot-media conventions, not a substitute for the H700 BROM implementation.

## Combined with the captured-image control-flow result

The primary image's actual eGON entry at 0x20400 does not reach the candidate CPU startup stub found by the bounded CFG audit.

The alternate-position image's actual eGON entry at 0x21300 does reach the shifted CPU2/CPU3 helper wrapper and the conditional RVBAR/RMR call chain. Its helper calls still depend on the captured bit-29 gate, and the RVBAR/RMR path depends on a nonzero third output parameter. Their live values are unknown.

Therefore:

1. The static CPU-startup chain exists in the alternate-position image.
2. Public H700-family documentation says stock uses the primary 8 KiB position. This makes the primary image the stronger candidate for the normal stock path.
3. We have **not** established the exact RG34XX BootROM scan/fallback order, whether it tries the 256 KiB copy after an invalid primary image, or which copy was actually selected during the captured boot.
4. The secondary-image path must not be used as evidence that CPU1–CPU3 are started during normal stock boot.
5. The primary entry's lack of a path to this particular candidate stub does not prove that secondary CPUs are running or parked; the full reset, BL31 and runtime evidence remains incomplete.

## Next bounded evidence task

Continue source-only correlation of the H700/SUN50IW9P1 BootROM media search order and the stock RG34XX boot-media layout. Prefer exact H700-family vendor documentation or reproducible public source. If the immutable BROM implementation is unavailable, retain the selection order as unresolved and do not infer it from the presence of a valid alternate image.

No firmware or media writes, BROM modification, target MMIO, SID/eFuse reads, payload execution, PSCI/SMC calls, or hardware application were performed by this audit. All existing safety gates remain closed:
`H700_MEMORY_LAYOUT_APPROVED=false`,
`candidate_eligible=false`,
`hardware_qualified=false`,
`hardware_applied=0`.

## 2026-11-29 superseding correction: primary outer selector

The statement above that the primary eGON entry `0x20400` does not reach the CPU-startup candidate is limited to the outer selector's bounded CFG and is not a conclusion about the selected primary boot stage. The outer image installs a temporary trampoline at `0x50000`, copies either the inner Boot0 (`file +0x1000`, source `0x21000`, 64 KiB) or SPL2 (`file +0x11000`, source `0x31000`, 48 KiB) to `0x20000`, then branches to `0x20000`.

If inner Boot0 is selected, its own eGON header at file offset `0x1000` enters at `0x21300`, the same VMA as the standalone secondary image. The primary inner Boot0 and secondary image differ at only five recorded bytes, so the secondary CFG's CPU2/CPU3 helper path is also present in the primary inner image. The outer selector's live conditions are unknown; the selected stage remains unresolved. See [the superseding outer-selector audit](rg34xx-primary-boot0-outer-selector-audit-20261129.md).

Do not interpret the outer entry's lack of a direct CFG edge to the inner entry as proof that the primary stock-position boot path lacks the CPU helper chain.

## 2026-11-29 H700-family LBA512 fallback corroboration

An independent public H700 boot project reports identical exact 64 KiB BootROM dumps from RG34XX SP and RG40XX V lab devices, host analysis of the actual ROM's 128 KiB load and checksum-failure fallback from LBA 16 to LBA 512, and successful checksum-only fallback controls on both devices. The underlying raw dumps and full proof bundle are not published in that repository snapshot, so this is strong H700-family corroboration, not direct qualification of this project's exact RG34XX unit.

Our pinned LBA16 primary capture has a valid outer eGON header/checksum. The best-supported interpretation is therefore that LBA512 is a checksum-failure recovery candidate, not a parallel normal-boot copy selected while LBA16 is valid. This BROM media fallback is distinct from the primary container's internal selection between inner Boot0 and SPL2, which remains unresolved. See [H700 BROM LBA16 → LBA512 fallback corroboration](h700-brom-lba-fallback-corroboration-20261129.md) and [the independent H700 handoff](https://github.com/pvaibhav/BaseOS/blob/d299e27139abf2b2f5e83489c2b8537405b5c9d0/experiments/h700-boot-speed/HANDOFF.md).

