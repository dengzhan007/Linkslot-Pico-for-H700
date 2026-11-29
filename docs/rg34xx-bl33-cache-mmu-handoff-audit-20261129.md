# RG34XX BL33 package / entry / cache-MMU contract audit — 2026-11-29

## Scope

Bounded source and emulator-harness audit of the active RG34XX non-SP A32 BL33 path. Inputs:

- BaseOS-MultiFrontend source pin: `cbe253a43f46cf551cc9a6c79a84015bde3686cf`
  - `experiments/h700-boot-speed/spl/native-boot.c`
  - `experiments/h700-boot-speed/spl/native-cache-off.S`
  - `experiments/h700-boot-speed/native/entry32.S`
  - `experiments/h700-boot-speed/spl/verify-monitor.py`
- Linkslot H700 wrapper:
  - `scripts/package-h700-bl33.py`
  - `scripts/audit-lk-bl33-layout.py`
  - `docs/h700-bl33-image-format.md`
  - `docs/rg34xx-bl33-entry-register-contract-audit-20261129.md`
- Reports-branch active loader provenance and firmware manifest.

No hardware state was read in this audit. No firmware/media write, payload execution, MMIO/SMC/PSCI experiment, or device action was performed.

**Evidence update:** Sections 2–5 below preserve the initial audit state. Section 6 supersedes their open question about the matched BL31 ERET-delivered EL1 MMU/cache state; the exact matched binary path is now asserted by CI. Other safety and memory-placement gates remain open.

## 1. Package geometry: supported by source and byte-level evidence

The deployed active firmware manifest identifies the current A32 loader extent as 32,768 bytes at destination `0x4a000000`; the active loader SHA-256 is pinned as `48b2a837ac5d8daad8f524c976f2b3911d26a838f8b68fa695e3283412dd8590`. Its first A32 instruction is `0xea0003fe`, which branches to `0x4a001000`; bytes +4..+8 contain `uboot`.

The Linkslot packager:
- requires exactly that 32 KiB reference loader and, in release mode, its pinned SHA-256;
- copies only reference bytes `[+4,+0x640)`;
- preserves the candidate's first branch, vector table at +0x1000, and remaining code;
- validates eight A32 non-link vector branches, 512-byte output alignment, and the 32 KiB active file extent;
- refuses a nonzero raw reserved-header window or any raw image over 32 KiB.

The native SPL source at the matched BaseOS pin copies trained DRAM parameters into loader offsets `+0x30..+0xaf`, and patches `+0xe4`, `+0x4e8..+0x4ea`, `+0x4f4..+0x4f7`, and `+0x4f8..+0x4fb`. All these runtime patch locations are inside the preserved `[+4,+0x640)` vendor header window. This is consistent with preserving the opaque header bytes and allowing the known SPL writes. Header-field semantics beyond the source-proven patch values remain opaque; do not reinterpret them.

**Result:** the current wrapper's byte geometry is consistent with the active loader extent and native SPL patch locations. This does not prove that a candidate payload is executable or that the monitor will accept it in all runtime states.

## 2. BL31 → BL33 facts and limits

The matched active-chain evidence establishes:
- BL33 entry PC: `0x4a000000`;
- SPSR: `0x1d3`, decoding to AArch32 SVC, ARM state, A/I/F masked;
- current loader first branch reaches `0x4a001000`;
- the wrapper relocates the exception vector table to +0x1000 and writes VBAR before continuing into the pinned LK reset path.

BaseOS `verify-monitor.py` executes the matched monitor in Unicorn and asserts the final ERET entry and SPSR. Its ERET record contains entry, SPSR, and x0..x3. The verifier's original ERET record contains entry, SPSR and x0..x3; it also emits a `system_register_accesses` trace. The new Linkslot-side `tools/audit-monitor-entry-state.py` parses that trace and asserts the explicit EL1 writes before ERET (Section 6). The companion `arm64-system.py::SystemRegisters` model seeds `SCTLR_EL3`, `CLIDR_EL1`, `CCSIDR_EL1`, and `ID_AA64MMFR2_EL1`; other EL1 system-register reads default to zero unless the emulated monitor explicitly writes them. Those defaults are emulator inputs, not measured silicon reset values. The Section 6 assertions intentionally require explicit writes for the MMU/cache and translation registers, rather than treating default-zero values as evidence.

## 3. Cache/MMU handoff: what the SPL source actually proves

At the SPL-to-monitor transition, `native-cache-off.S::baseos_native_cache_off()`:
1. reads `SCTLR_EL3`;
2. flushes all data/unified cache levels to PoC;
3. clears SCTLR_EL3.M, C and I;
4. executes DSB/ISB, TLBI ALLE3, IC IALLU, DSB/ISB;
5. returns to the native SPL, which programs the monitor RVBAR and requests EL3 reset.

