# H700 Boot0 CPUCFG register-map cross-check — 2026-11-29

> **地址口径声明（2026-11-29 校订）：** 本文按写作时间顺序叠加了三代结论，**以文末 "Correct inner-Boot0 addresses" 节为准**。`0x23188 / 0x231a0 / 0x231e0 / 0x23224 / 0x22300` 这组 `0x23xxx` 标签是早期以 capture file-offset 为基址的写法；正确运行时 VMA 需减 `0x1000`，即 `0x22188 / 0x221a0 / 0x221e0 / 0x22224 / 0x22300`（inner Boot0 与 secondary 均从 file `0x1000` 载入 VMA `0x20000`）。下文出现 `0x23xxx` 时请按此换算；`0x231a0` 是 `0x23188` 函数内的续接点，不是函数入口。

## 2026-11-29 secondary Boot0 image entry-path audit

The read-only audit now includes both captured Boot0 images. The secondary capture is 128 KiB of bytes, but its valid eGON image is 64 KiB; the trailing 64 KiB is zero padding. The 64 KiB image SHA-256 is `4701a85e4db7e8339b91b92f691a83cc954ec63a09369087c2e41d80eafa9f5d`, and its eGON checksum is valid.

The eGON header branches to different entry addresses:
- Primary image: `0x20400`
- Secondary image: `0x21300`

A byte-for-byte comparison confirms a 57,344-byte code-body match with a `-0x1000` file-offset shift: primary file range `0x2000..0xffff` equals secondary range `0x1000..0xefff`. The secondary entry `0x21300` is the shifted counterpart of the primary image's candidate ARM startup stub `0x22300`.

### Secondary eGON entry reaches the CPU startup chain

A bounded CFG walk from the actual secondary eGON entry `0x21300` reaches:
```
ARM   0x2133c  BLX 0x2addc
Thumb 0x2ae08  BL  0x22224
Thumb 0x22234  BL  0x221e0  (CPU2 helper call)
Thumb 0x2223a  BL  0x221e0  (CPU3 helper call)
Thumb 0x2aed2  BL  0x22188  (conditional RVBAR/RMR call)
```
The wrapper at `0x22224` gates the CPU2/CPU3 helper calls on bit 29 of `0x03006248`. The RVBAR/RMR call at `0x2aed2` occurs only if the third output parameter `[sp,#0xc]` from `0x2bc34` is nonzero. Both conditions' runtime values are unknown.

The complete Thumb RVBAR/RMR function at the secondary image's shifted address `0x22188` passed the same four host-only Unicorn selector/payload cases as primary entry `0x23188`. The secondary image's direct-call scan confirms the shifted call sites and helper relationships.

### Correct interpretation

The earlier absence of a path from primary entry `0x20400` to the candidate startup stub remains true for that image. It must not be generalized to the secondary image: the secondary image's own eGON entry is `0x21300`, and its static CFG directly reaches the CPU2/CPU3 helper wrapper and conditional RVBAR/RMR routine.

This establishes a real *image-specific static startup path* if the secondary Boot0 image is selected. It does **not** establish that BootROM selected this image on the captured boot, how failover selection works, or that the bit29/third-parameter conditions were true at runtime. The primary/secondary capture labels refer to Boot0 images/slots, not CPU0/CPU1 firmware.

