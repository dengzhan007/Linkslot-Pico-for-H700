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
| First P4 instruction / UART | At `0x4a001024`, reads UART0 status `0x0500007c`; at `0x4a001034`, writes marker `E` | Bound P4 shim ELF plus checkpoint31 snapshot | Checkpoint31 measured `SCTLR_EL1.M/C/I=0`, `TCR_EL1=0`; no candidate A64 path or ERET-stub write changes them before this UART access. Thus EL1 translation/cache are expected off at first UART (absent an asynchronous writer). Non-secure UART0 permission remains unproven. The v2 diagnostic UART output was emitted while SPL ran at Secure EL3; it did not execute the P4 shim's Non-secure AArch32 EL1 UART access and therefore does not qualify that access. Candidate ELF #167 confirms the setup boundary: `board_init_f` (`0x20460`) calls `clock_init` (`0x20990`), which calls `clock_init_uart` (`0x208b0`) and writes the UART clock/reset registers; `gtbus_init` (`0x2098c`) and `clock_init_sec` (`0x20988`) are each a single `ret`. The candidate `sunxi_board_init` (`0x24140`) contains GPIO/AXP/DRAM setup but no TZPC/SPC/TZASC call; no `tzpc_init` symbol is linked. For `CONFIG_MACH_SUN50I_H616`, U-Boot's `tzpc.h` compiles `tzpc_init()` to an empty inline. Thus the candidate does configure the UART clock path, but no Non-secure peripheral attribution is established. |
| P4 SCTLR normalisation | Reads SCTLR, clears M/C with mask `#5`, writes it back, executes ISB | Bound P4 shim ELF, PCs `0x4a00103c–0x4a001048` | Happens after first UART access. Does not clean/invalidate caches, clear I, install mappings, or establish memory ownership. |

## Important refinement from the v2 snapshot

The previous cache/MMU audit correctly stated that the v2 snapshot was not sampled at the ERET instruction itself. This review adds a narrower, useful correlation:

- The v2 snapshot-halt image was built from the candidate `vendor-handoff.c` direct-SPL path, not the deployed `native-boot.c` path. Its logger is placed immediately after checkpoint 31, after DRAM initialisation and before the TOC package read. After the logger, the diagnostic variant parks in an EL3 NOP loop; the later stock BOOT0 output is consistent with watchdog reset into the recovery chain, not continued execution of the candidate image. The reset-cause register was not sampled, so watchdog causation remains a strong correlation rather than a directly read reset reason.
- The candidate direct-SPL production build uses the same BaseOS `vendor-handoff.c` source path and same pre-checkpoint-31 setup as the v2 diagnostic build.
- The exact direct-SPL final ELF's **primary A64 CPU0 path** contains no reads or writes of `SCTLR_EL3/EL1`, `TTBR0/1`, `TCR`, or `MAIR`, and no `DC`, `IC`, `TLBI`, or CP15 c7 cache-maintenance instructions. Scope matters: the ELF also embeds a separate A32 Boot0/FEL return hook in a data region; that hook contains a CP15 `SCTLR` **read** to save the FEL context, but it is not on the primary A64 path and does not establish the A64 `SCTLR_EL3` value. The hook has no explicit cache clean before its RMR reset request.
- The EL3→AArch32 stub itself only writes `VBAR_EL1`, `SCR_EL3`, `SPSR_EL3`, and `ELR_EL3`.

Therefore, **there is no statically identified candidate direct-SPL instruction between checkpoint 31 and ERET that changes the sampled EL1 translation/cache control registers or performs cache maintenance**. The v2 values are consequently a high-confidence same-path baseline for the direct-SPL candidate, conditional on the two builds sharing the audited source/configuration and no asynchronous exception/firmware actor changing the state. This is stronger than treating the snapshot as unrelated, but it is still not an instruction-boundary silicon measurement immediately before ERET or at the first AArch32 instruction.

This refinement applies only to the candidate direct-SPL path. It does not describe the deployed `native-boot.c` path, and does not prove that the candidate's first UART transaction is permitted, that cache contents are coherent, or that DRAM has an exclusive owner. The snapshot reads EL1 registers while SPL executes at EL3; it does not read `SCTLR_EL3`. The checkpoint31 EL1 snapshot plus the no-write path through ERET closes one sub-question: at the candidate P4 shim's first UART instruction, EL1 M/C/I and TCR are expected to remain disabled. This is not proof of UART bus permission or of the A32 Boot0/FEL cache state before RMR.

## Candidate BootROM/eGON entry and mixed-mode boot0 hook

