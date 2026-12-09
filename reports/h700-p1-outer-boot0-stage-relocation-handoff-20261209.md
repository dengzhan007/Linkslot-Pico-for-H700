# H700 outer Boot0 stage relocation and handoff (2026-12-09)

## Scope / pinned source

Read-only trace of the captured primary outer Boot0 AArch32 image and its embedded inner Boot0/SPL2 payloads:

- Outer Boot0 disassembly: `boot0-primary-outer.arm.disasm`.
- Inner Boot0 ARM/Thumb disassembly: `boot0-primary-inner.arm.disasm` and `boot0-primary-inner.thumb.disasm`.
- SPL2 AArch64 disassembly: `boot0-primary-spl2-rg35xx-2024.aarch64.disasm`.
- Source capture: artifact #16180363655, same TOC1 capture previously used for SPL2 analysis.

No hardware access, MMIO, memory writes, firmware modification, image build/write, or payload execution occurred. The report describes instruction semantics from the captured disassembly, not a claim that either conditional stage branch was selected on the user's device.

## 1. Outer Boot0 entry and stage validation

Outer Boot0 entry is `0x20400`. It snapshots CPU state into a context block beginning at `0x20498`, masks interrupts, sets a temporary SVC stack pointer to `0x57000`, and calls `0x204e0`.

The validator at `0x204e0` checks the in-place candidate image/header and integrity data. Its return value is tested by the caller:

- Return `0x21000` selects a copy length of `0x10000` (64 KiB).
- Return `0x31000` selects a copy length of `0xc000` (48 KiB).
- Other values enter the fail-stop loop at `0x2048c`.

These source addresses correspond to the embedded inner Boot0 and SPL2 payload positions in the outer capture. The disassembly proves the two conditional source/length cases; it does not establish which branch occurred in the historical runtime capture.

## 2. Relocated copy-and-jump trampoline

Before the stage transfer, outer Boot0 prepares a small relocation trampoline:

- `0x20768–0x2078c` copies `[0x20840,0x20884)` (0x44 bytes) to `[0x50000,0x50044)`.
- `0x20790–0x207b0` copies 0x48 bytes from `[0x20498,0x204e0)` to `[0x52000,0x52048)`.
- The outer entry then calls the relocated trampoline at `0x50000` via the literal target at `0x20494`.

The copied trampoline semantics (original instructions at `0x20840–0x20880`) are:

1. Copy `r1` bytes from source `r0` to destination base `0x20000`, in 4-byte units.
2. Write the saved state byte from context `0x52000+0x44` to `0x20000+0x28`.
3. Execute DSB and ISB.
4. Restore CPSR and general registers/stack/link register from the context at `0x52000`.
5. Load PC from the copied literal, whose value is `0x20000`.

Thus both conditional payloads are relocated to `0x20000` and entered there. The inner Boot0 entry at `0x20000` branches to `0x21300), then sets its own SVC stack to `0x58000` at `0x21334`. SPL2 entry at `0x20000` follows its AArch64 startup path and derives `sp=x18=(0x52a00 - 0x2138) & ~0xf = 0x508c0` from anchor `0x52a00) minus `0x2138`.

## 3. Memory ranges written by this transfer

The statically explicit outer Boot0 writes in this handoff sequence are:

| Purpose | Address range | Length |
|---|---|---:|
| Relocated trampoline | `[0x50000,0x50044)` | 0x44 |
| Saved CPU context copy | `[0x52000,0x52048)` | 0x48 |
| Inner Boot0 destination (conditional) | `[0x20000,0x30000)` | 0x10000 |
| SPL2 destination (conditional) | `[0x20000,0x2c000)` | 0xc000 |
| Stage-state marker | byte `0x20028` | 1 |

