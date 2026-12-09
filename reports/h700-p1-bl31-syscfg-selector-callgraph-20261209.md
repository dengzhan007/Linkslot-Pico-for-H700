# RG34XX matched vendor BL31 — SYS_CFG SRAM selector call-path trace (2026-12-09)

## Scope and pinned input

Read-only static trace of the exact matched vendor BL31 monitor image.

- Input: `reports/rg34xx-inventory-20261128-2356-bootfmt/toc1-extracted/items/monitor.bin`
- Size: 107,216 bytes
- SHA-256: `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`
- Image base: `0x48000000`
- ISA: AArch64, little-endian
- No hardware, MMIO, device, TF-card, firmware, build, or payload operation.

This report traces the three previously identified SYS_CFG selector sequences. It distinguishes direct call edges from data-table references and runtime-service registration; it does not assume H616 mux semantics are H700-confirmed.

## 1. Selector writes and direct callers

| Sequence | Instructions | Direct caller | Immediate control-flow context |
|---|---|---|---|
| Set selectors | `0x480018b4`–`0x480018cc`: `0x03000000 <- 1`, `0x03000004 <- 0x01000000` | `0x48002998 -> 0x48001790` | Caller is within function `0x48002878`; after the helper, caller branches to `0x48002eb8` |
| Clear selectors | `0x480018e4`–`0x480018ec`: `0x03000000 <- 0`, `0x03000004 <- 0` | `0x48002858 -> 0x480018d8` | Caller is within function `0x480026c4`, after calls to `0x48002f9c` and `0x48002c78`; it then branches to `0x48002680` |
| Set selectors (second path) | `0x48001c20`–`0x48001c30`: `0x03000000 <- 1`, `0x03000004 <- 0x01000000` | `0x48002440 -> 0x48001b74` | Wrapper `0x48002438` is called from SMC handler `0x480035d0` at `0x48003844` |

All three instruction sequences are direct, static evidence of writes to the two SYS_CFG words. They do not prove the selected SRAM owner on H700: the meaning of bit 0 / bit 24 remains H616-reference-only until H700-specific semantics are confirmed.

## 2. First set path: function pointer in unresolved data block

Call chain established:

`0x48002998 (BL) -> 0x48001790`

The call site is inside the function beginning at `0x48002878`. After `0x48001790` returns, control reaches the caller's common exit path at `0x48002eb8`.

The exact function address `0x48002878` also appears as a 64-bit function pointer at monitor file offset `0x16610` (runtime address `0x48016610`). A nearby pointer block at `0x480165f8` contains several other code pointers, including:

- `0x48002680` at file offset `0x16618`
- `0x480026c4` at file offset `0x16620`
- `0x480025a0`, `0x48002574`, `0x48002544`, and other callbacks

The adjacent strings include `ERROR: Sunxi System Reset` and `Sunxi System Reset: operation not handled.` This makes a reset/operation callback table one possible interpretation, but it is not established. A full-image exact-value scan found no pointer to the block base and no code reference to the listed callback values; the targeted ADRP/ADD scan also found no code reference to this block. The consumer/registration path is therefore unresolved, and the block could be metadata or an unconsumed/orphaned pointer cluster. Do not promote adjacency to the reset strings into proof of a reset path.

**Classification:** instruction-level write; direct caller established; one code-pointer value present in an unresolved data block; data-block consumer / top-level trigger unresolved. No evidence that normal cold-boot initialization must call it.

## 3. Clear path: function pointer in the same unresolved data block

Call chain established:

`0x48002858 (BL) -> 0x480018d8`

The call is inside function `0x480026c4`. Immediately before it, that function calls `0x48002f9c` and `0x48002c78`; after it, the function restores its saved registers and tail-branches to `0x48002680`.

The exact function address `0x480026c4` is also present as a 64-bit code-pointer value at file offset `0x16620`, adjacent to the pointer to `0x48002680` and other code-pointer values. As with the first path, the block's consumer is not established; no code reference to the block base or exact function-pointer values was found. The fact that this function clears the same two words is instruction-level evidence; whether it is a suspend/resume cleanup, reset transition, or another operation remains unresolved.

**Classification:** instruction-level clear; direct caller established; one code-pointer value present in an unresolved data block; lifecycle classification unresolved.

## 4. Second set path: registered ARM SMC runtime service

This path has a stronger entry-chain result.

