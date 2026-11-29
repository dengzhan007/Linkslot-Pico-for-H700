# H700 pre-core newlib bootstrap contract — ABI v2

Date: 2026-11-29

## Problem closed

Before this change, \`slot-lk-runtime::bootstrap()\` validated the aggregate time/input/VFS descriptor, constructed the cooperative input event loop, installed VFS, and opened the static Libretro core. The C newlib adapter existed separately and had no place in the aggregate bootstrap contract. A caller could therefore reach the core opener without proving that newlib's malloc/syscall hooks had been installed.

## ABI v2 changes

The aggregate descriptor is now ABI version 2 and carries a required \`h700_newlib_service_v1_t\` installer table:

- C header: \`platform/h700/runtime/newlib_service.h\`
- Aggregate C descriptor: \`platform/h700/runtime/runtime_services.h\` (\`h700_runtime_services_v2_t\`)
- Rust descriptor: \`H700RuntimeServicesV2\`
- C bridge: \`h700_newlib_service_install()\` in \`lk_bindings.c\`

The Rust bootstrap rejects mismatched/undersized newlib tables and missing installers. It constructs the validated time/input event loop, invokes the newlib installer, installs VFS, and only then calls the static core opener. A newlib failure prevents VFS installation and core open; a VFS failure prevents core open.

## Fail-closed allocator preconditions

\`h700_newlib_install_lk_bindings()\` now checks both:
1. \`h700_platform_heap_ready()\` — the normal post-\`heap_init()\` readiness marker and non-empty LK heap;
2. \`h700_platform_single_cpu_active()\` — the platform's explicit CPU0-only allocator ownership proof.

If either is false, installation returns \`EBUSY\` and the service callback returns false. The adapter continues to deny allocations unless its runtime \`heap_ready\` and \`single_cpu_active\` callbacks remain true.

The generic installer is idempotent for the exact same callback table, allowing bootstrap retries after a later VFS or core-open failure. A different callback table is rejected with \`EBUSY\`.

## ABI validation

- Rust workspace tests exercise newlib → VFS → core order, each installer failure boundary, invalid service descriptors, and core-open failure behavior.
- C host tests exercise the actual \`lk_bindings.c\` bridge: rejection before heap readiness, rejection before CPU0-only ownership, successful installation after both gates, and idempotent retry.
- The C aggregate ABI probe now asserts ABI v2 structure size and member offsets, including the inserted newlib table, for both AArch32 and AArch64.
- Newlib adapter host regression and AArch32/newlib compile workflow: [run 46253891578](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46253891578). The five C source/test files used by that run were compared by blob SHA with the current branch and are identical.
- Linkslot runtime and AArch32/AArch64 aggregate ABI workflow: [run 46254024921](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46254024921) completed **successfully**. Rust workspace tests, full Linkslot Frontend compile with H700 software renderer/business overlay, CPU Performance QuickRow fail-closed test, and C input/runtime ABI cross-compile all passed.

## Remaining integration blockers

This change closes the ordering contract, not the target provider:
- No board-owned \`H700RuntimeServicesV2\` instance is constructed or passed from \`target_init()\`/application startup.
- \`h700_platform_single_cpu_active()\`, console input/output, RTC wall clock, and fatal/panic providers remain unresolved platform dependencies.
- The LK early scheduler timer/GIC/PPI provider is still missing; normal LK startup cannot be claimed runnable.
- The target LK heap layout and CPU1–CPU3 parked state are not approved/proven.

Do not fabricate callbacks or install the descriptor until those providers are qualified. This is a source/host/CI integration contract only.

## Safety

No target MMIO, timer/GIC/RTC access, SMC/PSCI call, firmware/media write, payload execution, or hardware application occurred. Safety gates remain \`H700_MEMORY_LAYOUT_APPROVED=false\`, \`candidate_eligible=false\`, \`hardware_qualified=false\`, \`hardware_applied=0\`.
