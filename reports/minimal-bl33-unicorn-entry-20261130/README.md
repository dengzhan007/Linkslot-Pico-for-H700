# Minimal H700 BL33 entry — Unicorn execution audit

**Date:** 2026-11-30  
**Project branch:** `porting/linkslot-1.0.45-feasibility`  
**Linkslot CI:** [H700 minimal LK link regression #18](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46342095491)  
**Code commit:** `29b03222ec73626776b3c1649bd90344d61d77c7` (the follow-up report-only digest commit is `f52df955ca7185f50cdbfabc268dc8c71a94fef5`)  
**Artifact:** [#15342138906](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46341851889/artifacts/15342138906)

## Result

`HOST_UNICORN_MINIMAL_ENTRY_PASS`

| Field | Result |
|---|---|
| Execution | `_start → lk_bl33_entry → kmain → h700_minimal_boot → _dputs → platform_halt` |
| Raw image | 6,252 bytes |
| Raw SHA-256 | `7fcbfd7630595122dbaccc2b0dfb83c35763b64c24684d2ac5f5825927c6feb3` |
| Link base | `0x4a000000` |
| Reserved loader extent checked | 32,768 bytes |
| Entry CPSR seeded | `0x1d3` |
| Expected symbol hits | Each of six symbols hit exactly once |
| External memory/MMIO accesses | 0 |
| Installable / bootable / hardware qualified | `false / false / false` |
| Device I/O performed | `false` |

The runner executes the linked raw image in a Unicorn AArch32 ARM emulator with only the 32 KiB loader window mapped. Any out-of-window memory read/write or MMIO attempt fails the test. The default H700 debug backend is silent and the board hook halts after emitting the marker through `_dputs`.

## Bug found and corrected

The first emulation attempt stopped at PC `0x4a001074` and attempted to read `0x49fffffc`. The overlay had inserted an extra `ldr r1, =(.Laddr - _start)` after `mov r0, pc` but retained the old ARM PC+8 distance. This shifted `.Laddr` by one word, producing a 4-byte self-relocation error.

Linkslot overlay patch now uses `adr r0, .Laddr` to compute the exact label address, then subtracts `.Laddr - _start`. A source regression asserts this sequence; the complete Unicorn path now reaches `platform_halt`.

## Scope and limits

- This is a host-side execution proof of the linked minimal path, not a physical boot test.
- The emulator does not execute BL31 ERET; it seeds `CPSR=0x1d3` from the independently audited BL31→BL33 handoff.
- No real MMU/cache coherence, DMA, SPC/fuse, peripheral clocks, pads, UART, PI12 or silicon behavior is modeled.
- The debug backend remains silent, so this is not externally observable proof-of-life.
- The 6,252-byte raw has not yet been paired through the pinned native/SPL/capsule builder. The prior 6,248-byte stub raw pairing is not evidence for this raw.
- No BaseOS `main` changes, device I/O, TF/Boot0/TOC1 writes, firmware installation or target payload execution occurred.

**Classification:** host-only control-flow audit PASS; package/native pairing OPEN; external observation OPEN; memory/install/hardware gates remain closed.
