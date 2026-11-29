# H700 newlib runtime contract audit — 2026-11-29

## Scope

Static source review of `platform/h700/runtime/newlib_syscalls.c`, `newlib_syscalls.h`, `lk_bindings.c`, `lk_heap_service.c`, `h700_arch_timer.c`, and `target/rg34xx_h700/init.c`. No code was executed on RG34XX and no hardware was accessed.

## Findings

### Heap and allocator

- The H700 newlib operations contract requires heap allocate/free, heap-ready, and single-CPU-active callbacks.
- The LK binding uses pinned LK `heap_alloc`/`heap_free`; heap-ready is gated by the H700 heap service, which is marked only from normal `target_init()` after LK `heap_init()`.
- The NAND-write bootstrap is explicitly excluded from setting the heap-ready marker.
- `malloc/calloc/realloc/free` and reentrant `_malloc_r/_calloc_r/_realloc_r/_free_r` route through the LK heap adapter; a separate newlib arena is not intended.
- `_sbrk()` always fails with `ENOMEM`, preventing accidental fallback to an independent newlib heap.
- `__malloc_lock/unlock` do not provide an SMP lock. LK's heap critical section masks local IRQs; it is safe only after proving single-core ownership or implementing a verified cross-core lock/allocator.

### Syscall contract matrix

| Newlib entry | Current behavior | Required platform service |
|---|---|---|
| `_close` | standard streams are permanent; other descriptors fail | none |
| `_fstat` | standard streams reported as character devices | none |
| `_isatty` | true only for descriptors 0–2 | none |
| `_lseek` | standard streams fail with `ESPIPE`; unsupported descriptors fail | none |
| `_read` | stdin only; delegates to callback and validates byte count | verified console input |
| `_write` | stdout/stderr only; delegates to callback and validates byte count | verified console output |
| `_gettimeofday` | delegates to RTC callback; unavailable until provider is installed | wall-clock RTC |
| `_getpid` | fixed token 1; does not imply process isolation | none |
| `_kill` | unsupported; reports `ENOSYS` for PID 1 | none |
| `_exit` | invokes fatal callback if installed, then loops on `WFI`; the fallback loop does **not** mask IRQs | verified fatal/panic policy |
| `_sbrk` | always fails with `ENOMEM` | none; do not enable a second heap |

Console callbacks use synchronous byte-count semantics. They must not report more bytes than requested; negative results are mapped to `EIO` if the callback did not set errno. A future UART implementation must document blocking behavior, panic/IRQ-context safety and partial-write semantics. The fallback `stop_forever()` in `newlib_syscalls.c` is only a repeated `WFI`; it does not execute `cpsid` or otherwise mask IRQs. A fatal callback must define its own terminal-state/interrupt policy if one is required, and the fallback must not be described as an IRQ-masked halt.

### Keep wall-clock and monotonic time separate

- `h700_arch_timer_init()` is a read-only monotonic counter provider using AArch32 `CNTVCT/CNTFRQ` (or the corresponding AArch64 registers).
- It does not initialize a comparator, interrupt, PPI, GIC route, LK periodic timer or scheduler tick.
- `_gettimeofday()` must remain unavailable until a real RTC-backed wall-clock provider exists. Monotonic milliseconds must never be reinterpreted as Unix epoch time.
- The target lifecycle does not call `h700_arch_timer_init()` or publish its service. Linking the object is not initialization.

### VFS is a separate provider

- The Rust VFS v3 bridge requires a process-lifetime backend implementation.
- The bridge does not itself implement SD, GPT, FAT32 or exFAT. A future provider must define mount lifetime, directory iteration, handle ownership, path normalization, traversal rejection, read/write/flush behavior and error translation.
- Host fake-VFS regression success is not evidence of physical SD-controller integration.

## Required order before enabling Linkslot/mGBA

1. Prove CPU1–CPU3 remain parked for the full LK runtime, or provide and validate SMP-safe allocator/locking and scheduling.
2. Confirm normal LK `heap_init()` completion and expose heap readiness only afterward.
3. Implement and test console and fatal/panic providers, including context-safety behavior.
4. Implement RTC wall-clock service independently of monotonic Generic Timer.
5. Prove BL31/EL3/EL2 timer access policy, then initialize and publish monotonic time; do not enable scheduler IRQs without GIC/PPI/EOI and LK timer contracts.
6. Implement a process-lifetime H700 VFS backend over the existing tested FAT/exFAT logic.
7. Only after all providers are tested, install `h700_newlib_install_lk_bindings()` and VFS during a defined post-heap runtime bootstrap, then run isolated core lifecycle tests.

## Explicit non-goals / safety

This audit does not authorize firmware writes, TF boot-area writes, payload execution, MMIO/SMC, PMIC/TWI access, CPU power-state changes or a device test. It does not qualify the memory map, timer access, GIC, SMP state, or hardware runtime.
