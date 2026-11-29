# RG34XX BL31 PSCI System-Off / System-Reset Audit — 2026-11-28

## Scope and identity

This is a read-only static audit of the matched RG34XX BL31 monitor image used by `scripts/audit-rg34xx-bl31-psci-cpu-on.py`:

- Runtime base: `0x48000000`
- Image length: `107216` bytes
- SHA-256: `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`
- Platform-ops table: `0x480165f8`

The nine table entries are already pinned by the PSCI audit tool. Their member order is retained as:
`affinst_standby`, `affinst_on`, `affinst_off`, `affinst_suspend`, `affinst_on_finish`, `affinst_suspend_finish`, `system_off`, `system_reset`, and `get_sys_suspend_power_state`.

The two callbacks in scope are therefore slot 6 at `0x480025a0` and slot 7 at `0x48002574`.

## SYSTEM_OFF callback — slot 6

At `0x480025a0`, the callback calls `0x48001ed8` and then `0x48015f14`.

The `0x48001ed8` helper begins by forming address `0x07000108`, reading its 32-bit value, and conditionally changing the value from `0x0e` to `0x02`, followed by a call to `0x48001d34`. The role/name of this RTC-domain scratch register is not assigned by this audit; the literal address and conditional transition are the observed facts.

The same helper then evaluates vendor global mode fields and performs a PM-controller transaction sequence through the low-level transfer helper at `0x48001094`. Visible calls include transfers involving register `0xf0` and register `0x27`; the latter is read, modified, and written on the selected path. The transfer's slave-address byte is loaded from a vendor global at `0x1b000 + 1668`, rather than being an immediate constant at the call site. The helper contains a `WFI` after one of its power-controller branches and additional mode-dependent branches.

The `0x48001094` routine accesses the vendor TWI controller context and implements the transaction/wait path. The callback is therefore not a pure PSCI bookkeeping stub: it invokes an RTC-domain state transition and a vendor TWI/PM-controller sequence before entering the common low-level handoff.

**Important boundary:** this static trace does not prove the runtime value of the global slave-address byte, that it equals the target PMIC address `0x34`, that the controller is the RG34XX R-TWI0 instance, or that the observed register `0x27` / `0xf0` operations are AXP2202 writes. Do not merge these BL31 transactions with the separate Boot0 AXP2202/DRAM_VCC audit without proving the address and bus context.

## SYSTEM_RESET callback — slot 7

At `0x48002574`, the callback emits the `Sunxi System Reset` diagnostic, calls `0x48001ec8`, executes `WFI`, emits the `Sunxi System Reset: operation not handled` diagnostic if execution continues, then calls `0x48015f14`.

The helper at `0x48001ec8` calls `0x48001db8` and `0x48001d34`. The latter includes a vendor TWI transaction against register `0x27` using the same global slave-address byte. This makes the reset callback's preparation path dependent on the vendor PM-controller/TWI layer; it is not yet proven to be a direct PMIC reset-pin or AXP2202 reset-register sequence.

The common handoff helper at `0x48015f14` checks `CurrentEL`. Its EL3 branch enters the exception/context-save path at `0x48015a54`; the non-EL3 path emits diagnostic state and loops. This is a terminal fallback/diagnostic path in the captured image, not evidence by itself that a hardware reset was successfully asserted.

## What is and is not established

Established by instruction-level static evidence:

1. The matched platform-ops table maps slot 6 to the vendor SYSTEM_OFF callback and slot 7 to SYSTEM_RESET.
2. SYSTEM_OFF calls the `0x1ed8` helper, which conditionally updates `0x07000108` and invokes vendor TWI/PM-controller transfers including register `0x27` and `0xf0`.
3. SYSTEM_RESET calls the `0x1ec8` helper, which reaches `0x1db8` and `0x1d34`, then enters a WFI/diagnostic fallback sequence.
4. Both paths ultimately reach the common `0x15f14` low-level handoff when their preceding path returns.

