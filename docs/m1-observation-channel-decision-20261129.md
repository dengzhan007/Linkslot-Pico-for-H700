# M1 first-device-test observation channel decision (2026-11-29)

## Decision summary

No currently reviewed path is approved as an externally observable BL33 proof-of-life channel. The project must not treat a successful host link, a BSS snapshot, or Linux's later peripheral state as proof that a replacement BL33 ran correctly.

## Candidate comparison (superseding status: 2026-11-30)

| Candidate | Positive evidence | Open qualification | Current disposition |
|---|---|---|---|
| CPU-only snapshot + WFI | Entry snapshot producer is integrated into generated A32 CRT0; host regression checks ordering and ABI; no peripheral MMIO needed | Snapshot is in BSS and has no qualified external reader/return path in the WFI flow | Keep as non-observable control-flow baseline only |
| UART0 | Pinned SPL source/link-map and exact monitor binary show early setup and gate-reuse path; public RG34XX Linux capture confirms PH0/PH1 mux to UART0 after Linux startup | Non-SP RG34XX physical PH0/PH1-to-pad/net route, electrical access, BL33-entry SPC/fuse permissions and APB2 clock/divisor continuity | **Primary static candidate, not yet qualified**; no pad location may be inferred from SoC pin names or SP/other-model references |
| PI12 work LED | Exact target DTB labels PI12 as `work_led` | Pinned native SPL panel sequence configures PI14/PI15, not PI12; no matched BL31 evidence of PI12 setup/toggle; original kernel consumer/polarity and BL33 PIO/SPC access unknown | **NO-GO for current Milestone A**; driver stays default-off. PI11 is low-power LED and must not be repurposed |
| USB/DC gadget | H700 SoC has USB 2.0 OTG/Host capability | RG34XX connector/PHY/role route and early BL33 UDC initialization not established; available BaseOS gadget reference is RG40XXV Linux 4.9 implementation | **NO-GO for current Milestone A**; do not port Linux gadget stack into minimal stub |

**Physical-route evidence correction:** public RG34XX Linux pinctrl capture proves only that Linux later muxes PH0/PH1 to UART0; it does not identify a non-SP RG34XX PCB test pad. Search results that describe PH0/PH1 test pads for RG35XXSP are a different model and are explicitly excluded. No traceable non-SP RG34XX PH0/PH1-to-test-pad map has been found. This is not a requirement to disassemble the device; continue only if a precise non-SP board photo/schematic/continuity map or a user-approved read-only observation becomes available.

## PI12 implementation constraints (historical implementation notes; candidate disposition above supersedes earlier preference)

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
