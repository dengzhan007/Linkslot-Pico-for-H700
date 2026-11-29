# RG34XX PI12 early-entry LED / PIO inheritance audit — 2026-11-29

## Scope

This is a host/source-only audit of the optional PI12 power-LED proof-of-entry path for the RG34XX non-SP H700 target. It does not authorize the optional MMIO path, a target-image write, or payload execution.

Inputs:
- Pinned U-Boot v2026.10: `u-boot/u-boot@5508406582f6f7120dce0c4b3059819a41788db2`
- Pinned BaseOS native SPL builder/handoff: `dengzhan007/BaseOS-MultiFrontend@cbe253a43f46cf551cc9a6c79a84015bde3686cf`
- Linkslot PI12 service: `platform/h700/power/h700_rg34xx_power_led.c/.h`
- Board lifecycle: `target/rg34xx_h700/init.c`
- Layout/compile regression: `scripts/test-h700-lk-overlay.py`

## 1. PI12 driver contract

The optional service targets the RG34XX non-SP PIO window at `0x0300b000`, Bank I:
- PI12 MUX1 register: PIO offset `0x124`, absolute address `0x0300b124`;
- PI12 DATA register: PIO offset `0x130`, absolute address `0x0300b130`;
- pin bit: 12;
- MUX1 nibble: GPIO output function 1;
- active-high output: DATA bit 12 set means LED on.

Initialization preloads the output latch high, reads it back, then switches PI12 to GPIO output and reads back the mux. The game-active service turns the active-high LED off while gameplay is active and on when inactive. The service does not program CCU/APB1, reset, PMIC, CPU clock, PLL or UART registers.

The physical access implementation is compiled only when `H700_RG34XX_PI12_EARLY_ACCESS_ENABLE=1`. The C file defaults this macro to zero. The normal H700 platform rules do not define it. The default target-init object therefore has no reference to `h700_rg34xx_power_led_early_init`; the opt-in object adds that call only when explicitly compiled.

## 2. Pinned U-Boot SPL evidence

The exact pinned H700 defconfig selects the H616-compatible path. In the pinned U-Boot source:
- `clock_init()` calls `clock_init_safe()`, then `gtbus_init()`, `clock_init_uart()` and `clock_init_sec()`;
- H616 `clock_init_safe()` writes `CCU_H6_APB1_CFG` using `CCM_APB1_DEFAULT=0x03000102`;
- the H616 header defines `CCU_H6_APB1_CFG=0x520`;
- the SPL GPIO helper computes the PIO bank address and performs direct PIO register reads/writes;
- the visible H616 `gpio_init()` configures UART0 GPH0/GPH1 and copies the PIO power-bias value. It does not configure PI12.

This establishes that the matched SPL source configures the APB1 clock register and uses the PIO block for GPIO operations. It does **not** establish the live APB1/PIO clock, bus-access permission, pad state or electrical route at BL33 entry. The source path inspected here does not supply a complete PI12-specific inheritance contract.

## 3. CI-backed layout/compile evidence

H700 minimal LK link regression [run 46245445852](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46245445852) passed. Its test output includes a separate real-LK early-MMU + PI12 target-hook layout ELF:
- raw ELF: 7,940 bytes;
- linked `_end=0x4a00c024`;
- 16 KiB translation table: `[0x4a008000,0x4a00c000)`;
- pinned LK early/abort stack: `[0x4a004000,0x4a006000)`;
- actual `arch_early_init()` executes in the diagnostic test before the real H700 `target_early_init()` and PI12 service call;
- the diagnostic layout variant explicitly compiles the PI12 MMIO path in order to validate code/link layout.

This is a source/layout/link regression only. It does not execute the generated ELF, access MMIO on silicon, prove APB1/PIO availability, or establish ownership of the BL33 runtime region.

The same run also passed the compact minimal CRT0/vector/board-hook link and generated the host-only BL33 wrapper. Its uploaded artifact is [h700-minimal-lk-bl33-packaging-46245445852](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46245445852/artifacts/15303752788). The packaged output is explicitly non-bootable, non-installable and not hardware validated.

## 4. Remaining PI12 gate

Do not enable `H700_RG34XX_PI12_EARLY_ACCESS_ENABLE` in the production build or execute the opt-in image yet.

The remaining prerequisites are:
1. Determine whether the exact matched BL31 execution changes APB1 clock configuration or relevant PIO access-control state before ERET. This is a static/binary-trace task; it must not add MMIO probes.
2. Establish a separately reviewed physical mapping/access basis for PI12 on the non-SP RG34XX board, including SPC/fuse permission and the exact pad route.
3. Establish the required BL33 memory ownership before any target payload execution.

The first item may be advanced from the already captured matched BL31 trace and pinned firmware inputs. If that trace cannot establish the relevant state, stop and record the residual as requiring separately approved read-only silicon observation. Do not create repeated source-only audits that cannot resolve the physical state.

## Safety state

`H700_MEMORY_LAYOUT_APPROVED=false`, `candidate_eligible=false`, `hardware_qualified=false`, `hardware_applied=0`.

No MMIO/SMC/PSCI experiment, firmware/media write, payload execution, hardware application, or device teardown was performed or authorized.


## 5. Matched BL31 CCU/PIO trace extension (CI pending)

The next static gate is implemented in the Linkslot branch:
- `tools/instrument-monitor-dram-accesses.py` now records ordered CCU/PIO data reads and writes in `0x03000000..0x0301ffff` during the existing matched BL31 Unicorn execution through first ERET.
- `tools/audit-monitor-pio-inheritance.py` checks the exact pinned TOC1/Boot0 hashes and ERET tuple, rejects any APB1_CFG write at `0x03001520`, and rejects any read/write of PI12 MUX1/DATA at `0x0300b124` / `0x0300b130`.
- `.github/workflows/h700-monitor-entry-state.yml` runs this check for both baseline and synthetic UART-inherited runs and uploads the reports.

The workflow change is committed, but its push-triggered run has not yet been independently observed. This section is a record of the test design, not a PASS result. The audit deliberately does not claim the live APB1 register value or PIO access permission from absence of BL31 writes. If the trace passes, it only closes the narrower question of whether the matched BL31 path itself accesses or rewrites these registers before ERET.

