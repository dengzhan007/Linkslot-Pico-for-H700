# H700 Boot0 CPUCFG register-map cross-check — 2026-11-29


## 2026-11-29 SUN50IW9P1 CPU-subsystem RVBAR alias cross-check

- Continued the Boot0 `0x09010044` investigation against Allwinner-family source. A public SyterKit header pinned at commit `61ac087b0ffdb82a7e6a5bf868948df14af381ca` defines `SUNXI_CPUXCFG_BASE=0x09010000`, `SUNXI_CPU_SUBSYS_CTRL_BASE=0x08100000`, and a `CONFIG_ARCH_SUN50IW9P1` conditional for the RVBAR low/high aliases.
- The conditional selects `CPU_SUBSYS_CTRL_BASE + 0x40/+0x44` when `(readl(SYSCRL_BASE + 0x24) & 7) == 2`; otherwise it selects `CPUXCFG_BASE + 0x40/+0x44`. This supplies a plausible *family-level alternate address window* for the same RVBARADDR0 symbol and means the H616-only 0x090100xx comparison is not sufficient to rule out an H700 CPU-subsystem alias.
- The same base definitions appear in the pinned public `bortsov/spl-pub` `cpu_ncat.h` source. Its README identifies the project as a T113-S4 SPL reduction, so it is not treated as an H700 board build or proof that the conditional was compiled into RG34XX Boot0. The SyterKit header is likewise family-level source, not the exact stock Boot0 source.
- Critical distinction: the available conditional changes the *base window* for the `RVBARADDR0` alias; it does not by itself prove that `0x08100044` aliases CPU2/CPU3 RVBAR high words, nor that the captured Boot0 binary used that branch. The captured helper still contains the literal `0x09010044` access. The SYSCRL selector value at boot and the H700 alias decode are unknown.
- Updated conclusion: classify the apparent Boot0 RVBAR mismatch as **UNRESOLVED H700 ADDRESS-ALIAS QUESTION**, not as a confirmed wrong-register write. Retain the previous H616/H6 per-core offset arithmetic as a reference only. Do not change the Boot0 audit's H616 reference mapping or treat this source discovery as device evidence.
- Safety boundary unchanged: no SYSCRL read, SID dump, MMIO access, payload execution, PSCI/SMC call, firmware/media write, or hardware application. CPU0-only remains unproven; allocator/SMP gates remain closed.

