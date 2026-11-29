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


## New target report: PMIC + PSCI candidate symbols observed in the running RG34XX kernel

Report: `reports/rg34xx-inventory-20261128-2341-pmic/`, captured 2026-11-28 23:41 local time.

### Target facts now established

- Kernel identity remains `Linux 4.9.170 #19`, build time Tue May 26 13:58:08 CST 2026.
- `/sys/kernel/notes` build-id note hash: `6065c1a7ae894047f0e902551811b39d0c5a11b5afd894083eae46497d56e12d`. The actual build-id bytes are `a1 d2 11 f8 47 a5 fb 69 fe 98 98 e1 5f bc cd d3 ea 8d 7b 68`.
- Boot0 stable body, TOC1 package, BL31 monitor and TOC1 DTB fingerprints match the earlier captures; this new report does not indicate a firmware update.
- The PMIC framework configuration is more specific than the earlier report stated:
  - `CONFIG_MFD_AXP2101=y`
  - `CONFIG_MFD_AXP2101_I2C=y`
  - `CONFIG_REGULATOR_AXP2101=y`
  - `CONFIG_INPUT_AXP2101_PEK=y`
  - `CONFIG_AXP2202_POWER=y`
  - `CONFIG_MFD_AXP20X_I2C` is not set.
- Runtime binding tree:
  - I²C client `5-0034` / `axp2202` bound to `axp20x-i2c`.
  - Child platform devices are bound to `axp2101-pek`, `axp2101-regulator`, `axp2202-bat-power-supply`, and `axp2202-usb-power-supply`.
  - This reconciles the naming split: AXP2101 MFD/I²C framework with an AXP2202-compatible PMIC and AXP2202-specific battery/USB children. The driver directory name `axp20x-i2c` does not imply `CONFIG_MFD_AXP20X_I2C` or upstream AXP20X register-map equivalence.

### Target symbol names present (addresses intentionally discarded)

The running kernel's `/proc/kallsyms` includes all of the following:

- AXP MFD/I²C candidate implementation: `axp20x_power_off`, `axp20x_pm_power_off`, `axp20x_device_probe`, `axp20x_device_remove`, `axp20x_device_shutdown`, `axp20x_i2c_probe`, `axp20x_i2c_remove`, `axp20x_i2c_shutdown`, `axp2101_i2c_driver`, `axp2101_i2c_init`.
- PSCI candidate implementation: `psci_sys_poweroff`.
- Generic poweroff infrastructure: `machine_power_off`, `kernel_power_off`, `do_poweroff`, `pm_power_off`, `pm_power_off_prepare`, `orderly_poweroff`.
- Additional names requiring careful classification: `sunxi_pm_callback_power_off`, `set_pm_poweroff`, `__mgmt_power_off`, `axp2202_bat_shutdown`, `axp2202_usb_shutdown`.

Symbol presence establishes that code/data names exist in the built kernel; it does not establish call graph, function-pointer value, registration order, or which callback wins.

### False-positive classification from public 4.9 source comparison

- In public Allwinner Linux 4.9 Mali source, `sunxi_pm_callback_power_off` is a Mali GPU power-management callback, not the system power-off function.
- In public Mali kbase core source, `set_pm_poweroff` is the store callback for a GPU-specific sysfs tuning attribute `pm_poweroff`; it sets GPU idle power-off timer parameters, not the kernel's global `pm_power_off` pointer.
- `axp20x_device_shutdown` in the inspected AXP2101 MFD lineage only disables the PMIC IRQ when present; it is not the final PMIC poweroff callback.
- Therefore do not treat every symbol containing `power_off` or `shutdown` as a system power-off owner.

### What this narrows, and what it does not

The exact target has both `axp20x_power_off` and `psci_sys_poweroff` symbol names, and both relevant AXP/PSCI code families appear built in. This narrows the investigation to the callback registration/assignment path. The report intentionally discarded symbol addresses and does not expose the current value of the global `pm_power_off` function pointer. We still cannot say whether PSCI or AXP owns the final callback, or whether a vendor-specific path overrides both.

### Next exact-target recovery path

