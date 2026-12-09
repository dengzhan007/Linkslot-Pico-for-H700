# H700 pre-SPL2 context FDT-pointer origin audit (2026-12-09)

## Executive result

The SPL2 image preserves the initial context field at `0x508d8` across its global-data relocation. The normal outer Boot0 selector/handoff path that chooses and transfers SPL2 does not write that address in its bounded reachable path:

- its temporary SVC stack is at `0x57000`, with the audited selector/handoff call-chain high-water around `0x56fb0`;
- its explicit relocation writes are the 0x44-byte trampoline at `[0x50000,0x50044)`;
- its saved CPU context is copied to `[0x52000,0x52048)`;
- the selected payload is copied to `[0x20000,0x2c000)` for SPL2;
- the marker is written at `0x20028`.

None overlaps `0x508d8`. The bounded entry-to-SPL2 path inspected contains no general SRAM clear or write to the `0x508c8` global-data reservation. This does not exclude an earlier ROM/platform initialization, an unrelated non-reachable Boot0 routine, or a dynamic write not covered by the bounded path. The field's pre-SPL2 value is therefore still unknown.

## 1. SPL2 source and relocation

SPL2 entry setup at `0x24ad8–0x24af0`:

- loads stack anchor `0x52a00`;
- `0x25c50` subtracts `0x2138` and aligns to `0x508c8`;
- assigns `sp=x18=0x508c8`;
- `0x25c60` clears `[0x50a08,0x50b40)`, not the initial context block;
- `0x251a4` sets allocator base/size, computes new context `0x4fcffec0`, and calls memcpy `0x26c08(new, old=0x508c8, 0x138)`;
- startup then selects new `x18=sp=0x4fcffec0`.

The context FDT-pointer field at +0x10 is copied from `0x508d8` to `0x4fcffed0`. No direct store to `[x18,#0x10]` appears later in the SPL2 image; the two direct references are reads at `0x2559c` and `0x255b4`.

## 2. Outer Boot0 normal SPL2-selection path

Pinned outer Boot0 ARM32 disassembly is `boot0-primary-outer.arm.disasm` from artifact #16180363655. Relevant entry path:

- `0x20400` snapshots incoming CPU state into its context at `0x20498`.
- It masks interrupts, installs temporary SVC SP `0x57000`, and calls selector `0x204e0`.
- Selector `0x204e0` validates the candidate at `0x21000`; when the SPL2 branch is selected, it validates candidate `0x31000` for `0xc000` bytes and returns `0x31000`.
- `0x20768` copies the trampoline bytes `[0x20840,0x20884)` to `0x50000).
- `0x20790` copies the 0x48-byte saved context `[0x20498,0x204e0)` to `0x52000`.
- Trampoline `0x20840` copies selected SPL2 bytes to `0x20000), writes the one-byte marker at `0x20028`, restores saved CPU state, and branches to `0x20000`.

The bounded selector stack usage was previously derived from the reachable helpers: selector frame 64 bytes, deepest nested helper 16 bytes, giving a lowest observed SP near `0x56fb0`. The source field `0x508d8` is well below that stack extent and is not reached by the explicit handoff copies.

The reachable selector helpers `0x20738` (CRC), `0x207c0` (status reads), `0x20810` (status-register writes), and `0x20830` (barrier) do not write the source field. The explicit copy helper `0x20840` writes only the selected payload destination `0x20000).

## 3. Interpretation and limits

The normal outer Boot0 path does not provide an identified producer for `0x508d8`. SPL2 does not initialize it before relocation; it copies the existing bytes into the new context. The actual value can only be resolved by identifying a prior producer or observing the pre-SPL2 memory contents through an authorized read-only measurement.

Do not conclude that the pointer is zero, valid, or used on a real boot. The fallback only dereferences it if the selected FIT configuration has no `fdt` property. When non-NULL, SPL2 reads totalsize at pointer +4 and copies that many bytes without visible validation of pointer range, FDT magic, length bounds, or destination overlap. When NULL, it skips the FDT copy.

## 4. Next bounded investigation

1. Inspect the full outer Boot0 call graph for other code reachable before the SPL2 branch that could clear or populate the SRAM interval containing `0x508c8`.
2. Determine whether the Boot ROM or platform early-SRAM initialization defines a guaranteed initial value for that interval.
3. If static provenance remains unavailable, request a narrowly scoped read-only capture of `0x508d8` at SPL2 entry or immediately after global-data setup; do not write the field or attempt the fallback.
4. Independently trace selected FIT configuration metadata to determine whether the no-`fdt` branch is reachable for the shipped image.

## Safety disposition

Static disassembly only. No hardware access, MMIO, register write, firmware modification, image build/write, SRAM-C paint/canary, DMA, allocator expansion, or payload execution. All P1 memory ownership and safe-paint gates remain closed.