- At file offset `0x18c98`, a runtime-service descriptor contains a pointer to the string `arm_svc`.
- At file offset `0x18ca8`, the descriptor contains handler pointer `0x480035d0`.
- The AArch64 handler at `0x480035d0` dispatches on the incoming 32-bit SMC function ID.
- Its compare/branch sequence at `0x480037f8`–`0x48003838` selects the `0x8000ff14` case: after comparing against `0x8000ff11`, it adds 3 and requires equality with `0x8000ff14`.
- The selected branch at `0x48003844` calls wrapper `0x48002438`.
- Wrapper `0x48002438` calls `0x48001b74`, which performs the second selector-set sequence at `0x48001c20`–`0x48001c30`.

Therefore the second set path is **not a direct BL31 cold-boot initialization path**; it is reachable through the registered `arm_svc` runtime SMC handler when the incoming FID equals `0x8000ff14` and the handler's dispatch checks pass. A separate BL33 trace now confirms that stock U-Boot contains a real client stub for this FID and that one caller is present in a function-pointer array passed to a generic initcall runner. The top-level invocation path for that runner remains unresolved, so a cold-boot U-Boot call is plausible but not proven. See [BL33 SMC FID 0x8000ff14 initcall trace](h700-p1-bl33-smc-ff14-initcall-trace-20261209.md). This remains static evidence only; no runtime SMC invocation was observed.

**Classification:** descriptor-to-handler registration and SMC-FID dispatch are statically established; runtime invocation is not observed.

## 5. Cold boot vs PSCI suspend/resume vs alternate paths

| Path | Evidence | Classification |
|---|---|---|
| `0x48001790` set path via `0x48002878` | Direct call edge; callback pointer at `0x48016610`; adjacent reset-related strings; table consumer not found | Likely operation callback, exact trigger unknown; not proven cold boot or PSCI |
| `0x480018d8` clear path via `0x480026c4` | Direct call edge; callback pointer at `0x48016620`; table consumer not found | Lifecycle unknown; cannot label suspend/resume without the dispatcher |
| `0x48001b74` set path via `0x48002438` | Registered `arm_svc` handler `0x480035d0`; FID `0x8000ff14` dispatch | Runtime SMC service path; not normal cold-boot setup |

No call path from the BL31 reset/entry path to either operation-table callback was established. Conversely, because the operation table's consumer is unresolved, the static analysis does not prove those callbacks are never reached during boot. No path was conclusively classified as a PSCI suspend/resume callback in this pass.

## 6. Implications for direct-SPL

- Direct-SPL bypasses the matched stock BL31 runtime-service registration and therefore does not inherit the `arm_svc` SMC path described in §4.
- Direct-SPL also bypasses any BL31-only operation-table callbacks **if** their consumer is indeed in BL31; however, that consumer and lifecycle are not closed here.
- The selector values after direct-SPL remain unknown. No assumption of CPU ownership is valid.
- Do not add SYS_CFG writes to direct-SPL based on this trace. Do not infer H700 mux semantics from H616 references.
- No SRAM-C paint/canary, DMA, allocator, payload execution, or hardware write is authorized by these findings.

## 7. Required next static-analysis closure

1. Resolve the pointer block at `0x480165f8`: find the section/registration metadata or consumer that iterates it; determine whether it is reset ops, PM ops, or another operation list.
2. Trace the top-level call/indirect dispatch that reaches functions `0x48002878` and `0x480026c4`.
3. Only after that, classify whether the set/clear pair is cold-reset, warm-reset, suspend/resume, or another transition.
4. BL33-side analysis now confirms a client stub and an initcall-list entry that reaches SMC FID `0x8000ff14`; resolve the top-level entry path to wrapper `0x4a00f2fc` / block `0x4a000f8c`, determine whether that initcall sequence is part of normal cold boot, and inspect the static assignments to argument global `0x4a09d05c`. No device-side SMC invocation has been observed.
5. Keep H700 SRAM-C mux/gate semantics unresolved pending H700-specific evidence.

## 8. Evidence limits

The trace is based on instruction-level disassembly, direct branch/call xrefs, and literal pointer matches. It is not dynamic execution. The pointer block is not treated as a proven dispatch table merely because it contains code addresses. Full-image exact-value and targeted ADRP/ADD scans found no reference to its base or these function-pointer values. The adjacent reset-related strings are supporting context only, not a call edge. No claim is made that the BL31 cold-boot path necessarily executes any of the three selector sequences.