The report identifies partition 4 as `PARTNAME=boot`, 64 MiB, start LBA 303104; partition 2 is `boot-resource`, 32 MiB. Neither is mounted in the captured Linux session. The next static route should identify their filesystem/container formats and locate the actual 4.9.170 kernel image or vmlinux/System.map if present, then analyze the exact kernel offline. Prefer metadata/format discovery first; any raw partition extraction remains read-only and must be bounded to the identified boot partition. Do not probe kernel memory, use `/dev/mem`, or read a live `pm_power_off` pointer.

### Capture boundary and CI

- The new report only used procfs/sysfs and existing dmesg text. It did not open I²C devices, scan buses, access PMIC registers, use MMIO/SMC, or write storage.
- H700 boot audit #1906 (run `46160886926`, commit `572ab1ed7693`) passed host-tools and Windows PowerShell.
- H700 boot audit #1907 (run `46160891608`, commit `a623682d2e30`) passed host-tools and Windows PowerShell.
- Earlier AArch32/AArch64 compile check #702 passed both compile-freestanding-objects and storage-host-regression.

Safety gates remain closed: no payload execution, PMIC access, MMIO/SMC, DRAM content access, TF/Boot0/TOC1 write, or firmware flashing.


## Follow-up refinement: avoid interpreting broad kallsyms matches as system poweroff callbacks

- Public Allwinner Linux 4.9 Mali source confirms `sunxi_pm_callback_power_off` is the Mali GPU platform's device power-off callback.
- Public Mali kbase core source documents `set_pm_poweroff` as the sysfs store handler for GPU idle power-off timer parameters (`gpu_poweroff_time`, shader ticks, GPU ticks), not the global Linux `pm_power_off` callback.
- In the public AXP2101 MFD lineage, `axp20x_device_shutdown()` disables the PMIC IRQ and returns; it is not the global final poweroff callback. The global callback candidate is the separate `axp20x_power_off()`.
- At this historical audit stage, these classifications were source-lineage corroboration, not exact target call-graph proof. The 2026-11-29 raw-FDT and init-order evidence later upgrades PSCI to strongly favored, while exact target pointer proof remains open.

## Next read-only collection refinement

- Collector commit `4649c1fce86e5620a8a08aecf1dff1dcc7274698` adds `boot-partition-metadata.txt`: sysfs metadata plus `blkid -p -o export` against only the named `boot-resource` and `boot` partitions. It does not mount partitions, read their payload contents, or write them.
- The same collector's filtered config view now includes ARM PSCI configuration symbols.
- Safety-test commit `2c064873ca7053a9a1bdea78c881a62fea2a2cc7` guards the metadata-only behavior. CI #1910 / #703 and #1911 / #704 were still running when this note was written; do not count them green until both workflows finish.
- Once the updated report is uploaded, identify whether boot partition 4 or boot-resource partition 2 contains a kernel image/container. Only then decide whether a bounded read-only extraction is useful for offline disassembly. No mounting, partition writes, kernel memory reads, or PMIC operations.


## CI correction for boot partition metadata test

- Initial H700 audit #1911 (run `46161924958`) and compile/storage check #704 (run `46161924923`) failed because a new safety assertion banned the token `fdisk` globally, while the existing collector already uses `fdisk -l` strictly as a read-only partition listing fallback. The collector itself did not invoke a write mode.
- Corrected the test to allow only the existing `fdisk -l` invocation and reject other fdisk invocation forms. Test-only correction commit: `7c38492bb686aa8b14457c1eb910003d426b41ca`. Await its rerun before considering the change green.


## Final CI reconciliation for read-only boot partition metadata probe

