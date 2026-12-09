# H700 P1: captured SPL2 EL3 cache/MMU lifecycle and direct-SPL boundary (2026-12-09)

## Scope and evidence identity

Host-only disassembly of the exact RG34XX primary Boot0 capture and its embedded SPL2, cross-checked against the matched BL31 binary and the existing direct-SPL state-transfer report. No device access, MMIO, card write, firmware write, or payload execution occurred.

Source artifact: workflow run `46827522608`, artifact `15578122281` (`rg34xx-boot0-readonly-source-capture`).
- Outer 128 KiB capture SHA-256: `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`.
- Inner stock Boot0: 64 KiB at capture offset `0x1000`, SHA-256 `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b`.
- SPL2: 48 KiB at capture offset `0x11000`, VMA `0x20000`, SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- Matched vendor BL31: 107,216 bytes, SHA-256 `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`.

## 1. Captured SPL2 normal-cold path: EL3 cache/MMU setup and teardown

The SPL2 dual-state entry is at `0x20060`. Its A64 interpretation branches through `0x20188`, checks CurrentEL, configures SCR/CPTR/timer state, then reaches its main initialization path. The A64 entry prologue itself does not program SCTLR_EL3.

The matched SPL2 disassembly contains a coherent EL3 cache/MMU lifecycle in the path ending at the vendor BL31 RMR handoff:

1. At `0x24388`, code calls `0x24834` after checking DRAM base is either `0x40000000` or `0x80000000`. The helper first reads SCTLR_EL3 and rejects the setup if `SCTLR_EL3 & 0x5` is nonzero (M or C already set).
2. The helper builds EL3 translation tables at `0x4a400000`, sets MAIR_EL3=`0xff00`, TCR_EL3=`0x80803519`, TTBR0_EL3=`0x4a400000`, executes `TLBI ALLE3` and `IC IALLU`, then writes the prior SCTLR_EL3 value OR `0x1005` (M/C/I enable bits) and ISB.
3. Immediately before the vendor BL31 handoff block, at `0x24790`, code calls `0x24918`. That helper reads SCTLR_EL3, calls the set/way maintenance routine with clean+invalidate mode, clears SCTLR_EL3.M/C/I, executes DSB/ISB, `TLBI ALLE3`, `IC IALLU`, then DSB/ISB.
4. The set/way routine at `0x249d8` reads CLIDR_EL1/CCSIDR_EL1, iterates data/unified cache levels, sets and ways, and issues `DC CISW` (clean and invalidate by set/way). The caller passes mode 0, selecting the clean+invalidate operation rather than invalidate-only.
5. The same handoff block programs the selected primary RVBAR, executes DSB/ISB, writes `RMR_EL3=3` at `0x247f4`, then ISB/WFI.

**Static conclusion:** this captured SPL2 handoff path explicitly initializes EL3 translation/cache state for its own DRAM work, then performs a whole data/unified-cache clean+invalidate and disables EL3 M/C/I before requesting the warm reset into the vendor BL31. This is stronger than inferring cache behavior from the RMR request alone.

