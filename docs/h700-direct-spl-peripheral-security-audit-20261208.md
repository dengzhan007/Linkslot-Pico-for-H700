# H700 direct-SPL peripheral security audit (2026-12-08)

## Verdict

The current direct-SPL ELF does not perform the vendor BL31 peripheral-security setup before its EL3-to-Non-secure-AArch32 handoff. This is now an active P1 question, separate from the inactive BL31 secure-DRAM parser.

## Exact build evidence

- Latest direct-SPL build/audit: workflow run 48011787886, artifact 16144713922.
- SPL ELF SHA-256: `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`.
- SPL raw image SHA-256: `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`.
- `clock_init()` calls `gtbus_init()` and `clock_init_sec()`; both linked functions are a single `ret` at ELF addresses `0x2098c` and `0x20988`.
- The linked ELF has no `sunxi_security_setup`, `sunxi_spc_set_to_ns`, or SPC/security setup symbol. A bounded disassembly scan found no construction of the target BL31's SPC/CCU/R_PRCM/DMA security-register addresses.
- Direct handoff at `0x23c38` branches to `h700_el3_enter_a32` at `0x23c3c`, which writes `VBAR_EL1`, sets `SCR_EL3=0x31`, `SPSR_EL3=0x1d3`, writes `ELR_EL3`, executes `DSB SY; ISB; ERET`. It does not configure SPC, CCU, R_PRCM, or DMA security attribution.

## What the vendor BL31 path does differently

The exact captured RG34XX monitor binary's BL33-preparation path attempts these writes (see `docs/rg34xx-uart-bl31-handoff-audit.md`):

| Register | Address | Value |
|---|---:|---:|
| SPC DEC_PORT_SET ports 0–13 | `0x03008004 + 0x10*n` | `0xffffffff` |
| CCU security switch | `0x03001f00` | `0x7` |
| R_PRCM security switch | `0x07010290` | `0x7` |
| DMA security register | `0x03002020` | `0x00000fff` |
| Additional SPC register | `0x030080e0` | `0x1` |

The target monitor therefore explicitly attempts to prepare peripheral/bus access for the later Non-secure BL33. The additional SPC write's semantics remain unresolved. The H616 ARM TF-A reference describes the same class of setup as making peripherals accessible to the Non-secure world, but warns that SPC writes may not take effect unless a fuse is programmed (possible erratum). These H616-family semantics are not a substitute for an H700 register manual.

## H700-family secure-status source (register offset, not NVMEM file offset)

The public Allwinner Linux 4.9 source lineage for `CONFIG_ARCH_SUN50IW9P1` defines `SUNXI_SECURITY_ENABLE_INDEX=2` and maps that status field to SID offset `0xA0`, mask `0xF`, shift `0`. The provider base in the RG34XX FDT is `0x03006000`; the status register is SID base + `0xA0` (`0x030060a0`), and the low nibble is the secure-status field. This is an SMC-backed secure-register read in the vendor Linux driver; it is **not** NVMEM file offset `0xA0`.

The matching H616/A133 `sunxi-tools` secure-boot path also reads SID+`0xa0`: zero means secure boot is not fused; nonzero means the secure-boot restrictions/workaround path is relevant. The H616 manual says SMC and SPC are secure-only blocks, accessible only from the Secure CPU, and SPC controls peripheral security attribution. ARM TF-A's Allwinner helper warns that the SPC writes may be fuse-dependent.

