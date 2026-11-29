# H700 pinned LK selected-object graph audit — 2026-11-29

## Scope and pinned inputs

This is a source-level reconstruction of the root object/module selection for pinned GammaOS LK:

- Repository: TheGammaSqueeze/lk-mt6785
- Revision: 9bf1419a49e0af6dba8b05916df382c9c9c6d0a8
- H700 overlay: scripts/apply-h700-lk-overlay.py
- H700 platform rules: platform/h700/rules.mk
- H700 target rules: target/rg34xx_h700/rules.mk

It is **not** a complete translation-unit compile, final link, or undefined-symbol inventory. Both the default H700 GNU Make graph and the `H700_MINIMAL_BOOT=yes` graph have now been captured in disposable worktrees. Linkslot LK Rust feasibility #46282726803 @ `a8c778e3`, project-guard step 21, passed the minimal-mode assertions: `H700_MINIMAL_BOOT` reaches `DEFINES`, while `BOOTOBJS`, `OBJS`, `ALLOBJS`, `MODULES`, and `ALLMODULES` remain unchanged. The probe is variable expansion only; no objects were compiled or linked.

The checked-in H700 project fragment currently sets H700_BUILD=yes, TARGET=rg34xx_h700, TOOLCHAIN_PREFIX=arm-none-eabi-, ENABLE_THUMB=true, and USE_DTB_NO_DWS=yes. It does not set DEVICE_TREE_SUPPORT, so the app/rules.mk libfdt/libufdt conditional is not enabled by this project fragment. The object-graph probe records the effective variables rather than assuming this from source fragments alone.

## 2026-11-29 expanded make-graph capture — host-only result

The CI artifact records the effective GNU Make variables from the pinned LK checkout plus the H700 overlay:

- `BOOTOBJS`: 1 object (`arch/arm/crt0.o`).
- `OBJS`: 85 selected objects; `ALLOBJS`: 86 total object paths.
- `ALLMODULES`: 5 modules (`lib/debug`, `lib/heap`, `lib/libc`, `lib/libshowlogo`, `lib/zlib`); top-level `MODULES` is empty.
- The graph retains generic `kernel/timer.o`, `kernel/thread.o`, `kernel/dpc.o`, `platform/init.o`, `platform/debug.o`, `target/target_display.o`, and `app/app.o`; the missing scheduler/GIC ABI is not removed by module filtering.
- Compiler flags in the captured graph include `-mcpu=cortex-a53`, `-mfpu=neon-vfpv4`, `-mfloat-abi=softfp`, and Thumb-2 C flags. The graph selects `arm-none-eabi-gcc` / `arm-none-eabi-ld`.

**Safety/interpretation limits:** the guard passes `H700_MEMORY_LAYOUT_APPROVED=yes`, `H700_MEMBASE=0x12340000`, and `H700_MEMSIZE=0x00010000` only as sentinel parser fixtures inside a disposable worktree; it runs a custom variable-print target and confirms no `build-rg34xx_h700` directory or image is created. These values are not RG34XX memory-map claims or approval. The captured graph does not define `H700_MINIMAL_BOOT`, so it describes the default H700 project selection, not a separate minimal-mode build configuration.
## 2026-11-29 minimal-mode graph comparison — host-only result

The new CI probe runs the same sentinel-only print target twice, with and without `H700_MINIMAL_BOOT=yes`. The macro appears in the minimal graph's `DEFINES`; the selected `BOOTOBJS`, `OBJS`, `ALLOBJS`, `MODULES`, and `ALLMODULES` values are identical between the two configurations.

**Interpretation:** `H700_MINIMAL_BOOT` selects the reduced `kmain` control-flow at compile time; it does not prune the default 86-object project graph. That does not invalidate the already-closed Milestone A reduced link: the separate minimal-link regression explicitly links the extracted minimal `kmain` with the real pinned CRT0, exception vectors, H700 board hook, logger/debug backend and `arch_disable_ints`, with no unresolved symbols. The full default LK graph is for normal runtime, not the minimal A proof.

**Classification:** full 86-object compile-only and per-object `nm -u` inventory are **B-deferred**. Do not run them as an A prerequisite. Revisit when Milestone B normal LK scheduler/timer/GIC/runtime integration begins.

