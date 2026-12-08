# H700 P1: Non-secure peripheral/security setup paths (2026-12-09)

**Scope:** distinguish the deployed RG34XX vendor-BL31 path from the project's current direct-SPL path. Host-side source and matched-binary static audit only; no hardware register readback or write.

## Finding

There are two materially different paths:

- **Deployed stock chain:** the exact RG34XX-matched vendor BL31 contains a primary-entry-reachable security setup routine. It writes all 14 H616-family SPC decode-port SET registers, the CCU and R_PRCM security switches, and the DMA security-attribution register.
- **Current direct-SPL candidate:** it bypasses BL31 entirely. Its own candidate SPL has no equivalent effective setup (`gtbus_init` and `clock_init_sec` are `ret`; no TZPC/SPC/SMC setup was found). It therefore cannot inherit the setup performed by the deployed stock BL31.

This corrects the earlier overly broad statement that the matched vendor BL31 had not been checked. The exact binary was checked; the source path for the direct-SPL candidate remains distinct.

## 1. Exact matched vendor BL31 binary evidence

Input identity from the existing matched-BL31 static audit:

- Monitor size: 107,216 B
- SHA-256: `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`
- Firmware package SHA-256: `dc9dc3ae66b30244911e7054ca66136991626cabb0d59c796c4b253a126f28e9`
- TOC1 SHA-256: `e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604`
- Static audit: H700 boot audit tools #586 / run `46827522608` @ `f8020ac`, artifact #15577419190.

The reachable first-entry call chain in the matched disassembly is:

```text
0x480000f8  BL31 first-entry branch target
0x48000170  BL 0x48002184
0x480021b4  BL 0x48002c78
0x48002c78  security-setup routine
```

The routine's decoded stores are:

| PC | Target | Value / operation | Interpretation boundary |
|---:|---:|---|---|
| `0x48002c8c` loop | `0x03008004, 0x03008014, ... 0x030080d4` | `0xffffffff`, stride `0x10`, 14 stores | Matches H616-family SPC decode-port SET register layout |
| `0x48002ca4` | `0x03001f00` | `0x7` | H616-family CCU security switch |
| `0x48002cb0` | `0x07010290` | `0x7` | H616-family R_PRCM security switch; differs from upstream TF-A H616 source value `0x1` |
| `0x48002cc0` | `0x03002020` | `0xfff` | H616-family DMA_SEC per-channel security attribution |
| `0x48002cd0` | `0x030080e0` | `0x1` | Additional SPC-aperture write; exact register semantics unclassified |

These stores are **statically reachable from the matched BL31 first-entry path**. This is not a bus trace or live register readback; static reachability alone does not prove the stores completed on this boot.

The existing artifact's limitations remain applicable: only direct control-flow edges are followed, register tracking is conservative, indirect calls/branches and dynamic addresses may be missed, and no hardware MMIO was read or written.

## 2. Upstream H616 TF-A source cross-check

The public upstream H616 implementation provides a useful structural reference:

1. `plat/allwinner/sun50i_h616/platform.mk` includes `plat/allwinner/common/allwinner-common.mk`.
2. The common makefile links `plat/allwinner/common/sunxi_security.c` into BL31.
3. `plat/allwinner/common/sunxi_bl31_setup.c::bl31_platform_setup()` calls `sunxi_security_setup()` after GIC initialization.
4. Upstream `sunxi_security_setup()` writes all 14 SPC decode-port SET registers, CCU security switch `0x03001f00=0x7`, R_PRCM security switch `0x07010290=0x1`, and DMA_SEC `0x03002020=0xffff`.

The exact vendor BL31 sequence has the same broad shape, but the R_PRCM value (`0x7`) and DMA_SEC value (`0xfff`) differ from this upstream source. Do not label the vendor binary as an exact build of upstream TF-A.

## 3. Important limitations and unresolved gates

