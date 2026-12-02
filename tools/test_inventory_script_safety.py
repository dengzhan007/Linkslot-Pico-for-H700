#!/usr/bin/env python3
"""Static safety regression for the on-device read-only inventory script."""

import re
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "collect-rg34xx-readonly-inventory.sh"
PFN_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "collect-rg34xx-dram-pfn-readonly.sh"


class InventoryScriptSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SCRIPT.read_text(encoding="utf-8")
        cls.lines = cls.source.splitlines()

    def test_every_dd_writes_only_to_the_report_directory(self):
        dd_lines = [
            line.strip()
            for line in self.lines
            if re.match(r"^\s*dd\s+", line)
        ]
        self.assertGreaterEqual(len(dd_lines), 2)
        for line in dd_lines:
            self.assertIn("if=", line, line)
            self.assertIn('of="$OUTDIR/', line, line)
            self.assertNotRegex(line, r"\bof\s*=\s*['\"]?\$?DISK\b", line)

    def test_expected_boot_regions_are_read_with_fixed_lengths(self):
        required = [
            'read_exact "boot0-primary" 16 256 "boot0-primary.bin"',
            'read_exact "boot0-secondary" 512 256 "boot0-secondary.bin"',
            'read_exact "toc1-package" 32800 2560 "toc1-package.bin"',
        ]
        for statement in required:
            self.assertIn(statement, self.source)

    def test_no_flash_or_power_mutation_commands(self):
        forbidden = re.compile(
            r"^\s*(?:sudo\s+)?(?:fw_setenv|flashcp|flash_erase|nandwrite|"
            r"sunxi-fel|reboot|poweroff|mkfs(?:\.\w+)?|parted)\b",
            re.IGNORECASE,
        )
        offenders = [line for line in self.lines if forbidden.search(line)]
        self.assertEqual(offenders, [])


    def test_windows_wrapper_only_runs_the_read_only_collector(self):
        runner = SCRIPT.parent / "run-rg34xx-inventory.ps1"
        source = runner.read_text(encoding="utf-8")
        self.assertIn("& adb @adbPrefix push $Collector $remoteScript", source)
        self.assertIn("& adb @adbPrefix shell sh $remoteScript $BlockDevice $remoteOutput", source)
        self.assertIn("& adb @adbPrefix pull $remoteOutput $OutputDirectory", source)
        self.assertIn('$FdtInspector = Join-Path $RepoRoot "tools\\inspect_h700_fdt.py"', source)
        self.assertIn("& $pythonExe @pythonArgs $FdtInspector $liveFdt", source)
        self.assertIn("& $pythonExe @pythonArgs $FdtInspector $packageDtb", source)
        self.assertIn('$EnvInspector = Join-Path $RepoRoot "tools\\inspect_h700_env.py"', source)
        self.assertIn("& $pythonExe @pythonArgs $EnvInspector $envImage", source)
        self.assertIn('$MemoryMapInspector = Join-Path $RepoRoot "tools\\inspect_h700_memory_map.py"', source)
        self.assertIn("$memoryMapCommandArgs += $memoryMapArgs", source)
        self.assertIn("& $pythonExe @memoryMapCommandArgs", source)
        self.assertIn('memory-map-report.json', source)
        self.assertIn('$SidCellInspector = Join-Path $RepoRoot "tools\\inspect_h700_sid_cells.py"', source)
        self.assertIn("& $pythonExe @pythonArgs $SidCellInspector $cpuPowerRuntime", source)
        self.assertIn('sid-cell-report.json', source)
        forbidden = re.compile(
            r"^\\s*&\\s*adb\\b.*\\bshell\\s+(?:reboot|poweroff|fw_setenv|"
            r"flashcp|flash_erase|nandwrite|sunxi-fel)\\b",
            re.IGNORECASE,
        )
        offenders = [line for line in source.splitlines() if forbidden.search(line)]
        self.assertEqual(offenders, [])


    def test_kernel_notes_build_id_is_decoded_after_read_only_pull(self):
        runner = SCRIPT.parent / "run-rg34xx-inventory.ps1"
        source = runner.read_text(encoding="utf-8")
        self.assertIn('tools\\inspect_linux_kernel_notes.py', source)
        self.assertIn('$KernelNotesInspector', source)
        self.assertIn('$kernelProvenance = Join-Path $OutputDirectory "kernel-driver-provenance.txt"', source)
        self.assertIn('& $pythonExe @pythonArgs $KernelNotesInspector --input $kernelProvenance', source)
        self.assertIn('"kernel-build-id.json"', source)
        self.assertIn('sha256sum /sys/kernel/notes', self.source)
        self.assertIn('[kernel_notes_first_256_bytes_hex]', self.source)
        self.assertIn('od -An -v -tx1 -N256 /sys/kernel/notes', self.source)

    def test_bl31_retention_pfn_collector_reads_both_source_pages_without_writing(self):
        source = PFN_SCRIPT.read_text(encoding="utf-8")
        lines = source.splitlines()
        self.assertIn("PFN_DEC=262144", source)
        self.assertIn("SECOND_PFN_DEC=393216", source)
        self.assertIn("physical_source_window=[0x40000000,0x40000140)", source)
        self.assertIn("secondary_physical_source_window=[0x60000000,0x60000140)", source)
        self.assertIn('read_page_metadata "kpageflags" "/proc/kpageflags"', source)
        self.assertIn('read_page_metadata "kpagecount" "/proc/kpagecount"', source)
        self.assertIn('read_secondary_metadata "kpageflags" "/proc/kpageflags"', source)
        self.assertIn('read_secondary_metadata "kpagecount" "/proc/kpagecount"', source)
        dd_lines = [line.strip() for line in lines if "dd if=" in line]
        self.assertEqual(len(dd_lines), 2)
        self.assertIn('dd if="$path" bs=8 skip="$PFN_DEC" count=1', dd_lines[0])
        self.assertIn('dd if="$path" bs=8 skip="$SECOND_PFN_DEC" count=1', dd_lines[1])
        for line in dd_lines:
            self.assertNotIn("of=", line)
        self.assertIn('for proc_path in /proc/iomem /proc/zoneinfo /proc/buddyinfo /proc/pagetypeinfo /proc/meminfo', source)
        self.assertNotIn("/dev/mem", source)
        for token in ("reboot", "poweroff", "fw_setenv", "flashcp", "flash_erase",
                      "nandwrite", "sunxi-fel", "i2cdetect", "i2cget", "i2cset"):
            self.assertNotIn(token, source.lower())
        self.assertNotIn("> /proc/", source)
        self.assertNotIn("> /sys/", source)
        self.assertNotIn("mount -t", source)

    def test_adb_inventory_wrapper_runs_and_decodes_dual_pfn_capture(self):
        runner = SCRIPT.parent / "run-rg34xx-inventory.ps1"
        source = runner.read_text(encoding="utf-8")
        self.assertIn('$PfnCollector = Join-Path $PSScriptRoot "collect-rg34xx-dram-pfn-readonly.sh"', source)
        self.assertIn("audit-rg34xx-dram-pfn-metadata.py", source)
        self.assertIn("& adb @adbPrefix push $PfnCollector $remotePfnScript", source)
        self.assertIn("$pfnLines = @(& adb @adbPrefix shell sh $remotePfnScript)", source)
        self.assertIn('[System.IO.File]::WriteAllLines($pfnCapture, [string[]]$pfnLines, [System.Text.Encoding]::ASCII)', source)
        self.assertIn("& $pythonExe @pythonArgs $PfnAuditor --input $pfnCapture --out-dir", source)
        self.assertIn('dram-pfn-metadata.txt', source)
        self.assertIn('dram-pfn-metadata', source)
        self.assertIn('Read-only DRAM PFN metadata collection failed.', source)
        self.assertIn('PFN metadata was preserved raw', source)

    def test_env_partition_is_discovered_by_exact_gpt_label(self):
        self.assertIn('for node in /sys/class/block/"$BASE"p*', self.source)
        self.assertIn("grep -qx 'PARTNAME=env' \"$node/uevent\"", self.source)
        self.assertIn('ENV_PART="/dev/$ENV_DEVNAME"', self.source)
        self.assertIn('ENV_MAX_SECTORS=131072', self.source)
        self.assertIn('ENV_BYTES=$((ENV_PART_SIZE * 512))', self.source)
        self.assertIn('of="$OUTDIR/env-partition.bin"', self.source)
        self.assertIn('count="$ENV_PART_SIZE"', self.source)
        self.assertNotIn("env-partition-first64k.bin", self.source)
        self.assertNotIn("/dev/mmcblk0p3", self.source)

    def test_h700_display_runtime_probe_is_read_only(self):
        self.assertIn('> "$OUTDIR/display-runtime.txt"', self.source)
        self.assertIn('DISPLAY_SYS="/sys/class/disp/disp/attr/sys"', self.source)
        self.assertIn('cat "$DISPLAY_SYS"', self.source)
        self.assertIn('FB="/sys/class/graphics/fb0"', self.source)
        self.assertIn('for attr in name mode modes virtual_size stride pan bits_per_pixel', self.source)
        self.assertIn('== display-related clock summary (read-only; indentation preserved) ==', self.source)
        self.assertIn('DISPLAY_CLK_SUMMARY="/sys/kernel/debug/clk/clk_summary"', self.source)
        self.assertIn('done < "$DISPLAY_CLK_SUMMARY"', self.source)
        self.assertNotRegex(self.source, r'>\s*/sys/(?:class/disp|class/graphics|kernel/debug/clk)/')
        self.assertNotIn('of="/sys/class/disp/', self.source)
        self.assertNotIn('of="/sys/class/graphics/', self.source)

    def test_cma_and_memblock_debugfs_capture_is_read_only(self):
        self.assertIn('/sys/kernel/debug/cma', self.source)
        self.assertIn('for name in memory reserved', self.source)
        self.assertIn('file="/sys/kernel/debug/memblock/$name"', self.source)
        self.assertIn('cat "$node/$attr"', self.source)
        self.assertIn('for range in "$node"/ranges/*', self.source)
        self.assertIn('cat "$range/$attr"', self.source)
        self.assertIn('cat "$file"', self.source)
        self.assertIn('getconf PAGESIZE', self.source)
        self.assertIn('> "$OUTDIR/page-size.txt"', self.source)
        self.assertIn('/proc/self/smaps', self.source)
        self.assertIn('KernelPageSize:', self.source)
        self.assertIn('> "$OUTDIR/page-size-source.txt"', self.source)
        self.assertIn('> "$OUTDIR/debugfs-memory-reservations.txt"', self.source)
        self.assertNotRegex(self.source, r">\s*/sys/kernel/debug/")
        self.assertNotIn('/alloc"', self.source)
        self.assertNotIn('/free"', self.source)

    def test_soc_revision_probe_uses_only_generic_read_only_attributes(self):
        self.assertIn('/sys/devices/soc0', self.source)
        self.assertIn('for attr in machine family soc_id revision', self.source)
        self.assertIn('NOT_PRESENT: no generic /sys/devices/soc0 node exported', self.source)
        self.assertIn('/sys/class/sunxi_info/sys_info and /dev/sunxi_soc_info are intentionally not read', self.source)
        self.assertNotIn('cat /sys/class/sunxi_info/sys_info', self.source)
        self.assertNotRegex(self.source, r"(?m)^\s*sunxi_get_soc_ver\s*\(")
        self.assertNotIn('CHECK_SOC_VERSION', self.source)

    def test_cpu_power_runtime_capture_is_read_only(self):
        self.assertIn('> "$OUTDIR/cpu-power-runtime.txt"', self.source)
        self.assertIn('/sys/devices/system/cpu/cpu[0-9]*/cpufreq', self.source)
        self.assertIn('/sys/devices/system/cpu/cpufreq/policy[0-9]*', self.source)
        self.assertIn('/sys/class/thermal/thermal_zone[0-9]*', self.source)
        self.assertIn('/sys/class/regulator/regulator.[0-9]*', self.source)
        self.assertIn('/sys/kernel/debug/regulator/regulator_summary', self.source)
        self.assertIn('/sys/kernel/debug/clk/clk_summary', self.source)
        self.assertIn('/sys/bus/nvmem/devices/*', self.source)
        self.assertIn('sunxi-sid-ng@03006000', self.source)
        self.assertIn('case "${SID_OF_NODE##*/}" in', self.source)
        self.assertNotIn('case "\\${SID_OF_NODE##*/}" in', self.source)
        self.assertIn('SID_NVMEM_PATH="$node/nvmem"', self.source)
        self.assertIn('dd if="$SID_NVMEM_PATH" bs=1 skip=0 count=2', self.source)
        self.assertIn('dd if="$SID_NVMEM_PATH" bs=1 skip=20 count=8', self.source)
        self.assertNotIn('cat "$node/nvmem"', self.source)
        self.assertNotIn('count=256', self.source)
        self.assertIn('NOT_PRESENT: no cpufreq policy directories exported', self.source)
        self.assertIn('NOT_PRESENT: no thermal_zone directories exported', self.source)
        self.assertIn('NOT_PRESENT: no regulator class directories exported', self.source)
        self.assertIn('NOT_PRESENT: no NVMEM device metadata directories exported', self.source)
        self.assertIn('NO_READABLE_CPUFREQ_ATTRIBUTES', self.source)
        self.assertIn('NO_READABLE_THERMAL_ZONE_ATTRIBUTES', self.source)
        self.assertIn('NO_READABLE_REGULATOR_ATTRIBUTES', self.source)
        self.assertNotIn('cat "$node/nvmem"', self.source)
        self.assertNotRegex(self.source, r'>\s*/sys/(?:devices/system/cpu|class/thermal|class/regulator|bus/nvmem)/')
        self.assertNotIn('scaling_governor=', self.source)
        self.assertNotIn('regulator_set_voltage', self.source)

    def test_cpux_clock_summary_focus_is_read_only_and_preserves_tree_indent(self):
        self.assertIn('CPU_CLK_SUMMARY="/sys/kernel/debug/clk/clk_summary"', self.source)
        self.assertIn('while IFS= read -r line; do', self.source)
        self.assertIn('*pll_cpu*|*pll_periph0*|*cpux*|*cpu*)', self.source)
        self.assertIn("printf '%s\\n' \"$line\"", self.source)
        self.assertIn('done < "$CPU_CLK_SUMMARY"', self.source)
        self.assertIn('NOT_READABLE_OR_ABSENT: CPUX clk_summary focus', self.source)

    def test_synchronized_cpufreq_clock_samples_are_read_only(self):
        self.assertIn('== synchronized cpufreq / CPUX clock samples (read-only) ==', self.source)
        self.assertIn('CPUFREQ_POLICY="/sys/devices/system/cpu/cpufreq/policy0"', self.source)
        self.assertIn('CPUFREQ_CPU0="/sys/devices/system/cpu/cpu0/cpufreq"', self.source)
        self.assertIn('while [ "$SAMPLE" -le 6 ]; do', self.source)
        self.assertIn('for attr in scaling_cur_freq cpuinfo_cur_freq; do', self.source)
        self.assertIn('cat /proc/uptime', self.source)
        self.assertIn('done < "$CPU_CLK_SUMMARY"', self.source)
        self.assertIn('sleep 0.2', self.source)
        self.assertNotRegex(self.source, r'>\s*/sys/devices/system/cpu/')
        self.assertNotIn('scaling_governor=', self.source)
        self.assertNotIn('scaling_min_freq=', self.source)
        self.assertNotIn('scaling_max_freq=', self.source)


    def test_cpufreq_path_identity_and_getter_reconciliation_are_read_only(self):
        self.assertIn('== cpufreq sysfs path identity and transition counters (read-only) ==', self.source)
        self.assertIn('readlink -f "$node"', self.source)
        self.assertIn('stats/time_in_state stats/total_trans stats/trans_table', self.source)
        self.assertIn('== thermal cooling devices and zone bindings (read-only) ==', self.source)
        self.assertIn('/sys/class/thermal/cooling_device[0-9]*', self.source)
        self.assertIn('"$zone"/cdev[0-9]*', self.source)
        self.assertIn('== cpufreq getter reconciliation samples (read-only) ==', self.source)
        self.assertIn('[scaling_cur_freq_before_getter]', self.source)
        self.assertIn('[cpuinfo_cur_freq_getter]', self.source)
        self.assertIn('[scaling_cur_freq_after_getter]', self.source)
        self.assertIn('[cpu_dcdc1_microvolts]', self.source)
        self.assertIn('while [ "$SAMPLE" -le 8 ]', self.source)
        self.assertIn('sleep 0.15', self.source)
        self.assertNotRegex(self.source, r'>\s*/sys/(?:devices/system/cpu|class/thermal|class/regulator)/')
        self.assertNotIn('scaling_governor=', self.source)
        self.assertNotIn('scaling_min_freq=', self.source)
        self.assertNotIn('scaling_max_freq=', self.source)

    def test_cpu_kernel_driver_provenance_capture_is_read_only(self):
        self.assertIn('> "$OUTDIR/kernel-driver-provenance.txt"', self.source)
        self.assertIn('/proc/version', self.source)
        self.assertIn('/sys/kernel/notes', self.source)
        self.assertIn('/proc/config.gz', self.source)
        self.assertIn('/sys/bus/platform/drivers/*cpufreq*', self.source)
        self.assertIn('/sys/bus/platform/devices/*cpufreq*', self.source)
        self.assertIn('/proc/modules', self.source)
        self.assertIn('/proc/kallsyms', self.source)
        self.assertIn('{ print $3 }', self.source)
        self.assertIn('filtered CPUFreq / OPP kernel symbol names (addresses discarded)', self.source)
        self.assertNotRegex(self.source, r'>\s*/sys/(?:kernel/notes|bus/platform|devices/system/cpu)/')
        self.assertNotRegex(self.source, r'>\s*/proc/(?:version|config\.gz|modules|kallsyms)')
        self.assertNotIn('dev_pm_opp_set_prop_name(', self.source)
        self.assertNotIn('dev_pm_opp_set_supported_hw(', self.source)
        self.assertNotIn('modprobe ', self.source)
        self.assertNotIn('insmod ', self.source)
        self.assertNotRegex(self.source, r"(?m)^\s*sunxi_get_soc_ver\s*\(")

    def test_dma_iommu_cpucfg_runtime_capture_is_sysfs_and_procfs_only(self):
        start = self.source.index('== DMA / IOMMU / CPUCFG build configuration (read-only) ==')
        end = self.source.index('== PMIC / AXP kernel symbol names', start)
        block = self.source[start:end]
        for required in (
            'CONFIG_(ARCH_SUN50IW9|ARCH_SUN50IW9P1|',
            '|DMA_SUNXI|',
            '|OF_IOMMU|IOMMU_DMA|SUNXI_IOMMU|',
            '/sys/bus/platform/devices/*dma*',
            '/sys/bus/platform/devices/*iommu*',
            '/sys/bus/platform/devices/*cpucfg*',
            '/sys/bus/platform/devices/*cpuscfg*',
            '/sys/bus/platform/drivers/*dma*',
            '/sys/bus/platform/drivers/*iommu*',
            '/sys/bus/platform/drivers/*cpucfg*',
            '/sys/bus/platform/drivers/*cpuscfg*',
            '/proc/modules',
            'dmesg 2>/dev/null | grep -iE',
            'safety=no_mmio_no_devmem_no_smc_no_psci_call_no_register_write',
        ):
            self.assertIn(required, block)
        self.assertNotIn('/dev/mem', block)
        self.assertNotIn('/dev/kmem', block)
        forbidden_command_pattern = r'(?im)^\s*(?:devmem|busybox\s+devmem|i2cdetect|i2cget|i2cset)\b'
        sysfs_write_pattern = r'>\s*/sys/'
        mmio_api_pattern = r'\b(?:readl|writel|ioremap|mmap)\s*\('
        forbidden_control_pattern = r'(?im)^\s*(?:smc|psci|reboot|poweroff)\b'
        # Prove each regex catches representative unsafe input; this prevents
        # accidental double-escaping from silently disabling the guard.
        self.assertRegex('    devmem 0x03002000', forbidden_command_pattern)
        self.assertRegex('echo 1 > /sys/bus/platform/devices/foo/enable', sysfs_write_pattern)
        self.assertRegex('writel(1, 0x03002020)', mmio_api_pattern)
        self.assertRegex('    psci cpu_on', forbidden_control_pattern)
        self.assertNotRegex(block, forbidden_command_pattern)
        self.assertNotRegex(block, sysfs_write_pattern)
        self.assertNotRegex(block, mmio_api_pattern)
        self.assertNotRegex(block, forbidden_control_pattern)
    def test_tee_ion_runtime_capture_is_read_only(self):
        self.assertIn('> "$OUTDIR/tee-ion-runtime.txt"', self.source)
        self.assertIn('/proc/config.gz', self.source)
        self.assertIn('CONFIG_(TEE|OPTEE|SUNXI_ION|ION|CMA|DMA_CMA|OF_RESERVED_MEM)', self.source)
        self.assertIn('/dev/ion', self.source)
        self.assertIn('/sys/kernel/debug/ion/heaps/$heap', self.source)
        self.assertIn('drm_base|drm_size|tee_base', self.source)
        self.assertIn('/proc/modules', self.source)
        self.assertIn('/sys/bus/platform/drivers/ion-sunxi', self.source)
        self.assertIn('cat "$path"', self.source)
        self.assertNotRegex(self.source, r">\s*/sys/(?:kernel/debug|bus/platform|class/misc)/")
        self.assertNotIn('ION_IOC_', self.source)
        self.assertNotIn('GET_DRM_INFO', self.source)

    def test_input_runtime_capture_is_read_only_and_does_not_mount_debugfs(self):
        self.assertIn('capture_proc "interrupts.txt" "/proc/interrupts"', self.source)
        self.assertIn('== /proc/bus/input/devices (read-only) ==', self.source)
        self.assertIn('getevent -lp 2>&1', self.source)
        self.assertIn('PINCTRL_DEBUG="/sys/kernel/debug/pinctrl"', self.source)
        self.assertIn('pinmux-pins', self.source)
        self.assertIn('pinconf-pins', self.source)
        self.assertIn('GPIO_DEBUG="/sys/kernel/debug/gpio"', self.source)
        self.assertIn('== existing gpiolib requested-line state (read-only; no debugfs mount) ==', self.source)
        self.assertIn('cat "$GPIO_DEBUG"', self.source)
        self.assertIn('collector did not mount it', self.source)
        self.assertIn('> "$OUTDIR/input-runtime.txt"', self.source)
        self.assertNotIn('mount -t debugfs', self.source)
        self.assertNotRegex(self.source, r'>\s*/sys/kernel/debug/pinctrl/')
        self.assertNotRegex(self.source, r'(?m)^\s*(?:gpio_request|gpiod_get|devm_gpio_request)')
        self.assertNotIn('getevent -lt', self.source)

    def test_i2c_pmic_runtime_inventory_is_metadata_only(self):
        self.assertIn('> "$OUTDIR/i2c-pmic-runtime.txt"', self.source)
        self.assertIn('/sys/class/i2c-dev/i2c-*', self.source)
        self.assertIn('/sys/bus/i2c/devices/i2c-*', self.source)
        self.assertIn('/sys/bus/i2c/devices/*-0034', self.source)
        self.assertIn('device/of_node device/driver', self.source)
        self.assertIn('== I2C device nodes (names and permissions only; never opened) ==', self.source)
        self.assertIn('i2c|twi|axp2202|axp717|pmic|x-powers', self.source)
        self.assertIn('== PMIC / AXP kernel symbol names (addresses discarded; no symbol execution) ==', self.source)
        self.assertIn("awk '$3 ~ /(axp|pm_power_off|pm_power_off_prepare|sys_off|power_off|poweroff|shutdown)/ { print $3 }' /proc/kallsyms | sort -u", self.source)
        self.assertIn('MFD_AXP|REGULATOR_AXP|INPUT_AXP|BATTERY_AXP|POWER_SUPPLY_AXP|AXP', self.source)
        self.assertIn('ARM_PSCI|PSCI|MFD_AXP', self.source)
        self.assertIn('> "$OUTDIR/boot-partition-metadata.txt"', self.source)
        self.assertIn('blkid -p -o export "$dev"', self.source)
        self.assertIn('no_partition_mount=1', self.source)
        self.assertIn('no_partition_write=1', self.source)
        self.assertNotRegex(self.source, r'(?i)\bmount\s+-t\s+')
        self.assertNotRegex(self.source, r'(?i)\b(?:mkfs|fsck|parted)\b')
        self.assertNotRegex(self.source, r'(?im)^\s*fdisk\s+(?!-l\b)')
        self.assertIn('== PMIC driver sysfs binding and child devices (metadata only) ==', self.source)
        self.assertIn('no_i2c_device_open=1', self.source)
        self.assertIn('no_i2c_bus_scan=1', self.source)
        self.assertIn('no_pmic_register_read_or_write=1', self.source)
        self.assertNotRegex(self.source, r'(?i)\b(?:i2cdetect|i2cget|i2cset)\b')
        self.assertNotRegex(self.source, r'(?i)\bI2C_SLAVE(?:_FORCE)?\b')
        self.assertNotRegex(self.source, r'>\s*/sys/(?:class/i2c-dev|bus/i2c)/')
        self.assertNotIn('cat /dev/i2c-', self.source)
        self.assertNotRegex(self.source, r'(?m)^\s*(?:dd|cat|od)\s+[^\n]*if=/dev/i2c-')

    def test_root_argument_is_recorded_even_when_disk_is_explicit(self):
        root_parse = self.source.index('for arg in $(cat /proc/cmdline')
        disk_guard = self.source.index('if [ -z "$DISK" ]; then')
        self.assertLess(root_parse, disk_guard)
        self.assertIn('ROOTARG="${arg#root=}"', self.source)
        self.assertIn('echo "root_argument_from_cmdline=$ROOTARG"', self.source)

    def test_device_is_never_used_as_dd_output(self):
        self.assertNotIn('of="$DISK"', self.source)
        self.assertNotIn("of=$DISK", self.source)


if __name__ == "__main__":
    unittest.main()