## Root selection reconstructed from pinned make rules

| Selection layer | Pinned/default selection | H700 overlay disposition | Current H700 implication |
|---|---|---|---|
| Kernel objects | debug.o, dpc.o, event.o, main.o, mutex.o, thread.o, timer.o | Retained | Generic scheduler/timer ABI remains a hard dependency; no H700 periodic timer/GIC provider exists yet |
| Kernel modules | lib/libc, lib/debug, lib/heap, lib/zlib, lib/libshowlogo | Retained | Recursive object lists and feature-conditioned dependencies still need full object-level audit |
| ARM boot/arch | crt0.o, arch.Ao, asm.o, cache.o, cache-ops.o, ops.o, exceptions.o, faults.o, mmu.o, thread.o, dcc.o | Retained with H700 CRT0/exception/arch overlay changes | AArch32 Cortex-A53 build flags are patched; A53 coherency and secondary-core handoff remain unqualified |
| Generic platform | platform/debug.o, platform/init.o | Shared platform rules remain included | Generic platform init/debug sources require independent H700 suitability checks; they do not supply the missing LK debug ABI by assumption |
| Target | Generic target/init.o and target/target_display.o | Generic init excluded; target display retained; H700 target/rg34xx_h700/init.o selected | Target display remains in the graph and needs dependency review |
| Device | dev/dev.o; modules video, lcm, gic, md_com; logo rules | MTK device modules and logo include excluded; generic dev.o retained | Confirm generic dev object has no hidden MTK assumptions in final compile graph |
| Application | app/app.o; optional FDT modules conditional on DEVICE_TREE_SUPPORT | Retained; optional modules remain configuration-dependent | Exact project configuration is required before claiming a complete graph |
| H700 platform | Explicit objects in platform/h700/rules.mk | Added | Includes silent debug ABI backend, policy/runtime services, read-only timer provider, input/display policy, memory/PIO mapping and probe objects |

The pinned top-level makefile includes project, target, device, platform, architecture, PAL/common, shared platform/target, kernel and app rules before recursively expanding MODULES. The overlay suppresses MediaTek PAL/common and MTK device modules, but does not remove generic kernel, ARM architecture, shared platform, target-display, app, or selected library code. This default object set is not the Milestone A minimal-link input.

## Toolchain and CPU code-generation discrepancy

A separate source comparison found a real configuration mismatch that must be resolved before claiming the LK object graph is build-ready:

- H700 `platform/h700/rules.mk` sets `ARM_CPU := cortex-a53`.
- The pinned generic `arch/arm/rules.mk` enters its `ifeq ($(ARM_CPU),cortex-a53)` branch, defines `ARM_CPU_CORTEX_A53=1`, but currently appends `-mcpu=cortex-a9` to `CFLAGS`.
- The project's independent H700 HAL compile matrix uses Clang with `--target=armv7a-none-eabi -mcpu=cortex-a53` for AArch32, and `--target=aarch64-none-elf -mcpu=cortex-a53` for AArch64.

This is not evidence of an immediate ABI or execution failure: Cortex-A53 supports the AArch32 ARMv7-A execution profile, so Cortex-A9 code generation is a conservative older-core target. It is nevertheless inconsistent with the declared H700 CPU and the HAL compile matrix, and may leave A53-specific scheduling/code-generation opportunities unused. Do not silently equate the two build profiles.

Next action: compile a minimal freestanding AArch32 probe with the exact pinned LK GNU `arm-none-eabi` toolchain and `-mcpu=cortex-a53`, then compare compiler version, ABI flags, emitted attributes, and object compatibility with the existing `-mcpu=cortex-a9` path. If supported, patch the overlay conditionally for `H700_BUILD=yes` only, preserving the original non-H700 Cortex-A53 branch behavior for other projects. Add a regression assertion that the H700 graph uses the A53 target. No CPU tuning or architecture flag change is approved by this observation alone.

## Known dependency classifications

### H700 providers already selected

