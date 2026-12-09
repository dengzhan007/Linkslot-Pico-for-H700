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

The helper at `0x4a006c3c` loads a value from global address `0x4a09d05c` and tail-branches to the FID stub. The image's initial word at file offset `0x9d05c` is zero; this is only the file-initialized value, not a runtime readback.

Function `0x4a00f1bc` also appears as a Thumb function pointer (`0x4a00f1bd`) at file offset `0x9e648`.

## 3. The containing pointer array is passed to U-Boot's initcall runner

A pointer array begins at `0x4a09e5e4` (file offset `0x9e5e4`), contains 33 function pointers including `0x4a00f1bd`, and ends with `0xffffffff` at `0x4a09e668`.

The Thumb wrapper at `0x4a00f2fc` loads `0x4a09e5e4` from its literal at file offset `0xf314`, then calls:

- `0x4a064064`: the generic function-list runner. Its code iterates the supplied pointer list and invokes entries indirectly; the adjacent error path references the format string `initcall sequence %p failed at call %p (err=%d)` at `0x4a085d35` via a pointer at file offset `0x640a0`.
- `0x4a068810`: a subsequent helper, not yet semantically identified.

Thus the list is not merely a random collection of function addresses: it is passed to a generic initcall-sequence runner. If this wrapper is invoked, entry `0x4a00f1bc` is among the functions the runner processes (subject to earlier initcall failure/abort behavior).

## 4. What remains unclosed: whether this initcall wrapper runs on the normal cold-boot path

The wrapper `0x4a00f2fc` is reached by an ARM-state block at `0x4a000f8c` which loads its function pointer from literal `0x4a000fcc` and tail-branches through `BX lr`. However:

- No direct ARM/Thumb branch or exact data-pointer reference to entry `0x4a000f8c` was found in this pass.
- The nearby startup function at `0x4a000f40`, called from `0x4a00093c`, branches to `0x4a00136c`; that branch skips the `0x4a000f8c` block. It therefore does not establish that the initcall wrapper is entered on this startup path.
- The function-pointer table is consumed by the generic runner once `0x4a00f2fc` is invoked, but the top-level caller that invokes the wrapper remains unresolved.

## 5. Revised conclusion

This materially changes the evidence boundary:

- **Confirmed:** BL33 has a real SMC `0x8000ff14` stub; one function in BL33's initcall pointer array calls it; that array is passed to a generic initcall-sequence runner by wrapper `0x4a00f2fc`.
- **Not confirmed:** that `0x4a00f2fc` / its caller `0x4a000f8c` is entered on the normal cold-boot path, that the initcall sequence completes on RG34XX, or that the SMC is actually issued on the device.
- Therefore it is no longer safe to describe the BL31 `0x8000ff14` path as necessarily post-boot-only. It is a runtime SMC interface that BL33 may invoke from an initcall sequence; whether that sequence runs during this device's cold boot remains open.
- This does not prove any H700 SRAM-C mux semantics, live selector values, DE/VE BGR gate state, or hardware ownership. Do not copy selector writes into direct-SPL.

## 6. Next closure

1. Resolve the top-level caller/entry path to `0x4a000f8c` or otherwise identify the wrapper's registration mechanism.
2. Identify the initcall list and stage (pre-relocation, post-relocation, board-init, or optional path) from the code that invokes `0x4a00f2fc`.
3. Trace the runtime value of `0x4a09d05c` only from static initialization/assignments; do not infer runtime values from its file-initialized zero.
4. Reconcile with the BL31 FID `0x8000ff14` handler and retain the no-device-execution boundary.