This proves the native SPL's EL3 cache/MMU shutdown sequence before the monitor reset. By itself it does not prove the later BL31 ERET-to-BL33 state, because BL31 runs after that point and owns the exception return. The matched BL31 binary execution in Section 6 now separately establishes the ERET-delivered `SCTLR_EL1` value for this exact firmware path.

The active A32 Linux loader later performs its own CP15 setup and its final Linux SMC path explicitly cleans data cache, disables SCTLR.M/C/I, invalidates TLB/I-cache and masks interrupts. Those operations happen in the loader's Linux handoff, not at its initial BL33 entry; they are not evidence of the state delivered to a replacement LK.

## 4. Consequences for the current LK entry wrapper

- The +0 branch and +0x1000 vector layout are internally consistent with the audited 32 KiB file format.
- The current entry wrapper executes a VBAR CP15 write immediately after entry. Its correctness still depends on the actual BL31-delivered AArch32 privilege/security and CP15 access state.
- If the MMU is enabled at BL33 entry, the candidate must not assume that physical address = virtual address or that its code/data/stack translations and attributes are already suitable. If caches are enabled, the candidate must establish the required coherency and instruction/data visibility before modifying executable code or tables.
- The wrapper does not currently capture the full entry CP15/cache/MMU state. The existing SP/LR/R4/CPSR snapshot cannot reconstruct it later.

**Bounded conclusion:** package/header/branch/vector geometry is source-consistent; BL31 entry PC and SPSR are established; the actual AArch32 BL33 MMU/cache/CP15 handoff contract remains unproven. This is a real Milestone A entry-environment blocker, not a reason to expand into GIC, RTC, storage, display or Linkslot features.

## 5. Original exact evidence needed to close this gate

**Historical status:** option 1 below is now satisfied for the matched firmware path by the binary-backed Unicorn trace and machine-checked register writes in Section 6. The physical-capture alternative is not required to establish that emulator/source-backed result, but would be needed for direct silicon qualification.

One of the following is required before claiming the entry contract is closed:

1. A source/binary-backed proof of the exact matched BL31 ERET path that establishes the AArch32 banked system-register state delivered to BL33, with register semantics and all relevant branches accounted for; or
2. A separately approved, fault-contained read-only capture at the actual BL33 entry that records the required CP15 state before the LK wrapper changes it.

A Linux-side post-boot read is not a substitute. Do not add speculative CP15 reads to the entry wrapper: an inaccessible/trapped read can fault before a safe diagnostic handler is active. Do not add MMIO/SMC/PSCI probes or infer a memory layout from this audit.

## Safety state

`H700_MEMORY_LAYOUT_APPROVED=false`, `candidate_eligible=false`, `hardware_qualified=false`, `hardware_applied=0`. No target image/payload is authorized, and no firmware/media write or hardware application is authorized by this report.


## 6. Matched BL31 ERET register trace — 2026-11-29

The previous unknown was narrowed using the actual read-only RG34XX inventory from reports branch, directory `rg34xx-inventory-20261128-2356-bootfmt`:

- TOC1 package SHA-256: `e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604`
- Boot0 SHA-256: `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`
- matched BaseOS verifier/system-register model pin: `cbe253a43f46cf551cc9a6c79a84015bde3686cf`
- CI workflow: `.github/workflows/h700-monitor-entry-state.yml`
- CI run #7: [46235758510](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46235758510), completed/success, including the register assertion script.
- Earlier assertion attempts #3/#4 failed because the test expected `SCR_EL3=0x30`; the actual binary trace is `0x31`. The test expectation was corrected and #7 passed.
- Machine-checkable assertion: `tools/audit-monitor-entry-state.py`.

The verifier executed the matched monitor binary from the actual TOC1 package to its ERET. It reported no Unicorn execution errors and captured:

| Register / field | Explicit final write observed before ERET |
|---|---:|
| `SCR_EL3` | `0x31` (NS=1, RW=0: Non-secure AArch32 lower state) |
| `SPSR_EL3` | `0x1d3` (AArch32 SVC, ARM state, A/I/F masked) |
| `ELR_EL3` | `0x4a000000` |
| `SCTLR_EL1` | `0x30c00820` |
| `ACTLR_EL1` / `CPACR_EL1` | `0` / `0` |
| `TTBR0_EL1` / `TTBR1_EL1` | `0` / `0` |
| `TCR_EL1` / `MAIR_EL1` / `AMAIR_EL1` | `0` / `0` / `0` |
| `VBAR_EL1` | `0` |

For `SCTLR_EL1=0x30c00820`, bits M[0], C[2], and I[12] are all clear. Importantly, the trace shows an explicit BL31 `MSR SCTLR_EL1` write; this result does not depend on the emulator's default-zero seed for that register. The other listed lower-EL setup registers also have explicit writes in the executed trace.

