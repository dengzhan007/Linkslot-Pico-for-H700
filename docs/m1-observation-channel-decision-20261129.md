# M1 first-device-test observation channel decision (2026-11-29)

## Decision summary

No currently reviewed path is approved as an externally observable BL33 proof-of-life channel. The project must not treat a successful host link, a BSS snapshot, or Linux's later peripheral state as proof that a replacement BL33 ran correctly.

## Candidate comparison

| Candidate | Positive evidence | Open qualification | Current disposition |
|---|---|---|---|
| CPU-only snapshot + WFI | Entry snapshot producer is integrated into generated A32 CRT0; host regression checks ordering and ABI; no peripheral MMIO needed | Snapshot is in BSS and has no qualified external reader/return path in the WFI flow | Keep as non-observable control-flow baseline only |
| PI12 power LED | External visual signal; no soldering required if existing LED route is usable; driver changes only PI12 mux/data fields and preserves other bits | APB1 value at BL33 entry, exact H700 SPC decode-port mapping/fuse effect, effective NS access and real pin behavior | Preferred no-solder candidate to qualify; default-off; no speculative writes |
| UART0 | Pinned SPL source/link-map and exact monitor binary show early setup and gate-reuse path; Linux report later confirms UART0/PH0/PH1 | Non-SP board physical PH0/PH1 pad/net/electrical route and UART access at BL33 entry | Secondary candidate; not a dependency until physical/access evidence exists |

## PI12 implementation constraints

The existing driver is intentionally fail-closed:
- `H700_RG34XX_PI12_EARLY_ACCESS_ENABLE` defaults to 0.
- The active path reads/writes only PIO Bank-I MUX1 (+0x124) and DATA (+0x130).
- It preserves unrelated mux/data bits, including PI11, preloads the active-high output latch, then selects GPIO output and checks readback.
- It does not initialize APB1, alter CCU, configure PMIC, or modify CPU/UART clocks.

This limited register footprint does not establish that the PIO bus is clocked or accessible to non-secure BL33. The pinned sun50iw9p1 reference source maps PIO's parent to APB1 candidate 0x03001520, but the reviewed clock path does not prove APB1's handoff value. The exact target monitor attempts SPC setup, but its decode-port mapping and fuse-dependent effectiveness remain unknown. Do not enable the driver or add guessed APB1/SPC writes until those facts are closed.

## UART0 implementation constraints

The exact monitor binary contains a path that detects an already-enabled UART gate and reuses its base without reprogramming the UART. The pinned SPL source/build evidence supports early UART0 setup. However, this does not prove the exact target's physical test-pad route or the BL33-entry access state. The FCC common-PCB declaration and SP reference board are corroboration, not a traceable PH0/PH1-to-pad map for the specific non-SP board. Do not use an assumed pad or solder location.

## Required acceptance gates before any device payload

1. **Artifact gate:** matched A32 entry, header, 32 KiB loader extent, full production ELF/map, and native-builder pairing; all outputs remain non-installable until separately reviewed.
2. **Memory gate:** a source-backed BL33-only runtime allocation with stack/BSS/page-table/heap boundaries and complete owner/lifetime exclusions. Linux's post-boot free ranges and the BaseOS 1 MiB staging arena are not authorization.
3. **Observation gate:** one channel must have source/binary-backed handoff permissions and a traceable physical observation route. CPU-only BSS without a reader does not satisfy this.
4. **Execution gate:** separate explicit user authorization after static review. This document does not grant permission for payload execution, MMIO, fuse/SID access, RTC/WDT, or storage writes.

## CI evidence

At the time of this note:
- H700 boot audit runs #46214189631 and #46214197009 completed successfully on host CI.
- Full Linkslot LK Rust feasibility run #46209136590 completed successfully.
- These results validate host-side tests only. They do not close any device access, memory, package, or hardware qualification gate.

## Current safety state

- `H700_MEMORY_LAYOUT_APPROVED=false`
- `hardware_applied=0`
- `candidate_eligible=false`
- `hardware_qualified=false`
- PI12 early MMIO default-off
- CPU0-only runtime policy retained