Pinned source: [SyterKit sun50iw9.h](https://github.com/YuzukiHD/SyterKit/blob/61ac087b0ffdb82a7e6a5bf868948df14af381ca/dts/include/dt-bindings/soc/sun50iw9.h). Related source: [bortsov/spl-pub cpu_ncat.h](https://github.com/bortsov/spl-pub/blob/e59667eb1e8076785ea1257daa114ae7b0207c3f/include/arch/cpu_ncat.h).

## Purpose

Resolve two easy-to-conflate details in the Boot0 CPU-reset helper: the SID gate bit at 0x03006248 and the unusual write to 0x09010044.

## 1. The two "bit 29" references are unrelated

- Boot0 reads a 32-bit word at **0x03006248**, then shifts it left by two and branches on the sign flag. The original word's bit 29 therefore gates calls to the helper for CPU2 and CPU3.
- 0x03006248 is in the H616-family SID peripheral address window 0x03006000–0x03006fff, offset 0x248. The public H616 register tables reviewed do not define this word or bit 29. Its exact meaning/value is unknown.
- Separately, H616 User Manual v1.0 describes **C0_RST_CTRL at 0x09010000**. Bits 31:29 are reserved/undocumented; CPU[3:0] reset controls are bits 3:0, where 0 asserts reset and 1 deasserts it.
- These are different registers and different bit 29s. Do not call the SID gate "C0_RST_CTRL bit29", and do not infer its meaning from the CPUCFG register map. Do not dump SID contents; no broad SID read is required or approved.

Reference: H616 User Manual v1.0, section 3.2.5.1, page 36: https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf

## 2. Boot0's 0x09010044 write is not a per-core RVBAR write under the H616 reference map

The pinned Boot0 disassembly at 0x231e0–0x23216 shows the helper:
1. clears DBG_REG1.C_DBGPWRUPREQ[core] at 0x090100c4;
2. reads 0x09010044 and ORs in (1 << core), then writes it back;
3. reads C0_RST_CTRL at 0x09010000 and clears (1 << core), which asserts that core's reset under the H616 reference convention.

The H616 register map identifies:
- 0x09010044 as **RVBARADDR0_H**, CPU0 reset-vector high word;
- CPU1 high word at 0x0901004c;
- CPU2 high word at 0x09010054;
- CPU3 high word at 0x0901005c.

The same per-core address arithmetic is independently reflected in the Allwinner TF-A H6 CPUCFG header: `RVBAR_HI_REG(n) = base + 0x0044 + n * 8` (source: https://android.googlesource.com/platform/external/arm-trusted-firmware/+/efb2826bb8160e2d8e0fcec85133a7468484f9fd/plat/allwinner/sun50i_h6/include/sunxi_cpucfg.h).

Therefore, **under the H616/H6 register map**, the Boot0 helper's OR operation targets CPU0's RVBAR high word even when called with core=2 or core=3. It does not target RVBARADDR2_H/3_H. This is an observed code-address/register-address mismatch, not evidence that secondary reset vectors are configured. The H700/SUN50IW9P1 family source additionally defines a conditional RVBAR0 alias window (see section 3 below). Therefore the H616-only mapping is a reference comparison, not a conclusive H700 address decode. Do not label this a confirmed silicon bug or infer live CPU0 vector corruption from static disassembly alone.

## 2026-11-29 Allwinner Brandy SUN50IW9P1 RVBAR selection cross-check

A second, more directly relevant public source was located: the Allwinner Brandy-derived SPL header `MYIR-ALLWINNER/brandy-2.0/spl-pub/include/arch/cpu_ncat.h`, pinned at `5a77bc013b189f055a567656d28980c72334a32f`. It contains the same `CONFIG_ARCH_SUN50IW9P1` conditional as the SyterKit `sun50iw9.h` header:

- `SUNXI_CPUXCFG_BASE = 0x09010000`
- `SUNXI_CPU_SUBSYS_CTRL_BASE = 0x08100000`
- `RVBARADDR0_H` selects `0x08100044` when `(readl(SUNXI_SYSCRL_BASE + 0x24) & 7) == 2`, otherwise `0x09010044`.
- The macro is explicitly named `RVBARADDR0_H`: it is a primary RVBAR0 high-word alias in this source, not a per-core `RVBARADDR2_H/3_H` address expression.

This is stronger family-level corroboration than the earlier SyterKit-only header, but it is still not the exact RG34XX vendor Boot0 source or its build configuration. It also does not document the silicon alias decode or establish the selector's live value on the device.

The captured Boot0 helper still uses the literal `0x09010044`; no dynamic `SYSCRL + 0x24` selector read is present inside the audited helper. Therefore the concrete unresolved question is now narrower: **does the RG34XX H700 Boot0 execution context require the CPUXCFG window (`0x09010044`) or the CPU_SUBSYS_CTRL window (`0x08100044`)?** We do not know the selector value or whether the two windows alias in the relevant mode. The helper's one-hot OR into the RVBAR0 high-word alias remains anomalous and must not be interpreted as proof of secondary vector programming.

Added a pure host-side selector model `sun50iw9p1_rvbar_high_address()` and unit tests for selector values whose low three bits equal or differ from 2. The audit report now records both family-reference branches and the fact that captured Boot0 uses a fixed literal. These tests validate only the source-derived address-selection arithmetic; they do not validate H700 hardware.

Pinned sources:
- [MYIR-ALLWINNER/brandy-2.0 cpu_ncat.h](https://github.com/MYIR-ALLWINNER/brandy-2.0/blob/5a77bc013b189f055a567656d28980c72334a32f/spl-pub/include/arch/cpu_ncat.h)
- [SyterKit sun50iw9.h](https://github.com/YuzukiHD/SyterKit/blob/61ac087b0ffdb82a7e6a5bf868948df14af381ca/dts/include/dt-bindings/soc/sun50iw9.h)

## 4. Consequences for the CPU0-only assessment

- The helper's C0_RST_CTRL write clears the selected CPU reset bit; under the H616 reference semantics this asserts reset, it does not release the core.
- Its separate RVBAR write is anomalous and cannot be credited as correct CPU2/CPU3 vector programming under the documented H616 map.
- CPU1 is still not passed to this helper. CPU2/CPU3 calls are still conditional on the unknown SID word bit29.
- The H616 reset default 0x13ff0101 leaves CPU0 reset bit 0 deasserted and bits 1–3 asserted, but this remains a family reference default, not live H700 state.
- The combined captured Boot0/BL31 evidence continues to support only **PROBABLE, NOT DEVICE-VERIFIED** secondary hold-off. No CPU0-only allocator, global Rust allocator, or SMP startup gate is opened.

## Safety boundary

Source/manual/disassembly cross-check only. No SID dump, MMIO read/write, CPU status or RVBAR readback, PSCI/SMC invocation, payload execution, boot-media write, firmware write, or hardware application occurred.
