# RG34XX AXP2202 Linux 4.9 kernel power-off ownership audit — 2026-11-28

## Scope and evidence hierarchy

This is a source-lineage audit, not a recovered copy of the exact Anbernic RG34XX kernel source.

Target runtime evidence from `reports/rg34xx-inventory-20261128-i2c/` establishes:

- Linux `4.9.170 #19`, AArch64, GCC 5.3.1.
- `/sys/bus/i2c/devices/5-0034` is the AXP2202 client at address `0x34`, parent TWI5 / MMIO base `0x07081400`.
- It is bound to I²C driver `axp20x-i2c`.
- `CONFIG_I2C=y`, `CONFIG_I2C_CHARDEV=y`, `CONFIG_I2C_SUNXI=y`.
- The current inventory's kernel provenance excerpt includes `CONFIG_REGULATOR_AXP2101=y`; it does not yet contain a PMIC-filtered `/proc/kallsyms` symbol list or a complete PMIC Kconfig matrix.

The KNULLI RG34XX developer page independently identifies the stock kernel as Allwinner BSP 4.9.170 and states that Anbernic has not published the RG34XX kernel source; KNULLI ships the stock kernel as an extracted binary. This is why a public 4.9 BSP source match must remain a reference, not an exact target-source claim:
https://knulli.org/devices/anbernic/rg34xx/

## Closest public 4.9 BSP source examined

Inspected the public Allwinner-derived Linux 4.9 source in `CrealityTech/sonic_pad_os`, commit `7f37a7fbf4ad59907034715e3d967b9177de1cd4`:

- `lichee/linux-4.9/drivers/mfd/axp2101.c`
- `lichee/linux-4.9/drivers/regulator/axp2101-regulator.c`
- `lichee/linux-4.9/drivers/power/supply/axp2202_charger.c`

Relevant source facts in that lineage:

1. The MFD core defines `axp20x_pm_power_off` and `axp20x_power_off()`.
2. `axp20x_power_off()` returns immediately for the AXP288 variant; otherwise it calls `regmap_write(..., AXP20X_OFF_CTRL, AXP20X_OFF)`, then waits 500 ms.
3. `axp20x_device_probe()` creates MFD child devices, stores the PMIC as the global power-off owner, initializes AXP sysfs, and assigns `pm_power_off = axp20x_power_off` only if `pm_power_off` is not already populated.
4. `axp20x_device_remove()` clears the global PMIC owner and `pm_power_off` callback if this device owns it.
5. The separate `axp2202_charger.c` platform driver's `.shutdown` callback is charger policy (`axp2202_shutdown`), not by itself proof of final system power removal.

This shows that at least one Allwinner 4.9 AXP MFD lineage delegates final poweroff to the kernel via the legacy `pm_power_off` hook. It is a strong lead because the RG34XX runtime reports an `axp20x-i2c` driver binding, but it is not yet proof that the exact RG34XX build uses the same MFD core implementation, register definition, variant handling, or callback registration.

## Implications for Linkslot

- Do not implement direct userspace I²C access to `/dev/i2c-5`.
- Do not transplant the public BSP's `AXP20X_OFF_CTRL` write or 500 ms delay into a Linkslot C platform layer.
- If the target kernel has already installed `pm_power_off`, a normal Linux orderly poweroff may already reach the PMIC through the kernel-owned regmap path. A second Linkslot PMIC write could race or duplicate that operation.
- Keep process quiescing and filesystem sync in userspace; leave final PMIC ownership with the kernel unless exact target evidence proves otherwise.
- Keep the vendor BL31 PSCI SYSTEM_OFF path as a separate firmware-level implementation. The existence of a Linux callback does not establish whether PSCI SYSTEM_OFF is called, bypassed, or reached after the Linux shutdown callback on this stock boot chain.

## Remaining exact-target questions

1. Does the running RG34XX kernel contain `axp20x_power_off` or another PMIC-specific shutdown function?
2. Does the target `axp20x_device_probe` assign the global `pm_power_off` hook, and is that hook later overwritten by another platform driver?
3. Which variant-specific register map and PMIC child-driver stack is present in the target build?
4. Does the Linux poweroff sequence call the PSCI SYSTEM_OFF conduit after `pm_power_off`, or does the vendor kernel use a different terminal path?
5. Is there any independent power-off hook registered by board code or a vendor platform driver?

