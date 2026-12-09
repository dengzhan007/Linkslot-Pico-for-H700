# H700 P1: EL3 → Non-secure AArch32 cache/MMU contract audit (2026-12-08)

## Scope

Host-only source review of the current direct-SPL handoff stub and P4 shim, cross-checked against the v2 snapshot-halt observation. No device access, card write, MMIO, payload execution, or firmware operation was performed.

## Exact current direct-SPL handoff

Files:
- `platform/h700/boot/shim/h700_a32_entry.S`
- `platform/h700/boot/shim/h700_spl_direct_handoff.c`
- `platform/h700/boot/shim/h700_shim_start.S`

The current EL3 stub performs only:
1. `VBAR_EL1 = x1`
2. `SCR_EL3 = 0x31` (Non-secure, AArch32 lower EL)
3. `SPSR_EL3 = 0x1d3` (AArch32 SVC, A/I/F masked)
4. `ELR_EL3 = x0`
5. `DSB SY; ISB; ERET`

It does **not** program `SCTLR_EL1`, `TTBR0_EL1`, `TTBR1_EL1`, `TCR_EL1`, or `MAIR_EL1`; does not install translation tables; and does not clean/invalidate data or instruction caches. Consequently the direct payload inherits the lower-EL control/translation/cache state established by earlier firmware. The stub's `DSB/ISB` orders the handoff but is not a cache clean/invalidate sequence and does not establish memory ownership or permissions.

## P4 first-instruction ordering

