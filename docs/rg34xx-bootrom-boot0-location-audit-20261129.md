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
