# T1 — LK production-image qualification gap (2026-11-29)

> **Scope clarification (2026-11-29):** This audit concerns the *full normal LK production runtime* and its complete object graph. It is **not** a Milestone A prerequisite. Milestone A uses the reduced no-heap `H700_MINIMAL_BOOT` path, whose host link with real pinned CRT0, exception vectors, H700 board hook and `arch_disable_ints` is already closed. Full LK object compilation/link qualification is B-deferred; the remaining A blocker is the minimal BL33 raw-to-native SPL/firmware package pairing.

## Scope reviewed

Reviewed the current feasibility branch at HEAD `ccf6d96d6085a37b4ea08c1556fecf8f791dbfe6`, including:

- `scripts/apply-h700-lk-overlay.py`
- `scripts/test-h700-lk-overlay.py`
- `scripts/audit-lk-bl33-layout.py`
- `scripts/test-h700-bl33-entry-snapshot.sh`
- `docs/m1-bl33-diagnostic.md`
- `.github/workflows/linkslot-lk-rust-feasibility.yml`

The pinned upstream LK source remains `TheGammaSqueeze/lk-mt6785@9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`.

## Confirmed source/host evidence

1. The overlay generator patches the pinned `arch/arm/crt0.S` and preserves the incoming A32 CPSR, SP, LR and r4 in unbanked r5/r6/r7 plus r4 before writing VBAR or changing the startup stack/mode.
2. The patched CRT0 publishes those four values into `h700_bl33_entry_snapshot` after the BSS clear loop and before `kmain`; the five-word ABI writes the magic word last.
3. The overlay regression checks the source ordering and compiles/links the patched CRT0, exception vectors, H700 Data Abort recovery objects and minimal stubs with an AArch32 cross-toolchain. It also checks exception recovery/fail-stop source contracts.
4. The separate LK layout probe compiles the pinned CRT0/vector objects with minimal C stubs, links a disposable layout ELF, and checks vector placement, branch target, header reservation, early stack, translation table and snapshot non-overlap.
5. The workflow audits the resulting disposable ELF/map artifacts and labels the stub-overlay profile separately. The snapshot host test manually populates the ABI structure; it does not exercise the actual CRT0 producer at runtime.

## Qualification gap

These checks are useful and should be retained, but they are not a full production LK build. The current evidence does not yet establish all of the following as one matched artifact chain:

- the complete H700 LK target object graph and final production ELF;
- final linked CRT0/vector/snapshot addresses in that production ELF;
- final production linker map and section/BSS/stack/page-table ownership;
- the exact 32 KiB BL33 loader input produced from that ELF;
- header/template pairing and the native builder's regenerated firmware FNV/size constants;
- the matching SPL and Boot0/capsule package generated from those constants.

Do not describe the existing minimal-stub ELF as a full LK image, bootable payload, or M1 candidate. It remains host-only layout/control-flow evidence.

## Milestone B next work order (deferred)

1. When normal LK runtime work begins, enumerate the complete selected object graph and compile every translation unit with the exact pinned toolchain.
2. Produce a machine-readable per-object undefined-symbol inventory; classify H700 providers, removable MTK dependencies, generic LK runtime requirements and unsupported features.
3. Resolve scheduler/timer/GIC and other normal-runtime dependencies without speculative hardware providers.
4. Only then link and audit the full normal LK production ELF/map/raw. Keep all outputs `NON-INSTALLABLE / NOT FOR DEVICE` until memory ownership and all separate safety gates are reviewed.

## Safety state

This work is static/host-only. No payload execution, MMIO/SMC/HVC, PMIC/TWI/RTC/WDT access, TF/Boot0/TOC1 write, firmware flash, or device-side operation was performed or authorized. Keep:

- `H700_MEMORY_LAYOUT_APPROVED=false`
- `hardware_applied=0`
- `candidate_eligible=false`
- `hardware_qualified=false`

The unresolved PI12 APB1/SPC access gate is independent of the production LK link gap and remains default-off.

## Additional fail-closed build-gate finding

The current `target/rg34xx_h700/rules.mk` refuses a normal LK target build unless all three operator-supplied values are present and valid: `H700_MEMORY_LAYOUT_APPROVED=yes`, `H700_MEMBASE`, and `H700_MEMSIZE`. The project guard tests this refusal behavior and only dry-runs the generated linker-script target; it deliberately does not create build output. This is correct and must remain fail-closed.

The separate layout probe's `0x4a000000` base and `0x4a0e0000` ceiling are test-fixture parameters and a researched upper bound, not an approved allocation. Do not pass guessed values merely to force a production link. The full production build is therefore gated not only by unresolved LK module dependencies, but also by the independent memory-ownership approval. Until a board-level memory map proves a BL33-slot-only runtime layout and its overlap/lifetime constraints, the production linker script must remain blocked.
