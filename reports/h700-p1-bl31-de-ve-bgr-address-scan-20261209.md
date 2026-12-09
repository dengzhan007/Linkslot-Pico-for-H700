# Matched RG34XX BL31: targeted DE/VE BGR address-generation scan (2026-12-09)

## Scope and pinned input

This is a read-only follow-up to the matched stock BL33 / vendor BL31 SRAM-C trace. It tests whether the matched vendor BL31 contains obvious instruction-level references to the DE/VE bus-gate/reset registers, including common immediate address-generation forms.

- Input: `reports/rg34xx-inventory-20261128-2356-bootfmt/toc1-extracted/items/monitor.bin`
- Size: 107,216 bytes
- SHA-256 (previously pinned in the matched BL31 audit): `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`
- Runtime image base used by the existing disassembly: `0x48000000`
- Target reference addresses: DE BGR `0x0300160c`; VE BGR `0x0300169c`
- Register interpretation remains H616-family reference only; no H700 TRM/live readback is available.

No device access, MMIO, firmware modification, build, or payload execution occurred.

## Checks performed

The binary was decoded as little-endian AArch64 words at 4-byte instruction alignment. Targeted checks covered:

1. Exact 32-bit and 64-bit literal occurrences for `0x0300160c`, `0x0300169c`, `0x03001600`, and relevant CCU/SYS_CFG base candidates.
2. MOVZ/MOVK immediate construction for low halves `0x160c`, `0x169c`, `0x060c`, and `0x069c`, including pairing with `0x0300 << 16`.
3. ADD-immediate candidates for offsets `0x60c` / `0x69c` (including shifted-immediate equivalents).
4. Unsigned-immediate LDR/STR candidates whose scaled offsets equal `0x60c` or `0x69c`.
5. Context around the only matched `MOVZ x0,#0x1000; MOVK x0,#0x300,LSL#16` sequence and the nearby `0x03001a78` construction.

## Findings

- No exact target BGR address constant was found in the aligned instruction words or as a full-width literal in the binary.
- No MOVZ/MOVK sequence constructing `0x0300160c` or `0x0300169c` was found.
- No ADD-immediate or unsigned-immediate LDR/STR encoding directly expressing offsets `0x60c` or `0x69c` was found.
- The apparent `0x069c` hits at `0x4800d96c` and `0x4800db24` are not MMIO references: each is `MOVZ x3,#0x69c`, paired shortly afterwards with `MOVK x3,#0x480,LSL#16`, constructing an image-RAM pointer in the `0x4800069c` range.
- A separate sequence at `0x480017d8–0x480017e0` constructs `0x03001000` and reads `[x0]`; a nearby sequence constructs `0x03001a78`. The inspected instructions do not form either target BGR address or a `+0x60c/+0x69c` access.
- These negative findings are limited to the enumerated instruction forms. They do not rule out register addresses obtained from data tables, pointer arguments, indexed/register-offset accesses, helper routines, or indirect writes.

## Conclusion

**No direct DE/VE BGR programming sequence has been identified in this targeted BL31 scan.** This is not proof that BL31 never programs the gates. The previous SYS_CFG selector sequences at `0x480018c4/0x480018cc`, `0x480018e8/0x480018ec`, and `0x48001c2c/0x48001c30` remain independently established instruction-level stores; their call paths and execution conditions are a separate question.

The safe project conclusion is unchanged:

- Do not infer DE/VE gate state from the presence of SYS_CFG SRAM selector writes.
- Do not infer that the direct-SPL candidate has inherited stock BL31 gate setup.
- Keep SRAM-C ownership, gate/reset state, and paint/canary authorization **unknown / blocked** until table-driven and indirect paths are traced and H700-specific semantics are established.

## Reproducibility note

This was a targeted decoder-assisted scan, not a complete control-flow disassembly or formal proof of absence. The local-agent BL33 descriptor-consumer audit and the independent BL31 SYS_CFG call-graph audit should be reconciled with this report before updating the P1 gate.