The latest direct-SPL audit artifact #167 / run `48177444100` @ `48d45789eb1b11812455deccda2e96138d19d6eb` contains the exact candidate ELF and raw SPL:
- Final SPL ELF SHA-256: `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`.
- Raw SPL SHA-256: `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`.
- ELF entry: `0x20060`, AArch64. The first A64 instructions are `tst x0,x0` then branch to `reset` at `0x20188`; `reset` reads `CurrentEL` at `0x2018c`. Its EL3 branch reads/updates `SCR_EL3` (OR `0xf`) and clears `CPTR_EL3`; it does not read or write `SCTLR_EL3`.
- Build config has `CONFIG_ARM_BOOT_HOOK_RMR=y`, `CONFIG_ENABLE_ARM_SOC_BOOT0_HOOK=y`, `CONFIG_MACH_SUN50I_H616=y`, `CONFIG_SUNXI_RVBAR_ADDRESS=0x09010040`, and `CONFIG_SUNXI_RVBAR_ALTERNATIVE=0x08100040`. Upstream U-Boot [`arch/arm/cpu/armv8/start.S`](https://github.com/u-boot/u-boot/blob/v2026.10/arch/arm/cpu/armv8/start.S) documents the A64 reset-entry assumption as little-endian with MMU and I/D caches disabled, and includes the SoC-specific [`arch/arm/include/asm/arch-sunxi/boot0.h`](https://github.com/u-boot/u-boot/blob/ddb50d58ee013903c11cb9a8f066cfe0b845b842/arch/arm/include/asm/arch-sunxi/boot0.h) hook. The [sunxi RMR switch reference](https://github.com/u-boot/u-boot/blob/ddb50d58ee013903c11cb9a8f066cfe0b845b842/arch/arm/mach-sunxi/rmr_switch.S) and [RVBAR Kconfig description](https://github.com/u-boot/u-boot/blob/ddb50d58ee013903c11cb9a8f066cfe0b845b842/arch/arm/mach-sunxi/Kconfig) define this reset-to-AArch64 sequence. These are source-level reset contracts; the v2 test confirms the A64 path was reached, but did not sample `SCTLR_EL3`.
- ELF mapping symbols mark `0x20060` as A64 code, `0x20068–0x20164` as data, and A64 code resumes at `0x20164`. Inside that data region, the image contains a 32-bit A32 boot0 hook at `0x200e4`. It saves the A32 Boot0/FEL context (`SP`, `LR`, `CPSR`, `SP_irq`, CP15 `SCTLR`, and `VBAR`) into the 32-byte `fel_stash` object at `.data` VMA `0x2b110`; reads `SRAM_VER_REG[7:0]` at `0x03000024`; selects RVBAR MMIO `0x08100040` or `0x09010040`; writes `CONFIG_SPL_TEXT_BASE=0x20060`; executes DSB/ISB; then reads `RMR`, sets bits 0–1 (`RMR_EL3=3`, request reset in AArch64), writes it back, and parks in WFI. The RVBAR addresses and variant selection match the U-Boot sunxi Kconfig. The `return_to_fel` function later consumes `fel_stash`, writes `RMR_EL3=2` to reset back into AArch32, and uses the embedded A32 `back_in_32` stub to restore the saved FEL context. This confirms the blob's role as Boot0/FEL context preservation plus RMR reset-to-AArch64, not a secondary-core startup stub.
- This A32 blob is not on the primary A64 `_start → reset → _main` control-flow path. Its CP15 SCTLR read belongs to the A32 Boot0/FEL context; it is **not** a measurement of the A64 core's `SCTLR_EL3`. The candidate source explicitly requests RMR reset into AArch64, and v2 reached the A64 diagnostic path; the A64 reset-entry cache state is expected off under the U-Boot contract, but `SCTLR_EL3` was not live-read.

**Refined conclusion:** the candidate image explicitly transitions from the A32 Boot0/FEL context to an AArch64 reset through RVBAR + `RMR_EL3=3`; the v2 test's successful A64 `EL1ENTRY` proves this path executed. Under the upstream U-Boot reset-entry contract, `SCTLR_EL3.M/C/I=0` is therefore the expected A64 initial state. The candidate A64 path does not subsequently read or program `SCTLR_EL3`, and the v2 snapshot did not sample it, so this is a strong source-based expectation rather than a live register measurement. The A32 hook's saved SCTLR value belongs to the FEL context and cannot substitute for the A64 reset value.

## FEL stash consumer scope — not on the normal MMC1 loader path

A second pass over the exact direct-SPL production artifact #167 / run `48177444100` @ `48d45789eb1b11812455deccda2e96138d19d6eb` resolves when the saved FEL state is consumed:

- The SPL eGON header has `boot_media` byte at image offset `0x28` equal to `0x00`. The exact ELF's `sunxi_get_boot_source` checks the eGON magic at `0x20004`, then reads the boot-media byte at `0x20028`; `sunxi_get_boot_device` maps source `0` to `BOOT_DEVICE_MMC1`.
- The link map registers `spl_board_load_image` only as `BOOT_DEVICE_BOARD` via `_u_boot_list_2_spl_image_loader_2_BOOT_DEVICE_BOARD0spl_board_load_image`. That function is the sole call site of `return_to_fel` in the final ELF. Thus the `fel_stash` reader/reset-to-A32 return path is the FEL/BOARD fallback, not the normal MMC1 image-loader path selected by this candidate header.
- `fel_stash` is still written by the embedded A32 entry hook on the common entry path. It occupies `0x2b110–0x2b12f`; adjacent `.data.result.1` (`0x2b130`) and `.data.needs_init.0` (`0x2b134`) share the same 64-byte-aligned cache-line span if the implementation uses 64-byte lines. The ELF confirms these objects and their initial bytes, but does not establish the A32 entry cache state or whether the hook's stores allocate a dirty cache line.
- Consequently, missing PoC visibility of `fel_stash` is **not by itself an active normal-MMC1 startup dependency**: the normal path does not call its consumer. It remains a bounded **FEL-return compatibility risk**: if the A32 hook executes with a cacheable mapping/cache enabled and the RMR warm reset invalidates a dirty line before the A64 `return_to_fel` reader, the saved context may not survive. If the A32 entry is non-cacheable/cache-off, that particular risk does not arise. No exact H700 BootROM A32 SCTLR sample or matching BROM cache contract has been obtained.
- This does not close the separate active-path cache/PoC, DRAM-owner, EL3 state, or payload visibility gates. It only narrows the `fel_stash` consumer to the optional FEL return path.

Evidence boundary: ELF disassembly, linker map, raw SPL header byte, and U-Boot source structure; no device I/O, no reset experiment, no MMIO writes. Source cross-reference: U-Boot sunxi `board.c` documents `spl_board_load_image` as `SPL_LOAD_IMAGE_METHOD(... BOOT_DEVICE_BOARD ...)` and maps valid eGON boot-media 0 to `BOOT_DEVICE_MMC1` ([source reference](https://git.ti.com/cgit/ti-u-boot/ti-u-boot/tree/arch/arm/mach-sunxi/board.c?id=a0a7a649a1b56db14aff6e4e7509662b663af42d)); exact candidate ELF and header are the primary evidence for this build.

**Audit limitation:** previous “no SCTLR access in the final SPL ELF” wording was too broad. It is true for the primary A64 CPU0 reachable path; the ELF also embeds the separate A32 Boot0/FEL hook containing a CP15 SCTLR read. Its role is confirmed by `fel_stash` + `return_to_fel` + `RMR_EL3=3`; the saved A32 SCTLR value itself was not captured. CPU1–CPU3 are expected held-reset under the H616 reference default plus candidate no-release path, with H700 equivalence still pending.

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

**P1 status:** candidate A64 entry is reset into AArch64 by the explicit RMR sequence; M/C/I disabled is the expected reset state per the pinned U-Boot entry contract, although not directly sampled. The candidate A64 code does not enable caches or perform cache maintenance. The A32 Boot0/FEL context is saved for possible return, but the hook performs no explicit cache clean before RMR; its entry cache state/visibility contract remains inherited from BootROM. DRAM ownership, cache/PoC visibility across the A32→A64 transition, peripheral permissions, CPU1–CPU3, secure attribution, and DMA remain blocked. No new device observation is requested yet; first exhaust source evidence. Any later EL3 snapshot would require a separately reviewed diagnostic change and authorization.

## Security and permission boundary

The candidate direct-SPL handoff sets `SCR_EL3.NS=1` and returns to Non-secure AArch32 EL1, but bypasses the vendor monitor's SPC/CCU/R_PRCM/DMA security setup. Do not transfer this candidate-path finding to the deployed native-boot chain, which does execute vendor BL31. The observed `SUNXI_SECURE_ATTR=0` ioctl result means the driver reports Secure Boot is not enabled; it does not prove UART0/SDMMC decode-port attribution or DRAM security permissions. No vendor security-register writes are approved.

## Updated assessment

- **Candidate direct-SPL EL1 control baseline:** observed at post-DRAM checkpoint 31; statically no later EL1 control-register writes found through the candidate handoff. Confidence: high for this candidate path, not an exact ERET-boundary sample.
- **First UART safety:** EL1 MMU/cache state is source/snapshot-supported as disabled at the first MMIO; Non-secure UART0 peripheral permission and SPC/CCU attribution remain unknown, so the access is not yet qualified.
- **Cache coherence / dirty lines / memory attributes:** still incomplete; no cache maintenance is present in the direct-SPL path, and no physical DRAM owner contract follows from the register snapshot.
- **CPU1–CPU3:** expected held-reset under H616 manual default plus candidate no-release path; H700 equivalence/live state not confirmed. **Secure attribution, IOMMU/DMA and other bus masters:** remain independent open gates.
- **P1 / memory approval:** remains blocked. No payload, allocator, 4 MiB expansion, DMA, firmware write, or additional hardware test is approved by this analysis.

No new hardware observation is required for this source/ELF correlation. A future exact ERET-boundary snapshot would only be justified if it resolves a specific remaining question that cannot be established statically, and would require a separate diagnostic-image review and authorization.
