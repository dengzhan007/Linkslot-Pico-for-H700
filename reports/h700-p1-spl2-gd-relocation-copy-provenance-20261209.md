# H700 SPL2 global-data relocation and FDT-pointer provenance (2026-12-09)

## Executive result

The SPL2 startup sequence does **not** zero the FDT-pointer field before using it. It relocates the initial global-data block by copying 0x138 bytes from the old context at `0x508c8` to a new context at `0x4fcffec0`. The pointer field at offset +0x10 is included in that copy.

Consequently, the FDT pointer later consumed at `0x4fcffed0` is inherited from the original memory at `0x508d8`; its producer and initial value remain unresolved. The previous suggestion that it was zeroed was wrong and is explicitly withdrawn.

## 1. Initial context and stack setup

At `0x24ad8–0x24af0`:

- Load stack anchor `0x52a00`.
- Align it to 16 bytes.
- Call `0x25c50`, which subtracts `0x2138` and aligns down.
- Result: `0x508c8`.
- Set both `sp` and `x18` to `0x508c8`.

The AArch64 U-Boot convention uses `x18` for the global-data pointer, but the exact vendor C structure layout is not recovered. The field at `x18+0x10` is proven by its use to be a context FDT-blob pointer; its exact source-level member name remains conditional.

## 2. The first memset does not clear the FDT-pointer field

At `0x25c60`:

- `x19 = x0 + 0x140`, where x0 is the initial context base `0x508c8`.
- Calls `0x26ba0(x19, 0, 0x138)`.
- `0x26ba0` is a memset-like fill routine: it repeats the byte value from x1 over x2 bytes.

This clears `[0x50a08, 0x50b40)`, not the initial context `[0x508c8,0x50a00)`. The pointer field `0x508d8` is outside this clear range.

## 3. Allocator setup relocates global data by memcpy

At `0x251a4–0x251e0`:

1. Set allocator base `0x4fd00000` and size `0x100000` into the old context at offsets +0x110 and +0x118.
2. Compute new global-data base `0x4fd00000 - 0x140 = 0x4fcffec0`.
3. Store the new base into old context +0x60.
4. Call `0x26c08(new_base, old_base, 0x138)`.

The callee `0x26c08` is a memcpy routine: it reads from x1 and writes to x0 for x2 bytes. It is not a memset. Therefore the copied range is:

- Source: `[0x508c8, 0x50a00)`
- Destination: `[0x4fcffec0, 0x4fcffff8)`
- Length: `0x138`

The FDT-pointer field is copied byte-for-byte:

- Source field: `0x508c8 + 0x10 = 0x508d8`
- Destination field: `0x4fcffec0 + 0x10 = 0x4fcffed0`

The caller then selects the returned new base for `x18` and `sp` at `0x24b04–0x24b14`. Subsequent `0x2559c/0x255b4` loads from `[x18,#0x10]` therefore read the relocated copy at `0x4fcffed0`.

## 4. No later SPL2 store to the pointer field found

The full captured SPL2 AArch64 disassembly has exactly two direct references to `[x18,#0x10]`, both loads in the no-FDT fallback:

- `0x2559c`
- `0x255b4`

There is no direct store to this field anywhere in the SPL2 disassembly. The whole-image search does not prove that no aliased pointer or indirect memory operation could ever modify it, but the startup path and identified global-data relocation show the direct provenance: it is inherited from the old context.

## 5. Fallback behavior and validation

At `0x25598–0x255bc`:

- If the context FDT pointer is NULL, the code branches to the common return path and does not copy an FDT.
- If non-NULL, it reads a 32-bit value at pointer +4, byte-swaps it as the FDT totalsize, stores the destination candidate in the outer image-info, reloads the pointer, and calls `0x26c08` to copy totalsize bytes.

The visible path does not validate the pointer's range, alignment, FDT magic, totalsize minimum/maximum, source extent, or destination overlap before dereferencing/copying. The memcpy helper itself performs no such FDT validation.

This establishes a conditional inherited-pointer input:
- NULL is accepted as “no FDT”.
- Non-NULL is trusted as an FDT pointer and its totalsize is trusted as a copy length.
- The actual value at `0x508d8` before SPL2 startup is not known from the captured SPL2 binary.

## 6. Remaining provenance question

The next investigation target is now precise: identify who, if anyone, initializes `0x508d8` before SPL2 begins.

The SPL2 image itself does not initialize the field. The first startup clear excludes it; the later global-data relocation copies it unchanged. The normal outer Boot0 selector/handoff explicit copy destinations, trampoline, and bounded stack high-water previously audited do not cover `0x508d8`, but that does not exclude every unrelated dynamic write or an earlier platform initialization.

Until the producer or initial memory state is established, do not assume NULL or a valid FDT pointer. Do not infer an actual FDT copy occurred on the device.

## Safety disposition

Read-only disassembly analysis only. No hardware access, MMIO, register write, firmware modification, image build/write, SRAM-C paint/canary, DMA, allocator expansion, or payload execution. All P1 memory ownership and safe-paint gates remain closed.