- TF-A source explicitly warns that SPC writes may not take effect unless a fuse is burned (described as an erratum). Therefore even the matched BL31's statically reachable SPC writes do not prove UART0 became Non-secure.
- The H616 SPC header gives the 14-port register layout, but does not map UART0 to a specific port/bit. The loop writes all 14 SET registers, but UART0 effective permission still requires H700-specific SPC mapping and silicon/fuse applicability.
- The matched BL31 security-setup routine at `0x48002c78` has no visible write to the known SMC master/region attribution registers. The full-image scanner does, however, find separate non-primary-entry-reachable accesses at `0x030070a0`, `0x030070a4`, and `0x030070a8` (PCs `0x48002760`, `0x4800292c`, `0x480073f4` etc.); their SMC-aperture semantics are unclassified. Do not claim the binary never accesses SMC. The known DRAM/master attribution policy remains blocked until these accesses and any indirect paths are classified.
- DMA_SEC=`0xfff` is a security-attribution setting, not evidence that a DMA channel was started or that any DMA transfer occurred. The current project keeps DMA disabled.
- The matched BL31 path belongs to the **deployed stock chain**. The current direct-SPL candidate copies the TOC u-boot item and bypasses the monitor/BL31. It does not execute this setup routine. The direct-SPL path still lacks a proven inherited Non-secure UART0/CCU/R_PRCM permission contract.
- The separate v2 snapshot-halt UART output was emitted at Secure EL3. It does not validate the P4 shim's Non-secure AArch32 EL1 UART access.

## Consequences for this project

| Resource | Deployed stock BL31 path | Current direct-SPL candidate | Gate |
|---|---|---|---|
| UART0 / SPC | 14 SPC SET writes statically reachable; fuse erratum and UART0 port mapping unresolved | Bypasses BL31; no candidate SPC setup | **BLOCKED** |
| CCU / R_PRCM | security-switch writes statically reachable | No equivalent candidate setup | **BLOCKED** |
| DMA | DMA_SEC write `0xfff` statically reachable; no DMA transfer implied | No DMA_SEC setup; project DMA disabled | **BLOCKED / keep disabled** |
| DRAM SMC attribution | No known master/region attribution write in primary security setup; non-primary SMC-aperture accesses `+0xa0/+0xa4/+0xa8` unclassified | No SMC setup | **BLOCKED** |

## Required evidence before changing the gate

1. Resolve H700 SPC register mapping for UART0 and the fuse erratum/applicability; obtain a trusted H700-specific source/TRM or read-only effective-state evidence.
2. For the current direct-SPL route, establish the pre-EL1 security attribution left by BootROM/Boot0, or design a separately reviewed Secure EL3 setup stage. Do not copy the upstream writes blindly.
3. Audit the exact matched vendor BL31's `0x030080e0` write and non-primary `0x030070a0/a4/a8` accesses without inferring semantics from address proximity.
4. Establish SMC DRAM/master regions independently.
5. Keep DMA, allocator, payload execution, and new security-register writes disabled until the above is reviewed and separately authorized.

## Sources

- [Matched RG34XX BL31 report index](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/README.md)
- [Matched BL31 static audit artifact #15577419190](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46827522608/artifacts/15577419190)
- [TF-A H616 platform.mk](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/sun50i_h616/platform.mk)
- [TF-A common makefile](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/common/allwinner-common.mk)
- [TF-A BL31 platform setup](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/common/sunxi_bl31_setup.c)
- [TF-A security setup](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/common/sunxi_security.c)
- [TF-A H616 SPC register definitions](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/sun50i_h616/include/sunxi_spc.h)
- [TF-A H616 address map](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/sun50i_h616/include/sunxi_mmap.h)
- [TF-A H616 CCU security-switch definitions](https://github.com/ARM-software/arm-trusted-firmware/blob/master/plat/allwinner/sun50i_h616/include/sunxi_ccu.h)

**No hardware operation performed. No firmware/security register write, payload execution, DMA, or allocator was enabled.**
