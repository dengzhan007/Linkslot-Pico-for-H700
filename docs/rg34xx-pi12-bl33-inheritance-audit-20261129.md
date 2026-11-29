# RG34XX PI12 early-entry LED / PIO inheritance audit — 2026-11-29

## Scope

Host/source-only audit of the optional PI12 power-LED proof-of-entry path for the RG34XX non-SP H700 target. This document does not authorize enabling the optional MMIO path, writing a target image, or executing a payload.

Inputs:
- Pinned U-Boot v2026.10: `u-boot/u-boot@5508406582f6f7120dce0c4b3059819a41788db2`
- Pinned BaseOS native SPL builder/handoff: `dengzhan007/BaseOS-MultiFrontend@cbe253a43f46cf551cc9a6c79a84015bde3686cf`
- PI12 service: `platform/h700/power/h700_rg34xx_power_led.c/.h`
- Board lifecycle: `target/rg34xx_h700/init.c`
- Layout/compile regression: `scripts/test-h700-lk-overlay.py`

## 1. PI12 driver contract

The optional service targets RG34XX non-SP PIO Bank I:
- PIO base: `0x0300b000`
- PI12 MUX1: `0x0300b124`
- PI12 DATA: `0x0300b130`
- Pin bit: 12; GPIO output function 1
- Active-high: DATA bit 12 set means LED on

Initialization preloads the output latch high, reads it back, switches PI12 to GPIO output, then reads back the mux. The game-active service turns the LED off during gameplay and on when inactive. The service does not program CCU/APB1, reset, PMIC, CPU clock, PLL or UART registers.

Physical access is compiled only when `H700_RG34XX_PI12_EARLY_ACCESS_ENABLE=1`; the driver defaults this macro to zero and normal H700 platform rules do not define it. The default target-init object therefore has no reference to `h700_rg34xx_power_led_early_init`. The opt-in object adds the call only when explicitly compiled.

## 2. Pinned U-Boot SPL evidence

The pinned H700 defconfig selects the H616-compatible path. In pinned U-Boot:
- `clock_init()` calls `clock_init_safe()`, then `gtbus_init()`, `clock_init_uart()` and `clock_init_sec()`;
- H616 `clock_init_safe()` writes `CCU_H6_APB1_CFG` using `CCM_APB1_DEFAULT=0x03000102`;
- `CCU_H6_APB1_CFG` is offset `0x520`;
- the SPL GPIO helper performs direct PIO register reads/writes;
- visible H616 `gpio_init()` configures UART0 GPH0/GPH1 and copies PIO power-bias state, but does not configure PI12.

This proves the pinned SPL source configures APB1 and uses PIO for GPIO. It does not establish the live APB1/PIO clock, bus-access permission, PI12 pad state or electrical route at BL33 entry.

## 3. CI-backed layout and compile evidence

H700 minimal LK link regression [run 46245445852](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46245445852) passed. Its separate real-LK early-MMU + PI12 target-hook diagnostic ELF reported:
- ELF size: 7,940 bytes
- `_end=0x4a00c024`
- 16 KiB translation table: `[0x4a008000,0x4a00c000)`
- early/abort stack: `[0x4a004000,0x4a006000)`

The test links pinned LK `arch_early_init()`, real H700 `target_early_init()`, and the opt-in PI12 service. It is compile/link/layout validation only; the generated ELF is not executed and no silicon MMIO is accessed. The packaged minimal output from the same run is explicitly a stub-linked, non-bootable, non-installable host artifact.

## 4. Matched BL31 CCU/PIO trace — strict CI PASS

The existing matched Boot0/TOC1/BL31 Unicorn execution was instrumented to record ordered data reads and writes in `0x03000000..0x0301ffff` through the first ERET. The instrumentation is confined to the CI workspace; it does not change the pinned verifier source in the repository or access hardware.

The audit script pins the package and Boot0 hashes, checks the ERET tuple, rejects any APB1_CFG read or write, and rejects any read/write in the PIO Bank I window, including PI12 MUX1/DATA.

- Initial trace workflow [run 46246991385](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46246991385) passed and produced both baseline and synthetic UART-inherited reports.
- A code review then found that APB1 read counts were reported but only APB1 writes were asserted. The assertion was tightened to reject either operation.
- Strict rerun [run 46247383311](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46247383311) passed all job steps. Artifact [rg34xx-bl31-eret-entry-state](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46247383311/artifacts/15304885793) contains both strict reports.

| Trace path | CCU/PIO events | APB1 reads | APB1 writes | PIO Bank I accesses | PI12 MUX1/DATA |
|---|---:|---:|---:|---:|---:|
| Matched baseline BL31 | 29 | 0 | 0 | 0 | 0 |
| Synthetic SPL-inherited UART0 | 22 | 0 | 0 | 0 | 0 |

Both reports pin TOC1 SHA-256 `e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604`, Boot0 SHA-256 `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`, and first ERET entry `0x4a000000` / SPSR `0x1d3`.

**Interpretation:** this closes the narrow binary-trace question: the matched BL31 path does not read or write APB1_CFG or PIO Bank I before first ERET. Absence of APB1 access does not establish its live value at ERET. The synthetic UART-inherited run is a model input path, not a silicon capture.

