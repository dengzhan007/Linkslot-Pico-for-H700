# H700 outer Boot0 GP14/GP15 attempt-marker clear-path audit (2026-12-09)

## Executive result

The outer Boot0's GP14/GP15 attempt pair is explicitly read, written and verified by its selector. The captured inner Boot0, TOC1 monitor and packaged U-Boot disassemblies contain no direct address-construction/reference pattern for these two registers. The raw live DTB (SHA-256 `5128d62ff44a94df871e2f5a84d9a24e8ce2d6c24c57cf4883041d1cb7b19b37`) sets RTC GPR `offset=0x100`, `len=8`, `cur_pos=6`; if the vendor driver follows the public H6 4.9 reboot-notifier path and that option is enabled, it writes GP6, not GP14/15. The exact vendor kernel source/config and BL33 clear behavior remain unknown. Therefore **no marker-clear producer is confirmed**. A sticky marker causing a later inner-Boot0 fallback is plausible, not proven.

## 1. Exact outer Boot0 accessors

In `boot0-primary-outer.arm.disasm`:

- `0x207c0` reads two words by calling `0x207f0` with selector `r1=0` and then `r1=1`.
- `0x207f0` forms `0x07000138` for selector 0 and `0x0700013c` for selector 1, then reads the selected word.
- `0x20810` uses the same selector/address formation and stores `r2` to the selected word.

The selector path at `0x20634–0x20718` performs the marker transaction:

1. After reading both words and confirming they are zero, it writes the inner-Boot0 FNV-1a hash `0x8fb6d562` to GP14 (`0x07000138`).
2. It reads both words back and checks GP14 equals the hash while GP15 remains zero.
3. It writes `BSP1` (`0x42535031`) to GP15 (`0x0700013c`).
4. It reads both back and verifies the pair before returning SPL2 source `0x31000`.

Failure paths after partial/full marker commit clear/stop the watchdog state but do not visibly clear GP14 or GP15. The success path also leaves the pair set as it transfers to SPL2.

## 2. Cross-stage direct-reference scan

I searched the archived disassembly set for the direct address constants and their AArch32 MOVW/MOVT construction pattern (`0x138` + `0x700`):

- Primary inner Boot0 AArch32/Thumb/AArch64 listings: no matching direct access pattern found.
- TOC1 monitor AArch64 listing: no matching direct access pattern found.
- Packaged U-Boot AArch32 listing: no matching direct access pattern found.

This is negative evidence only. A generic register accessor, pointer alias, or code not included in the artifact could still access the pair. The BL33 payload from p4 is not in this artifact and has not been analyzed here.

## 3. RTC register-map cross-reference — reference only

The H616 User Manual documents RTC GP_DATA_REGN at base `0x07000000` + offset `0x0100 + N*4`, with N=0..15. Under that H616 map, GP14 and GP15 are exactly `0x07000138` and `0x0700013c`; the manual states GP0..GP15 can retain values while RTC-VIO remains above 0.7 V. The same manual labels RTC offset `0x01f8` as `SP_STDBY_FLAG_REG`.

The archived live FDT declares compatibles `allwinner,h616` and `arm,sun50iw9p1`, so the H616 map is a relevant software-compatibility reference for this RG34XX image. It is still not a H700-specific silicon datasheet or proof that the exact retention threshold/behavior is identical; H700-specific register documentation or source remains authoritative.