- platform/h700/debug.c defines _dputc, dgetc, and non-returning platform_halt(). The implementation is intentionally silent and ends in a WFI fail-stop; it is not a console or external proof-of-life channel.
- platform/h700/runtime/h700_arch_timer.c is a read-only architected-counter provider. It is not a replacement for LK's periodic scheduler timer ABI.
- H700 input, display refresh policy, memory description, PIO mapping and Data Abort/SYS_CFG helper objects are present in the explicit platform object list; their inclusion does not authorize peripheral access.
- The H700 PI12 LED service is compiled with physical access disabled in production rules. The layout test's local opt-in is only a compile/link fixture.

### Known unresolved platform contract — B-deferred for normal LK runtime

- `kernel/timer.c::timer_init()` requires `platform_set_periodic_timer()` and the LK timer callback path. The H700 platform does not yet implement this ABI; the reduced Milestone A `kmain` bypasses `timer_init()`.
- Generic LK consumers also require `current_time()`, `current_time_hires()`, `mdelay()`, `udelay()`, and `platform_tick_rate()`. The existing H700 counter API is separate and must not be treated as satisfying these names without an audited adapter.
- The pinned MT6785 timer implementation is not a candidate provider: it programs GPT5 and MTK GIC registers and uses MTK-specific IRQ acknowledgment. No fake timer, MTK shim, or speculative PPI/GIC reconfiguration is acceptable.
- The H700 `platform_halt()` backend is present, but silent behavior means panic diagnostics are not externally observable; external observation remains the separate Milestone A A-risk.

### Excluded MTK-only dependencies

- MTK GPT startup/timestamp calls in generic kernel/main.c are removed only under H700_BUILD; non-H700 behavior is preserved.
- MTK GPT/RTC/ram-console includes and logger calls in generic lib/debug/debug.c are removed only under H700_BUILD; the generic logger ABI remains.
- MTK PAL, platform/common, MTK video/LCM/GIC/modem device modules and the MTK logo module are excluded by the H700 overlay.
- Do not restore MTK include paths or link MTK platform objects merely to satisfy unresolved symbols.

## Build and memory gates

- target/rg34xx_h700/rules.mk deliberately errors unless H700_MEMORY_LAYOUT_APPROVED=yes and explicit nonzero hexadecimal H700_MEMBASE and H700_MEMSIZE are supplied.
- platform/h700/rules.mk requests the generated one-segment linker script. ARM rules also require memory variables. A real make invocation must not pass by injecting guessed values, reusing the BaseOS loader BSS bound as an allocation, or deriving a region from post-Linux free memory.
- The 2026-11-29 CI success for scripts/test-h700-lk-overlay.py proves the specific overlay regression, including ARM/Thumb-2 compile and symbol probes for the H700 debug backend and generic logger. It does not compile every selected object or resolve the full image's undefined symbols.
- The AArch32/AArch64 H700 HAL compile workflow is a separate selected-object compile matrix; it is not a full LK link.

## Next action and stopping condition

- **Closed:** default and `H700_MINIMAL_BOOT=yes` make-variable graphs captured; minimal-mode define propagation and unchanged object lists asserted in Linkslot LK Rust feasibility #46282726803 @ `a8c778e3` (project-guard step 21).
- **Stop this A-risk audit here.** The full 86-object compile-only and per-object `nm -u` inventory are B-deferred; they are not prerequisites for the already-closed reduced Milestone A link.
- Resume the full graph audit only when Milestone B normal LK runtime work begins, with exact pinned toolchain and per-object pass/fail outputs. Do not use sentinel values for a target link or to bypass memory approval.

## Evidence boundary and safety state

Default and minimal-mode expanded root make graphs have been produced (85 `OBJS` + 1 `BOOTOBJS`, five `ALLMODULES`; the selected object lists are identical). No full default LK translation-unit compile, final link, or undefined-symbol inventory has been produced; those are B-deferred and not required for Milestone A. No firmware, Boot0, TOC1, TF storage or device payload was written or executed. No hardware MMIO, timer/GIC, RTC/WDT, fuse, PMIC or GPIO operation was performed by this audit.

Safety state remains:

- H700_MEMORY_LAYOUT_APPROVED=false
- hardware_applied=0
- candidate_eligible=false
- hardware_qualified=false

CPU0-only remains the design constraint. CPU1–CPU3 must not be released based on source-only inference.