The stock kernel image is not currently in the new I²C report as a directly disassemblable ELF/vmlinux, and the prior `kernel-driver-provenance.txt` captured CPUFreq symbols only. A bounded follow-up inventory now adds PMIC/AXP symbol names (without addresses), PMIC-related Kconfig entries, and PMIC driver sysfs metadata. It deliberately does not dump all of `/proc/kallsyms` or expose kernel symbol addresses.

## Follow-up collector and CI

- Collector change: commit `3f3168e98023077470ccef4462cbc6b08989f291`.
- Safety-test change: `89f8e1dcf59edec822a778e7bf553424316b1154` initially had one assertion-string mismatch; run #1902 failed only the host safety test due that test assertion, not a collector execution or hardware issue.
- Corrected assertion: commit `5ffd1879407c32bdc1184c53eddbc51601fba2c0`.
- H700 boot audit #1903, run ID `46160712546`, commit `5ffd1879407c`: host-tools and windows-powershell both passed.
- AArch32/AArch64 compile check #702, run ID `46160712550`, was still in progress at the time of this audit's update; do not count it as passed until Actions reports completion.
- Earlier run #1901 (collector-only commit) and compile check #700 completed successfully.

The user needs to rerun `scripts/run-rg34xx-inventory.ps1` with the updated collector and upload the generated report. The new `kernel-driver-provenance.txt` will contain the filtered PMIC symbol-name section. This is a read-only procfs/sysfs collection; no symbol is invoked and no PMIC register is accessed.

## Safety state

No payload execution, I²C device open, bus scan, PMIC register read/write, MMIO/SMC, DRAM content access, TF/Boot0/TOC1 write, or firmware flashing was performed or authorized.

- `H700_MEMORY_LAYOUT_APPROVED=false`
- `hardware_applied=0`
- `candidate_eligible=false`
- `hardware_qualified=false`


## Additional critical finding: AXP PMIC and PSCI can compete for the same legacy kernel power-off hook

A second source-lineage check shows why simply finding an AXP callback is not enough:

- ARM64 Linux 4.9 code in Android common has `machine_power_off()` call `pm_power_off()` after shutting down secondary CPUs. Reference: https://android.googlesource.com/kernel/common/+/ec6671589a07d9b27ff5832138ff435b3a3c9b09/arch/arm64/kernel/process.c
- The PSCI driver has a `psci_sys_poweroff()` function that invokes PSCI `SYSTEM_OFF`, and its initialization path assigns it to `pm_power_off` in the inspected kernel source lineage. Reference: https://code.googlesource.com/linux/torvalds/linux/+/68ff4a3ccda9f98c74f23c70c8c7c581f9eee931/drivers/firmware/psci/psci.c
- The inspected Allwinner AXP MFD 4.9 source assigns `axp20x_power_off` only under `if (!pm_power_off)`. Thus AXP and PSCI are potential competing providers of one legacy function pointer. Which one actually owns the target's final poweroff depends on exact target source, init ordering, and any vendor overrides.
- If PSCI owns the pointer, Linux terminal poweroff can invoke BL31 PSCI SYSTEM_OFF (the callback already statically audited in this project). If AXP MFD owns it, the kernel may instead write the PMIC OFF control register directly. Neither branch is yet proven for RG34XX.

This is now the highest-value blocker. The next report's filtered `/proc/kallsyms` can show whether both candidate functions exist, but symbol names alone cannot reveal the runtime value of the `pm_power_off` function pointer. A read-only capture of the pointer value is not available through ordinary sysfs/procfs, and we should not add a custom kernel probe or runtime instrumentation. Exact target kernel binary extraction/disassembly or source recovery is the preferred route.

Do not infer that the existence of BL31's PSCI SYSTEM_OFF callback means Linux calls it; nor infer that the AXP driver binding means its poweroff callback won registration.