- Collector commit `4649c1fce86e5620a8a08aecf1dff1dcc7274698`: H700 boot audit #1910 (run `46161920006`) passed both jobs; AArch32/AArch64 compile/storage check #703 (run `46161919965`) passed both jobs.
- Safety-test revision `2c064873ca7053a9a1bdea78c881a62fea2a2cc7` failed H700 #1911 (run `46161924958`) and compile/storage #704 (run `46161924923`) because the test banned all `fdisk` tokens, including the collector's pre-existing read-only `fdisk -l` fallback. This was a test assertion defect, not a collector write or hardware action.
- Corrected safety-test commit `7c38492bb686aa8b14457c1eb910003d426b41ca` permits only the existing `fdisk -l` form and rejects other fdisk invocation forms. H700 #1914 (run `46162046094`) and AArch32/AArch64 compile/storage #705 (run `46162046080`) both passed.
- Documentation-only commits also passed: H700 #1915 (run `46162069067`) and #1916 (run `46162074380`). Historical #1912/#1913 failures used the same pre-correction test and are retained as failures.
- Historical pre-23:56 note; superseded by the report at `reports/rg34xx-inventory-20261128-2356-bootfmt/`, which supplies p2/p4 metadata and `CONFIG_ARM_PSCI_FW=y`.


## 2026-11-29 follow-up: PSCI firmware config enabled; boot partition format evidence

The 2026-11-28 23:56 report at `reports/rg34xx-inventory-20261128-2356-bootfmt/` adds the missing metadata view and the expanded kernel config:

- Target config explicitly reports `CONFIG_ARM_PSCI_FW=y`; the filtered kallsyms list contains `psci_sys_poweroff`, `axp20x_power_off`, and the global `pm_power_off` symbol. This is stronger than the previous report: PSCI firmware support is configured into the running kernel and the PSCI system-poweroff function name is present. It is still not a runtime callback-owner proof. The report contains no addresses and no live `pm_power_off` pointer value; PSCI conduit initialization and successful SYSTEM_OFF method availability are not independently established by this evidence.
- The same report confirms the AXP2101 MFD / AXP2202 PMIC configuration and runtime binding from the prior capture. Thus both candidate code families are present in the target build; do not choose one based on config or binding alone.
- Partition metadata: p2 `boot-resource` is 32 MiB VFAT (`LABEL="Volumn"`); p4 `boot` is 64 MiB and has no filesystem signature recognized by `blkid -p`. This supports treating p4 as a non-filesystem boot-data region for planning, but does **not** prove a specific container, 32 KiB payload, payload offset, or load address. The probe only checks recognized signatures at bounded locations; it is not a full-partition content scan.
- The TOC1 manifest contains only U-Boot (1 MiB), monitor (107216 B), DTBO (2336 B), and DTB (144384 B). It does not expose the Linux 4.9.170 kernel image or System.map. The report's Linux memblock snapshot is post-boot evidence only and cannot be promoted into a BL33 memory map.
- Collector safety wording must be precise: `blkid -p` is read-only but reads a bounded amount of media at the partition start. This capture had no mount, write, p4 payload extraction, or full-partition read. Do not claim zero partition-byte reads, and do not repeat the probe if zero-media-read is required.
- At the 23:56 report-only stage, exact poweroff ownership remained open. The 2026-11-29 raw-FDT and source-order review now strongly favors PSCI; exact target binary/source recovery is still required for a definitive call-graph proof. No custom kernel probe, live-memory read, raw I2C, PMIC access, MMIO/SMC, or payload execution.


## 2026-11-29 boot image path lead from the CRC-validated U-Boot environment

The 23:56 target report includes a parsed env-report.json for the existing p3 environment capture:

- Environment format candidate: Allwinner/U-Boot CRC32 + NUL-separated variables; CRC matches 0xe3b6e401 over 131068 data bytes at offset 4; 25 variables.
- Stored boot_normal: 'sunxi_flash read 45000000 boot;bootm 45000000'.
- Stored boot_recovery: 'sunxi_flash read 45000000 recovery;bootm 45000000'.
- GPT/sysfs identify boot as p4, 64 MiB, start LBA 303104. If this captured boot_normal is executed, it reads the named p4 partition to RAM address 0x45000000 and calls bootm. This is a strong target-specific boot-image path lead.
- However, the stored bootcmd is 'run setargs_nand boot_normal', whereas the actual Linux command line has root=/dev/mmcblk0p5. The environment parser itself warns that CRC validity does not prove this copy was selected or that board startup code did not alter the active command. Therefore treat the command as a stored configuration candidate, not a proven live boot trace.
- Public KNULLI H700 documentation describes the boot image as containing kernel, ramdisk, and bootargs, and notes that Anbernic's RG34XX kernel/u-boot source is unpublished; this supports the boot-image interpretation but is not a substitute for exact RG34XX binary evidence. Its sample partition offsets belong to a different H700 layout and must not be transplanted to this RG34XX target.
- This narrows the exact-kernel artifact search: p4 is the leading candidate container consumed by bootm, while the TOC1 package separately contains U-Boot, monitor, DTBO, and DTB only. The p4 internal format, kernel offset, 32 KiB payload hypothesis, and load/entry ABI remain unverified.
- No p4 bytes were read or extracted as part of this analysis. Do not mount or read p4 under the current scope. A future p4 extraction would require explicit scope authorization; until then, continue with source recovery and metadata-only work.


## 2026-11-29 stronger PSCI ownership inference from raw FDT and init ordering

### New target DTB evidence

The published raw FDT binaries were parsed offline (the summarized live-fdt.json does not enumerate every root-level node):

- Live FDT SHA-256 (published/redacted): 5128d62ff44a94df871e2f5a84d9a24e8ce2d6c24c57cf4883041d1cb7b19b37.
- TOC1 embedded DTB SHA-256: c28c87380ffab00148bf4dc457e70b8c6c576470dcfbc53df64addddf89603a1.
- Both contain /psci, compatible arm,psci-1.0, method smc. CPU0-CPU3 each declare enable-method=psci.
- The target kernel config has CONFIG_ARM_PSCI_FW=y; target symbol names include psci_sys_poweroff, axp20x_power_off, axp20x_pm_power_off, and pm_power_off. The target also reports all four CPUs online.

This confirms the DT describes a PSCI v1.0 SMC conduit and the kernel includes PSCI support. It is materially stronger than symbol presence alone. It still does not expose the live function-pointer value.

### Public Allwinner 4.9 source-order cross-check

Inspected the exact previously cited source lineage, CrealityTech/sonic_pad_os commit 7f37a7fbf4ad59907034715e3d967b9177de1cd4:

1. lichee/linux-4.9/arch/arm64/kernel/setup.c calls psci_dt_init() from setup_arch before cpu_read_bootcpu_ops() and smp_init_cpus().
2. lichee/linux-4.9/drivers/firmware/psci.c: psci_0_2_set_functions() assigns pm_power_off = psci_sys_poweroff after successful PSCI probing.
3. lichee/linux-4.9/drivers/mfd/axp2101.c: axp20x_device_probe() sets its PMIC owner pointer, but only assigns pm_power_off = axp20x_power_off when !pm_power_off.

Therefore, if the target follows this source-lineage behavior, the valid /psci node and SMC conduit let PSCI claim the global hook during setup_arch; the later AXP2101 I2C/MFD probe sees a non-NULL pointer and leaves PSCI in control. The target's AXP poweroff function can still appear in kallsyms even when it is not the active callback.

### Assessment and confidence boundary

**PSCI is strongly favored as the owner of the target Linux pm_power_off hook.** This is a high-confidence inference from target DTB + config + symbols + SMP state and the matching Allwinner 4.9 init ordering. It is not yet an exact target binary proof: Anbernic's vendor kernel may contain downstream changes or a later unconditional callback assignment. Keep the formal status as source-order-inferred / exact-pointer-unverified until exact 4.9.170 kernel image or source is recovered.

Engineering disposition: no raw AXP I2C shutdown path; preserve kernel-managed PSCI shutdown in stock Linux. For standalone Linkslot, PSCI SYSTEM_OFF is the leading platform poweroff candidate, subject to the separate BL31/SMC ABI and memory ownership gates. No SMC execution or hardware test is authorized by this static finding.


## 2026-11-29 evidence hygiene: filtered dmesg and RG34XX-specific image layout

