# H700 direct-SPL state-transfer timeline: outer capsule to first BL33 access (2026-12-09)

## Scope and evidence identity

Host-only reconciliation of the exact direct-SPL build path, the v2 post-DRAM EL1 snapshot, and the bound P4 shim. No device access, card write, MMIO, firmware operation, or payload execution occurred in this review.

Primary evidence:
- Direct SPL build audit #125 / run `47990149265` @ `65252e93563577a2706b84fb4a2cba3386191d59`; final SPL ELF SHA-256 `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`.
- P4 shim ELF SHA-256 `9f14b38642637cd05e3076fd0279c63f37ae7be6a4fbfb56026a84ea130b1b97`; raw shim SHA-256 `09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1`. The #125 binding manifest binds this shim to the SPL build.
- v2 snapshot UART report: [reports/h700-v2-first-boot-uart-20261208-230108.md](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-v2-first-boot-uart-20261208-230108.md). Snapshot diagnostic ELF SHA-256 `d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326`; raw SPL SHA-256 `3441213f60ea920cb6d3897ade78bbd00bcc4cbfbfde97a8f06f66ec1d2d73e7`.
- Build definition: [h700-spl-direct-build.yml](../.github/workflows/h700-spl-direct-build.yml), [build-h700-spl-direct.py](../scripts/build-h700-spl-direct.py), [patch-h700-spl-direct.py](../scripts/patch-h700-spl-direct.py), and [direct entry audit](h700-direct-spl-entry-cache-state-audit-20261208.md).

## Route identity: deployed native-boot chain vs Linkslot direct-SPL candidate

On normal cold boot, the 128 KiB BaseOS outer capsule's A32 selector chooses the SPL2/native-SPL component at VMA `0x20000`; the 64 KiB inner stock eGON Boot0 is the resume/recovery fallback. The exact BROM lookup LBA is not established. The deployed BaseOS active chain uses `native-boot.c` and proceeds through vendor BL31 to its AArch32 loader. The Linkslot direct-SPL candidate audited below is a separate replacement path based on `vendor-handoff.c`; it is not the currently deployed native-boot chain. The v2 diagnostic image places a standalone diagnostic eGON at LBA16 and is loaded directly by Boot ROM; it bypasses the deployed 128 KiB outer capsule/selector. The candidate restores the stock Boot0 source to LBA16 before parking, so the later watchdog recovery starts a separate stock boot.

**Deployed device chain:** Boot ROM → 128 KiB BaseOS outer capsule → normal-cold selected SPL2/native SPL (`native-boot.c`) → vendor BL31 → AArch32 loader → BOL4/Linux kernel. The 64 KiB inner stock eGON Boot0 is the resume/recovery fallback. See the [active-loader provenance report](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-active-loader-provenance.md). This deployed chain is not the candidate path whose EL3→AArch32 contract is audited below.

The candidate direct-SPL build workflow (host-only; not the deployed native-boot path):
1. Checks out BaseOS-MultiFrontend commit `cbe253a43f46cf551cc9a6c79a84015bde3686cf`.
2. Extracts the Boot0-primary capture from the reports branch and derives the 64 KiB post-header Boot0 parameter block.
3. Replaces the TOC1 `u-boot` item with the project P4 shim.
4. Patches BaseOS `experiments/h700-boot-speed/spl/vendor-handoff.c`; it does not build the deployed `native-boot.c` → vendor-BL31 → A32-loader path.
5. Builds and audits a candidate SPL that hands directly to the project P4 shim.

The SPL2 VMA correction applies to the outer selector's normal-cold-boot SPL2 component at VMA `0x20000`; it is not a fallback correction. It fixes that component's host audit address but does not establish the candidate direct-SPL handoff state or the deployed `native-boot.c` register state.

## Instruction-ordered state table — candidate direct-SPL path

The following rows describe the v2 diagnostic candidate up to checkpoint31 and the host-built production candidate from checkpoint31 through direct ERET. They do not describe the deployed `native-boot.c` chain.