## 5. Remaining PI12 qualification boundary

Do not enable `H700_RG34XX_PI12_EARLY_ACCESS_ENABLE` in the production build or execute the opt-in image yet.

Remaining prerequisites:
1. Separately approved read-only silicon qualification of APB1/PIO access permissions (including SPC/fuse policy) and any live register state needed by the driver.
2. Verified PI12 pad route and exact test-point mapping on the non-SP RG34XX board, plus electrical behavior.
3. Approved BL33 memory ownership before any target payload execution.

The matched BL31 trace is closed; do not repeat it unless the pinned Boot0/TOC1/BL31 inputs change. If physical access qualification is not authorized, retain the default-off state and record the gate as external rather than creating more source-only audits that cannot prove silicon state.

## Safety state

`H700_MEMORY_LAYOUT_APPROVED=false`, `candidate_eligible=false`, `hardware_qualified=false`, `hardware_applied=0`.

No device MMIO, SMC/PSCI experiment, firmware/media write, payload execution, hardware application or device teardown was performed or authorized.


## 6. RG34XX LED identity cross-check — 2026-11-29

A board-specific public RG34XX boot-log/device-tree capture was reviewed after this audit. Its GPIO dump labels GPIO 267 / PI11 as `low_pwr_led_ctl` and GPIO 268 / PI12 as `work_led_ctl`; the pinconf table independently maps 267→PI11 and 268→PI12. Source: [macromorgan/Bootlog — RG34XX](https://gist.github.com/macromorgan/3e12146a63b53c5b61e4e3c7d4547a0e).

This conflicts with the current driver's description of PI12 as the power LED. The capture supports PI12 as a work/status-indicator candidate, but does not establish optical identity, board-revision universality, electrical polarity, or BL33-entry state. It is a community capture, not a fresh read-only capture from this project's exact target.

**Disposition:** retain the PI12 implementation only as an unqualified, default-off candidate. Do not enable it, do not switch to PI11, and do not call PI12 the power LED until the exact target DTB and the original `low_pwr_led_ctl` / `work_led_ctl` consumers are reconciled. No source code or driver behavior was changed. Full evidence and follow-up are recorded in [`rg34xx-led-identity-crosscheck-20261129.md`](rg34xx-led-identity-crosscheck-20261129.md).


## 7. Exact reports-branch DTB comparison — 2026-11-29

The exact project inventory's normalized `live-fdt.json` (blob `76b17b3a0114d537418fb12c76ce028c85850a31`) and `toc1-extracted/dtb-report.json` (blob `344be3d8c9316ca784dcb1fb67fd6db27495b5ba`) contain no `work_led`, `low_pwr_led`, `gpio-leds`, or PI11/PI12 LED labels. This does not prove the raw DTBs lack vendor properties because the files are normalized reports, but it means the exact inventory has not independently validated the community mapping.

The community RG34XX Gist's DTS text declares `work_led` on Bank I pin 12 and `low_pwr_led` on Bank I pin 11, and its runtime GPIO dump labels those as `work_led_ctl` and `low_pwr_led_ctl`. Its log contains one `set_my_work_lowpwr_led` message with `my_led_status=0`; the original function source and state transitions remain unavailable.

**Disposition refined:** PI12 is a work/status LED candidate, not a proven power LED. PI11 is a low-power LED candidate and must not be repurposed as a generic boot indicator. Keep both out of the hardware path; no code change or MMIO occurred. See [`rg34xx-led-identity-crosscheck-20261129.md`](rg34xx-led-identity-crosscheck-20261129.md).


## Independent RG34XX package-DTS corroboration

A further cross-check found two separately maintained RG34XX-specific package DTS files, both assigning the same vendor properties:

- [MustardOS/internal `device/rg34xx-h/package/sunxi.dts`](https://github.com/MustardOS/internal/blob/4bfcc83368a79940c8f6cbc64f04b4d8de1fd7de/device/rg34xx-h/package/sunxi.dts), blob `64cad2f59b9596dfe6d31e0b52d4f682b1081b4c`, lines 2838–2839.
- [Knulli `package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts`](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts), blob `4c5b7c804ffc1ddf847071285ce4960dd12b9750`, lines 2838–2839.

Both specify `work_led = <0x4b 0x08 0x0c ...>` (PIO Bank I pin 12 / PI12) and `low_pwr_led = <0x4b 0x08 0x0b ...>` (PIO Bank I pin 11 / PI11). This independently corroborates the community RG34XX dump's `work_led_ctl` / `low_pwr_led_ctl` GPIO labels. It is no longer reasonable to describe PI12 as the low-power or dedicated power LED based on the available board DTS evidence.

The original kernel's `set_my_work_lowpwr_led` implementation is still not located, and these package DTS files do not establish the electrical LED color/polarity or prove the exact running board's revision. The project's normalized target FDT reports still omit these vendor property names. Keep the existing MMIO path default-off until the exact runtime/board and SPC access gates are separately resolved.

**Recommended semantic correction for future code:** PI12 should be called the *work/status LED candidate*; PI11 should be called the *low-power LED candidate*. Do not repurpose PI11 for generic boot/game status. No source code changed in this audit.