Not established:

- The runtime TWI controller base/instance and slave-address value used by these callbacks.
- Whether the PM-controller target is AXP2202 at address `0x34`.
- The semantic meaning of every register `0x27` / `0xf0` bit on the RG34XX board.
- Whether a WFI return indicates a failed power transition, a wake event, or another platform-specific condition.
- Whether the final EL3 diagnostic path performs an external reset; the captured instructions establish exception/context handling, not a reset assertion.
- Any safe-to-reuse implementation sequence for Linkslot's own power-off/reboot path.

## Project implications

- Keep the current Linkslot M1 path preflight-only and do not transplant the vendor BL31 power-off/reset sequence.
- Before implementing a native power-off or reboot path, resolve the TWI controller context, global slave-address source, target PMIC identity, register semantics, and return/fallback behavior against the exact RG34XX target lineage.
- Treat vendor SYSTEM_OFF and SYSTEM_RESET as distinct paths. Do not assume that both are simple calls to a common PMIC command.
- Keep the independent Boot0 DRAM Profile A PMIC audit separate. A post-DRAM BL31 power-management transaction is not evidence of the pre-DRAM DCDC3 initialization sequence.

## Regression coverage

`scripts/audit-rg34xx-bl31-psci-cpu-on.py` now pins the SYSTEM_OFF/SYSTEM_RESET callback instructions, their helper call targets, the observed RTC-domain conditional store, the TWI helper callsites, and the common EL3 handoff. The corresponding host test checks the decoded BL targets and emitted disassembly windows.

All work was performed against the captured monitor binary and disassembly. No target code was executed; no MMIO/SMC, TWI transaction, PMIC write, DRAM content access, TF/Boot0/TOC1 write, or firmware flashing was performed or authorized.

Safety gates remain:
- `H700_MEMORY_LAYOUT_APPROVED=false`
- `hardware_applied=0`
- `candidate_eligible=false`
- `hardware_qualified=false`


## Follow-up: TWI slave-address source remains outside the matched monitor payload

A follow-up cross-reference audit narrowed the unknown global used by both power callbacks:

- The byte passed as the TWI slave address is loaded from `0x4801b684` (linked base `0x48000000` plus `0x1b684`). The code reads it at `0x1c6c` as `[x19+1668]`; a second path forms `x19 = 0x4801b684` at `0x1ce8` and reads `[x19]` at `0x1cfc`.
- The matched monitor payload ends at `0x4801a2d0` (base plus 107216 bytes). Therefore `0x4801b684` lies outside the captured payload extent and is not backed by a byte in the monitor image. Its runtime value is not recoverable from this payload's file bytes alone.
- A nearby initialization routine at `0x1790` reads `0x03001000` at `0x17d8–0x17e0` and stores the resulting word to `[0x1b000+1664]` at `0x17e8`. That is the adjacent global at `0x4801b680`, not the slave-address byte at `0x4801b684`. The four-byte store does not cover +1668; do not use this read as the missing slave-address value.
- The captured AArch64 disassembly shows the slave-address byte being read, but no direct store to the corresponding global is present in the reviewed monitor listing. It may be populated by an external initialization path or a different memory owner; that source is unresolved.

**Updated disposition:** we now know exactly which runtime global supplies the TWI address, and we know it is outside the matched monitor payload. We still do not know its value, and therefore cannot identify the target device or equate these transactions to AXP2202 at 0x34. The audit tool now asserts the payload boundary and pins the relevant read/store instructions. Keep the PM-controller identity unresolved.


## Superseding follow-up: PMU address and R-TWI0 base are derived from original TOC1 FDT

This section supersedes the earlier statement that the runtime global at `0x4801b684` had no identified initializer. A full instruction-level trace found an indirect FDT-property copy path in the common helper at `0x48001db8`.

### PMU slave-address dataflow