| Phase | Operation / state writer | Evidence and value | Confidence / limit |
|---|---|---|---|
| v2 diagnostic image entry | Dedicated test image places diagnostic eGON at LBA16, BOSP at LBA `0x56000`, and stock Boot0 restore source at LBA `0x56001` | v2 test-image report and packager manifest | This is a one-off candidate diagnostic image on a separate test TF, not the deployed 128 KiB BaseOS outer-capsule path. |
| Candidate SPL entry | Candidate SPL checks `CurrentEL == EL3` and the expected handoff record selector | Pinned BaseOS `vendor-handoff.c`; exact source path is captured by the direct-SPL workflow | Candidate EL3 execution is source-checked; inherited EL3/EL1 state at entry is not fully recorded. |
| SPL early setup / DRAM | Board init, DRAM training, MMC and TOC work | v2 snapshot was inserted immediately after `baseos_checkpoint(card, 31)`, after `sunxi_board_init()` | Actual DRAM training success is independently observed on RG34XX. This is not a memory-owner or cache-coherency proof. |
| Checkpoint 31 snapshot | Diagnostic variant reads `SCTLR_EL1`, `TTBR0_EL1`, `TTBR1_EL1`, `TCR_EL1`, `MAIR_EL1` | `SCTLR_EL1=0x00c50838`, `TCR_EL1=0`; M/C/I bits are all clear | Directly observed at this diagnostic checkpoint. TTBR values are not active translation roots while SCTLR.M=0; MAIR alone proves no mapping. |
| TOC package / shim staging | Direct branch reads the package and copies only the `u-boot` item to `0x4a000000`; non-`u-boot` items are skipped before memcpy | `patch-h700-spl-direct.py`; final SPL audit and binding manifest | Exact direct branch is host-audited. The vendor monitor copy and vendor monitor handoff are bypassed. |
| Direct handoff preparation | Writes watchdog strobe `0x14af` to `0x030090b0`, then calls `baseos_direct_handoff(0x4a000000, 0x4a001000)` | Direct patcher insertion in the `found & 1` success branch | Watchdog operation is independent of cache/MMU state; it does not establish reset cause or memory ownership. |
| EL3 → AArch32 ERET | `VBAR_EL1=x1`; `SCR_EL3=0x31`; `SPSR_EL3=0x1d3`; `ELR_EL3=x0`; `DSB SY; ISB; ERET` | Exact `h700_a32_entry.S` and final SPL ELF | Explicitly sets vector base, Non-secure AArch32 return state and entry. Does not program `SCTLR_EL1`, TTBR, TCR, MAIR, or perform cache/TLB maintenance. |
| First P4 instruction / UART | At `0x4a001024`, reads UART0 status `0x0500007c`; at `0x4a001034`, writes marker `E` | Bound P4 shim ELF | These MMIO operations precede the shim's SCTLR read/normalisation. UART access therefore still depends on inherited state and Non-secure peripheral permission. |
| P4 SCTLR normalisation | Reads SCTLR, clears M/C with mask `#5`, writes it back, executes ISB | Bound P4 shim ELF, PCs `0x4a00103c–0x4a001048` | Happens after first UART access. Does not clean/invalidate caches, clear I, install mappings, or establish memory ownership. |

## Important refinement from the v2 snapshot

The previous cache/MMU audit correctly stated that the v2 snapshot was not sampled at the ERET instruction itself. This review adds a narrower, useful correlation:

- The v2 snapshot-halt image was built from the candidate `vendor-handoff.c` direct-SPL path, not the deployed `native-boot.c` path. Its logger is placed immediately after checkpoint 31, after DRAM initialisation and before the TOC package read. After the logger, the diagnostic variant parks in an EL3 NOP loop; the later stock BOOT0 output is consistent with watchdog reset into the recovery chain, not continued execution of the candidate image. The reset-cause register was not sampled, so watchdog causation remains a strong correlation rather than a directly read reset reason.
- The candidate direct-SPL production build uses the same BaseOS `vendor-handoff.c` source path and same pre-checkpoint-31 setup as the v2 diagnostic build.
- The exact direct-SPL final ELF audit reports no reads or writes of `SCTLR`, `TTBR0/1`, `TCR`, or `MAIR`, and no `DC`, `IC`, `TLBI`, or CP15 c7 cache-maintenance instructions anywhere in that ELF.
- The EL3→AArch32 stub itself only writes `VBAR_EL1`, `SCR_EL3`, `SPSR_EL3`, and `ELR_EL3`.

Therefore, **there is no statically identified candidate direct-SPL instruction between checkpoint 31 and ERET that changes the sampled EL1 translation/cache control registers or performs cache maintenance**. The v2 values are consequently a high-confidence same-path baseline for the direct-SPL candidate, conditional on the two builds sharing the audited source/configuration and no asynchronous exception/firmware actor changing the state. This is stronger than treating the snapshot as unrelated, but it is still not an instruction-boundary silicon measurement immediately before ERET or at the first AArch32 instruction.

