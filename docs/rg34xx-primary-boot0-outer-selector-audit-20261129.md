# RG34XX primary Boot0 outer-selector and selected-stage load audit — 2026-11-29

## Scope and pinned input

This is a host-only static review of the exact primary read-only capture:

- Capture: `reports/rg34xx-inventory-20261126-timer/boot0-primary.bin`
- Size: 131,072 bytes
- SHA-256: `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`
- Outer eGON load base: `0x20000`
- No target code execution, MMIO read/write, SID/eFuse access, or media modification.

## 1. Three components and their actual entry offsets

| Component | File offset | Declared size | Header word | Branch target at load base `0x20000` |
|---|---:|---:|---:|---:|
| Outer selector/container | `0x0000` | `0x20000` | `0xea0000fe` | `0x20400` |
| Inner standard Boot0 | `0x1000` | `0x10000` | `0xea0004be` | `0x21300` |
| SPL2 | `0x11000` | `0x0c000` | `0xea000016` | `0x20060` |

The outer entry at `0x20400` is not the inner Boot0 entry. The two inner candidates must be treated as separate images selected by the outer loader.

## 2. Outer selector's transfer path

Disassembly of the outer entry shows:

1. Entry code at `0x20400` saves CPU state, checks the current processor/control state, sets SP from literal `0x57000`, and calls selector routine `0x204e0`.
2. If the selector returns zero, the outer path reaches the self-branch at `0x2048c`.
3. On a successful candidate, the path executes `DSB` / `ISB`, then `0x20488: LDR pc, [pc, #4]`. Its literal at file offset `0x494` / VMA `0x20494` is `0x50000`.
4. The code at `0x20768` installs a temporary trampoline: 0x44 bytes from `0x20840` are copied to `0x50000`, and 0x48 bytes from `0x20498` are copied to `0x52000` as saved-state helper data.
5. The trampoline at `0x50000` copies the selected candidate from `r0` for `r1` bytes to `0x20000`, restores saved CPU state, restores the boot-media byte into selected image header offset `0x28`, then branches to `0x20000`.

The copied trampoline's final instruction is `LDR pc, [pc, #-4]` with literal `0x20000`. Thus `0x50000` is a staging/trampoline address, **not** the SPL2 execution base.

## 3. Candidate selection evidence

The selector routine contains these candidate extents:

| Candidate | Source address in outer image | Length | Destination after trampoline |
|---|---:|---:|---:|
| Inner Boot0 | `0x21000` | `0x10000` | `0x20000` |
| SPL2 | `0x31000` | `0x0c000` | `0x20000` |

The image-integrity helper at `0x20738` uses FNV-1a constants `0x811c9dc5` and `0x01000193`. It is not a CRC routine. The selector also reads hardware state at `0x070001f8` and `0x07000138/0x0700013c`, with additional checks before returning a candidate. Static code identifies the candidate sources and transfer mechanism, but the actual register values during the captured boot are not available. No claim is made about which candidate was selected.

## 4. Consequences for the prior CPU-startup and SPL2 audits

- If inner Boot0 is selected, the header at file offset `0x1000` enters at `0x21300`. The standalone secondary Boot0 also enters at `0x21300`; the primary inner image and secondary image differ at only five recorded bytes. The existing secondary-entry CFG is therefore applicable to the primary inner executable path, including the conditional CPU2/CPU3 helper chain. The helper's runtime gate and register alias semantics remain unresolved.
- If SPL2 is selected, its header enters at `0x20060`. The AArch64-looking code at component offset `0x188` is at VMA `0x20188`, not `0x50188`.
- Previous SPL2 absolute addresses derived from `0x50000 + component_offset` are overstated by `0x30000`. Subtract `0x30000` from those absolute VMAs. Component-relative offsets and raw instruction bytes remain unchanged.
- Absolute pointers embedded in SPL2 (for example `0x20288`, `0x25c40`, `0x27d30`, `0x27c20`) already resolve inside the image loaded at `0x20000`; they do not need a `+0x30000` relocation.

The earlier primary CFG result from entry `0x20400` only described the outer selector. Its bounded walker did not model the PC-relative `LDR pc` transfer through the temporary trampoline and therefore did not establish that the selected inner Boot0 or SPL2 lacks CPU startup behavior.

## 5. Corrective code and regression

- `ci/rg34xx_boot0_disassemble.py` now disassembles SPL2 at load VMA `0x20000`, and reports its entry as `0x20000 + branch_target_offset`.
- `tools/test_rg34xx_stock_boot0_reports.py` now pins all three eGON branch targets, the temporary `0x50000` trampoline, the `0x52000` saved-state helper, the two candidate source extents, the final `0x20000` transfer, and FNV-1a constants.
- SPL2 callback/name/descriptor assertions now resolve the stored absolute pointers directly against base `0x20000`.

## 6. Remaining boundary

The static selector has two valid candidate extents, but runtime selector conditions have not been observed. Therefore the selected stage during the captured RG34XX boot remains unresolved. The next source-only task is to re-run the complete SPL2 and inner-Boot0 CFG/disassembly at their corrected VMAs and reconcile all dependent absolute-address claims. No target MMIO, SID/eFuse read, payload execution, PSCI/SMC, firmware/media write, or hardware application is authorized by this audit. Existing gates remain:

`H700_MEMORY_LAYOUT_APPROVED=false`,
`candidate_eligible=false`,
`hardware_qualified=false`,
`hardware_applied=0`.