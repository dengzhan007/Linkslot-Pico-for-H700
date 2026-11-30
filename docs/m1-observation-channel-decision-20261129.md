# M1 first-device-test observation channel decision (2026-11-29)

## Decision summary

No currently reviewed path is approved as an externally observable BL33 proof-of-life channel. The project must not treat a successful host link, a BSS snapshot, or Linux's later peripheral state as proof that a replacement BL33 ran correctly.

## Candidate comparison (superseding status: 2026-11-30)

| Candidate | Positive evidence | Open qualification | Current disposition |
|---|---|---|---|
| CPU-only snapshot + WFI | Entry snapshot producer is integrated into generated A32 CRT0; host regression checks ordering and ABI; no peripheral MMIO needed | Snapshot is in BSS and has no qualified external reader/return path in the WFI flow | Keep as non-observable control-flow baseline only |
| UART0 | Exact pinned SPL source/build audit closes PH0/PH1 mux, APB2 OSC24M, UART0 gate/reset and NS16550 24 MHz/115200 divisor setup; exact BL31 binary has gate-reuse path; RG34XX MB V0.2 P3 receive-only capture twice decodes repeatable BaseOS SPL/BL31/Linux text and maps P3 to PH0/TX | BL33-entry live UART access, SPC/fuse effectiveness and clock/divisor continuity remain unproven; no live register readback at BL33 entry | **Board-level TX route PASS; BL33 handoff access A-risk**. P2 is not classified as RX; do not drive it. Keep writer opt-in until remaining gates and per-test authorization close |
| PI12 work LED | Exact target DTB labels PI12 as `work_led` | Pinned native SPL panel sequence configures PI14/PI15, not PI12; no matched BL31 evidence of PI12 setup/toggle; original kernel consumer/polarity and BL33 PIO/SPC access unknown | **NO-GO for current Milestone A**; driver stays default-off. PI11 is low-power LED and must not be repurposed |
| USB/DC gadget | H700 SoC has USB 2.0 OTG/Host capability | RG34XX connector/PHY/role route and early BL33 UDC initialization not established; available BaseOS gadget reference is RG40XXV Linux 4.9 implementation | **NO-GO for current Milestone A**; do not port Linux gadget stack into minimal stub |

**Physical-route evidence correction (superseded by 2026-11-30实机结果):** the exact RG34XX MB V0.2 non-SP board's P3 pad has now been passively captured twice using CH340 RX-only (GND=P1, RX=P3, adapter TX floating, no VCC, 115200 8N1). Both cold boots decode the same SPL→BL31→Linux/BaseOS text; P3 is therefore confirmed as the PH0/UART0 TX board net. P2 produced no decodable TX and is not identified as RX. This closes the physical TX route and adapter repeatability only; it does not establish BL33-entry UART access or authorize payload execution. Do not repeat pad searches or ask for more probing unless a changed board revision/evidence appears.

## PI12 implementation constraints (historical implementation notes; candidate disposition above supersedes earlier preference)

The existing driver is intentionally fail-closed:
- `H700_RG34XX_PI12_EARLY_ACCESS_ENABLE` defaults to 0.
- The active path reads/writes only PIO Bank-I MUX1 (+0x124) and DATA (+0x130).
- It preserves unrelated mux/data bits, including PI11, preloads the active-high output latch, then selects GPIO output and checks readback.
- It does not initialize APB1, alter CCU, configure PMIC, or modify CPU/UART clocks.

This limited register footprint does not establish that the PIO bus is clocked or accessible to non-secure BL33. The pinned sun50iw9p1 reference source maps PIO's parent to APB1 candidate 0x03001520, but the reviewed clock path does not prove APB1's handoff value. The exact target monitor attempts SPC setup, but its decode-port mapping and fuse-dependent effectiveness remain unknown. Do not enable the driver or add guessed APB1/SPC writes until those facts are closed.

## UART0 implementation constraints

The physical observation route is now P3=PH0/TX on the exact RG34XX MB V0.2 non-SP board and has passed two cold-boot text captures. The pinned SPL source audit closes the source-level clock/gate/reset/pinmux/divisor setup, and the exact monitor binary's reuse path is host-emulated with synthetic SPL-derived state. Remaining gap is specifically BL33-entry live UART accessibility: no physical CCU/APB2/UART/PIO/SPC readback proves the gate, clock, divisor and non-secure permission remain valid at ERET. Keep the writer opt-in; do not rewrite clock/reset/pinmux or assume P2 is RX.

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