This refinement applies only to the candidate direct-SPL path. It does not describe the deployed `native-boot.c` path, and does not prove that the candidate's first UART transaction is permitted, that cache contents are coherent, or that DRAM has an exclusive owner. The snapshot reads EL1 registers while SPL executes at EL3; it does not read `SCTLR_EL3`.

## Candidate BootROM/eGON entry and mixed-mode boot0 hook

The latest direct-SPL audit artifact #167 / run `48177444100` @ `48d45789eb1b11812455deccda2e96138d19d6eb` contains the exact candidate ELF and raw SPL:
- Final SPL ELF SHA-256: `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`.
- Raw SPL SHA-256: `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`.
- ELF entry: `0x20060`, AArch64. The first A64 instructions are `tst x0,x0` then branch to `reset` at `0x20188`; `reset` reads `CurrentEL` at `0x2018c`. Its EL3 branch reads/updates `SCR_EL3` (OR `0xf`) and clears `CPTR_EL3`; it does not read or write `SCTLR_EL3`.
- Build config has `CONFIG_ENABLE_ARM_SOC_BOOT0_HOOK=y`. Upstream U-Boot [`arch/arm/cpu/armv8/start.S`](https://github.com/u-boot/u-boot/blob/v2026.10/arch/arm/cpu/armv8/start.S) documents its entry assumption as little-endian with MMU and I/D caches disabled, and includes the SoC-specific `asm/arch/boot0.h` hook. The [sunxi Kconfig RVBAR description](https://github.com/u-boot/u-boot/blob/v2026.10/arch/arm/mach-sunxi/Kconfig) documents the same H6/H616 RVBAR MMIO variants. These are expected source contracts, not runtime measurements.
- ELF mapping symbols mark `0x20060` as A64 code, `0x20068–0x20164` as data, and A64 code resumes at `0x20164`. Inside that data region, the image contains a 32-bit A32 boot0 hook at `0x200e4`. It saves the A32 Boot0/FEL context (including CP15 SCTLR and VBAR reads) into the 32-byte `fel_stash` object at `.data` VMA `0x2b110`, reads the SoC variant register at `0x03000024`, selects the Allwinner RVBAR MMIO backing address `0x08100040` or `0x09010040`, writes the A64 entry address `0x20060`, and parks in WFI. The two RVBAR addresses and their variant selection match the U-Boot sunxi Kconfig description for the H616/H6 variants. The `return_to_fel` function later consumes `fel_stash`, writes `RMR_EL3=2`, and uses the embedded A32 `back_in_32` stub to restore the saved A32 context. This confirms the blob's role as Boot0/FEL context preservation plus A64 RVBAR setup, not a secondary-core startup stub.
- This A32 blob is not on the primary A64 `_start → reset → _main` control-flow path. Its CP15 SCTLR read belongs to the A32 Boot0/FEL context; it is **not** a measurement of the A64 core's `SCTLR_EL3`. The exact hardware reset/release timing of the A64 core is still not directly observed.

**Refined conclusion:** the candidate image's A64 entry is arranged through a SoC boot0/RVBAR hook, and upstream U-Boot expects MMU/I/D cache disabled at that reset entry. This makes `SCTLR_EL3.M/C/I=0` the expected initial state if the target core is freshly reset as intended, but the candidate A64 path does not verify or explicitly program it. The v2 snapshot still did not read `SCTLR_EL3`. The A32 hook's saved SCTLR value cannot close that gap.

**Audit limitation:** previous “no SCTLR access in the final SPL ELF” wording was too broad. It is true for the primary A64 CPU0 reachable path; the ELF also embeds the separate A32 boot0 hook containing a CP15 SCTLR read. CPU1–CPU3/reset-vector ownership and the A32 hook's exact runtime context remain open.

## Deployed native-boot cache lifecycle vs candidate direct-SPL

The deployed path and the Linkslot direct-SPL candidate have materially different cache contracts. These source files are from the pinned BaseOS-MultiFrontend revision `cbe253a43f46cf551cc9a6c79a84015bde3686cf`, which is the repository HEAD used by the active-loader provenance report.

### Deployed path: `native-boot.c` → vendor BL31 → A32 loader

- After `sunxi_board_init()`, DRAM training, and checkpoint31, `native-boot.c` calls `baseos_native_cache_on()`.
- `native-cache.c` first reads `SCTLR_EL3` and refuses if M or C is already set. It builds EL3 translation tables at `0x4a400000`–`0x4a403000`: the low 1 GiB window is Device-nGnRnE/XN except the first 2 MiB SRAM block; the DRAM table maps only `[0x40000000,0x50000000)` (first 256 MiB) as Normal WBWA and leaves the remainder invalid. It invalidates D-cache, writes `MAIR_EL3=0xff00`, `TCR_EL3=0x80803519`, `TTBR0_EL3=0x4a400000`, performs TLBI/IC IALLU, then sets `SCTLR_EL3.M/C/I` via `control | 0x1005`.
- After loading the firmware/image and publishing records, `native-boot.c` calls `baseos_native_cache_off()` immediately before programming RVBAR and issuing `RMR_EL3` to reset into vendor BL31.
- `native-cache-off.S` calls the pinned U-Boot `__asm_flush_dcache_all` routine (source comment: clean every data/unified level to PoC), clears `SCTLR_EL3.M/C/I`, executes DSB/ISB, `TLBI ALLE3`, `IC IALLU`, then DSB/ISB before returning.
- The deployed A32 loader has its own explicit transitions: `native_enable_mmu` installs TTBR0/DACR and enables SCTLR M/C/I; `native_kernel_enter` cleans D-cache by set/way, disables M/C/I, invalidates TLB/I-cache, and then issues the vendor Linux-start SMC. Vendor BL31 is between native SPL and this loader; its exact entry/exit register state is not directly sampled by the current report.

This is an explicit cache/MMU lifecycle for the deployed Linux boot chain. It is not a generic bare-metal jump ABI and does not transfer automatically to the Linkslot candidate.

### Candidate path: `vendor-handoff.c` → direct EL3→AArch32 ERET

- The candidate build patches `vendor-handoff.c`; it does not link or call `baseos_native_cache_on()` / `baseos_native_cache_off()` from the separate deployed `native-boot.c` path.
- The candidate production ELF's primary A64 CPU0 path finds no SCTLR_EL3/TTBR/TCR/MAIR writes and no DC/IC/TLBI/cache-maintenance instructions; the separate embedded A32 boot0 hook is described above and must not be treated as part of the A64 CPU0 path.
- The v2 candidate diagnostic snapshot reads `SCTLR_EL1`, `TTBR0/1_EL1`, `TCR_EL1`, and `MAIR_EL1`, but **does not read `SCTLR_EL3`**. Its `SCTLR_EL1.M/C/I=0` sample therefore does not establish the EL3 cache/MMU state while the candidate SPL is executing at EL3.

**P1 status:** candidate direct-SPL EL3 cache/MMU state is expected to start with M/C/I disabled under the U-Boot reset-entry assumption, but this is not directly measured or verified by the candidate A64 code. The candidate has no explicit cache clean/disable sequence, so the dirty-line/PoC and DRAM ownership contract remains open. The deployed path's cache-off sequence before RMR is evidence about the deployed path only. No new device observation is requested yet: first resolve the boot0/RVBAR hook and reset semantics from source/TRM evidence. Any later EL3 snapshot would require a separately reviewed diagnostic change and authorization.

## Security and permission boundary

The candidate direct-SPL handoff sets `SCR_EL3.NS=1` and returns to Non-secure AArch32 EL1, but bypasses the vendor monitor's SPC/CCU/R_PRCM/DMA security setup. Do not transfer this candidate-path finding to the deployed native-boot chain, which does execute vendor BL31. The observed `SUNXI_SECURE_ATTR=0` ioctl result means the driver reports Secure Boot is not enabled; it does not prove UART0/SDMMC decode-port attribution or DRAM security permissions. No vendor security-register writes are approved.

## Updated assessment

- **Candidate direct-SPL EL1 control baseline:** observed at post-DRAM checkpoint 31; statically no later EL1 control-register writes found through the candidate handoff. Confidence: high for this candidate path, not an exact ERET-boundary sample.
- **First UART safety:** still unknown because the first MMIO occurs before P4 normalisation and Non-secure peripheral permission is not proven.
- **Cache coherence / dirty lines / memory attributes:** still incomplete; no cache maintenance is present in the direct-SPL path, and no physical DRAM owner contract follows from the register snapshot.
- **CPU1–CPU3, secure attribution, IOMMU/DMA and other bus masters:** independent unknowns; unchanged.
- **P1 / memory approval:** remains blocked. No payload, allocator, 4 MiB expansion, DMA, firmware write, or additional hardware test is approved by this analysis.

No new hardware observation is required for this source/ELF correlation. A future exact ERET-boundary snapshot would only be justified if it resolves a specific remaining question that cannot be established statically, and would require a separate diagnostic-image review and authorization.