**Important visibility limit:** AArch64 set/way clean is architecturally defined to clean to the next level of cache, not automatically to the Point of Coherency (PoC). The routine walks the cache levels exposed by CLIDR_EL1; this disassembly does not establish whether a system-level cache exists beyond those levels or whether the final clean reaches PoC. The DSB orders/completes the maintenance sequence but does not extend its architectural point of visibility. Therefore the stock SPL2 path proves a CPU-visible set/way clean+invalidate sequence, **not a proven PoC flush** ([Arm AArch64 cache-maintenance definitions](https://support.arm.com/documentation/ddi0487/mb/-Part-D-The-AArch64-System-Level-Architecture/-Chapter-D7-The-AArch64-System-Level-Memory-Model/-D7-5-Cache-support)).

**Runtime boundary:** the capture and host disassembly prove code and instruction ordering, not that this routine executed on the RG34XX during the recorded cold boot. The outer selector's runtime choice is not captured; the audit classifies SPL2 as the normal-cold candidate and inner stock Boot0 as the resume/recovery fallback. The DRAM-base predicate and all runtime branch outcomes also remain unobserved.

## 2. This lifecycle does not transfer to the Linkslot direct-SPL candidate

The [direct-SPL state-transfer timeline](h700-p1-direct-spl-state-transfer-20261209.md) establishes that the Linkslot candidate is a separate replacement path based on BaseOS `vendor-handoff.c`; it is not the deployed `native-boot.c → vendor BL31 → AArch32 loader` chain, and it does not link/call the deployed `baseos_native_cache_on/off()` helpers.

The candidate's primary A64 CPU0 path has no SCTLR_EL3/TTBR/TCR/MAIR writes and no DC/IC/TLBI maintenance before its direct EL3→AArch32 ERET. Its embedded A32 Boot0/FEL hook saves context and requests `RMR_EL3=3`, but has no explicit cache clean before that reset request. The v2 snapshot sampled EL1 registers, not SCTLR_EL3.

Therefore the stock SPL2 clean+invalidate sequence is **not evidence that the candidate's FEL→A64 RMR transition cleans dirty lines**. Do not borrow the deployed SPL2 or native-boot cache lifecycle as a candidate guarantee.

## 3. Architectural reset boundary: disabled controls are not cache-content proof

Arm's RMR_EL3 definition says RR requests a warm reset and AA64 selects the execution state after reset ([Arm RMR_EL3 register description](https://support.arm.com/documentation/ddi0601/2024-03/AArch64-Registers/RMR-EL3--Reset-Management-Register--EL3-)). For EL3 warm reset, SCTLR_EL3.M, C and I reset to 0 ([SCTLR_EL3 M/C/I reset behavior](https://asm-docs.microagi.org/arm/SysReg_xml_A_profile-2024-06/xhtml/AArch64-sctlr_el3.html)). The AArch64 reset rules further state that TLBs and caches are in IMPLEMENTATION DEFINED states (possibly UNKNOWN), while cacheability controls force Normal memory non-cacheable; an implementation can still require a specific cache/TLB initialization sequence before enabling translation or cacheable Normal-memory accesses ([Armv8-A Architecture Reference Manual, D1.9.1 and D3.4.5](https://cs140e.sergio.bz/docs/ARMv8-Reference-Manual.pdf#page=1980)).

Consequently:
- RMR plus SCTLR_EL3.M/C/I reset values supports the expectation that EL3 translation and cacheability controls start disabled after the warm reset.
- It does **not** prove cache arrays were invalidated, dirty data was written to PoC, or stale lines cannot affect the next stage.
- The exact H700 reset/cache integration and any required initialization sequence still need a matching SoC/core TRM or explicit vendor source.
- A reset-time I/D cache control value is not a memory-ownership or TrustZone attribution guarantee.

## 4. Updated SMC +0xa8 classification from the exact matched BL31 binary

The previously unclassified PC `0x480073d4` is real A64 code in the full disassembly of the exact 107,216-byte matched BL31, inside helper `0x480072e8`; it is not merely an isolated overlapping-decode window.

- The helper begins at `0x480072e8`, builds a software descriptor array at `0x4803cc38`, and reads the SMC window `0x03007110–0x030071f8` in `0x10`-byte strides. It derives candidate base/size pairs and stores them in the descriptor array.
- Its log strings include `NOTICE: sec mem [%d] size:0x%llx`, supporting the classification as **secure-memory region enumeration / descriptor construction**.
- It then reads SID `0x030060a0`; if bit 0 is set, the `0x480073d4–0x48007414` branch reads SMC `+0xa8`, computes a boundary candidate from `0x40000000 + ((value+1)<<30)`, writes zero to `+0xa0` as part of the indexed access protocol, and reads `+0xa4`. It uses the returned field to derive another range and stores a resulting base/limit pair in the software descriptor array.
- The helper is directly called at `0x480060f4` from dispatcher `0x480060a8`; that dispatcher is called at `0x48006924` and `0x48006990` from parser/event-processing callback `0x480065d4`. The callback is present at `0x4801a280` in the callback table rooted at `0x4801a258`. The table is registered by `0x4800461c`, which stores its address at global `0x4803cbf8`.
- The registration path is reached from the BL31 SMC dispatcher at `0x480035d0`: both SMC function-ID encodings `0x80000095` (SMC32 fast call) and `0xC0000095` (SMC64 fast call) route to `0x48003c54`, which calls `0x480024e0`; that function registers the callback table and then returns an error status. This maps the code into a **runtime SMC service/parser subsystem**, not the primary cold-boot security-setup routine. The client invocation and subsequent parser event execution on the target remain unobserved.
- A direct downstream consumer is visible at `0x480063dc`: it forms a candidate interval from a parsed base/size pair (`0x40000000 + base`, inclusive end), then scans 15 `(base,size)` entries beginning at `0x4803cc38` (`size` qwords start at `0x4803cc40`, end before `0x4803cd30`) and tests interval overlap. On the overlap branch (`0x48006434`), it zero-fills the per-record buffer using helper `0x4800aa30` with the parsed size; the exact higher-level policy represented by that buffer is not assigned here.
- Thus the +0xa8 path is no longer semantically unclassified: it participates in secure-memory descriptor enumeration within a runtime SMC service/parser path, and the resulting table feeds a later interval-overlap check. It is **not** evidence that this code writes SMC DRAM/master attribution policy; the observed +0xa0 write is an indexed-query selector operation, and the derived intervals are recorded in BL31 software state. It still does not prove the descriptors were selected/applied on the target or that a specific DRAM owner/master policy is active.

## 5. P1 impact and next host-only work

- The deployed stock SPL2 has a statically visible set/way clean+invalidate (to the next cache level, PoC not proven) → disable M/C/I → RMR sequence before vendor BL31 handoff.
- The separate Linkslot direct-SPL candidate still lacks an equivalent verified cache-clean/ownership contract. Candidate PoC/dirty-line visibility remains BLOCKED.
- The matched BL31 +0xa8 code is a secure-memory range discovery path, not a proven cold-boot SMC attribution write. Actual client invocation, secure-memory descriptor values and the higher-level meaning of the overlap buffer remain unknown.
- UART0 SPC decode-port mapping, SPC fuse erratum applicability, DRAM/master attribution, secondary-core hold-off and IOMMU/DMA gates remain BLOCKED.
- Continue with host-only xref/consumer tracing of the descriptor array at `0x4803cc38` and the parser callback dispatch. Do not request another device test for these static questions; do not add firmware/security-register writes, allocator, DMA, or payload execution.

