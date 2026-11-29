# RG34XX BL33 entry register contract audit — 2026-11-29

## Scope

Static review of the pinned GammaOS LK overlay generator, its host regression, the H700 entry snapshot ABI, the Boot0/SPL/BL31 startup evidence, and the LK lifecycle. No target code was executed and no hardware state was read.

## Exact current entry wrapper behavior

The generated AArch32 CRT0 overlay replaces the original `_start` prefix with:

1. `b lk_bl33_entry` at the image entry.
2. A reserved `0xffc` byte gap, placing the vector table at image offset `+0x1000`.
3. At `lk_bl33_entry`, capture `CPSR -> r5`, `SP -> r6`, and `LR -> r7`.
4. Load `__lk_vectors_start` into `r0`, write VBAR with `MCR p15,0,...,c12,c0,0`, then execute `ISB`.
5. Continue into the pinned CRT0 reset path. The incoming `r4` is separately saved to `BOOT_ARGUMENT_LOCATION`.
6. After BSS clear, publish SP/LR/R4/CPSR to the 20-byte snapshot and write magic last, before calling `kmain`.

The branch at `_start` does not itself alter general-purpose registers, but the wrapper's subsequent instructions do.

## Register preservation / clobber matrix

| Entry state | Current handling | Consequence |
|---|---|---|
| SP | copied to r6, published after BSS clear | Original entry SP is recorded |
| LR | copied to r7, published after BSS clear | Original entry LR is recorded |
| R4 | left intact and saved as boot argument; later published | Existing loader argument is retained |
| CPSR | copied to r5, later published | Original CPSR is recorded |
| R0 | overwritten with vector-base address before reset path | Incoming R0 is not preserved by this wrapper |
| R5 | overwritten by CPSR capture | Incoming R5 is not preserved |
| R6 | overwritten by SP capture | Incoming R6 is not preserved |
| R7 | overwritten by LR capture | Incoming R7 is not preserved |
| R1–R3, R8–R12 | not touched in the entry prefix shown | Preservation through the subsequent pinned reset path is not established by this snapshot audit |

Do not describe the existing snapshot as preserving the full incoming register frame. In particular, the original R0/R5/R6/R7 values are lost before C startup. The current snapshot is a deliberately narrow diagnostic record, not a general-purpose boot-argument ABI.

## CPSR interpretation

For the matched handoff sample `0x000001d3`:

- `M[4:0] = 0x13`: AArch32 SVC mode.
- `A[8] = 1`: asynchronous abort masked.
- `I[7] = 1`: IRQ masked.
- `F[6] = 1`: FIQ masked.
- `T[5] = 0`: ARM state, not Thumb state.

This decodes the processor mode and mask bits only. CPSR does not encode the current Secure/Non-secure state, EL3 ownership, SCTLR/MMU/cache configuration, GIC group/routing, CPU reset state, or secondary-core execution state.

## Why not append CP15/MMIO fields immediately

A larger snapshot is not a harmless struct extension:

- The current wrapper uses R5–R7 as scratch before the original values could be preserved.
- Reading CP15 state requires a deliberate privilege/security-state contract; a trapped or inaccessible register access could abort before the diagnostic handler is safely established.
- CPUCFG reset/status/RVBAR registers are MMIO and must not be read until the access path, mapping, abort recovery and register semantics have been separately reviewed.
- Publishing pre-BSS values requires storage that survives CRT0 BSS clearing. The existing post-BSS publication is safe for the four values held in registers, but it cannot preserve an arbitrary larger entry frame without a dedicated non-BSS staging design.
- A later LK read cannot reconstruct the earlier BL31→BL33 CPU reset/RVBAR state.

Therefore do not extend the snapshot with guessed Secure-state, MMU, GIC or CPUCFG fields in this phase.

## Startup and runtime consequences

1. Treat incoming R0–R3 meanings as unresolved unless the exact matched BL31 caller proves them. R4 is preserved by the current overlay as the legacy boot-argument register.
2. Treat CPU1–CPU3 as UNKNOWN at BL33 entry and during LK lifetime. The Boot0 helper, native SPL primary RVBAR programming and BL31 PSCI callback do not close the entire pre-entry state chain.
3. Keep CPU0-only as an enforced design constraint, not a proven target fact. No shared allocator/VFS or SMP assumptions are qualified by this audit.
4. The current target lifecycle marks the LK heap phase in `target_init()`, but does not install a target-owned runtime-services descriptor, Generic Timer scheduler tick, newlib bindings, or SDC0/FAT/VFS service.
5. The H700 Generic Timer reader provides a monotonic counter service only. It does not implement the pinned LK `platform_set_periodic_timer()` callback contract; do not substitute a fake timer or MTK GPT/GIC implementation.

## Required future work

- If a larger entry record is needed, design a separately reviewed assembly ABI: explicitly enumerate preserved input registers, select a staging location that is not cleared by CRT0, define alignment/ownership, and publish a versioned record after memory initialization.
- Keep any CP15 reads and MMIO capture out of the entry wrapper until access permissions and fault containment are proven from the exact BL31 contract.
- Continue host-only source/ABI tests and cross-compilation. Hardware qualification and diagnostic payload execution remain separate approval gates.

## Safety state

`H700_MEMORY_LAYOUT_APPROVED=false`, `candidate_eligible=false`, `hardware_qualified=false`, `hardware_applied=0`. No PSCI/SMC, MMIO, PMIC/TWI write, boot-media write, payload execution, or hardware application was performed.
