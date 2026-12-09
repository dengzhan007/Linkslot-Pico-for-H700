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
| `0x48002cc0` | `0x03002020` | `0xfff` | H616-family DMA_SEC per-channel security attribution; per H616 manual bit semantics, bits 0–11 are set Non-secure and bits 12–15 are written 0 (Secure) |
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
- The sequence at `0x480073d4` is part of helper `0x480072e8`, now identified as secure-memory descriptor enumeration. Its parser callback table is registered through runtime SMC FID `0x80000095` / `0xC0000095`; it is not part of the primary cold-boot security setup. The H616 manual still does not define the individual SMC fields, and this path does not prove active DRAM attribution.
- The matched BL31 security-setup routine at `0x48002c78` has no visible write to the known SMC master/region attribution registers. The full image does access SMC `+0xa0/+0xa4` in the mapped PSCI suspend-save/resume-restore callbacks and accesses `+0xa8` in a separate runtime SMC FID 0x95 parser path that enumerates secure-memory descriptors. These are not proof of a cold-boot attribution write or active hardware policy. Do not claim the binary never accesses SMC.
- DMA_SEC=`0xfff` is a security-attribution setting, not evidence that a DMA channel was started or that any DMA transfer occurred. Under the H616 reference register definition (16 channel bits; 0=Secure, 1=Non-secure), the literal write sets channels 0–11 Non-secure and channels 12–15 Secure. This bit interpretation is H616-family reference evidence, not H700 live readback; see [H616 User Manual v1.0, §3.9.6.5, pp.185–186](https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf#page=185) (default 0; bit 0 means Secure and bit 1 means Non-secure). The H616 system memory map lists SMC at `0x03007000` ([§3.1, p.30](https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf#page=30)). The current project keeps DMA disabled.
- The matched BL31 path belongs to the **deployed stock chain**. The current direct-SPL candidate copies the TOC u-boot item and bypasses the monitor/BL31. It does not execute this setup routine. The direct-SPL path still lacks a proven inherited Non-secure UART0/CCU/R_PRCM permission contract.
- The separate v2 snapshot-halt UART output was emitted at Secure EL3. It does not validate the P4 shim's Non-secure AArch32 EL1 UART access.

## Consequences for this project

| Resource | Deployed stock BL31 path | Current direct-SPL candidate | Gate |
|---|---|---|---|
| UART0 / SPC | 14 SPC SET writes statically reachable; fuse erratum and UART0 port mapping unresolved | Bypasses BL31; no candidate SPC setup | **BLOCKED** |
| CCU / R_PRCM | security-switch writes statically reachable | No equivalent candidate setup | **BLOCKED** |
| DMA | DMA_SEC write `0xfff` statically reachable; no DMA transfer implied | No DMA_SEC setup; project DMA disabled | **BLOCKED / keep disabled** |
| DRAM SMC attribution | No known master/region attribution write in primary security setup; `+0xa0/+0xa4` are PSCI suspend/resume state access, `+0xa8` is runtime secure-memory descriptor enumeration | No SMC setup | **BLOCKED** |

## Required evidence before changing the gate

1. Resolve H700 SPC register mapping for UART0 and the fuse erratum/applicability; obtain a trusted H700-specific source/TRM or read-only effective-state evidence.
2. For the current direct-SPL route, establish the pre-EL1 security attribution left by BootROM/Boot0, or design a separately reviewed Secure EL3 setup stage. Do not copy the upstream writes blindly.
3. Continue tracing the runtime SMC FID 0x95 parser's descriptor consumer and determine the semantic role of its overlap buffer; keep this separate from cold-boot SMC attribution.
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


## 4. Follow-up: SPC special register clue and SMC aperture classification

### 4.1 Additional write at SPC +0xe0

A cross-family TF-A A133 suspend patch names:

- `0x030080e0` as `A133_SPC_SPECIAL0_REG`
- `0x030080e4` as `A133_SPC_SPECIAL1_REG`

Its restore routine writes SPECIAL0=`0x3` and SPECIAL1=`0x1`, in addition to the 14 decode-port SET registers. This is a useful naming clue because the matched RG34XX BL31's extra write is exactly SPC base +`0xe0`, but **A133 is not the RG34XX H700/H616 target**. It does not establish H700 register semantics or prove that the vendor write `0x030080e0=1` enables a particular UART, bus, or security mode. The H616 TF-A header defines the 14 decode-port registers but does not define SPECIAL0/1. Keep the extra write classified as an SPC special-register write with semantics unresolved.

### 4.2 SMC aperture accesses

The H616 manual identifies `0x03007000–0x03007fff` as the SMC aperture and describes SMC at a functional level as controlling secure DRAM regions, master access properties, and DRM regions. It does not provide a usable register description for offsets `+0xa0/+0xa4/+0xa8` in the material located.

The matched BL31 full-image scanner reports candidate accesses at:

- `0x030070a0`: PCs `0x48002760`, `0x4800292c`, `0x4800740c`
- `0x030070a4`: PCs `0x48002938`, `0x48007414`
- `0x030070a8`: PC `0x480073f4`

These are outside the previously traced primary-entry security routine. The scanner's full-image decode is not a proof that every candidate is a real instruction or reachable path; overlapping decode and incomplete indirect-flow tracking remain possible. Therefore this evidence supports only **unclassified SMC-aperture references**, not confirmed register semantics, active DRAM-region programming, or absence/presence of effective SMC policy.

### 4.3 UART0 SPC mapping remains unresolved

The H616 manual maps UART0 at `0x05000000` and SPC at `0x03008000`; the H616 TF-A header defines 14 decode-port SET registers at base +`0x4 + 0x10*n`. Neither source located maps UART0 to a specific decode-port output. The A133 SPECIAL0 naming clue is cross-family only and cannot fill that gap.

The TF-A security setup source also warns that SPC writes may not take effect unless a fuse is burned (erratum). The device's prior `SUNXI_SECURE_ATTR=0` ioctl result reports normal / non-Secure-Boot status; it is not evidence of the SPC erratum fuse bit. No inference about fuse applicability is permitted from that ioctl.

## Updated conclusion

- `0x030080e0`: identified only as a likely SPC SPECIAL0 counterpart by A133 cross-family source; H700/H616 semantics remain unverified.
- `0x030070a0/a4`: indexed SMC interface used by the mapped PSCI suspend/resume callbacks; field semantics remain undocumented. `0x030070a8`: read by helper `0x480072e8` during secure-memory descriptor enumeration; exact register field meaning, parser runtime reachability and descriptor consumer remain unverified.
- UART0 decode-port mapping and SPC fuse erratum applicability: unresolved.
- Direct-SPL still bypasses vendor BL31 and has no equivalent security setup; NS UART0 permission and DRAM/master attribution remain **BLOCKED**.

No hardware operation, register read/write, payload execution, DMA, or allocator enablement was performed.


### 4.4 Deeper matched-binary context for SMC offsets

Re-downloaded the exact matched BL31 static-audit artifact #15577419190 and inspected `PSCI-CALLBACK-DISASSEMBLY.txt` alongside the full-image candidate JSON. This provides stronger context than isolated overlapping-decode hits:

- The `0x030070a0` accesses at `0x48002760` occur in a coherent loop that reads bytes from a table based at `0x48180000`, combines each byte with an index/flag, and writes the result to SMC +`0xa0`. The branch into this loop is conditioned on bit 0 of SID +`0xa0` (`0x030060a0`); the meaning of that SID bit is not established here.
- The `0x030070a0/+0xa4` sequence at `0x48002914–0x48002944` writes an index to +`0xa0`, reads +`0xa4`, and copies the returned word into the `0x48180000` table while iterating. This is consistent with an indexed SMC register/table save or restore interface, but the register fields and operation are not documented by the source located.
- The separate sequence around `0x480073d4–0x48007414` is real A64 code in helper `0x480072e8` in the exact matched BL31 binary. The helper reads SMC descriptors, constructs a software range table at `0x4803cc38`, and emits the string `NOTICE: sec mem [%d] size:0x%llx`. The +`0xa8` branch is therefore part of **secure-memory range enumeration / descriptor construction**, not merely an unknown SMC register access.
- The helper is directly called by dispatcher `0x480060a8` at `0x480060f4`; that dispatcher is called from parser callback `0x480065d4` at `0x48006924` and `0x48006990`. Callback table base `0x4801a258` is registered by `0x4800461c` into global `0x4803cbf8`; table entry `0x4801a280` points to `0x480065d4`. Registration is reached from SMC dispatcher `0x480035d0`: FIDs `0x80000095` (SMC32 fast) and `0xC0000095` (SMC64 fast) route through `0x48003c54` to `0x480024e0`, which registers the table. This is a runtime SMC service/parser path, not the primary cold-boot security setup; actual client invocation on RG34XX remains unobserved.
- When SID `0x030060a0` bit 0 is set, the helper reads SMC +`0xa8`, derives a candidate upper boundary, writes zero to +`0xa0` as part of the indexed query sequence, reads +`0xa4`, derives a range and stores it in the software descriptor array. This is not evidence that the code writes SMC DRAM/master attribution policy or that the derived range is active on the target.

This narrows the +`0xa8` sequence from “unknown semantics” to **secure-memory descriptor enumeration**. The exact SMC field semantics, SID branch on the target, actual client invocation, descriptor values, and higher-level meaning of the overlap buffer remain unverified. Static callback registration and the downstream interval-overlap consumer are now mapped. No claim is made that a particular DRAM range/master policy is active, and no gate is opened.


### 4.5 Callback ownership resolved: the SMC table path is suspend/resume, not cold boot

The exact matched binary's legacy PSCI table and dispatcher mapping in `PSCI-CPU-ON.md` identify slot 3 as `affinst_suspend` and slot 5 as `affinst_suspend_finish`. The callback disassembly now lets us classify the SMC sequences more precisely:

- **Suspend save (slot 3, entry `0x48002878`)**: after checking SID `0x030060a0` bit 0, the branch at `0x480028d4` enters the indexed SMC read path. It selects indices through SMC `+0xa0`, reads SMC `+0xa4`, and stores the returned words into the buffer based at `0x48180000` (loop body `0x48002914–0x48002944`). The alternate branch reads the corresponding state from the absolute window `0x03007100–0x030071ff` (SMC base `0x03007000` + offset `0x100`); this is **not** an SMC offset of `+0x7100`.
- **Resume restore (slot 5, entry `0x480026c4`)**: after the same SID bit-0 test, the branch at `0x4800271c` enters a loop that reads bytes from `0x48180000`, encodes index/data, and writes them through SMC `+0xa0` (`0x48002738–0x48002764`). It then proceeds through the remaining restore work; the tail calls include `0x48002f9c`, the security setup routine `0x48002c78`, and `0x480018d8` before returning through slot 4.
- These callback identities are supported by the exact nine-entry legacy PSCI ops table at `0x480165f8`, its dispatcher offsets, and the callback report. They are **not** cold-boot BL31 primary-entry code. This resolves the main ambiguity from the previous section: the SMC indexed-register/table handling is part of the suspend/resume state-preservation path, conditional on SID bit 0.
- On the SID bit-0-clear branch, the save callback walks the 0x100-byte window `0x03007100–0x030071ff` in 0x10-byte strides, reading four 32-bit words per stride into the save buffer; the matching restore callback writes selected saved words back through the same `+0x100` window. This is a distinct direct-window implementation, not the indexed `+0xa0/+0xa4` interface used when SID bit 0 is set. The two branches both participate in callback state preservation, but their register-level equivalence and field semantics are undocumented.
- The exact meaning of SID `+0xa0` bit 0, the semantic names of SMC `+0xa0/+0xa4/+0xa8` and the `+0x100` window, the active SoC variant branch, and whether the target's runtime actually invokes this suspend/resume path remain unknown. The save/restore code is static evidence, not proof of a completed hardware suspend cycle.
- The separate full-image SMC `+0xa8` sequence is helper `0x480072e8` secure-memory range enumeration, registered through runtime SMC FID 0x95. It is distinct from PSCI slot-3/slot-5 callbacks and is not primary-entry cold-boot setup. Actual client invocation remains unobserved.

### Updated interpretation

The SMC accesses at `+0xa0/+0xa4` should no longer be described merely as generic unknown callback operations: they are **conditional PSCI suspend-state save / resume-state restore** in the matched vendor BL31. They do not demonstrate that SMC DRAM/master attribution is configured by the cold-boot path, nor do they supply the missing direct-SPL security initialization contract. Direct-SPL still bypasses BL31, and no SMC/SPC state may be assumed inherited.


### 4.6 SID +0xa0 bit 0: strong secure-mode correlation, not the SPC erratum fuse

Further source cross-check narrows the SID branch condition:

- Public Allwinner-family sources identify SID word `0x030060a0` as a secure-boot / `SID_SECURE_MODE` status word: the FEL tooling describes non-zero as signed-boot-only, and vendor Boot0 references use the same label. A 2026 Linux mailing-list report also identifies `SID + 0xa0` as `SID_SECURE_MODE` on A733, while explicitly noting the H616 manual does not document the SID field. TF-A's current Allwinner platform documentation lists H700 under the `sun50i_h616` target.
- Thus the bit-0 test in matched BL31 suspend/resume callbacks is **strongly consistent with secure-mode selection**, rather than an arbitrary fuse flag. It selects between two SMC register windows: the bit-set branch uses indexed `0x030070a0/+0xa4`; the bit-clear branch uses the alternate window beginning at `0x03007100` (and adjacent offsets).
- The device's earlier `SUNXI_SECURE_ATTR=0` result is consistent with a clear secure-mode bit, but the exact ioctl implementation/source that produced that variable was not present in the current audit artifact. Treat this as corroboration only, not a verified raw read of SID `0x030060a0`.
- Crucially, this SID secure-mode word is **not proven to be the separate fuse condition** mentioned by TF-A's SPC erratum warning. The SPC erratum fuse applicability remains unresolved.
- Runtime branch selection on this exact RG34XX, and actual invocation of PSCI suspend/resume, remain unverified. No new hardware read was performed.



### 4.6 Secure-memory descriptor table consumer traced

A further full-image disassembly pass found a direct consumer of the table built by helper `0x480072e8`, and traced the callback registration to the runtime SMC dispatcher:

- At `0x480063dc`, BL31 forms a candidate interval from a parsed base/size pair: base `0x40000000 + input_base`, inclusive end `base + size - 1`.
- It scans 15 `(base,size)` descriptors beginning at `0x4803cc38`: base qwords at `0x4803cc38 + n*0x10`, size qwords at `0x4803cc40 + n*0x10`, with the size scan ending before `0x4803cd30`.
- Callback ownership is now traced: parser callback table base `0x4801a258` is registered by `0x4800461c` into global `0x4803cbf8`; its entry at `0x4801a280` points to parser callback `0x480065d4`, which reaches dispatcher `0x480060a8` and secure-memory helper `0x480072e8`.
- The registration path is reached from SMC dispatcher `0x480035d0`: both function-ID encodings `0x80000095` (SMC32 fast) and `0xC0000095` (SMC64 fast) route through `0x48003c54` to `0x480024e0`, which registers the callback table. This places the parser/helper in a runtime SMC service subsystem, not the primary cold-boot security setup. The actual client call and subsequent parser event execution on RG34XX remain unobserved.
- It performs interval-overlap comparisons against each descriptor. On the overlap branch at `0x48006434`, it calls `0x4800aa30` to zero-fill a per-record buffer using the parsed size, then continues record-state handling. The exact higher-level meaning of that buffer and the later consumer are not yet identified.

This confirms the SMC-derived secure-memory descriptor table is consumed by a later interval-overlap check in the matched BL31. It still does not establish live descriptor values, parser callback invocation on RG34XX, final FDT/reservation semantics, or a hardware SMC DRAM/master attribution write. Do not equate a software overlap table with live hardware permission state.


## 2026-12-09 shared ARM SMC dispatcher cross-reference

A separate callgraph trace found that the registered `arm_svc` handler at `0x480035d0` dispatches vendor SMC FID `0x8000ff14` to `0x48002438 -> 0x48001b74`. The stock BL33 client is now traced from its normal post-relocation initcall sequence to the SMC instruction; it calls only if U-Boot global `0x4a0000e0` is zero. BL31 `0x48001b74` then performs helper/status checks before the SYS_CFG stores. This is a conditional cold-boot candidate path, but actual SMC issuance and selector writes were not observed on hardware. It is distinct from secure-memory descriptor parser FID `0x80000095/0xC0000095`; do not conflate their arguments, semantics, or effects. Full traces: [BL31 SYS_CFG selector trace](../reports/h700-p1-bl31-syscfg-selector-callgraph-20261209.md), [BL33 SMC initcall trace](../reports/h700-p1-bl33-smc-ff14-initcall-trace-20261209.md).


## 2026-12-09 BL33-side SMC FID 0x8000ff14 caller trace

The matched stock U-Boot BL33 contains a real SMC stub for FID `0x8000ff14`: Thumb stub `0x4a03a820` loads the FID and tail-branches through a veneer to A32 `SMC #0` at `0x4a000b5c`. Function `0x4a00f1bc` calls that stub through `0x4a006c48 -> 0x4a006c3c`; it is an entry in the 33-function pointer array at `0x4a09e5e4`. Wrapper `0x4a00f2fc` passes that array to generic initcall runner `0x4a064064`. The wrapper is reached from the normal post-relocation startup continuation: `0x4a000f40` sets LR to relocated `0x4a000f8c`, branches to copy/relocation helper `0x4a00136c`, then resumes at that continuation, which tail-calls `0x4a00f2fc`. Thus this is a normal U-Boot cold-boot initcall path. The individual SMC call is gated by global `0x4a0000e0`: the image-initialized value is zero, and the stub skips the SMC if the runtime value is nonzero. An identified setter writes `0x13`, but its caller reachability is not established. The SMC arg1 is loaded from mutable global `0x4a09d05c` (image-initialized zero); initcall entry `0x4a00f22c` copies `[r9,#0x5c]` into it, and additional setter/store sites exist, so the runtime argument is unknown. Earlier initcalls may also abort the sequence. Therefore the SMC is a statically reachable cold-boot candidate, but actual SMC issuance and the subsequent BL31 selector writes remain conditional and were not observed on hardware. Full report: [BL33 SMC FID 0x8000ff14 initcall trace](../reports/h700-p1-bl33-smc-ff14-initcall-trace-20261209.md).
