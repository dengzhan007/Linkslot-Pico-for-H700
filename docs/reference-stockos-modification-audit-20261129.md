# Reference audit: cbepx-me Anbernic H700 StockOS Modification

Date: 2026-11-29

Upstream: https://github.com/cbepx-me/Anbernic-H700-RG-xx-StockOS-Modification
Reviewed default branch: \`main\`, latest observed commit \`9511ace9e40a6aea4d4cbf2d6a4215c3541ac2f4\`
Reviewed files:
- \`README.md\`
- \`Modify_System_Settings/README.md\`
- \`Modify_System_Settings/mod_set/set.py\`
- \`Modify_System_Settings/mod_set/menu_config.json\`
- \`Modify_System_Tools/README.md\`
- \`Modify_System_Tools/mod_tools/set.py\`
- \`Temporary_SSH_Server/README.md\`
- \`Temporary_SSH_Server/Temporary_SSH_Server.sh\`
- \`Temp/README.md\`

## Applicability

The upstream README explicitly lists RG34xx and RG34xx SP among supported models and describes 64-bit StockOS images, upgrade packages, and customization tools. The settings utility's model table also includes RG34xx. This makes it a useful RG34XX StockOS behavior/reference project, not merely an H700-family project.

The repository is primarily a userland StockOS modification/tool collection (Python/SDL2 UI, shell launchers, config handlers). Its tracked tree does not contain the original H700 kernel source, LK port, BL31/BL33 implementation, or a reproducible low-level platform build. It is not a replacement for the project's boot-chain sources.

## Confirmed reusable findings

### 1. Kernel-managed work LED interface

\`Modify_System_Settings/mod_set/set.py::handle_led()\` accesses:

\`/sys/class/power_supply/axp2202-battery/work_led\`

The setting modes update this sysfs node and two persistent config markers under \`/mnt/mod/ctrl/configs/\`:

- OFF: write \`0\`; create \`led_boot.cfg\` containing \`0\`; remove \`led_launch.cfg\`.
- ON: write \`1\`; remove both marker files.
- AUTO: write \`0\`; remove \`led_boot.cfg\`; create \`led_launch.cfg\` containing \`0\`.

The menu's selected mode is inferred from marker-file existence, not by reading the sysfs value. This distinction matters: these files encode policy/state for other StockOS components, while the sysfs node is the immediate kernel-facing control surface.

This is valuable evidence that the running StockOS kernel exposes a named work-LED control to user space. It aligns semantically with the exact RG34XX DTB's \`work_led\` property / PI12 identity, but it does not by itself prove electrical polarity, physical optical mapping, early-BL33 accessibility, or the exact kernel driver implementation.

Project decision:
- Keep PI12 as a board-declared work/status LED candidate, not a dedicated power LED.
- Do not add direct PI12 MMIO writes to BL33 based on this repository.
- If/when a Linux-kernel runtime is used, prefer a capability-checked kernel LED interface over raw GPIO MMIO; validate the sysfs ABI and ownership on the exact target image first.
- The \`led_boot.cfg\` / \`led_launch.cfg\` policy markers are StockOS-specific and must not be copied as if they were a hardware ABI.

### 2. Power-management settings surface

The utility writes the following configuration keys:
- \`power.key\` (three selectable values)
- \`power.lock\` (two values)
- \`power.hdmi\` (two values)

The reviewed code stores these values in \`/mnt/mod/ctrl/configs/system.cfg\`; it does not establish the meanings or implementation of each option in the kernel. This is a useful map of StockOS userland policy knobs, not evidence for the Linkslot platform power API or H700 PMIC/PSCI behavior.

### 3. Runtime observability and maintenance

The Temp/System Monitor documentation identifies CPU/GPU/VE/DDR temperature zones and battery temperature, percentage, voltage and charging status as user-visible runtime telemetry. It is a useful checklist for a future Linux runtime diagnostics page. It does not provide a source-backed DVFS implementation or CPU-frequency control.

The temporary SSH helper assumes WLAN, systemd and \`mpv\`; its README documents root/root credentials. Do not copy those credentials or its service policy. Our LAN-only management endpoint must use its own authentication and lifecycle design.

## Explicit non-reuse / safety exclusions

\`Modify_System_Tools/mod_tools/set.py\` contains a Gamma-kernel switching path that:
- reads a kernel region from \`/dev/mmcblk0p4\` using \`dd\`;
- writes a replacement kernel to \`/dev/mmcblk0p4\` using \`dd\`;
- calls \`sync\` and \`reboot\`.

This is a destructive system-modification workflow and is not part of our project. Do not invoke, port, or adapt it for the RG34XX TF-only test strategy.

The online upgrade tooling downloads, extracts, and prepares StockOS update packages. It is not a suitable substitute for our reproducible host-only package pipeline without a separate provenance, signature, rollback, and format audit.

## Value assessment

| Area | Value to Linkslot-Pico-for-H700 | Decision |
|---|---|---|
| RG34XX model coverage | High | Use as a target-specific userland reference |
| Work LED sysfs interface | High | Record interface; no BL33 MMIO change |
| LED boot/launch policy markers | Medium | Understand semantics; do not adopt StockOS paths |
| Power key / lock / HDMI settings | Medium | Reference policy keys only |
| Temperature/battery telemetry | Medium | Future diagnostics checklist |
| SSH helper | Low / security caveat | Do not reuse root/root design |
| Gamma kernel writer | Negative risk | Explicitly exclude |
| Kernel/BL33/LK source | Not present in tracked tree | Not a low-level source dependency |
| CPU frequency control | Not found in reviewed tracked files | Continue using our own pinned runtime evidence and kernel interfaces |

## Scope and safety

This was a read-only source review. No scripts were run, no StockOS image was downloaded or modified, no device or TF card was accessed, and no kernel/firmware write or payload execution occurred.


## Cross-project corroboration found after the initial audit

The same work-LED sysfs ABI is used by two independent H700 software projects:

1. **pvaibhav/BaseOS**, pinned at \`d299e27139abf2b2f5e83489c2b8537405b5c9d0\`, file \`overlay/usr/sbin/baseos-charger\`: after an explicit POWER hold is accepted, the charger-boot path writes \`1\n\` to \`/sys/class/power_supply/axp2202-battery/work_led\`. It deliberately does not render on ordinary boots or idle charging.
2. **slot-cfw/slot**, pinned at \`8fbc6084ece5bc9b4b18a0fb6ef423df21606f49\`, file \`card/System/led.sh\`: the \`green()\` routine writes \`1\` to \`work_led\` and \`0\` to \`lowpwr_led\`; \`red()\` writes the inverse; \`dark()\` writes \`0\` to both. Its policy uses battery capacity hysteresis and charger status.

This strengthens the user-visible semantics:
- sysfs \`work_led=1\` means the kernel-managed work/green indicator is requested on;
- sysfs \`lowpwr_led=1\` means the low-power/red indicator is requested on;
- both values \`0\` request both indicators off.

It does **not** establish the underlying GPIO electrical active level. The kernel LED/power-supply driver translates the sysfs request to board GPIO operations. Therefore do not reinterpret sysfs value 1 as a direct GPIO high write.

This evidence is particularly useful for the product requirement that the power indicator be visible during startup: a Linux userspace service can request the work LED through the kernel ABI after that ABI exists, while early BL33 still has no qualified direct GPIO path. It does not prove the same interface exists before Linux or that BL33 can safely access PI12.

Pinned source links:
- [BaseOS charger boot helper](https://github.com/pvaibhav/BaseOS/blob/d299e27139abf2b2f5e83489c2b8537405b5c9d0/overlay/usr/sbin/baseos-charger)
- [slot LED policy script](https://github.com/slot-cfw/slot/blob/8fbc6084ece5bc9b4b18a0fb6ef423df21606f49/card/System/led.sh)
- [StockOS settings handler](https://github.com/cbepx-me/Anbernic-H700-RG-xx-StockOS-Modification/blob/9511ace9e40a6aea4d4cbf2d6a4215c3541ac2f4/Modify_System_Settings/mod_set/set.py)


## Additional BaseOS early-boot behavior and CPU governor pattern

The pinned BaseOS charger helper also iterates over every writable/readable \`/sys/devices/system/cpu/cpufreq/policy*/scaling_governor\` node. It records each original value under \`/run/charger/restore\`, temporarily selects \`powersave\` while waiting for explicit charger-boot input, and restores the saved governor values before showing the work LED and splash.

This is a useful implementation pattern for any future temporary CPU policy:
1. enumerate all cpufreq policies rather than assuming policy0;
2. read and preserve each prior value;
3. change only nodes that are both readable and writable;
4. restore the exact prior values on the normal exit path.

It is not a performance-mode implementation, does not define safe game frequencies, and must not be copied without robust crash/power-loss restoration. The StockOS Modification repository itself contains no CPU-frequency tuning implementation in the reviewed tracked files; its \`power.key\` setting is unrelated to cpufreq.