None of these explicit destination ranges includes `0x508d0`, the later SPL2 no-`fdt` fallback pointer slot. The two stage-copy ranges end at or below `0x30000), far below the slot. The trampoline and context ranges are also disjoint from the slot.

The source/destination ranges for the inner Boot0 case overlap: source `[0x21000,0x31000)`, destination `[0x20000,0x30000)`. The trampoline copies forward from lower destination to higher source; after each source word is read, the corresponding lower destination write cannot overwrite a not-yet-read source word. The SPL2 source `[0x31000,0x3d000)` and destination `[0x20000,0x2c000)` do not overlap.

## 4. What this resolves about `0x508d0`

This closes the explicit outer Boot0 stage-relocation question:

- Outer Boot0 does not copy either candidate stage into or across `0x508d0`.
- The helper relocation and saved-context copy do not cover `0x508d0`.
- The handoff code writes a one-byte marker at `0x20028), not at the SPL2 stack slot.
- No explicit clear/copy destination in this handoff sequence reaches `0x508d0`.

It does **not** prove the slot's runtime contents or exclude every indirect write in all outer Boot0 routines. The outer temporary stack is anchored at `0x57000`, and the later inner Boot0 stack is anchored at `0x58000`; the slot is respectively 0x6730 and 0x7730 bytes below those stack tops. This report does not claim a whole-call-chain stack high-water bound for either stage. The inner Boot0 disassembly previously showed no direct absolute reference to the slot and no BSS clear covering it, but deep/nested stack writes or dynamic pointers remain outside the bounded evidence.

## 5. Safety disposition and next step

The no-`fdt` SPL2 fallback remains an unproven inherited-pointer input. The explicit outer Boot0 transfer does not provide a producer for it. Do not treat the slot as initialized or the fallback copy as safe.

Next bounded work: derive a call-graph-aware stack high-water bound for the inner Boot0 path from entry through its normal control flow, and separately inspect any outer Boot0 memory-clear/copy helpers with dynamic ranges. Runtime branch selection and slot contents still require an authorized read-only capture if static proof cannot close them.

No stage-map change or range approval. All P1 memory-layout/ownership/cache/security/safe-paint gates remain closed. No SRAM-C paint/canary, DMA, allocator expansion, MMIO, register write, firmware modification, image build/write, hardware test, or payload execution occurred.


## Correction / refinement — mutually exclusive stage paths and outer stack bound

The selector logic at `0x2053c–0x2071c` refines the branch interpretation:

- If bit 16 is set in the status word read from `0x070001f8`, control goes to `0x2067c`, validates the 64 KiB candidate at `0x21000` against the expected CRC, and returns `0x21000` on success. This selects inner Boot0.
- If bit 16 is clear, it validates the same inner-Boot0 candidate and checks additional state/handshake values. On the successful path at `0x20718`, it returns `0x31000`, selecting the 48 KiB SPL2 candidate. Several failed checks fall back to `0x21000` or fail-stop; actual device status and historical branch remain unknown.

This establishes that inner Boot0 and SPL2 are **alternative payloads** in this outer handoff, not sequential stages in the same transfer. Therefore, when the outer selector chooses SPL2 at `0x31000`, inner Boot0's later stack at `0x58000` is not active in that boot path. The earlier comparison between `0x508d0` and inner Boot0's stack is useful only as a cross-image address comparison, not as evidence of a live predecessor stack.

The outer selector's own stack path can be bounded more tightly. Outer entry sets temporary SP to `0x57000` immediately before calling `0x204e0`. That routine pushes 24 bytes and reserves 40 bytes (64 bytes total). Its deepest called helper, `0x207c0`, pushes 16 bytes and calls leaf `0x207f0`; the other helpers in this selector/transfer path (`0x20738`, `0x20768`, `0x20810`, `0x20830`) do not allocate stack frames. The maximum statically visible nested use is therefore 80 bytes, giving a lowest SP of approximately `0x56fb0`. This is far above `0x508d0` and excludes the normal selector/handoff call chain as a writer of that slot via stack growth. This bound is for the reviewed outer selector/transfer path only; it is not a global bound for every unrelated outer Boot0 routine.

Together with the explicit destination ranges already listed, the normal outer Boot0 SPL2-selection and handoff path has no identified stack or copy write that reaches `0x508d0`. The slot remains uninitialized/unproven from the evidence in this capture; this is a stronger negative result, not a proof of its runtime contents.
