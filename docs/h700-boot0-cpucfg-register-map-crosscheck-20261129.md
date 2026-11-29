# H700 Boot0 CPUCFG register-map cross-check — 2026-11-29

## Purpose

Resolve two easy-to-conflate details in the Boot0 CPU-reset helper: the SID gate bit at 0x03006248 and the unusual write to 0x09010044.

## 1. The two "bit 29" references are unrelated

- Boot0 reads a 32-bit word at **0x03006248**, then shifts it left by two and branches on the sign flag. The original word's bit 29 therefore gates calls to the helper for CPU2 and CPU3.
- 0x03006248 is in the H616-family SID peripheral address window 0x03006000–0x03006fff, offset 0x248. The public H616 register tables reviewed do not define this word or bit 29. Its exact meaning/value is unknown.
- Separately, H616 User Manual v1.0 describes **C0_RST_CTRL at 0x09010000**. Bits 31:29 are reserved/undocumented; CPU[3:0] reset controls are bits 3:0, where 0 asserts reset and 1 deasserts it.
- These are different registers and different bit 29s. Do not call the SID gate "C0_RST_CTRL bit29", and do not infer its meaning from the CPUCFG register map. Do not dump SID contents; no broad SID read is required or approved.

Reference: H616 User Manual v1.0, section 3.2.5.1, page 36: https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf

## 2. Boot0's 0x09010044 write is not a per-core RVBAR write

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

Therefore, **under the H616/H6 register map**, the Boot0 helper's OR operation targets CPU0's RVBAR high word even when called with core=2 or core=3. It does not target RVBARADDR2_H/3_H. This is an observed code-address/register-address mismatch, not evidence that secondary reset vectors are configured. The actual H700 mapping/alias semantics are not verified, so do not label it a confirmed silicon bug or infer a live CPU0 vector corruption from the static disassembly alone.

## 3. Consequences for the CPU0-only assessment

- The helper's C0_RST_CTRL write clears the selected CPU reset bit; under the H616 reference semantics this asserts reset, it does not release the core.
- Its separate RVBAR write is anomalous and cannot be credited as correct CPU2/CPU3 vector programming under the documented H616 map.
- CPU1 is still not passed to this helper. CPU2/CPU3 calls are still conditional on the unknown SID word bit29.
- The H616 reset default 0x13ff0101 leaves CPU0 reset bit 0 deasserted and bits 1–3 asserted, but this remains a family reference default, not live H700 state.
- The combined captured Boot0/BL31 evidence continues to support only **PROBABLE, NOT DEVICE-VERIFIED** secondary hold-off. No CPU0-only allocator, global Rust allocator, or SMP startup gate is opened.

## Safety boundary

Source/manual/disassembly cross-check only. No SID dump, MMIO read/write, CPU status or RVBAR readback, PSCI/SMC invocation, payload execution, boot-media write, firmware write, or hardware application occurred.
