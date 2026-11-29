# H700 LK runtime installation-order audit — 2026-11-29

## Executive result

The current H700 runtime pieces are individually defined and some are host-tested, but there is no board-owned runtime bootstrap that installs them into the pinned GammaOS LK lifecycle. The source audit also identifies a hard ordering constraint: LK's periodic scheduler timer is initialized **before** `target_init()`, so the existing post-heap hook cannot be the place where the first working LK timer is installed.

Pinned upstream: `TheGammaSqueeze/lk-mt6785@9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`.

## Exact startup order

The pinned `kernel/main.c` startup contract, independently checked by `scripts/audit-h700-lk-timer-prerequisites.py`, is:

1. `platform_early_init()`
2. `target_early_init()`
3. `heap_init()`
4. `thread_init()`
5. `dpc_init()`
6. `timer_init()`
7. In `bootstrap2()`: `platform_init()` → `target_init()` → `apps_init()`

The normal `kernel/timer.c::timer_init()` path registers `platform_set_periodic_timer(timer_tick, NULL, 10)` (10 ms). The target lifecycle hook runs too late to provide this initial scheduler timer. The H700 platform therefore needs a separately qualified early timer/GIC path available by `platform_early_init()`; this is distinct from the later runtime service descriptor and from the existing read-only Generic Timer counter reader.

The current `target/rg34xx_h700/init.c` implements only:
- optional PI12 LED early initialization in `target_early_init()`;
- optional LED readiness handling and `h700_lk_heap_service_mark_target_init_complete()` in `target_init()`.

It does not install a periodic timer, runtime descriptor, newlib bindings, storage/VFS backend, console, RTC, or input service.

## Runtime descriptor and Rust bootstrap contract

`platform/h700/runtime/runtime_services.h` defines ABI v1 with time, input and VFS service tables. The descriptor and callback contexts are required to remain alive for the runtime session. The Rust `slot-lk-runtime::bootstrap()` validates the descriptor and time/input contracts, allocates the gesture action buffer, installs VFS idempotently, and only then calls the static-core opener (which is where `retro_init()` must not precede VFS installation).

This is a useful ordering contract, but it is not yet connected to a target-owned descriptor or target startup call. The Rust bootstrap does not call `h700_newlib_install_lk_bindings()`; newlib therefore remains a separate mandatory pre-core installation step. The C newlib adapter also depends on platform callbacks for single-core-active, console read/write, RTC wall clock and fatal handling. Those callbacks must not be fabricated to make the installer return success.

## Heap and allocation ordering

The H700 heap readiness service is intentionally guarded:
- target init marks the post-heap phase;
- only then may `h700_platform_heap_ready()` call `heap_get_info()`;
- it returns true only when the allocator reports a non-empty free list.

That check is a readiness predicate, not a memory budget or proof that later allocations will succeed. The Rust gesture adapter allocates its bounded action buffer during construction, and newlib/mGBA may allocate later. The real LK heap lifecycle and concurrency assumptions must therefore be qualified before constructing the runtime descriptor or opening a core. CPU1–CPU3 remain UNKNOWN at BL33 entry/runtime; the current allocator critical section is not an SMP lock.

## Time services are three separate contracts

1. **LK scheduler timer:** `platform_set_periodic_timer()`, `platform_tick_rate()`, `current_time()`, `current_time_hires()`, `mdelay()`, and `udelay()`. This must be available early enough for `timer_init()`; the H700 provider is not implemented.
2. **H700 monotonic service:** `h700_arch_timer_init()` reads CNTVCT/CNTFRQ and publishes monotonic milliseconds through `h700_time_service_v1_t`. It does not program a compare register, register an IRQ, or satisfy the LK scheduler ABI. Even this read path remains gated on BL31→BL33 access/permission evidence.
3. **Wall-clock RTC:** newlib `_gettimeofday()` requires a real RTC provider. Monotonic milliseconds must not be converted into fabricated Unix time.

No H700 periodic timer, PPI/GIC interrupt path, or RTC provider is qualified. Do not import the MTK GPT/GIC implementation, use a fake successful timer callback, or infer interrupt ownership from Linux's later timer observations.

## Storage/VFS installation boundary

The existing read-only storage chain is implemented and host-regression tested: SDC0 setup/card identification → CMD17 block reads → GPT → FAT16/FAT32/exFAT read-only mount → Libretro VFS v3 backend. The backend installer has an idempotent process-lifetime context contract and host tests.

However:
- the storage/MMC objects are not yet selected by the H700 target object list as a complete runtime provider;
- no board-owned `H700RuntimeServicesV1` instance points at the backend;
- `target_init()` does not install it;
- SDC0 PIO/CCU/APB1/MMC access is not hardware-qualified;
- writes, flush, rename and persistent-save semantics are not implemented/authorized.

The VFS installer must run before the static core opener. The newlib adapter must also be installed before `retro_init()`; it is not currently represented in `H700RuntimeServicesV1`.

## Minimal dependency graph and disposition

