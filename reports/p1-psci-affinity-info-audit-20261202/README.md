# P1 matched-BL31 PSCI AFFINITY_INFO CPU-state path audit

Date: 2026-12-02
Target: RG34XX non-SP / Allwinner H700
Scope: host-only static analysis of the captured vendor monitor. No device SMC, MMIO, register access, payload execution, or boot-media write was performed.

## Inputs and CI

- Matched monitor: 107,216 bytes
- Monitor SHA-256: `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`
- Workflow: [H700 boot audit tools #614](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46844534953), success
- Artifact: [rg34xx-bl31-static-audit #15586280716](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46844534953/artifacts/15586280716)
- The workflow pins the fast-call dispatch byte, branch targets, argument remapping, the complete helper through its `RET`, register-operation instruction words, and core-index address arithmetic.

## FID and dispatch

The matched binary dispatches SMC64 function ID `0xC4000004`, the standard PSCI `AFFINITY_INFO` FID, through:

1. Common SMC dispatcher at `0x4800989c` selects the SMC64 fast-call path.
2. The 32-bit index expression `FID + 0x3bffffff` wraps to table index `3`.
3. Fast-call table at `0x48017f58`, byte index `3`, contains `0x04`.
4. Table dispatch resolves to `0x48009980`, which calls handler `0x480097e0`.
5. SMC ABI arguments are target affinity in `X1` and lowest affinity level in `X2`; the common dispatcher remaps them to handler-entry `X0` and `X1`.
6. On a valid affinity request, the handler extracts MPIDR `Aff0` with `UXTB` at `0x4800982c`, then calls `0x480029b8`, which branches to helper `0x48002eb8`.

## Helper behavior

The full matched helper spans `[0x48002eb8, 0x48002f9c)` and ends with `RET` at `0x48002f98`.

It first polls `C0_CPU_STATUS` at `0x09010080` until the selected status bit is set, using mask `1 << (Aff0 + 0x10)`. It then calls a selector helper at `0x48002d18` and chooses one of two paths:

### Path A

- Reads `DBG_REG0` at `0x090100c0`, clears the bit selected by `1 << Aff0`, and writes it back (`0x48002efc`–`0x48002f04`).
- Reads AON clamp-side word `0x07000444`, ORs the selected core bit, and writes it back (`0x48002f10`–`0x48002f18`).
- Reads `C0_RST_CTRL` at `0x09010000`, ORs the selected core bit, and writes it back (`0x48002f20`–`0x48002f28`).

### Path B

- Computes `0x09010060 + 4*Aff0`, reads it, clears bit 8, and writes it back (`0x48002f40`–`0x48002f48`).
- Reads `0x07000470 + 4*Aff0`, sets bit 1, and writes it back (`0x48002f58`–`0x48002f60`).
- Reads `0x09010060 + 4*Aff0` again, sets bit 0, and writes it back (`0x48002f64`–`0x48002f6c`).

### Common tail

- Computes `0x70000450 + 4*Aff0`, reads it, and writes `0xff` when the current value is not already `0xff` (`0x48002f80`–`0x48002f90`).

The addresses and read/write/bit operations above are established by the matched binary. Exact H700 field names and electrical/power semantics for `0x09010060 + 4*Aff0`, `0x07000470 + 4*Aff0` and `0x70000450 + 4*Aff0` are not established; they remain unclassified. Do not import H616 field names as if they were H700-qualified.

## P1 interpretation and safety

Although the FID is named `AFFINITY_INFO`, this matched vendor implementation can poll CPU state and modify debug, clamp, reset and per-core control words. **Do not invoke this SMC as a read-only CPU-state probe.** The path is request-driven and callable; no evidence shows it ran during the initial BL31→BL33 handoff.

This audit therefore does not establish whether CPU1–CPU3 were reset, parked or running at BL33 entry. Their state remains `UNKNOWN`. CPU0-only remains an LK policy constraint. `H700_MEMORY_LAYOUT_APPROVED=false`; no scratch or canary is approved.

Related source documents:
- [CPU startup audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/porting/linkslot-1.0.45-feasibility/docs/h700-a53-single-core-startup-audit.md)
- [Current project state](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/porting/linkslot-1.0.45-feasibility/docs/CURRENT-STATE.md)
- [BL33 memory ownership audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/porting/linkslot-1.0.45-feasibility/docs/h700-bl33-memory-ownership.md)

