# RG34XX SenkOS / TF-A PMIC binding audit — 2026-11-29

## Executive result

The earlier wording that treated the RG34XX target's AXP2101-named Linux driver stack as a different physical PMIC from SenkOS's AXP717 is incorrect. The project's existing AXP2202/AXP717 crosswalk documents strong evidence that Allwinner BSPs call the AXP717-compatible PMIC AXP2202. The relevant remaining issue is not silicon identity but the Device Tree compatible string consumed by BL31.

**Target stock DT evidence:** the RG34XX inventory and KNULLI RG34XX boot-package DTS identify the PMIC as `x-powers,axp2202`, at I2C address `0x34` under TWI5 / R-TWI0. The Linux inventory's `CONFIG_MFD_AXP2101` and `axp2101-*` child names describe the BSP driver framework; they must not be interpreted as proof that the board has a physically distinct AXP2101 chip. The runtime PMIC client is named `axp2202`.

**SenkOS RG34XX DTS chain:** `sun50i-h700-anbernic-rg34xx.dts` includes `sun50i-h700-anbernic-rg35xx-plus.dts`, which in turn includes `sun50i-h700-anbernic-rg35xx-2024.dts`. The latter defines the PMIC node as `compatible = "x-powers,axp717"`, address `0x34`, and declares DCDC3 as the DRAM rail. Thus SenkOS's non-SP RG34XX board definition deliberately presents the PMIC to Linux/firmware using the AXP717 binding, not the stock RG34XX `x-powers,axp2202` string.

## Exact TF-A binding behavior

At upstream TF-A commit `87cc230066271910096e025cf07376dba6c361d8`:

- `plat/allwinner/sun50i_h616/sunxi_power.c` searches the FDT for `x-powers,axp806`, then `x-powers,axp313a`, then `x-powers,axp717`.
- It does not search for `x-powers,axp2202`.
- When the detected PMIC is AXP717, `sunxi_power_down()` sets bit 0 of register `0x27`.
- When no recognized PMIC is found, the PMIC state remains `UNKNOWN`; `sunxi_power_down()` returns without a PMIC power-down request.
- `plat/allwinner/common/sunxi_native_pm.c` implements PSCI `SYSTEM_OFF` by disabling the GIC CPU interface, calling `sunxi_power_down()`, then powering off the CPUs if the PMIC operation returns.

Therefore, **if** the stock RG34XX BL31 uses this unmodified H616 PMIC detector and receives the stock `x-powers,axp2202` FDT node, the public source path would not identify the PMIC and would skip its register-0x27 power-off request. The PSCI call could still complete its CPU shutdown path without physically removing board power. This is a conditional source-level finding, not proof about the exact vendor BL31 installed on the user's device.

## SenkOS scope and transfer limits

- SenkOS commit: `HookedBehemoth/SenkOS@802be0c07939ab4f729f901d3c275101754e9e34`.
- Its generic `h700.conf` includes both RG34XX and RG34XX-SP DTBs and selects U-Boot `anbernic_rg35xx_h700_defconfig`.
- Its RG34XX DTS is a non-SP definition, but inherits the AXP717-compatible parent DTS described above.
- SenkOS pins TF-A 2.12 LTS and applies an optional PSCI `SYSTEM_SUSPEND` SRAM-stub patch. That patch retains `.system_off = sunxi_system_off`; it does not implement a different system-off backend.
- SenkOS's AXP717 charger plug-in shutdown patch is a U-Boot SPL boot-policy path, not proof of Linux or BL31 shutdown behavior on the stock RG34XX DTB.
- Its suspend stub, LPDDR4/LPDDR3 selection and DRAM policy are outside this project's first-release scope and are not to be transplanted without a separate exact-board audit.

## Engineering disposition

1. Keep PSCI `SYSTEM_OFF` as the standard firmware-level request interface, but do not claim that it guarantees physical power removal on the stock image.
2. Treat AXP2202/AXP717 as a naming/binding reconciliation, not as a silicon incompatibility.
3. Keep the stock `x-powers,axp2202` string and SenkOS `x-powers,axp717` string distinct in all evidence tables. A future BL31 candidate would need explicit, audited support for the target's actual compatible string or an independently justified board-DTB binding change.
4. Do not copy the AXP717 register write into Linkslot userspace, do not access `/dev/i2c-5`, and do not issue SMC/PMIC/MMIO operations to test this theory.
5. The exact vendor BL31 source/binary identity and its FDT PMIC matching behavior remain unresolved. No stock BL31 binary has been extracted or disassembled in this audit.

## Source identities