1. At `0x48001dbc`, BL31 loads its FDT parser context pointer from `[0x4803cbc0]`.
2. At `0x48001dd0`, it forms a pointer to the embedded string `pmu0` at `0x480163ee`; the call at `0x48001de0` resolves that alias.
3. At `0x48001df0`, it forms destination pointer `0x4801b684`; at `0x48001df4`, it forms a pointer to the embedded property name `reg` at `0x48016417`; the call at `0x48001dfc` invokes the property-copy helper at `0x48000e60`.
4. The helper obtains the property bytes through `0x48000974`, converts each big-endian 32-bit cell through `0x48000508` (`REV W0`), and writes cells indirectly through the supplied output pointer (store at `0x48000ec0`). Thus the PMU node's `reg` property populates the runtime global at `0x4801b684`; it is not an unexplained external byte.

### Parent TWI controller dataflow

The same `0x48001db8` helper resolves `pmu0` again, obtains its parent node through `0x48000cb8`, and reads the parent's `reg` property through `0x48000f18`. The code requests four cells (`0x48001e38`, `w4=4`), loads the second cell at `0x48001e44`, and stores it to `0x4801b68c` at `0x48001e48`. The call at `0x48001e50` publishes that base through helper `0x48001024` into the pointer global `0x4801b300`; the low-level TWI helper later loads that pointer at `0x48000fb4`.

The common FDT discovery helper is called from both power paths: SYSTEM_RESET reaches it at `0x48001ed0`; SYSTEM_OFF reaches it at `0x48001f08` and again at `0x480020e4`.

### Exact matched TOC1 DTB values

The source DTB used by the matched inventory has length 144,384 bytes and SHA-256 `c28c87380ffab00148bf4dc457e70b8c6c576470dcfbc53df64addddf89603a1`.

- `/aliases/pmu0` resolves to `/soc@03000000/twi@0x07081400/pmu`.
- PMU node compatible is `x-powers,axp2202`; its `reg` property is one big-endian cell, `0x34`.
- The parent controller node is `/soc@03000000/twi@0x07081400`, with `device_type = "twi5"`.
- The parent `reg` property is four cells: `[0x0, 0x07081400, 0x0, 0x400]`. The second cell is the controller base `0x07081400`; the fourth is the region size `0x400`.

