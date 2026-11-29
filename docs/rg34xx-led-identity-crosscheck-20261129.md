# RG34XX LED identity cross-check — 2026-11-29

## Result

A public RG34XX boot-log/device-tree capture provides a board-specific semantic cross-check that was missing from the earlier PI12 audit. The Gist is titled **RG34XX**, and its boot log identifies the vendor Linux as 4.9.170. Its GPIO debug dump reports:

| Linux GPIO | H700 PIO pin | GPIO consumer label | Sampled direction/value |
|---:|---|---|---|
| 267 | PI11 | `low_pwr_led_ctl` | output low |
| 268 | PI12 | `work_led_ctl` | output high |

The same dump's pinconf table maps GPIO 267 to PI11 and GPIO 268 to PI12. Allwinner PIO numbering is port-based, with Bank I beginning at 256, so these mappings are internally consistent.

Primary source: [macromorgan/Bootlog — RG34XX](https://gist.github.com/macromorgan/3e12146a63b53c5b61e4e3c7d4547a0e), especially the GPIO dump and pinconf lines. The capture is community-published, not a fresh capture from this project's target device.

## Consequence for the current candidate

The current source file `platform/h700/power/h700_rg34xx_power_led.c` describes PI12 as the active-high power LED and says PI11 is the low-power LED. The community RG34XX capture instead labels PI11 `low_pwr_led_ctl` and PI12 `work_led_ctl`. This is a material semantic conflict:

- PI11 being the low-power LED is corroborated by the capture.
- PI12 being a work/status LED is supported by the capture, not a power LED.
- The GPIO debug consumer names do not prove the physical LED color, optical location, circuit polarity, or that every RG34XX PCB revision routes the same way.
- The capture's sampled PI12 output-high state is a Linux runtime observation, not a BL33-entry state or permission to drive the pin.

Therefore **do not relabel PI12 as the power LED or enable the PI12 MMIO path** on this evidence alone. Keep `H700_RG34XX_PI12_EARLY_ACCESS_ENABLE` default-off. Treat PI12 as a possible work/status indicator candidate until the exact target's original DTB/source and physical board route are reconciled. Do not switch to PI11: it is explicitly identified as the low-power LED and may be involved in power-state signalling.

## Required follow-up

1. Compare the exact RG34XX DTB from the project's read-only inventory with the public capture's GPIO consumer labels and pinctrl data. Prefer the exact device's captured DTB over cross-device DTS references.
2. Trace the original kernel's `low_pwr_led_ctl` and `work_led_ctl` consumers to determine their intended state transitions; do not infer semantics from names alone.
3. Keep the physical route, SPC/access permission, APB1/PIO state, and electrical polarity as separate unresolved gates.
4. Only after those source-level checks, consider a separately approved read-only target observation. No disassembly is needed for this source reconciliation.

## Safety boundary

This is a documentation/source-evidence update only. No driver behavior changed; no GPIO was read or written; no target payload, image, firmware, or media was built or applied. The existing fail-closed flags remain:

`H700_MEMORY_LAYOUT_APPROVED=false`, `candidate_eligible=false`, `hardware_qualified=false`, `hardware_applied=0`.


## Exact project inventory cross-check

The project's reports branch was checked as a second, target-specific source:

- `reports/rg34xx-inventory-20261128-2356-bootfmt/live-fdt.json` (blob `76b17b3a0114d537418fb12c76ce028c85850a31`)
- `reports/rg34xx-inventory-20261128-2356-bootfmt/toc1-extracted/dtb-report.json` (blob `344be3d8c9316ca784dcb1fb67fd6db27495b5ba`)

Neither parsed JSON contains `work_led`, `low_pwr_led`, `gpio-leds`, or PI11/PI12 LED labels. This means the exact captured FDT reports do not independently confirm the community mapping. It does **not** prove the raw DTBs lack vendor properties: the reports are normalized JSON, and the inventory's own note limits the result to static declarations. Treat the Gist's mapping as a strong RG34XX-specific lead, not as a substitute for decoding the exact raw DTB or tracing the original kernel consumers.

The community RG34XX DTS text in the Gist explicitly declares `work_led = <... bank-I pin-12 ...>` and `low_pwr_led = <... bank-I pin-11 ...>`; its GPIO debug dump labels the same pins `work_led_ctl` and `low_pwr_led_ctl`. That dual declaration/runtime naming is stronger than borrowing the RG35XX DTS, but it is still a separate community capture. The kernel log also shows `set_my_work_lowpwr_led` with `my_led_status=0`; without the function source or multiple state observations, this does not establish the LED state machine or active polarity.

**Updated conclusion:** do not treat PI12 as the power LED. PI12 is the best-supported *work/status LED candidate*; PI11 is the low-power LED candidate and must not be repurposed as a generic boot LED. Both remain default-off pending exact-target source/board reconciliation and separately approved access qualification.


## Independent RG34XX package-DTS corroboration

A further cross-check found two separately maintained RG34XX-specific package DTS files, both assigning the same vendor properties:

- [MustardOS/internal `device/rg34xx-h/package/sunxi.dts`](https://github.com/MustardOS/internal/blob/4bfcc83368a79940c8f6cbc64f04b4d8de1fd7de/device/rg34xx-h/package/sunxi.dts), blob `64cad2f59b9596dfe6d31e0b52d4f682b1081b4c`, lines 2838–2839.
- [Knulli `package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts`](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts), blob `4c5b7c804ffc1ddf847071285ce4960dd12b9750`, lines 2838–2839.

Both specify `work_led = <0x4b 0x08 0x0c ...>` (PIO Bank I pin 12 / PI12) and `low_pwr_led = <0x4b 0x08 0x0b ...>` (PIO Bank I pin 11 / PI11). This independently corroborates the community RG34XX dump's `work_led_ctl` / `low_pwr_led_ctl` GPIO labels. It is no longer reasonable to describe PI12 as the low-power or dedicated power LED based on the available board DTS evidence.

The original kernel's `set_my_work_lowpwr_led` implementation is still not located, and these package DTS files do not establish the electrical LED color/polarity or prove the exact running board's revision. The project's normalized target FDT reports still omit these vendor property names. Keep the existing MMIO path default-off until the exact runtime/board and SPC access gates are separately resolved.

**Recommended semantic correction for future code:** PI12 should be called the *work/status LED candidate*; PI11 should be called the *low-power LED candidate*. Do not repurpose PI11 for generic boot/game status. No source code changed in this audit.


## Exact raw target DTB located and CI decoder added

The reports branch contains the original extracted binary at \`reports/rg34xx-inventory-20261128-2356-bootfmt/toc1-extracted/items/dtb.bin\` (144,384 bytes; Git blob \`016f74804c06ed0ae0a234203a069e6f217cc196\`; manifest SHA-256 \`c28c87380ffab00148bf4dc457e70b8c6c576470dcfbc53df64addddf89603a1\`). This corrects the earlier scope limitation: the exact binary was available even though the normalized JSON omitted the vendor properties.

Added \`tools/audit_rg34xx_target_dtb_leds.py\` and workflow \`rg34xx-target-dtb-led-audit.yml\`. The workflow retrieves the pinned binary from the reports branch, verifies its SHA-256, decodes it with \`dtc\`, and emits a JSON report for \`work_led\` and \`low_pwr_led\`. This is offline host-side artifact inspection only.

The original vendor kernel implementation remains unavailable: KNULLI's RG34XX developer page says Anbernic has not published the RG34XX U-Boot/kernel source, and its releases use stock extracted binaries. Do not keep repeating public searches for \`set_my_work_lowpwr_led()\` absent a newly identified vendor source archive or matching symbols. See \`docs/rg34xx-led-source-boundary-20261129.md\`.

The decoder workflow was triggered on commit \`3b86776298888d2c118cbaffebe0360f9ca97539\` (run [46252767639](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46252767639)); its result is pending at this update. No driver behavior or hardware path was changed.


## Exact target DTB decoded — confirms both vendor properties

The new decoder [workflow run 46252763964](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46252763964) passed against the exact inventory binary and verified SHA-256 \`c28c87380ffab00148bf4dc457e70b8c6c576470dcfbc53df64addddf89603a1\`.

Decoded values:
- \`work_led = <0x4b 0x08 0x0c 0x01 0x01 0xffffffff 0x00>\` → PI12.
- \`low_pwr_led = <0x4b 0x08 0x0b 0x01 0x01 0xffffffff 0x00>\` → PI11.

This resolves the previous exact-target-DTB gap: the vendor properties are present in the target's extracted binary. The exact package DTB, two independent RG34XX package DTS sources, and the community GPIO debug labels now agree on the pin identities. They still do not establish electrical polarity, LED color/optical identity, or BL33 access permission. The original kernel function/state machine remains unavailable because Anbernic has not published the matching RG34XX kernel source.

Keep the current PI12 MMIO driver disabled. Its active-high assumption is not proven by these DTB tuples, and PI12 should not be described as a dedicated power LED. PI11 remains the low-power LED and must not be repurposed.