- SenkOS RG34XX DTS: blob `ea5b010f67be9f2e870a8f5cdd7186a1737297ed`.
- SenkOS RG35XX Plus parent DTS: blob `c8135e2c08cf3072839a466722feb32ba0bbf11e`.
- SenkOS RG35XX 2024 base DTS: blob `f64e418894b49d1dc5a31d177fbbd91a713ce78f`.
- SenkOS H700 machine include: blob `88865743268a564beb51f25b01a976437e282ade`.
- SenkOS TF-A suspend patch: blob `11da01591d63698c38128b92207b74cb71c3399a`.
- Upstream TF-A H616 power code: blob `8ae16bbce900d1073262ad41006baaace3093912`.
- Upstream TF-A native PSCI power code: blob `28abd3c67ed4d3d19ad81d015627f241e4b57385`.
- Project AXP2202/AXP717 crosswalk: `docs/rg34xx-axp2202-axp717-crosswalk-20261128.md`.

## Safety state

This was source/metadata-only analysis. No firmware archive was downloaded or unpacked; no user TF/p4 bytes were read; no payload was extracted or executed; no DRAM contents, MMIO, SMC, PMIC registers or I2C bus were accessed; no TF/Boot0/TOC1 write, firmware flash or hardware application occurred.

- `H700_MEMORY_LAYOUT_APPROVED=false`
- `hardware_applied=0`
- `candidate_eligible=false`
- `hardware_qualified=false`


## Version-specific confirmation: SenkOS TF-A 2.12 LTS

SenkOS's H700 machine include pins `PREFERRED_VERSION_trusted-firmware-a = "2.12%"` and `TFA_PLATFORM = "sun50i_h616"`. The upstream TF-A `v2.12.0` file `plat/allwinner/sun50i_h616/sunxi_power.c` (blob `cab7e4643e4ea137d5e6450da19aacb5faa34bc0`) was checked independently. It has the same relevant PMIC compatible search set as the later pinned upstream source: AXP806, AXP313A and AXP717; it does not contain `axp2202`. Its AXP717 power-down path also uses register `0x27`, bit 0.

This removes a possible version ambiguity: the binding gap is present in the TF-A 2.12 baseline selected by SenkOS, not merely in a newer TF-A snapshot. SenkOS's own RG34XX DTB inheritance changes the PMIC compatible to AXP717, which is why that baseline can recognize it.

This remains a conditional comparison against public source. It does not identify the proprietary stock RG34XX BL31 binary or establish which DTB pointer it receives at runtime.


## Critical qualification: the captured stock BL31 has a vendor-specific PMIC path

The upstream compatible-string gap above must **not** be used to conclude that the captured stock RG34XX BL31 skips PMIC power-off. The project's separate matched BL31 instruction-level audit is more target-specific and supersedes that broad implication:

- Captured monitor identity: runtime base `0x48000000`, length 107,216 bytes, SHA-256 `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`.
- Its PSCI `SYSTEM_OFF` callback has a vendor-specific path through FDT discovery and a TWI transfer helper; the PMU slave address is populated from the `/aliases/pmu0` node's `reg` property.
- The exact matched TOC1 DTB resolves `pmu0` to `/soc@03000000/twi@0x07081400/pmu`, compatible `x-powers,axp2202`, `reg = 0x34`; the parent controller is `twi5`, base `0x07081400`, size `0x400`.
- The matched BL31's `SYSTEM_OFF` path therefore statically resolves its TWI target to the RG34XX's AXP2202 node at address `0x34` on R-TWI0. The captured disassembly includes PM-controller transfers involving registers `0xf0` and `0x27`; the latter is read/modified/written on a selected branch.
- The vendor BL31 is not the unmodified public TF-A H616 `sunxi_power_down()` implementation analyzed above. Its custom FDT/TWI path is direct evidence that it does not rely solely on the upstream AXP717-compatible detector described in this document.

The remaining unknowns are narrower: register semantics and bit-level meaning on this board, branch conditions, successful transfer/PMIC acceptance, whether the final branch actually removes board power, and any timeout/fallback behavior. Static target/transaction construction is not proof of a completed electrical power transition.

Source of the matched vendor evidence: `docs/rg34xx-bl31-psci-power-ops-audit-20261128.md`, including the superseding PMU-address/R-TWI0 derivation and CI #179 (run `46158494710`). Do not transplant this vendor sequence into Linkslot or userspace; it remains an observed firmware implementation, not an approved new implementation.

