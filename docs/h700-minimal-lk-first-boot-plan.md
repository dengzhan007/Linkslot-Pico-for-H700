# RG34XX Milestone A: minimal LK proof-of-life path

**Status:** source-backed design finding; not a bootable candidate and not hardware authorization.  
**Pinned LK:** `TheGammaSqueeze/lk-mt6785@9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`

## Decision

Milestone A does **not** need to bring up the full LK kernel scheduler or Linkslot runtime. The pinned LK startup can be given a deliberately reduced proof-of-life entry path that reuses the existing H700 BL33 CRT0/vector overlay, runs a minimal `kmain`, emits one bounded diagnostic marker through a separately qualified output provider, and then halts.

This is the shortest credible path to prove that the active RG34XX native SPL → vendor BL31 → AArch32 SVC BL33 chain can enter our LK image. It avoids making GIC, periodic scheduler timer, RTC, storage, Rust, display, audio and input prerequisites for the first proof.

## Source evidence and exact boundary

Pinned `kernel/main.c::kmain()` normally performs:

1. `thread_init_early()`
2. `arch_early_init()`
3. `platform_early_init()`
4. `target_early_init()`
5. constructors
6. `heap_init()`
7. `thread_init()`
8. `dpc_init()`
9. `timer_init()`
10. create bootstrap and I/O threads, enable interrupts, idle

The pinned `kernel/timer.c::timer_init()` unconditionally registers a periodic platform timer (normally 10 ms). It is called before `bootstrap2()`, where `platform_init()`, `target_init()` and `apps_init()` occur. Consequently, the normal kernel path requires a working early scheduler timer/interrupt provider before board runtime initialization. That is a full-runtime prerequisite, not an unavoidable prerequisite for executing a minimal LK proof-of-life.

The H700 CRT0 overlay already establishes the BL33 vector base before entering the pinned reset path. The reset path:
- saves the incoming r4 boot argument;
- configures exception-mode stacks and an SVC stack using the linker-provided `abort_stack_top`;
- copies initialized data if required;
- clears `[__bss_start, _end)`;
- calls `kmain()`.

Therefore a Milestone A-specific `kmain` can avoid `arch_early_init()`, `platform_early_init()`, `target_early_init()`, constructors, heap, threads, DPC, `timer_init()`, `platform_init()`, `target_init()` and `apps_init()`. This is a proposed compile-time bring-up mode, not a change already implemented.

## Milestone A dependency classification

| Item | Classification | Reason / stopping condition |
|---|---|---|
| Exact BL33 entry address and image header/entry packaging | **A-blocker** | Must prove the actual package invokes the expected A32 entry and does not collide with BL31/loader metadata |
| Linker VMA/LMA, image extent, BSS and 8 KiB CRT0 exception/SVC stack | **A-blocker** | CRT0 writes/clears these ranges before `kmain`; no safe placement is approved yet |
| DRAM ownership and non-overlap with monitor, handoff records, display/DMA and unknown reservations | **A-blocker** | Existing Linux memblock is not a free-RAM map for the replacement BL33 runtime |
| CPU mode / entry register and cache/MMU contract | **A-blocker** | Current evidence gives AArch32 SVC and SPSR `0x1d3`, but not every incoming register or all relevant CP15/cache state |
| Minimal `kmain` that does not call the normal scheduler path | **A-implementation** | Can be implemented and host-checked without a GIC/timer provider |
| Diagnostic output path | **A-risk** | UART0 is the best-supported candidate (SPL configures it; exact monitor has a reuse path), but target BL33 access state, SPC fuse effect and physical non-SP pad route are not proven |
| GIC + 10 ms scheduler timer | **B-deferred** | Needed by normal LK kernel path; bypassed by minimal `kmain` |
| Heap, newlib, RTC, SDC0/VFS, Rust runtime | **B-deferred** | Not touched by a no-heap proof-of-life |
| Display, audio, input, emulator cores, cloud/MOD/Web | **C-deferred** | Product functionality, not first entry proof |

## What this changes

The previous plan treated a real LK scheduler timer/GIC provider as a near-term blocker. That was too broad for Milestone A. It remains a blocker for **Milestone B normal LK runtime**, but it should no longer prevent construction of a reduced first-boot candidate.

The reduced path still cannot be linked at a real target address or tested until the A-blockers above are closed. The current `H700_MEMORY_LAYOUT_APPROVED=false` guard is correct and remains in force.

### Important link-closure qualification

The source-level bypass proves only that the minimal `kmain` branch does not *execute* the normal scheduler initialization. It does not yet prove that a complete LK link can omit every timer/thread/GIC symbol. The pinned LK build uses `-ffunction-sections` and `-gc-sections`, which may discard unreachable normal-kernel sections, but the selected kernel objects and exception-vector references still need a real map/undefined-symbol audit. Until that minimal-mode link is checked, scheduler/GIC hardware initialization is **B-deferred**, while residual link dependencies remain an **A-risk**.

The current H700 debug backend deliberately makes `_dputc()` silent. The minimal hook emits the marker through `_dputs()` and then halts, but this is not yet externally observable proof-of-life. A qualified output provider (UART0 is the best-supported candidate) is still required before a device test can demonstrate successful entry.

## Next bounded task

Create a compile-time-only `H700_MINIMAL_BOOT` path in the pinned-LK overlay:
- preserve the existing normal `kmain` unchanged when the define is absent;
- route the minimal mode to a tiny no-heap/no-thread/no-timer entry function;
- make the terminal state deterministic and non-returning;
- initially use a host-testable diagnostic callback contract, with no MMIO implementation;
- test that the generated minimal-mode source has no references to `timer_init`, `thread_init`, `dpc_init`, `heap_init`, `apps_init`, or peripheral MMIO.

**Stop condition:** source/host checks prove the minimal path bypasses normal scheduler and runtime initialization, and both normal and minimal source variants remain compile-valid. Do not create a target-address ELF, image, or hardware payload while the memory-layout gate is closed. UART hardware output and any physical test remain separately gated.

## Safety

No device access, MMIO/SMC/PSCI operation, firmware write, media write, or payload execution was performed. The following gates remain unchanged:

- `H700_MEMORY_LAYOUT_APPROVED=false`
- `candidate_eligible=false`
- `hardware_qualified=false`
- `hardware_applied=0`
