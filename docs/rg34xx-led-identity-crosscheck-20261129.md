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