- dmesg-hardware-lines.txt is generated by a grep filter that does not include psci, firmware, smc, or hvc. It therefore cannot be used to argue that PSCI initialization did not happen merely because a PSCI detection line is absent. The raw DTB + Kconfig + CPU enable-method evidence remains the basis of the PSCI inference.
- KNULLI's RG34XX-specific genimage.cfg (knulli-cfw/knulli-linux commit 57afa662009641d181f57241bcc480119b131530) places the H700 boot package at byte offset 16793600, but defines its own boot partition at 36 MiB. The stock target report labels p1 at 36 MiB as special and p4 at 148 MiB as boot. Therefore KNULLI's build layout is not interchangeable with the stock RG34XX GPT; only the boot-package offset is a cross-check, not a source of target p4 offsets.
- The exact public Allwinner source blobs used for the callback ordering review are setup.c b5222094ab52db6fb56ea196767ba45e547a5920, psci.c 3c7129028764912ad6b4ce5210cae430823fd94d, and axp2101.c 0b15e526bd8f82f1cb631f16250e92ac3c8f950e, all at commit 7f37a7fbf4ad59907034715e3d967b9177de1cd4. These are source-lineage references, not a claim that Anbernic published the exact target source.


## 2026-11-29 public RG34XX stock-derived boot artifact identified (not extracted)

A metadata-only search found an exact-SKU public artifact route in `pvaibhav/BaseOS`:

- BaseOS commit: `d299e27139abf2b2f5e83489c2b8537405b5c9d0`.
- Prepared manifest: `manifest/prepared/rg34xx.json`, blob `8fadc1784bf78460edb9039115411debdfc738e7`.
- Model is explicitly `RG34XX` (non-SP). Source image recorded by the manifest: `RG34XX-V1.0.6-BASE-20260526-mod-v3.9.9.img`.
- The preserved p4 `boot` partition is LBA 303104, 131072 sectors / 64 MiB, SHA-256 `bc53333953f5f6e0962705e08f626f809d6afad88fcd714e2af96416b7f1afdf`. Its geometry exactly matches the user's published inventory. Exact byte identity to the user's current card remains unverified.
- Pinned prepared archive URL: `https://github.com/pvaibhav/BaseOS/releases/download/prepared-20260914/baseos-prepared-20260914.tar.zst`; archive SHA-256 `86a0186b5ac8ab907dc1d5c24220c9fcd94f38dd9dc3fddb7fb5cf59d4c7719f`. The per-target RG34XX boot-prefix manifest entry is 222298112 bytes, SHA-256 `fb75bc4c835fa74ff41c0a1fdbe79b8871a960fc249716847fb7be529835c3c3`. BaseOS documents this prepared input as carrying the stock boot partition containing the 4.9.170 kernel and initramfs.
- BaseOS's all-target survey reports RG34XX boot-image kernel size 17461256 bytes and abbreviated fingerprint `39cf8c3eb9a75ff0` (64-bit survey digest, not SHA-256), with a 4.9.170 Linux banner. Treat this only as a candidate comparison key.

This is a concrete route to an exact-SKU stock-derived binary, but not proof that this archived image matches the currently installed firmware or that the public Allwinner source lineage is the exact Anbernic source. No archive was downloaded or unpacked; no p4 bytes were read, mounted, extracted, or executed. The current restriction on p4 inspection remains in force. If scope is later expanded, first verify the archive SHA-256, then compare the candidate p4 partition hash to an authorized reference; only after explicit authorization may its bytes be inspected offline. No hardware, MMIO, I2C, PMIC, or SMC operation is part of this path.


## 2026-11-29 exact kernel hash and emulated stock boot trace

The public BaseOS RG34XX metadata was cross-checked beyond the abbreviated survey digest:

- BaseOS `experiments/h700-kernel-gzip/evidence/build-matrix.json` blob `dcd83e5eb66b4ff673922464492a5324bad27e3f` records RG34XX kernel SHA-256 `39cf8c3eb9a75ff0eda51b4074cd65860c5aa5386093bcaf69339819421d84b7`, size 17461256 bytes, original p4 boot-partition SHA-256 `bc53333953f5f6e0962705e08f626f809d6afad88fcd714e2af96416b7f1afdf`, boot package offset 16793600, package size 1310720, and boot image size 9766912 bytes.
- BaseOS `src/h700-speaker-amp/profiles.json` blob `16d9dfb7110c6ae5010d5c1bc63f82a63343ee51` independently repeats the full kernel SHA-256 and records config SHA-256 `227791d28d252d19c1dc94f8315d2e32af66ea8d88b56fb6a22940c583589afd`. The previously cited `39cf8c3eb9a75ff0` is merely its 64-bit prefix.
- BaseOS `experiments/h700-boot-speed/evidence/fast-boot-emulation.log` blob `5e9e51786198d61dc4ce88dbd607c4c71fafc557` reports a software-emulated RG34XX stock boot path: kernel jump with 17461256-byte kernel at `0x40080000`, initramfs 2606324 bytes copied to `0x42000000`, boot package at byte offset 16793600. This supports the candidate stock boot flow only; these addresses are not a validated RAM ownership map, not proof of DRAM size, and not linker/heap/stack values for Linkslot BL33.

The build-matrix original p4 hash matches the earlier prepared-manifest p4 hash exactly, strengthening the provenance chain inside this public BaseOS artifact set. It still does not establish that the user's currently installed p4 has that hash. No package/archive was downloaded, unpacked, or inspected at the p4-byte level. The exact kernel SHA is a candidate identity for a future explicitly authorized offline artifact comparison; it does not establish exact Anbernic source availability, the global Linux `pm_power_off` pointer at runtime, BL31 PSCI behavior, or BL33 memory safety.


## 2026-11-29 SenkOS and upstream TF-A SYSTEM_OFF compatibility boundary

SenkOS commit 802be0c07939ab4f729f901d3c275101754e9e34 has an explicit non-SP RG34XX DTS, but its H700 reference hardware documentation identifies AXP717. Its TF-A patch 0001-allwinner-h616-psci-system-suspend.patch adds an SRAM-stub-based PSCI SYSTEM_SUSPEND path (DRAM self-refresh + WFI + resume); the new PSCI ops table retains .system_off = sunxi_system_off. It is therefore a suspend implementation, not a new power-off implementation. The LPDDR3/LPDDR4 stub-selection architecture is a useful BL31 reference, but suspend/super-standby is outside this project's initial product scope.

The public upstream TF-A comparison is especially important:

- plat/allwinner/common/sunxi_native_pm.c, blob 28abd3c67ed4d3d19ad81d015627f241e4b57385, defines sunxi_system_off() as GIC CPU-interface disable -> sunxi_power_down() -> CPU power-off for other CPUs and self if control returns.
- plat/allwinner/sun50i_h616/sunxi_power.c, blob 8ae16bbce900d1073262ad41006baaace3093912, recognises PMIC enum values AXP305, AXP313 and AXP717 in sunxi_power_down(); it has no AXP2101 case.
- SenkOS's H700 recipe and hardware documentation are AXP717-oriented. **Corrected 2026-11-29:** the earlier statement that "the uploaded RG34XX inventory identifies AXP2101" was a naming error. `AXP2101` appears only in the Linux driver/config naming (`CONFIG_MFD_AXP2101`, `axp2101-pek`, `axp2101-regulator`); the runtime PMIC I2C client (`5-0034`) and the stock DT binding are **`x-powers,axp2202`** (AXP2202). See [senkos PMIC binding audit](rg34xx-senkos-pmic-binding-audit-20261129.md). Thus SenkOS's board DTS lineage and suspend design are relevant, but its PMIC-specific shutdown behavior cannot be transplanted or used as proof of the stock target's power-off path.

Assessment: PSCI SYSTEM_OFF remains the correct standard interface to investigate at the non-secure/secure boundary, but successful SMC dispatch does not prove physical power removal. We need exact stock BL31 evidence for **AXP2202** handling (or a vendor-specific alternative) before qualifying shutdown. The upstream code's lack of an AXP2202/AXP717-class case is a compatibility gap to resolve, not proof that the stock device cannot shut down; its vendor BL31 may contain additional support. No PMIC register access, I2C, MMIO or SMC was performed, and no register sequence should be copied into userspace.