The P4 shim at `platform/h700/boot/shim/h700_shim_start.S`:
- Reads UART0 status at physical-looking address `0x0500007c` and writes the early `E` marker at `0x05000000) **before** reading SCTLR and clearing `M|C`.
- Installs SP only after the first UART access.
- Then clears `SCTLR.M` and `SCTLR.C`, executes ISB, prints `M`, installs its own VBAR, clears BSS, and enters C.
- Does not explicitly clear `SCTLR.I`, invalidate I-cache, clean/invalidate D-cache, configure TTBCR/TTBR/TCR/MAIR, or establish an MPU/MMU mapping policy.

This ordering places the first UART access before the shim installs its own stack or normalises SCTLR. The paired-artifact follow-up below now provides high-confidence evidence that EL1 M/C/I are already clear at this point; the first access is therefore not presently blocked on an unknown EL1 translation/cache-enable bit. Clearing M/C remains defensive normalisation, not a substitute for cache-maintenance, PoC visibility, ownership, or security-permission guarantees.

## Correct interpretation of the v2 snapshot result

The v2 snapshot helper `platform/h700/boot/diag/h700_spl_entry_snapshot_printf.c` executes five AArch64 `MRS` instructions at the diagnostic SPL's EL3-side snapshot point. The observed values were:
- `SCTLR_EL1 = 0x00c50838`: M=0, C=0, I=0.
- `TCR_EL1 = 0`.
- TTBR0/TTBR1 and MAIR were printed but do not prove an active translation regime.

This is a direct observation of the **v2 diagnostic SPL's checkpoint31 point after DRAM initialisation**, not a direct sample at the later ERET or first P4 UART instruction. The diagnostic-only variant halts at checkpoint31, while the production candidate continues through TOC read/copy and direct handoff. The two builds are not identical full runtime paths; whether the checkpoint sample can be carried forward must be established by paired build-input and no-write analysis, as done in the 2026-12-09 follow-up below.

Also, the file `platform/h700/boot/diag/h700_el3_entry_snapshot.S` is explicitly a host-only ABI specimen and is not linked into production SPL/P4. It must not be cited as evidence that the deployed direct-SPL path captures or changes these registers.

## Required evidence before relaxing this gate

1. Identify the exact Boot0 → SPL2 → direct-SPL state handoff for the selected RG34XX image and enumerate all writes to SCTLR_EL1, translation controls, cache maintenance, SCR_EL3 and security-controller registers before the candidate ERET.
2. Bind any state snapshot to the exact direct-SPL ELF and exact instruction boundary: immediately before ERET, at the first AArch32 instruction, and after the shim's SCTLR normalisation. Do not infer one boundary from another.
3. Define a conservative, architecture-correct transition contract for the payload: cache clean/invalidate scope, barriers, MMU-off/on policy, I-cache handling, alignment, and the physical-memory ownership required for each accessed range.
4. Prove UART0 and SD/MMC access are permitted to Non-secure EL1 independently of the `SUNXI_SECURE_ATTR=0` Secure-Boot status result. That status does not expose SPC decode-port, CCU/R_PRCM, DMA, or DRAM attribution.
5. Keep CPU1–CPU3, other bus masters, DRAM ownership, and DMA/IOMMU as independent gates.

## Current verdict

`EL3_A32_CACHE_MMU_CONTRACT=INCOMPLETE`

- Known: the direct handoff stub does not configure lower-EL SCTLR/translation/cache state.
- Known: the P4 shim's first UART MMIO occurs before it clears M/C.
- Observed on a different diagnostic path: at its post-DRAM snapshot point, M/C/I were clear and TCR was zero.
- Not directly sampled: exact register values at the ERET boundary and first A32 instruction. The paired-artifact follow-up below upgrades EL1 M/C/I and TCR to high-confidence inferred values at those points; full EL3 cache state, PoC/dirty-line visibility, ownership, and Non-secure UART permission remain unresolved.
- No payload, allocator, BL33, DMA, or 4 MiB expansion gate is approved.

## Next host-only task

Continue from the paired-artifact state table: trace Boot0/SPL2's EL3 cache state and dirty-line/PoC visibility into the direct-SPL handoff, and correlate it with the P4 shim's memory accesses. Keep EL1 M/C/I/TCR at the high-confidence inferred status recorded below; do not repeat the checkpoint31 comparison or request another device sample. Stop at unsupported transitions; do not propose speculative MMIO/security writes.


## Follow-up 2026-12-09: checkpoint31 snapshot correlated to direct-SPL first EL1 access

The earlier wording above was deliberately conservative but omitted an important build-identity/control-flow comparison. Re-inspection of the exact production and diagnostic artifacts refines the conclusion:

- Direct production artifact from H700 direct SPL build audit #167 / run `48177444100`: SPL ELF SHA-256 `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`, raw SPL SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`.
- Paired snapshot diagnostic artifact from the same workflow: ELF SHA-256 `d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326`, raw SPL SHA-256 `3441213f60ea920cb6d3897ade78bbd00bcc4cbfbfde97a8f06f66ec1d2d73e7`.
- The workflow pins the same BaseOS commit `cbe253a43f46cf551cc9a6c79a84015bde3686cf`, U-Boot v2026.10 archive SHA-256 `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`, Boot0 SHA-256 `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b`, and TOC package SHA-256 `d1f720cff681f584a93f250e375089e64e98fbf43956af07aa87b861b5286e0f`.
- In the diagnostic ELF, the snapshot call is immediately after `baseos_checkpoint(card, 31)` and before the TOC package read. The production ELF has the same `baseos_vendor_handoff()` path through checkpoint31; it then performs TOC read/FNV/item selection/copy and checkpoint34 before calling the direct-handoff stub.
- Full production SPL disassembly contains no `MSR SCTLR_EL1`, `TCR_EL1`, `TTBR0_EL1`, `TTBR1_EL1`, or `MAIR_EL1` writes. The handoff stub writes only `VBAR_EL1`, `SCR_EL3`, `SPSR_EL3`, and `ELR_EL3`, then barriers and ERET. The first P4 AArch32 UART status/data accesses occur before the shim clears SCTLR.M/C.
- Therefore the observed checkpoint31 values `SCTLR_EL1=0x00c50838` (M/C/I=0) and `TCR_EL1=0` are a **high-confidence inferred inherited state** at the direct-SPL ERET and first P4 UART access, subject to the stated exact-build/path correlation. This is not a direct sample at those later instruction boundaries. TTBR/MAIR remain inactive/uninterpretable as live translation roots while M=0.

This refines (does not erase) the earlier distinction: the v2 logger is a diagnostic-only build and its UART output is Secure EL3, not a Non-secure EL1 UART test; however, its checkpoint31 EL1-register sample is now correlated to the production direct-SPL path by shared pinned inputs and the audited no-write interval.

### Updated gate interpretation

- EL1 stage-1 translation, EL1 D-cache enable, and EL1 I-cache enable are no longer wholly unknown at the first P4 UART access: they are **high-confidence inferred disabled** from the checkpoint31 observation plus the production ELF/stub audit.
- This does **not** prove SCTLR_EL3 cache state, PoC visibility/dirty-line ownership, memory ownership, or cache maintenance correctness. It also does not prove Non-secure access to UART0/SPC/CCU. Those gates remain blocked.
- No new hardware operation is needed for this refinement. No register was read or written on-device during this follow-up.
