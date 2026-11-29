# Pinned GammaOS LK residual MTK dependency audit — 2026-11-29

## Scope

Source-level review of the immutable upstream:
`TheGammaSqueeze/lk-mt6785@9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`

The current H700 overlay excludes:
- `platform/pal/rules.mk`
- `platform/common/rules.mk`
- MTK device modules video, LCM, GIC and modem communication
- MTK logo module
- generic MediaTek `target/init.o`

That exclusion is correct, but does not remove MTK references embedded in generic LK sources.

## Confirmed blockers

### 1. `kernel/main.c` — MTK GPT at first C entry

The pinned file directly includes `<platform/mt_gpt.h>`. In normal non-FPGA/non-SB builds, `kmain()` executes `boot_time = get_timer(0)` before `thread_init_early()`, `arch_early_init()`, or `platform_early_init()`.

Consequences:
- H700 does not add `platform/mt6785/include` to its include path.
- H700 does not link MT6785 `timer.c` / GPT implementation.
- The include is a compile-time dependency, and the call is an early runtime dependency before any H700 hook can initialize a clock.

Do not add MT6785 include paths or import its GPT driver. The H700 overlay should conditionally exclude the MTK header and use a neutral boot-time value until a verified H700 early timebase exists. The later periodic scheduler tick is a separate requirement.

### 2. `lib/debug/debug.c` — MTK GPT, RTC and ram-console

The generic `kernel/rules.mk` adds `lib/debug`, whose rules include `debug.o`. The pinned `lib/debug/debug.c` includes:
- `<platform/mt_gpt.h>`
- `<platform/mt_rtc.h>`
- `<platform/ram_console.h>`

The first `_dprintf()` invokes `rtc_get_time()`; every timestamp invokes `get_timer(boot_time)`; `_panic()` invokes `ram_console_set_exp_type()`. The first logger call can occur before `timer_init()`.

Consequences:
- Removing PAL/common and MTK modules does not make the generic logger H700-compatible.
- A later H700 scheduler timer implementation does not solve the first log call's early RTC/GPT dependencies.
- These functions are not currently provided by the H700 platform object list.

Required H700-specific treatment:
- Guard out MTK-only includes and calls under `H700_BUILD`.
- Preserve the generic `dprintf`/panic ABI and output path.
- Use a neutral timestamp (or omit timestamps) until an early monotonic source is independently qualified.
- Preserve non-returning fatal halt semantics. Audit a real H700 `platform_halt()` implementation; do not use a no-op or returning stub.

## Current selected root graph (source-level)

The pinned makefile plus H700 overlay establish these root selections:

| Layer | Selected objects/modules | Disposition |
|---|---|---|
| Kernel | debug, DPC, event, main, mutex, thread, timer; modules libc/debug/heap/zlib/libshowlogo | Generic base, but debug/main contain MTK leaks above |
| ARM architecture | CRT0, arch, assembly, cache/cache-ops, ops, exceptions, faults, MMU, thread, DCC | Required A32 architecture base; overlay patches selected startup/exception files |
| Platform | generic weak `platform/init.o` and debug; H700-specific object list | Generic weak hooks are not a functional H700 HAL |
| Target | H700 target lifecycle; generic target display stubs | No MTK target init |
| Device | generic `dev.o`; no MTK video/LCM/GIC/modem/logo modules | No GIC provider in selected graph |
| MTK layers | platform/common, PAL, MTK device modules | Excluded by H700 overlay |

The generic application root contributes `app/app.o`; optional app submodules are controlled by `DEVICE_TREE_SUPPORT`. The H700 project sets `USE_DTB_NO_DWS=yes`, which disables DWS generation but is not itself proof that a device-tree application module is enabled.

## Timer/GIC relationship

The generic kernel still requires:
- `platform_set_periodic_timer()`
- `mdelay()` / `udelay()`
- `platform_tick_rate()`
- `current_time()` / `current_time_hires()`

The existing H700 Generic Timer provider is read-only and exports a separate time-service ABI; it does not implement these LK hooks. The MT6785 GPT implementation is not reusable. The H700 GIC/timer implementation remains blocked on BL31→BL33 counter, PPI and GIC Group1NS ownership evidence.

## What this audit does not claim

- This is not yet the actual recursive `ALLOBJS` list emitted by GNU make.
- It is not a compiled full object set or object-level undefined-symbol report.
- It is not a production ELF, linker map, BL33 binary or bootable artifact.
- No device execution, MMIO, RTC, timer/GIC programming, storage write or firmware operation was performed.

## Next static steps

1. Add explicit H700 conditionals to the pinned overlay for `kernel/main.c` and `lib/debug/debug.c`, with tests proving the MTK headers/calls are absent only in H700 builds and preserved for non-H700 projects.
2. Audit and provide a real H700 fatal halt path; keep generic debug output ABI intact.
3. Generate the actual recursive object list and compile every selected object without linking. Produce per-object undefined/defined symbol inventories and classify remaining unresolved symbols.
4. Keep the memory gate closed; do not link or package a firmware image to produce this report.

## Safety state

`H700_MEMORY_LAYOUT_APPROVED=false`, `hardware_applied=0`,
`candidate_eligible=false`, `hardware_qualified=false`.


### Additional generic debug-provider gap

The pinned generic `platform/debug.c` is effectively empty. The MTK implementation `platform/mt6785/debug.c` supplies `_dputc()`, `dgetc()`, and the non-returning `platform_halt()`; it is not selected by H700. The current H700 platform object list does not supply these symbols. Therefore the issue is not limited to MTK headers in `lib/debug/debug.c`: the generic debug output/input ABI and fatal halt provider are also missing from the H700 object graph. The next overlay/platform work must provide an explicit H700 debug backend (a silent sink is acceptable for the earliest CPU-only baseline only if its lack of observability is explicit) and a real non-returning halt implementation. No weak returning or no-op halt is acceptable.