| Stage | Required provider/action | Current status |
|---|---|---|
| Before `timer_init()` | H700 early monotonic source plus LK periodic timer/GIC/PPI implementation | **Missing / hardware-gated** |
| Before heap use | Approved LK memory layout and verified allocator ownership | **Not approved** |
| After `heap_init()` | Post-heap phase mark and meaningful heap readiness | Partial; host contract exists |
| Before runtime construction | Single-core-active proof or SMP-safe allocator/input/VFS synchronization | **Unresolved; CPU1–CPU3 UNKNOWN** |
| Before core open | Console/fatal callbacks and newlib installer; RTC only if wall-clock requested | **Missing providers** |
| Before core open | Persistent runtime descriptor with valid time/input/VFS tables; idempotent VFS install | ABI and Rust ordering exist; board descriptor absent |
| Before core open | Qualified SDC0 backend if ROM/BIOS VFS is required | Host implementation exists; target hardware access not qualified |
| Core open | mGBA static core init/load/run | Link probe exists; runtime execution not qualified |

## Next safe engineering steps

1. Continue source-only audit of the pinned LK startup and exact selected object graph; keep the production memory gate unchanged.
2. Define the H700 early platform timer design only after source evidence for BL33 timer access, GIC ownership, PPI selection and interrupt semantics is available. Until then, do not claim normal LK scheduler startup is runnable.
3. Specify a versioned board-owned runtime descriptor and installation function, but do not call it from target init while required providers are absent.
4. Add a distinct newlib-install stage to the runtime bootstrap contract (or an explicitly ordered board pre-core step); require real callbacks and fail closed.
5. Keep SDC0/VFS target installation separate from host validation and from media write support.
6. Keep CPU1–CPU3 UNKNOWN; do not enable SMP or shared allocator/VFS concurrency based on Linux runtime topology.

## Verification and safety boundary

The pinned-source audit script verifies the upstream call order and declared timer ABI. H700 Boot Audit #2072 (run `46227523769`) passed its host-tools and Windows PowerShell jobs on branch head `586e8e17ba0389f491c3a3c623b864c5f261707d`; that workflow does not execute this full runtime integration or qualify hardware.

No device code was executed. No timer/GIC/RTC/MMIO/SMC/PSCI access, firmware write, TF/Boot0/TOC1 write, payload execution or hardware application was performed.

Safety gates remain:
- `H700_MEMORY_LAYOUT_APPROVED=false`
- `candidate_eligible=false`
- `hardware_qualified=false`
- `hardware_applied=0`


## Additional selected-object review: weak generic lifecycle fallbacks

The pinned generic sources were inspected directly at the exact LK revision:

- `platform/init.c` supplies weak, empty defaults for `platform_early_init()`, `platform_init()`, `display_init()`, `display_shutdown()`, and `platform_init_mmu_mappings()`.
- The H700 platform object list does not currently select an H700 `platform.c` or equivalent implementation overriding the early/platform lifecycle functions. The generic weak functions therefore remain the selected behavior unless another selected object supplies a strong override; the current H700 target init does not.
- `target/target_display.c` contains weak no-op display hooks (`mdp_lcdc_config()`, `lvds_on()`, `mdp_lcdc_on()`, `mdp_lcdc_off()`). This is not an H700 panel/display driver.
- `dev/dev.c::dev_init()` is empty. The H700 overlay excludes the MTK video/LCM/GIC/modem modules and logo rules, while retaining generic `dev.o`; retaining this object does not initialize hardware.
- Thus the H700 graph currently has no real early platform bring-up, no real `platform_init()`, and no display/device initialization provider. The weak fallbacks allow source/link shape but do not establish a usable board runtime. In particular, adding only a periodic timer implementation would not close the platform bootstrap contract.

These are source-level facts about the pinned tree and selected H700 make rules. They do not authorize implementing arbitrary register writes: required clock, UART, GIC, display, memory and interrupt ownership evidence must be established independently before any provider is added.


## Selected H700 LK object graph: lifecycle-provider proof

The current selected make fragments were compared with the pinned LK generic rules and overlay:

- `platform/h700/rules.mk` selects debug, policy/runtime helpers, memory/abort diagnostic helpers and display-refresh policy objects. It does **not** select `platform.o`, `init.o`, `timer.o`, or `gic.o`; it contains no H700 lifecycle/timer/GIC implementation.
- Pinned LK `platform/rules.mk` selects the generic `platform/init.o`, whose weak lifecycle functions are empty. No selected H700 strong definition replaces `platform_early_init()` or `platform_init()`.
- `target/rg34xx_h700/rules.mk` selects only `target/rg34xx_h700/init.o` for target lifecycle calls. It intentionally does not select generic `target/init.o`; its memory-layout make guard remains closed unless separately approved.
- The H700 overlay removes the MTK `dev/gic` module from `dev/rules.mk`. The upstream MTK GIC driver depends on MTK register-base/IRQ APIs and is not a generic H700 GIC implementation.
- `scripts/build-h700-objects.sh` compiles individual freestanding source files and checks object architecture. It does not invoke LK make, produce a complete selected object graph, or perform a full LK link. Its successful result must not be described as full HAL/LK compile or link success.
- Several H700 SDC0 source files contain clock/PIO register operations, but they are not selected by `platform/h700/rules.mk` as an initialized board service and their callbacks require qualified MMIO mappings and access rights. Their existence or standalone compile does not supply platform early init, GIC, or scheduler timer.

The timer prerequisite audit script now asserts these selected-object boundaries directly against the checked-out repository files. The assertions are source-shape regression guards, not a substitute for an actual LK make database/object manifest. A future complete-object-graph audit should capture `make -pn`/verbose build output from the pinned source with the H700 overlay, but it must preserve the closed memory-layout gate and must not attempt a final target link using guessed addresses.