**Revised disposition:** the upstream TF-A AXP2202-compatible-string gap is a portability issue for a future upstream-derived BL31 build. It is not evidence of a defect in the captured stock RG34XX BL31. For the existing stock boot chain, prioritize understanding the matched vendor callback's branch and register semantics, while retaining the no-SMC/no-I2C/no-MMIO test boundary.


## Register-semantic cross-check for the captured vendor BL31's 0x27 / 0xf0 accesses

A further source cross-check narrows the likely meaning of the two register addresses in the matched BL31 trace, without claiming that the vendor callback exactly reuses the public U-Boot functions:

- The X-Powers AXP717 datasheet identifies register 0x27 as Soft Poweroff configure and bit 0 as Soft PWROFF (normal=0, power-off configure=1). It also documents other bits in the same register for restart and power-key behavior; therefore the matched BL31's read-modify-write is important and its exact mask/value must be recovered rather than treating a whole-register write as interchangeable. Datasheet reference: https://dl.100ask.net/Hardware/MPU/R818-DshanPI-ROSx/AXP717_Datasheet_V1.0_en.pdf, section 6.15.2.26.
- Allwinner BSP source CrealityTech/sonic_pad_os@7f37a7fbf4ad59907034715e3d967b9177de1cd4 defines AXP2202_OFF_CTL as 0x27 and its pmu_axp2202_set_power_off() reads that register, sets bit 0, and writes it back. This independently matches the AXP717 datasheet's soft-poweroff bit and the AXP2202/AXP717 crosswalk.
- The same Allwinner BSP defines AXP2202_DATA_BUFFER3 as 0xf0; its pmu_axp2202_set_sys_mode() writes this register and pmu_axp2202_get_sys_mode() reads it and tests bit 3. This makes a system-mode marker/state interpretation for the BL31's 0xf0 access plausible.
- 0xf0 is not yet safely classified as a universal AXP717/AXP2202 register semantic. The public AXP717 register-map header in YuzukiHD/SyterKit labels 0xf0 AXP2202_EFUS_OP_CFG, while the Allwinner BSP labels it AXP2202_DATA_BUFFER3; the AXP717 datasheet copy reviewed here does not document 0xf0. Preserve this discrepancy. It may reflect BSP lineage, register-map revision, or an alternate function; do not assert equivalence without exact silicon/vendor documentation.
- The matched BL31 audit currently proves only that its vendor helper performs operations involving 0xf0 and a read-modify-write of 0x27 on a selected branch. It does not yet prove that the 0x27 RMW sets bit 0, that the 0xf0 operation writes the BSP's expected mode marker, or that the PMIC completes power-off. The next static step is to decode and pin the actual instruction window inside the matched transfer helper and its callers, including data bytes and branch predicates, then compare them with the public BSP helpers. No PMIC access or runtime execution is permitted.

Current confidence: 0x27 is a strong soft-poweroff candidate because the target PMU address/controller are already resolved and the X-Powers datasheet defines bit 0 as Soft PWROFF. The actual bit value written by the captured BL31 remains to be proven. 0xf0 remains an unresolved mode/PMIC register with conflicting public names.

## Superseding 0xf0 clarification from the matched BL31 branch

The earlier note that 0xf0 remained wholly unresolved is now narrowed by a stronger target-specific correlation:

- The matched stock BL31 writes exactly 0x08 to PMU register 0xf0 in its special branch, then sets register 0x27 bit 1.
- Allwinner AXP2202 U-Boot source (itlhd/u-boot-2018 commit 3cb41e264f0d7a75829b5e81fd8f3ca796fa657c) names 0xf0 DATA_BUFFER3; get_sys_mode() checks bit 3 and maps it to SUNXI_CHARGING_FLAG (0x61).
- The same U-Boot source maps that charging flag to AXP_BOOT_SOURCE_CHARGER in its power manager. This makes the matched BL31's 0xf0=0x08 write a strong charging-mode marker, not an arbitrary register write.
- The X-Powers AXP717 datasheet defines register 0x27 bit 1 as restart and bit 0 as Soft PWROFF. The matched BL31 sets bit 1 in the special VBUS/battery branch and bit 0 in its normal/fallback AXP2202 branch.
- The alternate SyterKit register header's 0xf0 EFUS_OP_CFG label and the absence of 0xf0 in the reviewed AXP717 datasheet remain a reason not to generalize this semantic to every AXP717-family silicon revision. For this RG34XX AXP2202 BSP/BL31 lineage, however, the Allwinner AXP2202 driver is the directly relevant source.

See the appended 2026-11-29 section in docs/rg34xx-bl31-psci-power-ops-audit-20261128.md for instruction addresses, chip-ID branches, status-register predicate, regression pins and the implementation disposition.