Reference: [Allwinner H616 User Manual, RTC register list and GP register description](https://linux-sunxi.org/images/2/24/H616_User_Manual_V1.0_cleaned.pdf#page=282).

## 4. Linux RTC driver evidence and limits

The archived RG34XX inventory reports Linux `4.9.170` and contains the filtered symbol `sunxi_rtc_shutdown`. Important limitation: `kernel-driver-provenance.txt` obtains this symbol list with an `awk` filter matching only `(axp|pm_power_off|pm_power_off_prepare|sys_off|power_off|poweroff|shutdown)`; it does not search `reboot` or GPR names. Therefore absence of `sunxi_reboot_callback` or GPR symbols in that file is **not evidence** that those symbols are absent from the kernel. The `sunxi_rtc_shutdown` symbol alone does not establish any GP14/GP15 write.

The raw archived live DTB has been parsed directly (SHA-256 `5128d62ff44a94df871e2f5a84d9a24e8ce2d6c24c57cf4883041d1cb7b19b37`). RTC node `/soc@03000000/rtc@07000000` declares `compatible=allwinner,sunxi-rtc`, `reg=0x07000000/0x200`, `gpr_offset=0x100`, `gpr_len=8`, `gpr_cur_pos=6`. Under the public Allwinner H6 Linux 4.9 `CONFIG_SUNXI_BOOTUP_EXTEND` reference implementation, an enabled reboot notifier therefore targets GP6 (`0x07000118`), not GP14/15. This is an upstream-family inference only: the exact RG34XX vendor kernel source and compile-time option state were not recovered.

References: [AllwinnerH6-Android Linux 4.9 RTC driver](https://github.com/AllwinnerH6-Android/linux-4.9/blob/h6-p/drivers/rtc/rtc-sunxi.c), [H616 DTS RTC node](https://github.com/AllwinnerH6-Android/linux-4.9/blob/h6-p/arch/arm64/boot/dts/sunxi/sun50iw6p1.dtsi).

## 5. Conclusion and boot-flow hypothesis

**CONFIRMED:** outer Boot0 writes GP14=inner hash, then GP15=`BSP1`, and verifies both before selecting SPL2. Its own observed failure paths do not clear the pair.

**NOT FOUND:** no direct GP14/GP15 clear path in the captured inner Boot0, monitor, or packaged U-Boot disassemblies.

**UNKNOWN:** whether any non-standard kernel/BL33 code clears the pair; whether the vendor kernel enables the standard GP6 reboot notifier; whether H700 RTC register retention exactly matches H616; whether the historical stock boot entered SPL2 and then reset; and whether the pair was nonzero when the captured Linux system was running.

A plausible sequence is: clean-cold selector commits the pair and starts SPL2; SPL2 fails on its source-sector/Boot0-media contradiction; watchdog resets; next outer Boot0 sees nonzero GP14/GP15 and selects inner Boot0. The current artifacts do not prove that sequence, so it must remain a hypothesis.

## 6. Next static-only work

1. Search the matching vendor kernel source/build tree (build ID `6065c1a7ae894047f0e902551811b39d0c5a11b5afd894083eae46497d56e12d`) for non-standard writes to GPR14/GPR15 and determine whether `CONFIG_SUNXI_BOOTUP_EXTEND` is enabled.
2. Inspect the unavailable BL33 payload/source for any GP14/GP15 clear path if it becomes available as a small static artifact; do not request the full 64 MiB p4 image merely for this question.
3. If matching source remains unavailable, leave non-standard clear-path ownership UNKNOWN; do not use live MMIO reads or device writes without separate authorization.

## 7. Safety disposition

Host-only analysis of archived disassemblies and inventory text, plus public reference source/docs. No device access, MMIO, register write, DMA, SRAM-C paint/canary, firmware modification, image write, or payload execution. No hardware gate is opened.


## Public vendor-source availability check

The current KNULLI RG34XX developer documentation states that Anbernic has not published the RG34XX stock kernel or U-Boot source and that KNULLI ships those components as binaries extracted from stock firmware: https://knulli.org/devices/anbernic/rg34xx/ (see “Extracting the kernel and bootloader”). This is consistent with the absence of an exact source tree matching the captured Linux 4.9.170 build ID. It does not prove that no third-party mirror exists, but it means an official vendor-source search cannot currently close the GP14/GP15 kernel-clear question. The captured binary and live-DTB evidence remain the authoritative available inputs unless a matching source tree is supplied or independently located.