**Bounded conclusion:** for this exact matched monitor + Boot0 + TOC1 path, the binary-backed Unicorn execution establishes that BL33 is entered in Non-secure AArch32 SVC with EL1 MMU, data cache, and instruction cache disabled. The previous claim that the BL33 EL1 SCTLR state was wholly unknown is superseded for this matched path. The wrapper can therefore reason from a flat, MMU-off initial address space, subject to the remaining memory-ownership and image-placement gates.

**Remaining limits:** this is execution of the actual binary in Unicorn, not a physical H700 register capture. The emulator's cache topology inputs (CLIDR/CCSIDR) and cache-maintenance effects remain modeled. `VBAR_EL1` is zero at ERET; the wrapper's early VBAR installation remains a critical first-instruction sequence, and no exception-safety claim is made before it completes. The monitor's console also reports its existing TSP fast-service initialization errors before it proceeds to ERET; the audit proves the observed handoff path, not successful TSP service initialization.

This closes only the BL31-to-BL33 EL1 MMU/cache-state uncertainty for the pinned matched path. It does not approve a memory layout, produce a candidate image, prove a diagnostic UART route, qualify hardware, or authorize device writes or payload execution. Safety flags remain unchanged.

## 7. Matched BL31 UART0 console path — 2026-11-29

The same pinned Boot0/TOC1/BL31 Unicorn execution now asserts the UART0 register writes and final monitor console markers. Linkslot H700 BL31-to-BL33 entry-state audit #16 (https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46238449114) completed successfully on branch HEAD 34acaa598ecec3bc5e5e27632f04295f7f528b15. The prior #15 failed only because a newline was missing in the new Python assertion script; #16 reran after the syntax fix and passed.

Observed before ERET in the matched monitor execution (387 ordered UART writes):
- UART0 MMIO base: 0x05000000.
- MCR (+0x10) = 0x3.
- LCR is set to 0x80 (DLAB=1), then DLH (+0x04) = 0x0 and DLL (+0x00) = 0x0d; divisor = 13.
- LCR is then set to 0x0 and 0x3; final 0x3 is 8 data bits, no parity, one stop bit (8N1).
- FCR (+0x08) = 0x7. **Corrected 2026-11-29: there is no IER write in this sequence.** The earlier "IER (+0x04) = 0x0" label was wrong — with DLAB=1 the offset +0x04 write at the top of this list is DLH.
- Captured monitor output includes Preparing for EL3 exit to normal world, Next image address = 0x4a000000, and Next image spsr = 0x1d3.

This proves the matched monitor's emulator-executed console path reaches UART0 and programs divisor 13. If the UART input clock is 24 MHz, this yields approximately 115384.6 baud. The trace does not establish the actual BL33-entry UART clock, physical APB clock, pinmux, pad route, or electrical signal. Linux's post-boot 24 MHz APB2 / ttyS0 115200 observation is supporting context only, not a BL33-entry guarantee. Keep the LK diagnostic provider disabled until the clock and physical route are separately qualified.

**Bounded status:** UART0 now has a proven emulator-side BL31 configuration path, including divisor programming, but its input clock and physical route remain unqualified. It remains an A-risk rather than an A-blocker for the no-output minimal proof-of-life. Keep the first proof-of-life independent of console output; qualify visible output only after all image and safety gates are met.

## 8. Ordered UART0 register trace clarification — 2026-11-29

The downloadable artifact from H700 BL31-to-BL33 audit #28 (run 46240058468, artifact rg34xx-bl31-eret-entry-state) contains the ordered MMIO write trace produced by the instrumented pinned monitor verifier. This allows register aliases at offsets 0x00 and 0x04 to be interpreted using the LCR.DLAB value at the time of each write.

Unseeded fallback path, as observed in the trace:
- MCR (+0x10) = 0x03.
- LCR (+0x0c) = 0x80, enabling DLAB.
- DLH (+0x04) = 0x00 and DLL (+0x00) = 0x0d.
- LCR returns through 0x00 to 0x03; FCR (+0x08) = 0x07.
- The monitor then performs 380 THR writes and emits the BL33 address/SPSR console markers.
- There is no IER write in this captured sequence. The earlier summary label IER=0 was incorrect: the offset +0x04 write is DLH because DLAB is set.

Synthetic SPL-inherited path, from the same artifact:
- Seeded model inputs: CCU UART gate/reset 0x00010001, DLL=13, DLH=0, LCR=0x03 and nominal 24 MHz input clock. These are synthetic source-derived inputs, not physical readbacks.
- The monitor performs 380 THR writes, emits the same final console markers, and does not write DLL/DLH, CCU gate/reset (0x0300190c), or APB2 clock (0x03001524).
- This verifies the monitor's reuse branch under the supplied model state. It does not establish that the exact live SPL instance or silicon state matches the seed.

The audit script now labels the offset +0x04 fallback write as DLH and explicitly reports whether an IER write was observed. No LK UART MMIO enablement follows from this result; the inherited-state writer remains opt-in and disabled pending physical access/pad qualification.
