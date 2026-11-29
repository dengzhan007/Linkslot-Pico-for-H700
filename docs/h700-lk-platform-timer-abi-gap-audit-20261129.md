# H700 LK platform timer ABI gap audit — 2026-11-29

## Pinned source

`TheGammaSqueeze/lk-mt6785@9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`

## Required generic LK timer interfaces

The pinned generic LK sources expose several distinct platform timer contracts:

| Interface | Generic consumer | Required behavior |
|---|---|---|
| `platform_set_periodic_timer(callback,arg,interval)` | `kernel/timer.c::timer_init()` | Register the 10 ms scheduler tick; callback runs from interrupt context |
| `current_time()` | `kernel/timer.c` timer queue and deadlines | Monotonic millisecond timebase |
| `current_time_hires()` | `lib/debug/debug.c::spin()`, `kernel/thread.c` idle accounting | Monotonic high-resolution timebase |
| `mdelay()`, `udelay()` | platform/device code | Bounded delay functions |
| `platform_tick_rate()` | declared by `include/platform/timer.h` | Platform tick frequency contract |

The H700 project currently links `platform/h700/runtime/h700_arch_timer.c`, which exposes its own read-only Generic Timer API. It does not currently implement the LK platform timer ABI above. Do not conflate the read-only H700 counter service with a scheduler timer.

## Startup ordering

Pinned `kernel/main.c::kmain()` calls `timer_init()` after `thread_init()` and `dpc_init()`. Pinned `kernel/timer.c::timer_init()` unconditionally invokes `platform_set_periodic_timer(timer_tick, NULL, 10)` on the normal configuration. The earlier startup path also requires the H700 build to avoid MTK GPT calls before `platform_early_init()`; the H700 overlay now removes those calls conditionally.

The MT6785 implementation in `platform/mt6785/timer.c` uses MTK GPT5 and MTK GIC helpers, writes GPT control/compare/IRQ registers, and acknowledges the MTK GPT interrupt. It is not an H700 timer implementation and must not be imported.

## H700 disposition

1. Keep the existing H700 Generic Timer reader read-only. It may support monotonic time and busy-wait delays only after BL31→BL33 counter access and CNTFRQ/CNTVCT permissions are proven.
2. Implementing `platform_set_periodic_timer()` requires a separate interrupt-path qualification: architected timer PPI selection, Group1NS ownership, GIC distributor/CPU interface access, handler registration, correct IAR/EOI semantics, and timer compare/control writes.
3. Do not assume PPI27, PPI30, or any GIC group is usable merely because Linux later observes timer interrupts. Existing source evidence makes PPI27 the priority investigation candidate, not an approved route.
4. Preserve CPU0-only operation. Do not enable CPU1–CPU3 or add SMP assumptions as part of timer work.
5. Do not implement a fake periodic timer, return success without an interrupt, or link MTK GPT/GIC shims to satisfy the LK ABI.
6. Delay helpers may be implemented independently from scheduler IRQ support only after counter access/frequency are proven and wrap/overflow behavior is tested.

## Verification status

This is a source-level dependency audit. It does not establish BL33 access permissions, timer interrupt delivery, GIC ownership, or hardware behavior. The full LK selected-object compile and unresolved-symbol inventory remain pending.

Safety state unchanged: `H700_MEMORY_LAYOUT_APPROVED=false`, `hardware_applied=0`, `candidate_eligible=false`, `hardware_qualified=false`. No timer/GIC register writes, device execution, or firmware/storage writes were performed.