CI: [BL31 static audit #46268564555](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46268564555) passed. It validates both eGON header entry addresses, the secondary image checksum/hash, the shifted 57,344-byte code-body identity, secondary CFG/call xrefs, and both primary/secondary full-function Thumb replays.

The helper's fixed `0x09010044` address remains anomalous under the H616 reference map; H700 alias semantics are not proven. No live register reads, target MMIO, PSCI/SMC, payload execution, or device/storage writes occurred. Keep all memory-layout, candidate, hardware qualification, and hardware-application gates closed.


## 2026-11-29 Boot0 candidate startup-stub call-chain and complete Thumb RVBAR replay

A second bounded control-flow walk was added from candidate ARM startup stub `0x22300`, in addition to the eGON header entry walk from `0x20400`. The candidate stub at `0x22300` branches to `0x22304`; the body sets CPSR mode/interrupt masks, configures SCTLR, sets SP to `0x58000`, calls `0x22340`, then performs `BLX 0x2bddc` at `0x2233c` into Thumb code.

The candidate-stub CFG (11,120 decoded instructions, not truncated) reaches this direct chain:
```
ARM 0x2233c  BLX 0x2bddc
Thumb 0x2be08 BL  0x23224
Thumb 0x23234 BL  0x231e0  (core 2 call)
Thumb 0x2323a BL  0x231e0  (core 3 call)
```
The wrapper at `0x23224` still gates its CPU2/CPU3 helper calls on bit 29 of `0x03006248`. In the same `0x2bddc` function, the path at `0x2bed2` conditionally calls `0x23188`: it loads R0 from stack output `[sp,#0xc]`, skips the call if zero, otherwise calls the Thumb RVBAR/RMR function. That stack output is supplied by the third out-parameter of `0x2bc34`; its semantic meaning and runtime value remain unresolved.

### Corrected identification of the Thumb RVBAR/RMR function

The actual function entry is `0x23188`, not `0x231a0`. `0x231a0` is an in-function continuation. The complete function:
1. Reads `0x03000024`, masks bits [2:0], and selects RVBAR low word `0x08100040` when the value is 2, otherwise `0x09010040`.
2. Writes caller R0 to that selected low word.
3. Reads `0x03000024` again, applies the same predicate, selects the corresponding high word `0x08100044` or `0x09010044`, and writes zero.
4. Sets modeled RMR value 3 and enters WFI.

A new bounded Unicorn replay starts at the true entry `0x23188`, maps SYSCRL+0x24 as host test memory, and checks four selector/payload combinations. All passed; the ordered writes were low-word=payload followed by high-word=0. The earlier continuation-only replay at `0x231a0` remains only an isolated arithmetic test; its R2 value is supplied by the preceding instruction at `0x2319e` in the full function, not by the original caller.

### Reachability and unresolved entry

The eGON entry walk from primary entry `0x20400` decodes 230 instructions and does not reach the primary image's alternate stub at `0x22300`; no direct caller or exact pointer to that primary stub was found. This is **primary-image-specific**. The secondary image has its own eGON entry at `0x21300`, which is the shifted counterpart of that stub and directly reaches the CPU startup chain, as established in the dual-image section above. Whether BootROM selects the secondary image on the captured boot remains unknown. The ARM-state path at `0x31100` remains unreferenced by discovered direct calls and is not reached by either traced entry.

CI:
- [BL31 static audit #46267340808](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46267340808) passed the complete-entry replay, direct-call scan, and both bounded control-flow walks.
- The full-function replay verified selector values 0, 1, 2, and 0x102 with payloads 0x20060, 0x12345678, 0x20060, and 0x89abcdef respectively.

Interpretation remains static and conditional: no live SYSCRL/SID value, H700 register alias decode, CPU reset state, or actual entry into `0x22300` was observed. No target hardware, MMIO, PSCI/SMC, payload execution, or storage/firmware write was performed. Keep all memory-layout, candidate, hardware qualification, and hardware-application gates closed.


## 2026-11-29 captured Boot0 direct-call and function-pointer cross-reference audit

A whole-image host-side candidate scan was added to `scripts/audit-rg34xx-boot0-handoff.py`. It disassembles every halfword-aligned location as Thumb and every word-aligned location as ARM, looking for direct `BL/BLX` instructions targeting the three reviewed routines; it also byte-searches for exact little-endian function-pointer literals (including the Thumb-state bit).

Results for the exact 128 KiB RG34XX primary Boot0 capture:
- `0x231a0` (the continuation point of the `0x23188` function; see the address-scope note above) Thumb RVBAR selector/RMR routine: **no direct BL/BLX target candidates; no exact function-pointer literal**.
- `0x31100` ARM selector/RMR routine: **no direct BL/BLX target candidates; no exact function-pointer literal**.
- `0x231e0` CPU2/CPU3 helper: two direct Thumb callers, exactly `BL 0x231e0` at `0x23234` and `0x2323a`; no exact function-pointer literal. This matches the already audited caller at `0x23224`, which invokes the helper for core 2 and core 3 under the `0x03006248` gate.

This materially narrows the question: the CPU2/CPU3 helper has a direct, statically visible caller; the two selector/RMR routines previously emulated have **not** been connected to that caller by any direct branch or exact function-pointer reference found in the image. Their bounded emulation proves their internal behavior only, not that they are used in normal boot. Do not use them to explain away the helper's fixed `0x09010044` access.

Important limits: Boot0 mixes code and data, so scanning all aligned offsets can produce false positives; no direct match is stronger evidence than a local disassembly guess but does not exclude indirect calls, computed/relocated pointers, veneers, or state transitions. The result is not a full control-flow graph and does not prove either routine unreachable.

CI: [BL31 static audit #46264011179](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46264011179) passed, including the new cross-reference scan and both bounded selector/RMR replays.

Disposition: keep the selector routines classified as **unreferenced by any discovered direct call/pointer in this capture**; keep the CPU2/CPU3 helper classified as **directly called at 0x23234 and 0x2323a**. H700 address alias semantics, live selector state, and CPU1–3 handoff state remain unverified. All hardware and allocator/SMP gates remain closed.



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

## 2026-11-29 exact captured Boot0 RVBAR/RMR path emulation

The exact RG34XX primary Boot0 capture was replayed with a bounded host-only Unicorn model. This corrects the earlier attempt to reuse the `0x22189` entry address from a different public BaseOS experiment: that address is not the corresponding routine in this capture. The pinned capture is 131072 bytes, SHA-256 `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`, with a valid eGON checksum.

The exact captured Thumb routine (entry `0x23188`, replayed from its `0x231a0` continuation for the isolated R2 arithmetic test) was emulated with R2 inputs `0,1,2,3,7,10`. All six cases passed:
- The routine masks R2 with `0x7` and compares against `2`.
- When the low three bits equal `2`, it writes zero to `0x08100044` (CPU_SUBSYS_CTRL RVBARADDR0_H family alias).
- Otherwise it writes zero to `0x09010044` (CPUXCFG RVBARADDR0_H family alias).
- It then performs the modeled RMR read/OR/write sequence, with RMR write value `3`.

The separate ARM-state path at `0x31100` was also emulated, with its real read of `0x03000024`. Inputs `0,1,2,0x100,0x102` passed:
- It tests whether the low byte is nonzero, not whether the low three bits equal 2.
- Zero selects low RVBAR address `0x09010040`; any nonzero low byte selects `0x08100040`.
- It writes `0x00020060` to that low-word address and then requests RMR value `3`.

These two exact-capture replays establish that both selector predicates and both address windows exist in this Boot0 image. They do **not** establish that the two routines belong to the same boot path, which one is reached in a normal RG34XX boot, or the live H700 register alias decode. The Thumb routine still receives R2 from its caller; the ARM routine reads the selector directly.

Three code paths must remain distinct:
1. **Thumb selector/RMR routine (`0x23188` entry, `0x231a0` continuation)**: R2 input; low-three-bit comparison; selects the RVBAR high-word alias and requests RMR.
2. **CPU2/CPU3 helper `0x231e0`**: separate function called for core 2 and 3; uses fixed literal `0x09010044` while ORing the one-hot core bit, and separately accesses `0x090100c4` and `0x09010000`. Its interaction with the selected alias remains unresolved.
3. **ARM-state RMR path `0x31100`**: directly reads `0x03000024`, masks with `0xff`, chooses low-word address `0x09010040` for zero or `0x08100040` for nonzero, writes `0x00020060`, then requests RMR value 3. Its predicate differs from the Thumb routine and its caller relationship is not established.

The previous H616-only comparison therefore remains useful as a reference, but the captured binary itself contains selector-driven alternate RVBAR windows. Do not call the CPU2/CPU3 helper's fixed literal a confirmed bad write; equally, do not assume it is safe merely because the other routine has a selector branch.

CI: [BL31 static audit #46263297683](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46263297683) passed all 30 audit steps, including both exact-capture selector/RMR emulations. The generated `boot0-final-handoff.json` is included in the `rg34xx-bl31-static-audit` artifact.

Safety boundary unchanged: this was host-only execution of a bounded Boot0 function. No target MMIO, SYSCRL read, SID dump, PSCI/SMC, payload execution, firmware/media write, or hardware application occurred. CPU0-only and live H700 alias semantics remain unqualified.

## 5. Consequences for the CPU0-only assessment

- The helper's C0_RST_CTRL write clears the selected CPU reset bit; under the H616 reference semantics this asserts reset, it does not release the core.
- Its separate RVBAR write is anomalous and cannot be credited as correct CPU2/CPU3 vector programming under the documented H616 map.
- CPU1 is still not passed to this helper. CPU2/CPU3 calls are still conditional on the unknown SID word bit29.
- The H616 reset default 0x13ff0101 leaves CPU0 reset bit 0 deasserted and bits 1–3 asserted, but this remains a family reference default, not live H700 state.
- The combined captured Boot0/BL31 evidence continues to support only **PROBABLE, NOT DEVICE-VERIFIED** secondary hold-off. No CPU0-only allocator, global Rust allocator, or SMP startup gate is opened.

## Safety boundary

Source/manual/disassembly cross-check only. No SID dump, MMIO read/write, CPU status or RVBAR readback, PSCI/SMC invocation, payload execution, boot-media write, firmware write, or hardware application occurred.

## 2026-11-29 superseding correction: component VMA and primary-inner CPU path

This section supersedes the earlier primary-versus-secondary VMA interpretation above. The 128 KiB primary capture is an outer selector/container, not a flat 128 KiB executable image. Its `0x20400` entry uses `0x50000` only as a temporary trampoline; the selected inner Boot0 or SPL2 component is copied to `0x20000` before entry.

- Primary inner Boot0: file offset `0x1000`, 64 KiB, load VMA `0x20000`, eGON entry `0x21300`.
- Secondary Boot0: standalone 64 KiB image, load VMA `0x20000`, eGON entry `0x21300`.
- The primary inner image and secondary image differ at five bytes only. Their executable body therefore shares the same post-load VMAs; do not add or subtract `0x1000` from runtime addresses merely because the primary inner image is stored at file offset `0x1000` in the outer container.
- Correct inner-Boot0 addresses are RVBAR/RMR function `0x22188`, continuation `0x221a0`, CPU2/CPU3 helper `0x221e0`, and wrapper `0x22224`. Earlier primary labels `0x23188`, `0x231a0`, `0x231e0`, `0x23224`, candidate stub `0x22300`, and parent/wrapper addresses offset by `+0x1000` are superseded; subtract `0x1000` for those inner-Boot0 VMA labels.
- SPL2 is a separate candidate loaded at `0x20000`; its entry is `0x20060`, its AArch64 candidate region begins at `0x20188`, and the ARM-state path previously labeled `0x31100` is at component VMA `0x20100`. The outer trampoline at `0x50000` is not SPL2.
- The CPU reset audit now slices the primary inner Boot0 before disassembly, and the handoff emulator separately loads the inner Boot0 and SPL2 at their post-trampoline VMA. It no longer analyzes the outer-container file offsets as if they were runtime addresses.

The outer selector still chooses between the inner Boot0 and SPL2 using runtime state and image-integrity checks. Those runtime values are unknown, so neither candidate is asserted to be the stage selected on the captured boot. The CPU2/CPU3 helper remains conditional; no H700 register equivalence or live reset state is claimed.

## 2026-11-29 SPL2 A32→A64 path and RVBAR alias predicate comparison

The primary outer selector's clean-cold branch chooses the embedded 48 KiB SPL2; resume or a nonzero GP14/GP15 attempt pair chooses the 64 KiB inner stock Boot0. These are different execution paths and must not be merged into one generic “Boot0 startup” narrative.

The SPL2 A32 entry shim at `0x200e4` reads `SYSCRL+0x24` and tests **the low byte**:
- low byte zero → write `0x20060` to `0x09010040`;
- any nonzero low byte → write `0x20060` to `0x08100040`.

It then requests RMR bits `[1:0]=3`; the same address `0x20060` is interpreted in AArch64 state as `TST X0,X0; B 0x20188`.

This predicate differs from both the inner Boot0 Thumb routine and the pinned BaseOS-MultiFrontend native SPL source:
- Inner Boot0 Thumb routine: `(SYSCRL+0x24 & 7) == 2` selects the `0x08100044` high alias; otherwise `0x09010044`.
- Pinned native SPL source at commit `cbe253a43f46cf551cc9a6c79a84015bde3686cf`: `(readl(0x03000024) & 7) == 2 ? 0x08100040 : 0x09010040`.
- SPL2 A32 shim: `(value & 0xff) != 0` selects `0x08100040`; zero selects `0x09010040`.

The paths agree for selector values 0 and 2, but diverge for values such as 1 or 3. The selector value at the user's device was not captured. Do not assume the broader SPL2 low-byte predicate is equivalent to the vendor/native SPL low-three-bit predicate.

The public H700/SUN50IW9P1 Brandy header maps `SUNXI_CPUXCFG_BASE` to `0x09010000` and defines `RVBARADDR0_L/H = CPUXCFG_BASE + 0x40/+0x44`; the alternate `0x08100000` window is identified as a CPU-subsystem alias in related Allwinner family headers, but its exact RG34XX silicon decode is not verified. The two address windows and the selector predicate therefore remain an unresolved alias question, not a proven bug or proven equivalence.

The A32→A64 shim programs one selected RVBAR low word and requests a warm reset. It does not, by itself, demonstrate CPU2/CPU3 power-up or release. The inner Boot0 CPU2/CPU3 helper is a separate resume/recovery-branch path and remains gated by the unknown bit29 at `0x03006248`.