**Updated conclusion:** the matched BL31 SYSTEM_OFF/SYSTEM_RESET TWI path statically resolves to PMU slave address `0x34` (AXP2202 per the matched FDT) on controller base `0x07081400` (R-TWI0 per the matched FDT's `twi5` node). The code stages the PMU address at `0x4801b684`, the parent controller base at `0x4801b68c`, and the controller pointer at `0x4801b300`. The adjacent `0x4801b680` write from the `0x48001790` CCU-save helper is a separate snapshot word and is not the PMU address initializer.

This closes the previous address/controller-identity uncertainty at the static source level. It does **not** establish live bus electrical behavior, successful transaction completion, register `0x27`/`0xf0` semantics, or that this vendor sequence is safe to transplant into Linkslot. No live TWI operation or hardware write was performed.


## CI confirmation for the FDT-derived PMU/TWI chain

- RG34XX BL31 static memory audit #179 (run ID `46158494710`, source commit `8a360eed29c2`) completed **success**.
- The run passed the matched BL31 PSCI audit, the PSCI host regression test, the RTC soft-entry TWI descriptor audit, the TWI selector/relocation host test, and the exact original TOC1 FDT/relocation audit.
- Artifact `rg34xx-bl31-static-audit` (ID `15268631793`) contains the generated `psci-cpu-on-report.json`, `PSCI-CPU-ON.md`, `twi-selector-relocation-report.json`, and `TWI-SELECTOR-RELOCATION.md`. The generated PSCI JSON reports PMU address `0x34`, controller base `0x07081400`, parent size `0x400`, and the expected runtime globals `0x4801b684`, `0x4801b68c`, and `0x4801b300`.
- Earlier runs #165–#178 failed while authoring the new regression assertions (instruction offset mismatches, indirect-store offset, embedded NUL literal, and synthetic FDT string offset). These failures remain in Actions history; only #179 is counted as the successful validation of the completed code/test pair.
- This CI result is host-side static verification only. It does not claim a live R-TWI0 transfer, PMIC register effect, power-off, reset, or hardware qualification.


## Comparative reference: NextUI / TrimUI Brick AXP2202 power-off hook (not a drop-in)

A comparison was made against the public NextUI poweroff_next implementation at LoveRetro/NextUI/workspace/tg5040/poweroff_next/poweroff_next.c (main, blob 181a0c0aec948e4f4dff1b88deee121ecbffe619) and the separate Helaas/nextui-brick-poweroff-hook project. This is useful as a behavioral reference, but it targets the TrimUI Brick / TG5040 environment, not the RG34XX.

### What matches

- Both the matched RG34XX TOC1 DTB and the independent KNULLI RG34XX board DTS identify /aliases/pmu0 as /soc@03000000/twi@0x07081400/pmu, with compatible = "x-powers,axp2202" and PMU address 0x34.
- KNULLI's RG34XX DTS identifies the parent as device_type = "twi5", reg = <0x0 0x07081400 0x0 0x400>, status = "okay". This independently corroborates the controller base and region from the original TOC1 DTB.
- The NextUI C implementation uses PMIC address 0x34 and writes the following register groups: 0x40..0x44 = 0x00, 0x48..0x4c = 0xff, 0x22 = 0x0a, then 0x27 = 0x01. The associated hook project describes this as its AXP717/AXP2202 safe-minimal shutdown sequence.

### What does not match / remains unproven

- NextUI hard-codes /dev/i2c-6. That is a TrimUI Brick software adapter number. The RG34XX DTB gives the controller node and physical MMIO base, not the Linux i2c-N adapter number. A DTS node called twi5 is not sufficient proof that this RG34XX kernel exposes it as /dev/i2c-5 or /dev/i2c-6; adapter numbering depends on the exact kernel driver and enabled adapter registration. Do not copy /dev/i2c-6 into Linkslot.
- The NextUI source's register sequence is not the same as the BL31 vendor control flow audited here. The BL31 path performs FDT discovery, controller setup, reads the RTC-domain word at 0x07000108, conditionally changes it from 0x0e to 0x02, and enters its own vendor TWI/controller helper path involving PMIC registers 0xf0 and 0x27. It must not be collapsed into or replaced by the NextUI sequence.
- The NextUI hook's claims about AXP717 datasheet compatibility and safe semantics are claims made by that project, not primary silicon-vendor documentation and not proof of the RG34XX board's electrical/power behavior.
- The source implementation's I2C_SLAVE_FORCE fallback and userspace raw writes bypass the normal PMIC driver's ownership model. That is an additional reason not to transplant it into a new platform layer without an explicit bus-arbitration and shutdown-ownership design.

### Linkslot disposition

1. Reuse the conceptual ordering from NextUI only: quiesce user processes and storage first; PMIC power transition last; then allow the platform/kernel shutdown handoff.
2. Do not reuse its fixed bus number, direct /dev/i2c-6 access, I2C_SLAVE_FORCE, register batch, or module binary.
3. Prefer a single platform-owned PMIC shutdown interface with explicit ownership over the bus. Linkslot should not race the kernel AXP PMIC driver or another firmware layer.
4. Before choosing a Linux adapter API, inspect the exact RG34XX kernel's I2C adapter registration code or a read-only runtime inventory of /sys/class/i2c-dev, /sys/bus/i2c/devices, and adapter names. Do not perform a bus scan or read/write PMIC registers as part of that inventory.
5. Keep the BL31 sequence as a reference for the existing vendor firmware's SYSTEM_OFF/SYSTEM_RESET semantics, not as an approved payload to reproduce in Linkslot.

Sources reviewed:
- KNULLI RG34XX board DTS: knulli-cfw/knulli-linux/package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts (branch knulli-main, blob 4c5b7c804ffc1ddf847071285ce4960dd12b9750).
- NextUI poweroff_next.c: LoveRetro/NextUI/workspace/tg5040/poweroff_next/poweroff_next.c (branch main, blob 181a0c0aec948e4f4dff1b88deee121ecbffe619).
- NextUI/TrimUI Brick hook technical guide: Helaas/nextui-brick-poweroff-hook/README_Technical.md.

No hardware bus enumeration, bus scan, PMIC read/write, or poweroff test was performed.

## 2026-11-29: AXP2202 charging-restart vs soft-poweroff branch decoded

### Exact matched BL31 control flow

The previous report established the PMU target and controller, but described register 0x27 operations too generically. The CI artifact's matched disassembly (monitor SHA-256 676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31) now pins the branch-specific operations:

- PMIC identity path reads register 0x03 into the primary ID global 0x4801b690 and register 0x0e into the extended-ID global 0x4801b688. The Allwinner AXP2202 driver identifies variant A as chip-ID 0x01 and variant B as extended-ID 0x02.
- The helper at 0x48001c50 reads PMU status register 0x00. The X-Powers AXP717 datasheet defines bit 3 as battery-present and bit 5 as VBUS-good. When both are set, the helper explicitly returns nonzero. If battery is present but VBUS is not good, it takes a separate register 0x41 bit-7 cleanup/readback path; register 0x41 bit 7 is VBUS Insert IRQ enable. That edge/error path remains separately qualified.
- For an AXP2202 ID (variant A or B), when that helper returns nonzero, the BL31 writes value 0x08 to PMIC register 0xf0, then reads register 0x27, ORs bit 1, writes it back, and executes WFI. The relevant instruction sites are 0x48001f44/0x48001f48 (value 8 and register 0xf0), 0x48001f84 (ORR bit 1), and 0x48001f94 (WFI).
- The normal/fallback AXP2202 branch reads register 0x27 and ORs bit 0 before writing it back. The two bit-0 set sites are 0x48002060 and 0x480020a4.

### Independent register semantics

- The X-Powers AXP717 datasheet, section 6.15.2.26, defines register 0x27 bit 1 as Restart the System / POWOFF-POWON reset behavior and bit 0 as Soft PWROFF. Thus the BL31's special branch is a restart request, not the ordinary soft-poweroff bit.
- Allwinner AXP2202 U-Boot source defines register 0xf0 as DATA_BUFFER3. Its get_sys_mode() maps DATA_BUFFER3 bit 3 to SUNXI_CHARGING_FLAG (0x61), and include/spare_head.h defines that flag. The matched BL31's value 0x08 sets exactly that bit.
- Allwinner U-Boot power_manage.c maps SUNXI_CHARGING_FLAG to AXP_BOOT_SOURCE_CHARGER when the recorded boot source is unknown or IRQ-low; when a battery is present it enters charger mode. This independently explains the 0xf0 marker plus register-0x27 bit-1 restart sequence as a charger-mode restart path.
- The same Allwinner AXP2202 driver implements normal power-off by clearing DATA_BUFFER3, then reading register 0x27, setting bit 0 and writing it back. This matches the BL31's normal/fallback bit-0 path.

### Revised interpretation and limits

The captured vendor BL31 therefore has two distinct AXP2202 shutdown outcomes:

1. Explicit battery-present + VBUS-good condition: write the charging marker (0xf0=0x08), request restart (0x27 bit 1), then WFI. On the next boot, Allwinner U-Boot recognizes the charging marker and selects charger boot reason. This is not standby/suspend.
2. Normal/fallback AXP2202 branch: set 0x27 bit 0, the datasheet's Soft PWROFF request.

The helper also contains a battery-present/no-VBUS path that clears and reads back register 0x41 bit 7; exact nonzero/error behavior in that branch is not yet fully characterized. WFI return and the subsequent fallback branch are static control-flow possibilities, not measured behavior. The register semantics are cross-checked against public AXP2202 BSP and AXP717 documentation, not against a live PMIC. No SMC, I2C, MMIO or PMIC transaction was performed, and no physical power transition was observed.

### Implementation disposition

- For the first Linkslot bring-up on the stock BL31, retain PSCI SYSTEM_OFF as the only shutdown request and let the matched vendor BL31 preserve its charging/restart policy.
- Do not add userspace I2C, direct AXP2202 register writes, or a second PMIC poweroff path.
- If product requirements later demand forced power-off while VBUS is present, treat that as a separate explicit product decision; do not silently bypass the vendor charger-mode behavior.
- The audit script now pins the exact 0xf0=0x08, 0x27 bit-1, WFI and bit-0 set instructions; host regression tests assert those words. The next CI run must validate the new assertions against the exact matched monitor.

Source identities: itlhd/u-boot-2018 commit 3cb41e264f0d7a75829b5e81fd8f3ca796fa657c; AXP2202 driver blob a563b3992e9d3f9b94c20cf535b663633db19474; spare_head.h blob 2794539342c6c7ac8fcaced4dbed81e205c086c4; power_manage.c blob db4d4310458718f3a1f1a901667dbb9ae31c9b42; X-Powers AXP717 datasheet section 6.15.2.26.

Safety: static analysis only. No firmware writes, no p4 read, no payload execution, no MMIO/SMC/PMIC/I2C access, no hardware application.
### PMIC TWI transfer-helper ABI and error propagation

The complete 0x48001094 helper window was added to the matched-BL31 disassembly and pinned by the host audit:

- Entry 0x48001094 saves the operation argument from w0, slave address from w1, register address from w2, and retains x3 as the one-byte data pointer. At 0x48001194 it compares the saved operation with 1; the write path loads the byte from [x3] and writes it to the controller data register, while the alternate path performs a read and stores the received byte through x3. Therefore the observed call convention is w0=1 for write, otherwise read; w1=slave; w2=register; x3=data byte pointer.
- It initializes/cleans up the R-TWI controller through 0x48000fb0 and uses the FDT-derived controller context global 0x4801b300. The PMIC slave address remains the separately resolved global 0x4801b684 (0x34).
- The helper returns w4 as w0. Its success path returns 0; several controller-state/timeout branches return nonzero values (0xf8, 0xff, 0xfe, 0xfd, 0xfc, 0xfb, 0xfa, 0xf9, or 0x28). These are recorded as nonzero return codes, not assigned undocumented semantic labels.
- At the inspected PSCI PMIC callsites, the caller does not branch on w0 after the helper call; it immediately loads the stack data byte and continues. Thus the code constructs explicit read/write transactions, but the PMIC callback does not visibly propagate/check the transfer helper's status before consuming the buffer or proceeding to the next operation. This reduces confidence in error handling if a transfer fails; it does not prove that any transfer fails in practice.
- The expanded disassembly window and regression pins are part of scripts/audit-rg34xx-bl31-psci-cpu-on.py and scripts/test-audit-rg34xx-bl31-psci-cpu-on.py. CI run #186 validated the full helper window; the next run after the additional instruction pins will validate the exact ABI words.

Engineering implication: keep PSCI SYSTEM_OFF as the request interface and do not implement a second userspace PMIC path. The stock callback's charging/restart policy is statically understood, but its TWI error handling remains a firmware reliability question. No hardware transaction was used to test it.
### Full battery/VBUS decision helper now decoded

The previous 0x90-byte window for helper 0x48001c50 stopped before its return path. The window is now expanded to 0x160 bytes and pins the complete control flow through 0x48001d30:

1. Read PMU status register 0x00. If bit 3 (battery present) is clear, return 0.
2. If battery-present bit 3 is set and VBUS-good bit 5 is set, return 1 immediately.
3. If a battery is present but VBUS is not good, read register 0x41, clear bit 7, write it back, and read it again. The AXP717 datasheet identifies register 0x41 bit 7 as VBUS Insert IRQ enable. If the readback shows bit 7 cleared, return 0.
4. If bit 7 remains set, the helper reads register 0x0a (its purpose is not assigned here) and polls status register 0x00 up to 10 times. If VBUS-good bit 5 becomes set, return 1; if it never becomes set, return 0.

Thus the special charging-restart path is entered for an AXP2202 ID when a battery is present and VBUS is already good, or when VBUS becomes good during the bounded retry path. It is not entered merely because a battery is present. The helper's 0x41 cleanup/readback and 10-iteration retry are now statically decoded and regression-pinned.

Important error-path limitation: the underlying TWI transfer helper returns status codes, but the inspected callsites do not branch on those return values before consuming the stack data byte. Therefore the logical branch is decoded for successful reads/writes; behavior after a failed TWI transfer remains uncertain. This does not establish a real hardware failure and was not tested by issuing any transaction.
### Target PMIC identity resolved: parent PMIC is AXP2202

The earlier AXP2101 concern came from reading the power-key child compatible in isolation. Rechecking the exact RG34XX inventory report `reports/rg34xx-inventory-20261128-2356-bootfmt/live-fdt.json` shows:

- `pmic_nodes` contains parent compatible `x-powers,axp2202` at `/soc@03000000/twi@0x07081400/pmu`.
- `input_devices.pmic_power_keys` separately contains child compatible `x-powers,axp2101-pek`. This child driver name does not reclassify the parent PMIC as AXP2101.
- The AXP2202 parent matches the PMIC node used by the BL31 FDT discovery path. Public U-Boot source `CrealityTech/sonic_pad_os@7f37a7fbf4ad59907034715e3d967b9177de1cd4`, `lichee/brandy-2.0/u-boot-2018/drivers/sunxi_power/pmu_axp2202.c`, checks chip ID register 0x03 for 0x01 and extended ID register 0x0e for 0x02. Those are the same values checked by the BL31 AXP2202-specific branch.
- The corresponding `pmu_axp2202.h` defines `AXP2202_OFF_CTL` at 0x27 and `AXP2202_DATA_BUFFER3` at 0xf0; `pmu_axp2202_set_power_off()` sets OFF_CTL bit 0. This corroborates the register selection for the target's AXP2202 branch.

Thus the AXP2202-specific BL31 branch is the high-confidence expected path for RG34XX, based on exact parent FDT compatible plus matching public AXP2202 ID constants. This remains source/FDT inference, not a live PMIC ID read.

### Non-AXP2202 fallback is a SoC watchdog reset, not a PMIC path

The matched BL31's `0x480072c4` helper is only eight instructions long. It writes the H700 watchdog block at base 0x030090a0:

- 0x030090b4 (WDT_CFG) = 0x00000001
- 0x030090b8 (WDT_MODE) = 0x00000011
- 0x030090b0 (WDT_CTRL) = 0x000014af

The H616/H700-family DTS maps 0x030090a0 as the watchdog block; the BaseOS register inventory independently names these offsets `wdt_cfg`, `wdt_mode` and `wdt_ctrl`. The reset helper 0x48001d34 calls 0x480072c4 at 0x48001da0 when the PMU ID does not match AXP2202, then executes WFI at 0x48001da4. This is a SoC watchdog reset fallback, not a PMIC soft-poweroff routine and not an AXP2101 register-0x10 path.

The adjacent function at 0x480071dc is a separate MMIO read-modify-write helper; it is not called by 0x480072c4 and has been removed from the PMIC audit windows. No watchdog or PMIC hardware action was performed.
### RTC GP_DATA2 identity and unresolved 0x0e producer

The SYSTEM_OFF selector address `0x07000108` is identified as RTC GP_DATA2 in the Allwinner RTC data-window convention, not as the calendar HHMMSS register. The public U-Boot source in `CrealityTech/sonic_pad_os` defines `SUNXI_RTC_DATA_BASE = SUNXI_RTC_BASE + 0x100` and implements indexed accesses as `SUNXI_RTC_DATA_BASE + index * 4`; for the `0x07000000` RTC-base lineage, index 2 resolves exactly to `0x07000108`. This makes the BL31 use of the address as a retained state word consistent with GP_DATA2 semantics.

That same public U-Boot `rtc.c` assigns `RTC_FEL_INDEX = 2` and `EFEX_FLAG = 0x5AA5A55A`; `rtc_set_fel_flag()` writes that 32-bit magic and `rtc_clear_fel_flag()` writes zero. Thus the U-Boot FEL convention does reuse GP_DATA2, but BL31's selector value `0x0e` is not the documented FEL magic. The shared slot is evidence of possible state reuse, not evidence that the `0x0e` branch means FEL.

The same U-Boot source uses index 6 for boot-mode flags and index 7 for bootcount. No public source found in this pass writes `0x0e` to GP_DATA2. The exact producer and semantic meaning of `0x0e` therefore remain unresolved; it may be set by a vendor-specific boot/recovery/firmware path not present in the public source lineage. Do not label it as FEL, recovery, charging, or standby without locating that writer.

The audit JSON now names this path `rtc_gp_data2_restart_branch`, and the host regression pins the GP_DATA2 address and public FEL magic distinction. This is static source cross-reference only; no RTC MMIO read/write was performed.
### Cross-project negative controls

- The public RG34XX BaseOS `src/baseos-regs.c` independently labels `0x07000108` as `rtc_gp2` in its fixed register inventory. The file documents read-only `/dev/mem` mapping for its own diagnostic tool; this audit did not run that tool and did not read the register.
- A separate Sun50iw10 AXP2601 battery-gauge driver also aliases `0x07000108` as `AXP2601_FLAGE_REG` and stores battery-SOC smoothing flags there. This is explicitly not evidence for RG34XX: the target inventory identifies AXP2101, not AXP2601, and the AXP2601 implementation belongs to a different SoC/PMIC configuration. It is a caution that RTC GP_DATA2 can be repurposed by unrelated firmware/drivers, not a candidate explanation for the target's `0x0e` without matching device evidence.
- Global code search found repeated Allwinner FEL convention using GP_DATA2 index 2 with magic `0x5AA5A55A`; no source writer for the target BL31 selector value `0x0e` was identified. The unresolved-writer conclusion therefore remains unchanged.
### H700-family RTC reference cross-check

A second, H700-family-specific open implementation was checked: `YuzukiHD/SyterKit` at commit `61ac087b0ffdb82a7e6a5bf868948df14af381ca` defines `SUNXI_RTC_BASE=0x07000000` and `SUNXI_RTC_DATA_BASE=SUNXI_RTC_BASE+0x100` for its `sun50iw9` platform; its RTC header defines `RTC_FEL_INDEX=2` and `EFEX_FLAG=0x5AA5A55A`. The RTC implementation uses GP-data index 2 for FEL flag set/probe/clear, and also uses that slot for a boot-time timestamp in a separate code path. This independently confirms that the `0x07000108` slot is a shared persistent GP-data word in the H700/H616-family address map, not a unique power-off flag.

This H700-family reference still does not explain the target BL31's exact-match value `0x0e`. In the public Allwinner/SyterKit conventions, FEL requires the full 32-bit `0x5AA5A55A` magic. The target's 0x0e selector is therefore not the standard FEL marker; its producer remains unlocated.