# RG34XX BL33 — SMC FID 0x8000ff14 initcall-side trace (2026-12-09)

## Scope and pinned input

Read-only follow-up against the exact matched stock BL33 image:

- Input: `reports/rg34xx-inventory-20261128-2356-bootfmt/toc1-extracted/items/u-boot.bin`
- Size: 1,048,576 bytes
- SHA-256: `4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127`
- Load base: `0x4a000000`
- ISA: AArch32, mixed ARM and Thumb-2

No device, MMIO, TF-card, firmware, build, or payload operation occurred.

## 1. BL33 has a real SMC wrapper for FID 0x8000ff14

The Thumb stub at `0x4a03a820` does the following:

1. `movs r3,#0`
2. `mov r1,r0` (preserve the caller's input as SMC arg1)
3. `mov r2,r3` (SMC arg2 = 0)
4. `ldr r0,[pc,#4]`, loading literal `0x8000ff14` at file offset `0x3a82c`
5. Tail-branches to the common SMC veneer at `0x4a072398`

The veneer switches from Thumb to ARM at `0x4a07239c` and branches to `0x4a000b558`. That routine saves registers, executes A32 `SMC #0` at `0x4a000b5c`, and restores registers. This is instruction-level evidence that BL33 contains an executable SMC call stub for FID `0x8000ff14`, not merely a data occurrence of the FID.

## 2. A BL33 initcall entry reaches that stub

The caller chain is:

`0x4a00f1bc` (Thumb function)
→ `BL 0x4a006c48` at `0x4a00f1c2`
→ `BL 0x4a006c3c` at `0x4a006c50`
→ `B.W 0x4a03a820` at `0x4a006c40`
→ `B.W 0x4a072398`
→ `SMC #0` at `0x4a000b5c`.

The helper at `0x4a006c48` first calls `0x4a0027a4`, which reads global `0x4a0000e0`; `CBNZ r0` skips the SMC if this gate is nonzero. If zero, it calls `0x4a006c3c`, which loads a value from global address `0x4a09d05c` and tail-branches to the FID stub. The image's initial words at file offsets `0xe0` and `0x9d05c` are both zero; these are file-initialized values, not runtime readbacks. The SMC wrapper returns zero whether it skips or issues the SMC.

The SMC argument global `0x4a09d05c` is not proven constant: setter wrapper `0x4a008680` stores its input there, and initcall entry `0x4a00f22c` (list index 1) loads `[r9,#0x5c]` and calls that setter at `0x4a00f242`. Additional setter call sites exist at `0x4a008760`, `0x4a00f358`, `0x4a0127e0`, and `0x4a067a6a`. Stores to `[r9,#0x5c]` were also found at `0x4a008732`, `0x4a00ef0c`, and `0x4a067a7e`; the callers/lifecycle of these assignments are not fully closed. Consequently the SMC arg1 at initcall entry `0x4a00f1bc` cannot be inferred as zero from the image's initial word.

Function `0x4a00f1bc` also appears as a Thumb function pointer (`0x4a00f1bd`) at file offset `0x9e648`, the 26th entry (zero-based index 25) in the 33-entry list. The initcall runner must reach this entry after the preceding 25 entries return success.

## 3. The containing pointer array is passed to U-Boot's initcall runner

A pointer array begins at `0x4a09e5e4` (file offset `0x9e5e4`), contains 33 function pointers including `0x4a00f1bd`, and ends with `0xffffffff` at `0x4a09e668`.

The Thumb wrapper at `0x4a00f2fc` loads `0x4a09e5e4` from its literal at file offset `0xf314`, then calls:

- `0x4a064064`: the generic function-list runner. Its code iterates the supplied pointer list and invokes entries indirectly; the adjacent error path references the format string `initcall sequence %p failed at call %p (err=%d)` at `0x4a085d35` via a pointer at file offset `0x640a0`.
- `0x4a068810`: a subsequent helper, not yet semantically identified.

Thus the list is not merely a random collection of function addresses: it is passed to a generic initcall-sequence runner. If this wrapper is invoked, entry `0x4a00f1bc` is among the functions the runner processes (subject to earlier initcall failure/abort behavior).

## 4. The initcall wrapper is reached from the normal post-relocation startup continuation

The earlier interpretation of `0x4a000f8c` as an unreferenced block was incorrect. The image entry at `0x4a000000` branches to `0x4a000640`; that startup block branches to `0x4a000900`, whose early startup path calls `0x4a000f40` at `0x4a00093c`. The startup function at `0x4a000f40` constructs the return continuation explicitly:

- At `0x4a000f78`, `ADD lr,pc,#12` sets LR to `0x4a000f8c`.
- At `0x4a000f7c`, it loads the relocation offset from `[r9,#0x54]`; at `0x4a000f80`, it adds that offset to LR.
- At `0x4a000f84`, it loads the relocation destination from `[r9,#0x38]`, then branches at `0x4a000f88` to `0x4a00136c`.
- The helper at `0x4a00136c` copies the image and applies relocation fixups, then returns through LR. Execution therefore resumes at the relocated continuation corresponding to `0x4a000f8c`.
- That continuation runs its initialization calls and tail-calls `0x4a00f2fc` through the literal function pointer at `0x4a000fcc` (`BX lr` at `0x4a000fbc`).

Consequently, the wrapper that invokes the initcall runner is part of the normal U-Boot entry → early startup → relocation → post-relocation path, not an unreferenced optional block. The table at `0x4a09e5e4` is therefore a normal boot-time initcall sequence in the matched BL33 image.

## 5. Conditional SMC call gate in the initcall entry

The function `0x4a006c48` calls helper `0x4a0027a4` at `0x4a006c4a`. That helper reads the word at global address `0x4a0000e0`; the following `CBNZ r0` at `0x4a006c4e` skips the SMC call if the value is nonzero. If it is zero, `0x4a006c50` calls `0x4a006c3c`, which loads the same global value and tail-branches to the FID stub.

- The matched image's initial word at file offset `0xe0` is zero.
- The identified setter at `0x4a002798` stores its input to `[0x4a000000,#0xe0]`; one call site at `0x4a003658` passes `0x13`. No direct branch or exact data-pointer reference to the code at `0x4a003656` was found in this pass, so its execution on the normal path is not established. Other indirect/runtime writes are not excluded.
- Therefore the initcall's SMC call is gated by the runtime value of `0x4a0000e0`; the file-initialized zero makes the call path open by default, but does not prove the runtime value at that point.

## 6. Revised conclusion

- **Confirmed statically:** the normal U-Boot post-relocation startup continuation invokes the initcall runner on the 33-entry list at `0x4a09e5e4`; one entry (`0x4a00f1bc`) reaches a real BL33 SMC stub for FID `0x8000ff14`.
- **Conditional:** the initcall entry calls the SMC only if global `0x4a0000e0` is zero. The image-initialized value is zero; a setter to `0x13` exists but its caller/reachability is not established.
- **Not observed:** no runtime SMC call or hardware-side execution was observed on the RG34XX. Initcall runner may stop on an earlier failing entry, and the BL31 handler itself has additional hardware/status checks before reaching its selector stores.
- Thus the BL31 FID `0x8000ff14` route is **potentially part of normal cold boot**, not necessarily post-boot-only. The static code path to the client is established, while the global gate and BL31 status conditions remain runtime-dependent.
- This does not prove H700 SRAM-C mux semantics, live selector values, DE/VE BGR gate state, or hardware ownership. Do not copy selector writes into direct-SPL.

## 7. Next closure

1. Trace all assignments/reachability for gate global `0x4a0000e0` and determine whether the `0x13` setter at `0x4a003656` can execute before initcall entry `0x4a00f1bc`.
2. Trace the runtime source of `[r9,#0x5c]` and all setters of SMC argument global `0x4a09d05c`; initcall entry `0x4a00f22c` copies this field before the SMC caller at index 25.
3. Determine whether earlier entries in the 33-function initcall list can abort before `0x4a00f1bc`.
4. In BL31, trace helper/status conditions inside `0x48001b74` for the runtime SMC args; selector stores occur only on the success path.
5. Retain the no-device-execution boundary; no runtime state or MMIO readback is available.
