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

BaseOS `verify-monitor.py` executes the matched monitor in Unicorn and asserts the final ERET entry and SPSR. Its ERET record contains entry, SPSR, and x0..x3. The verifier does **not** assert or publish the BL33 AArch32 values of SCTLR, TTBR0, TTBCR, DACR, VBAR, ACTLR, CPSR security state, or cache-maintenance state. The emulator's modeled EL3 register accesses and its later AArch64 Linux-entry proof are not an AArch32 BL33 CP15-state proof. The companion `arm64-system.py::SystemRegisters` model seeds `SCTLR_EL3`, `CLIDR_EL1`, `CCSIDR_EL1`, and `ID_AA64MMFR2_EL1`; other EL1 system-register reads default to zero unless the emulated monitor has explicitly written them. Those defaults are emulator inputs, not measured silicon reset values. The current verifier neither snapshots the model's EL1 register dictionary at the BL33 ERET nor asserts that its values match the physical handoff.

## 3. Cache/MMU handoff: what the SPL source actually proves

At the SPL-to-monitor transition, `native-cache-off.S::baseos_native_cache_off()`:
1. reads `SCTLR_EL3`;
2. flushes all data/unified cache levels to PoC;
3. clears SCTLR_EL3.M, C and I;
4. executes DSB/ISB, TLBI ALLE3, IC IALLU, DSB/ISB;
5. returns to the native SPL, which programs the monitor RVBAR and requests EL3 reset.

This proves the native SPL's EL3 cache/MMU shutdown sequence before the monitor reset. It does **not** prove the later BL31 ERET-to-BL33 state: BL31 runs after that point and owns the exception return. In particular, do not infer that EL1 SCTLR.M/C/I are all clear when LK starts.

The active A32 Linux loader later performs its own CP15 setup and its final Linux SMC path explicitly cleans data cache, disables SCTLR.M/C/I, invalidates TLB/I-cache and masks interrupts. Those operations happen in the loader's Linux handoff, not at its initial BL33 entry; they are not evidence of the state delivered to a replacement LK.

## 4. Consequences for the current LK entry wrapper

- The +0 branch and +0x1000 vector layout are internally consistent with the audited 32 KiB file format.
- The current entry wrapper executes a VBAR CP15 write immediately after entry. Its correctness still depends on the actual BL31-delivered AArch32 privilege/security and CP15 access state.
- If the MMU is enabled at BL33 entry, the candidate must not assume that physical address = virtual address or that its code/data/stack translations and attributes are already suitable. If caches are enabled, the candidate must establish the required coherency and instruction/data visibility before modifying executable code or tables.
- The wrapper does not currently capture the full entry CP15/cache/MMU state. The existing SP/LR/R4/CPSR snapshot cannot reconstruct it later.

**Bounded conclusion:** package/header/branch/vector geometry is source-consistent; BL31 entry PC and SPSR are established; the actual AArch32 BL33 MMU/cache/CP15 handoff contract remains unproven. This is a real Milestone A entry-environment blocker, not a reason to expand into GIC, RTC, storage, display or Linkslot features.

## 5. Exact evidence needed to close this gate

One of the following is required before claiming the entry contract is closed:

1. A source/binary-backed proof of the exact matched BL31 ERET path that establishes the AArch32 banked system-register state delivered to BL33, with register semantics and all relevant branches accounted for; or
2. A separately approved, fault-contained read-only capture at the actual BL33 entry that records the required CP15 state before the LK wrapper changes it.

A Linux-side post-boot read is not a substitute. Do not add speculative CP15 reads to the entry wrapper: an inaccessible/trapped read can fault before a safe diagnostic handler is active. Do not add MMIO/SMC/PSCI probes or infer a memory layout from this audit.

## Safety state

`H700_MEMORY_LAYOUT_APPROVED=false`, `candidate_eligible=false`, `hardware_qualified=false`, `hardware_applied=0`. No target image/payload is authorized, and no firmware/media write or hardware application is authorized by this report.
