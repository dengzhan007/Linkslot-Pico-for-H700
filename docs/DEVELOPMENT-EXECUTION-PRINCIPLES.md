# Development Execution Principles

**Status:** Active project policy  
**Applies to:** Linkslot-Pico-for-H700 on RG34XX / Allwinner H700  
**Primary objective:** Reach a safe, diagnosable first minimal LK boot as soon as the evidence permits.

## 1. Outcome over activity

A commit, document, audit, or green CI job is not by itself a project milestone. Report progress by identifying which concrete blocker was removed and what new capability is now demonstrated. If no blocker was removed, say so plainly.

Every task must be tied to one of:
- a hard prerequisite for the next milestone;
- a test that reduces a material risk for that milestone; or
- a clearly labelled later-stage feature.

Do not create follow-up audit work merely because another adjacent subsystem could also be investigated.

## 2. First-boot-first milestone sequence

### Milestone A — Minimal LK boot candidate

The immediate goal is a deliberately small, diagnosable LK environment booted from the dedicated TF card. It is not a complete Linkslot product.

Only require components demonstrated to be necessary for this milestone:
- verified boot-chain handoff and BL33 entry contract;
- evidence-backed image placement, DRAM ownership, stack and BSS ranges;
- minimum CPU execution state and exception/vector setup;
- minimum clock and console path needed to observe startup;
- minimal LK startup path with optional subsystems disabled or stubbed only where the LK contract permits;
- bounded failure behavior and a practical recovery/log collection plan.

Do not require full display, audio, input, RTC, cloud, MOD, Web management, emulator cores, or the complete Rust application runtime for Milestone A unless source-level dependency analysis proves one is a hard boot prerequisite.

### Milestone B — Platform runtime

After Milestone A produces repeatable boot evidence, integrate and validate scheduler timer/interrupts, storage/VFS, heap and allocator lifecycle, console, input, display, audio, RTC, and Rust/newlib runtime in dependency order.

### Milestone C — Linkslot product

After the platform runtime is stable, integrate the Linkslot UI, GB/GBC/GBA cores, saves/cloud sync, MOD loading, LAN management, CPU policy controls, and user-facing LED settings.

### Parallel host-only preintegration while Milestone A awaits hardware validation

Milestone A's first real LK execution and repeatable cold-boot evidence remain a hardware gate. They must wait for the user's device-test window and a separately reviewed, explicitly authorized preflight; host evidence must never be presented as a substitute.

This gate does **not** prohibit independent later-stage work that is completely testable on the host. B/C business models, configuration formats, pure state machines, ABI layouts, mocked service logic and cross-compilation may proceed as **host-only preintegration** when they do not assume unverified H700 memory, clocks, interrupts, MMIO or peripheral behavior.

Host-only preintegration:
- does not mark Milestone B or C as started or accepted;
- must remain disconnected from the LK boot path until its runtime dependencies are proven;
- must not add hardware writers or device I/O as a shortcut;
- must have explicit host tests and freestanding target checks where applicable;
- stops at the boundary where implementation would require unverified silicon behavior.

Do not keep expanding Milestone A audits simply because independent B/C source work is available. Keep the A hardware gate stable and advance bounded host-only work in parallel.

## 3. Required/optional/deferred classification

For every newly discovered issue, classify it as:
- **A-blocker:** proven necessary to produce the minimal LK boot candidate;
- **A-risk:** not yet proven necessary, but a material risk that must be bounded before the relevant test;
- **B/C-deferred:** not needed for the first minimal boot.

Only A-blockers may expand Milestone A scope. A-risk items receive a bounded evidence task with a defined stopping condition. B/C items are recorded and deferred; they must not block first boot.

## 4. Audit stopping rule

An audit must answer a specific question and finish with:
1. evidence and exact source/revision;
2. a yes/no/unknown conclusion;
3. whether it is an A-blocker, A-risk, or deferred;
4. the next implementation or verification action;
5. a stopping condition.

Do not recursively expand an audit into unrelated subsystems. Once the required confidence threshold is met, move to implementation or the next milestone.

## 5. CI and progress reporting

- Distinguish source/static checks, host fixtures, cross-compilation, complete target linking, and real-device validation.
- Never describe one category as proof of another.
- A green CI run only closes the checks it actually executed.
- Each progress update must state: current milestone, blockers removed this round, remaining A-blockers, and the next bounded task.
- If the round only corrected an audit/test harness, report it as such rather than claiming platform progress.
- Prefer one integrated, source-driven test over many overlapping documentation-only checks.

## 6. Safety and authorization gates

This policy does not authorize firmware writes, boot-area writes, payload execution, MMIO/SMC/PSCI experiments, or hardware application.

Until separately reviewed and explicitly authorized:
- `H700_MEMORY_LAYOUT_APPROVED=false`
- `candidate_eligible=false`
- `hardware_qualified=false`
- `hardware_applied=0`

**Current exception (2026-12-01):** the user authorized exactly one cold boot of the candidate image `88d6ec75…` on a sacrificial test card. `hardware_applied` is therefore `1` for that artifact only. The authorization is consumed and does not extend to a second cold boot or to any other image; every remaining gate above is still `false`, and the next run needs its own approval.

The absence of eMMC and TF-card bootability do not eliminate the possibility of hardware damage or unrecoverable test states. Any future first-boot test requires a separate preflight covering exact image layout, media identity, recovery procedure, observability, and explicit user approval.

## 7. Decision rule for continuing work

When choosing the next task, ask:

> Does this task directly remove or bound a Milestone A blocker, and can it be completed with a clear pass/fail result?

If not, defer it unless it is independently testable host-only B/C preintegration under section 2, or it prevents a materially unsafe test. Such preintegration must remain disconnected from hardware and does not change milestone status. The project must converge toward a minimal boot candidate, not toward an ever-growing list of audits.
