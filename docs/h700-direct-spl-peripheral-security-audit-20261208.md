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

## H700-family secure-status source

The public Allwinner Linux 4.9 source lineage for `CONFIG_ARCH_SUN50IW9P1` defines `SUNXI_SECURITY_ENABLE_INDEX=2` and maps that status field to SID offset `0xA0`, mask `0xF`, shift `0`. The provider base in the RG34XX FDT is `0x03006000`; therefore the candidate read-only status word is `0x030060a0`, and the low nibble is the secure-status field.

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

## One bounded read needed next

The existing reports do not contain the secure-status word. The next useful device observation is a read-only 4-byte read from the SID NVMEM provider at offset `0xA0` only. Do not read the full SID, chip ID, serial, ROTPK, LCJS, or other eFuse regions. Use the provider's `nvmem` file if exposed; do not use `/sys/class/sunxi_info/sys_info`, whose legacy path has unrelated side effects and emits identifying data.

After the value is known:
- low nibble zero: secure-boot fuse path is not active according to the sun50iw9p1 driver; continue checking whether SPC/CCU restrictions are disabled by that fuse condition.
- low nibble nonzero: stop direct-SPL qualification and re-evaluate the secure-boot entry state and required secure monitor handoff before any further device test.

This read is diagnostic only. It does not authorize a firmware write, payload execution, MMIO probing, or a new test image.