Sources:
- [sunxi-sid.c, sun50iw9p1 secure-status field](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/linux-4.9/drivers/soc/sunxi/sunxi-sid.c)
- [sunxi-tools fel.c, H6 secure-boot status read](https://github.com/linux-sunxi/sunxi-tools/blob/e6471397143e4d20f05bb182f563ee98371393ae/fel.c)
- [H616 User Manual, Security Engine / SMC / SPC, p.20](https://linux-sunxi.org/images/2/24/H616_User_Manual_V1.0_cleaned.pdf#page=20)
- [ARM TF-A sunxi_security.c](https://github.com/ARM-software/arm-trusted-firmware/blob/87cc230066271910096e025cf07376dba6c361d8/plat/allwinner/common/sunxi_security.c)

## Consequence and safety boundary

- Current direct-SPL path skips the vendor monitor; it therefore also skips the monitor's peripheral-security setup.
- After ERET, the P4 shim accesses UART0 and then performs SD/MMC PIO. If those peripheral decode ports remain Secure, Non-secure EL1 accesses may be blocked. The current ELF does not resolve that question.
- A prior P0 watchdog pass on the earlier vendor-handoff test image does not qualify the new direct-SPL path's Non-secure peripheral access.
- Do not copy the vendor's all-ports/DMA writes into SPL yet. The H700 port mapping, fuse condition, and exact meaning of `0x030080e0` are not fully established; broadening DMA access would also violate the current conservative bus-master policy.
- No hardware register was read or written in this audit. No image was flashed or executed.

## Device observation status

The previous NVMEM read request was based on an incorrect address-space assumption and is withdrawn. The user read NVMEM file offset 0xA0 and got 00000000; due to the NVMEM provider's 0x200 value_offset, this is SID data-window offset 0x2A0 and does not report the secure-status register at SID +0xA0. See the correction appended below. No further device read is requested until a safe, narrow way to obtain the SMC-backed status is established.


## 2026-12-08 correction: NVMEM offset is not the SID secure-status register

The user ran the previously suggested read:

```
SID_NVMEM=/sys/bus/nvmem/devices/sunxi-sid0/nvmem
00000000
```

**This result does NOT identify the secure-boot status.** The prior instruction incorrectly equated the NVMEM file offset 0xA0 with the SID controller register offset 0xA0. Source review found the exact H700-family NVMEM driver configuration:

- `drivers/nvmem/sun50i_sid.c` matches `allwinner,sun50iw9p1-sid`.
- Its `sun50iw9p1_cfg` sets `value_offset = 0x200`, `size = 0x100`.
- `sunxi_sid_read()` reads from `sid->base + sid->value_offset + offset`.
- Therefore NVMEM file offset 0xA0 maps to SID provider window offset 0x2A0, not 0xA0. The returned 4 zero bytes are merely the contents of that NVMEM data location.

By contrast, `drivers/soc/sunxi/sunxi-sid.c` defines the `CONFIG_ARCH_SUN50IW9` secure-status field as `EFUSE_SID_BASE + 0xA0`, mask 0xF, shift 0. `sid_rd_soc_secure_status()` reads that physical SID register through `sunxi_smc_readl()` (secure monitor call), not through the NVMEM provider's data window. The NVMEM read cannot be substituted for this secure SMC-backed register read.

### Corrected conclusion

- The user's NVMEM read is a valid, harmless observation of data-window offset 0xA0, but is **not evidence** that secure boot is enabled or disabled.
- The secure-status register value remains UNKNOWN. Do not claim fuse state zero, and do not use the result to relax SPC/CCU security assumptions.
- The TF-A comment remains: SPC decode-port writes may not take effect unless a particular fuse is burned (erratum), although the setup is still attempted for secure-boot boards. The relationship between that condition and the H700 SID secure-status field still requires exact H700 evidence; do not assume the H616-family description resolves it.
- Do not read NVMEM offset 0xA0 again. Do not directly read SID MMIO 0x030060A0 from Non-secure EL1: the vendor Linux driver uses SMC for this access, so direct devmem is not an approved method.
- Existing `/sys/class/sunxi_info/sys_info` remains disallowed because it may emit identifying data and has unrelated side effects. Continue source-only investigation for a narrow, already-exported secure-status interface; request another device observation only if a safe, bounded method is established.

No firmware, eFuse, MMIO, or device state was written. No image was flashed or executed.

## Narrow SMC-backed status interface discovered (source audit)

The same Allwinner Linux source tree provides a better observation path than the aggregate `/sys/class/sunxi_info/sys_info` attribute:

- `drivers/char/sunxi-sysinfo/sunxi-sysinfo-user.h` defines `CHECK_SOC_SECURE_ATTR = 0x00`.
- `drivers/char/sunxi-sysinfo/sunxi-sysinfo.c` dispatches that ioctl to `sunxi_soc_is_secure()` and returns its integer result directly. It does not copy chip ID, serial, FT-zone, or ROTPK data to userspace for this ioctl.
- `sunxi_soc_is_secure()` reads the H700-family SID status field at SID base + 0xA0 (mask 0xF) using `sunxi_smc_readl()`.
- On ARM64, `sunxi_smc_readl()` calls the read-secure-register SMC service (`ARM_SVC_READ_SEC_REG = 0xC000FF05`) with the address. The path is read-only in the audited source. It does not call the efuse write service.
- The misc device name is `sunxi_soc_info`, expected node `/dev/sunxi_soc_info`.

This is a **source-validated candidate interface**, not yet confirmed present in the exact stock RG34XX kernel. A narrow probe, only if the node exists and Python 3 is already installed, is:

```sh
python3 -c 'import os,fcntl; f=os.open("/dev/sunxi_soc_info",os.O_RDONLY); print("SUNXI_SECURE_ATTR="+str(fcntl.ioctl(f,0))); os.close(f)'
```

The expected return convention in this driver is 0 = normal / not secure, nonzero = secure. The command invokes only ioctl 0x00. Do not run the aggregate sys_info read, any other ioctl, raw SMC, devmem, or eFuse commands. If the device node or Python 3 is absent, stop; do not install packages or improvise another access route.

Before requesting this observation, check whether the exact RG34XX report or running image confirms `/dev/sunxi_soc_info` and the driver build option. Until then, secure-status remains UNKNOWN and no direct-SPL peripheral-security gate is relaxed.

Sources:
- [sunxi-sysinfo-user.h](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/linux-4.9/drivers/char/sunxi-sysinfo/sunxi-sysinfo-user.h)
- [sunxi-sysinfo.c](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/linux-4.9/drivers/char/sunxi-sysinfo/sunxi-sysinfo.c)
- [sunxi-smc.c](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/linux-4.9/drivers/char/sunxi-sysinfo/sunxi-smc.c)

## Exact-device interface availability check

The uploaded 2026-11-27 kernel provenance confirms `CONFIG_NVMEM_SUN50I_SID=y`, which explains the `sunxi-sid0` NVMEM provider. It does not contain a positive record for `CONFIG_SUNXI_SYS_INFO` or `/dev/sunxi_soc_info`; the collector did not inventory that misc node. Thus the ioctl interface is validated in the public H700-family source, but its presence in the exact stock RG34XX kernel is not yet established.

A single bounded runtime command can both check availability and, only if both the character device and Python 3 exist, invoke ioctl 0x00:

```sh
if [ -c /dev/sunxi_soc_info ] && command -v python3 >/dev/null 2>&1; then
  python3 -c 'import os,fcntl; f=os.open("/dev/sunxi_soc_info",os.O_RDONLY); print("SUNXI_SECURE_ATTR="+str(fcntl.ioctl(f,0))); os.close(f)'
elif [ ! -c /dev/sunxi_soc_info ]; then
  echo SUNXI_SOC_INFO_NODE_NOT_FOUND
else
  echo PYTHON3_NOT_FOUND
fi
```

This performs no operation if the node or interpreter is absent. If invoked, ioctl 0x00 is the one read-only status operation described above; no other ioctl or sysfs aggregate is accessed. A nonzero ioctl error is not a status value and must be reported as an error, not interpreted as secure/normal.



## 2026-12-08 exact-device secure-status result

The user ran the bounded read-only ioctl probe against `/dev/sunxi_soc_info` and returned:

```text
SUNXI_SECURE_ATTR=0
SUNXI_SECURE_ATTR_ERRNO=0
SUNXI_SECURE_ATTR_ERRSTR=Success
exit=0
```

The successful result confirms that the character-device node and ioctl path exist on this RG34XX image. In the source-audited driver, ioctl `CHECK_SOC_SECURE_ATTR=0x00` returns `sunxi_soc_is_secure()` directly; its convention is 0 = normal / not Secure Boot, nonzero = secure. Record the device's secure-status attribute as **0 (driver reports not Secure Boot)**, with errno 0 and successful process exit. This supersedes the previous UNKNOWN status for this specific field.

Scope limits: this result does not prove SPC decode-port state, CCU/R_PRCM attribution, DMA/IOMMU permissions, DRAM security attribution, or CPU1–CPU3 state. It therefore does not qualify Non-secure UART0/SDMMC access in the direct-SPL path and does not relax P1 memory ownership/cacheability gates. Do not add speculative security-register writes. The earlier NVMEM offset 0xA0 result remains unrelated to this status and must not be cited as corroboration.
