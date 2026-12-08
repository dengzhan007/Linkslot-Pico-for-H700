# H700 P1: Non-secure peripheral/security setup gap (2026-12-09)

**Scope:** host/source-only comparison of the current direct-SPL path with the public upstream Allwinner H616 TF-A implementation. This is not an exact match to the RG34XX vendor BL31 binary and is not a hardware register readback.

## Finding

The current direct-SPL path enters Non-secure AArch32 EL1 through its own EL3 ERET stub. It does not load or execute the vendor BL31 monitor. Its own candidate SPL has no effective `gtbus_init` / `clock_init_sec` security setup (both are `ret`) and no TZPC/SPC/SMC setup. Therefore it does **not** inherit the security setup performed by the normal H616-family TF-A BL31 path.

The upstream H616 TF-A implementation makes the missing work explicit:

1. `plat/allwinner/sun50i_h616/platform.mk` includes `plat/allwinner/common/allwinner-common.mk`.
2. The common makefile links `plat/allwinner/common/sunxi_security.c` into BL31.
3. `plat/allwinner/common/sunxi_bl31_setup.c::bl31_platform_setup()` calls `sunxi_security_setup()` after GIC initialization.
4. `sunxi_security_setup()`:
   - writes `0xffffffff` to each of 14 SPC decode-port SET registers;
   - writes `0x7` to CCU security switch (`SUNXI_CCU_BASE + 0x0f00`, H616 map: `0x03001f00`);
   - writes `0x1` to R_PRCM security switch (`SUNXI_R_PRCM_BASE + 0x0290`, H616 map: `0x07010290`);
   - writes `0xffff` to DMA security register (`SUNXI_DMA_BASE + 0x20`, H616 map: `0x03002020`).
5. H616 map defines SPC base `0x03008000`, 14 decode ports, SET register at `base + 0x4 + 0x10 * port`; UART0 is `0x05000000`.

## Important limitations

- TF-A source explicitly warns that SPC writes may not take effect unless a fuse is burned (described as an erratum). Thus even the normal BL31 source sequence is not, by itself, proof that UART0 becomes Non-secure. Need fuse applicability and actual SPC readback / silicon evidence.
- The public H616 source writes every SPC decode-port SET register, but does not document which individual SPC port/bit corresponds to UART0 in this header. Do not infer a specific UART0 bit from the 14-port loop.
- `sunxi_security_setup()` does **not** configure SMC DRAM/master attribution. The SMC is a separate Secure-only controller. The presence of SPC/CCU/DMA setup in BL31 does not close DRAM ownership or master attribution.
- The public upstream H616 TF-A source is a family reference, not the exact RG34XX vendor BL31 source/binary. It establishes what the standard H616 BL31 intends to do, not what the matched vendor binary did at this boot.
- The current direct-SPL route bypasses BL31 entirely. It cannot rely on this upstream BL31 setup having run earlier in the current route.

## Consequences for this project

| Resource | Current direct-SPL evidence | Gate |
|---|---|---|
| UART0 from NS A32 EL1 | UART clock/reset setup exists; no candidate SPC/CCU security setup; H616 TF-A baseline has a later BL31 setup but current route bypasses it | **BLOCKED** |
| CCU / R_PRCM access | candidate has no effective security-switch writes | **BLOCKED** |
| DMA | H616 reference defaults channels Secure; candidate does not set DMA_SEC_REG; current MMC path uses CPU/FIFO and project DMA remains disabled | **BLOCKED / keep disabled** |
| DRAM SMC attribution | upstream `sunxi_security_setup` does not program SMC; candidate has no SMC setup | **BLOCKED** |
| SPC erratum/fuse | upstream source warns writes may not work without fuse | **UNRESOLVED** |

## Required evidence before changing the gate

1. Exact H700/RG34XX vendor BL31 binary/source match, if assessing the stock monitor route; prove whether its initial `bl31_platform_setup` reaches the SPC/CCU/DMA security writes.
2. For the current direct-SPL route, identify the trusted pre-EL1 security attribution state left by BootROM/Boot0, or design a separately reviewed Secure EL3 setup stage. Do not copy the upstream write sequence blindly.
3. Obtain H700-specific SPC register mapping and the SPC erratum/fuse applicability; establish UART0's decode-port mapping and actual effective permission.
4. Establish SMC DRAM/master regions independently; no inference from SPC setup.
5. Keep DMA, allocator, payload execution, and new security-register writes disabled until the above is reviewed and separately authorized.

## Sources

- [TF-A H616 platform.mk](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/sun50i_h616/platform.mk)
- [TF-A common makefile](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/common/allwinner-common.mk)
- [TF-A BL31 platform setup](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/common/sunxi_bl31_setup.c)
- [TF-A security setup](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/common/sunxi_security.c)
- [TF-A H616 SPC register definitions](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/sun50i_h616/include/sunxi_spc.h)
- [TF-A H616 address map](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/sun50i_h616/include/sunxi_mmap.h)
- [TF-A H616 CCU security-switch definitions](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/sun50i_h616/include/sunxi_ccu.h)

**No hardware operation performed. No firmware/security register write, payload execution, DMA, or allocator was enabled.**
