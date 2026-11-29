# RG34XX H700 SMP and CPU-frequency evidence audit — 2026-11-29

## Evidence source

Read-only runtime inventory uploaded on the `reports` branch:

`reports/rg34xx-inventory-20261128-2356-bootfmt/cpu-power-runtime.txt`

The source is a Linux runtime capture from the RG34XX. It is not a BL31-to-BL33 handoff trace and does not show CPU state while LK is executing.

## Confirmed observations

- Linux reports `possible=0-3`, `present=0-3`, and `online=0-3`: all four H700 CPU logical IDs are online in the captured Linux session.
- The only exposed cpufreq policy in the report has `affected_cpus=0 1 2 3` and `related_cpus=0 1 2 3`.
- The policy driver is `cpufreq-dt`; governor is `schedutil`.
- The captured frequency table is 480, 720, 936, 1008, 1104, 1200, 1320, 1416 and 1512 MHz; captured `scaling_cur_freq`/`cpuinfo_cur_freq` are 1320 MHz. These are runtime observations, not fixed hardware guarantees.

## What this proves — and does not prove

It proves the RG34XX's normal Linux configuration brings all four cores online and manages them through one shared cpufreq policy. It is therefore unsafe to assume the hardware is inherently single-core or that per-core DVFS requests are supported.

It does **not** prove that CPU1–CPU3 are executing at the instant BL31 hands off to the proposed AArch32 BL33, nor that they remain parked during an LK-only boot. Linux may have brought them online later through PSCI. Conversely, Linux's four-online state means the project cannot use a vague "the other cores are probably off" assumption as allocator or scheduler justification.

No BL31 PSCI trace, per-core BL33 entry snapshot, or LK runtime rendezvous evidence is included in this capture. The single-core-active gate remains closed.

## Consequences for Linkslot-Pico

1. Keep the LK heap adapter and Rust global allocator disabled for runtime startup until CPU1–CPU3 parking is proven for the entire LK lifetime, or a real SMP-safe allocator/lock is implemented and tested.
2. Treat H700 DVFS as a cluster/shared-policy service unless further SoC evidence demonstrates independently controllable domains. Do not expose per-core frequency controls based only on this Linux policy.
3. Preserve the reported OPP/frequency table as observed platform data, not as an unconditional hard-coded list. Runtime firmware/DT/thermal constraints may alter available states.
4. A future CPU-performance service should model a shared cluster request with policy bounds, arbitration and thermal constraints; the Linkslot UI may offer performance modes, but must not directly write PLL/CCU registers.
5. The next evidence needed is BL31 source/config tracing for secondary-core release/parking and PSCI CPU_ON behavior, plus a non-invasive BL33 per-core handoff snapshot before enabling any scheduler or allocator concurrency.

## Safety boundary

This is analysis of a user-supplied read-only Linux inventory. It does not authorize CPU power-control MMIO, PSCI calls from the candidate, firmware modification, boot-area writes, or a hardware test. No conclusion is made about secure-world ownership or BL31/EL3 timer/GIC access.


## Existing CPU-performance code review

The current H700 CPU-performance policy/service/runtime objects are policy plumbing only: they validate and expose the selected board profile and request state. They do not currently implement a hardware frequency transition or direct PLL/CCU register writes. This is an appropriate boundary for the feasibility phase.

The Linux inventory's single policy affecting CPUs 0–3 is consistent with keeping the future API cluster-scoped. The next implementation should add a platform-owned cluster request provider only after the actual H700 clock/OPP contract, firmware ownership, voltage coupling, thermal limits and safe transition sequence are established. Do not add direct register writes to the Rust frontend or map the Linux OPP list directly into a fixed LK table.


## Pinned LK startup-source cross-check

Pinned source: `TheGammaSqueeze/lk-mt6785@9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`.

- `arch/arm/crt0.S::_start/reset` follows one current-CPU boot path: it records the boot argument, configures the current processor's exception-mode stacks, copies data/clears BSS, and calls `kmain()`. The inspected path contains no MPIDR-based CPU-index gate, no secondary-core parking loop, no PSCI CPU_ON/CPU_OFF handling, and no per-core startup rendezvous.
- Its only explicit SMP-bit manipulation is guarded by `ARM_CPU_CORTEX_A7`; the H700 build targets Cortex-A53, so this code does not establish A53 secondary-core state.
- `kernel/main.c::kmain()` initializes the current LK execution context and starts the generic scheduler/bootstrap threads. It does not establish that CPUs 1–3 are parked. `arch/arm/arch.c` performs current-core cache/MMU/vector/NEON setup and contains no secondary-core parking contract.
- The pinned MTK `platform/mt6785/platform.c` has platform-specific interrupt/timer and multi-cluster cache routines, but this MT6785 implementation is not selected by the H700 overlay and is not valid evidence for the Allwinner H700 secondary-core state. Do not port its register operations.

**Disposition:** the pinned LK startup source supplies no CPU0-only proof. It also does not prove that CPUs 1–3 are executing. The state at BL31→BL33 handoff and throughout LK remains unknown until a matched BL31 source/config audit or a separately authorized read-only per-core handoff observation establishes it. Keep the allocator/newlib CPU0-only gate closed; do not infer a safe single-core runtime from the absence of secondary startup code.
