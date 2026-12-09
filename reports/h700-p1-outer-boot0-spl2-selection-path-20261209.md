# H700 outer Boot0 inner/SPL2 selection path (2026-12-09)

## Scope and pinned evidence

Host-only analysis of the existing primary Boot0 capture and archived ARM disassembly. No device access, MMIO, writes, firmware execution, or payload execution.

- Input: `reports` artifact `boot0-spl2-disassembly.zip`, workflow artifact ID `16180363655`.
- Primary Boot0 capture: 131,072 bytes, whole-disk capture offset recorded as LBA 16.
- SPL2 component begins at capture-file offset `0x11000`, loaded VMA candidate `0x31000`, declared size `0xc000`.
- Outer Boot0 code is AArch32 ARM at VMA `0x20000`; SPL2 candidate code begins with branch instruction `0xea000016`, targeting `0x20060`.

## 1. Outer selector and component integrity

The outer entry at `0x20400` establishes its execution context and calls selector `0x204e0`. The selector uses the following candidate ranges:

| Candidate | Source VMA | Size | Captured FNV-1a | Embedded expected value | Result |
|---|---:|---:|---:|---:|---|
| Inner Boot0 | `0x21000` | `0x10000` | `0x8fb6d562` | `0x8fb6d562` | Match |
| SPL2 | `0x31000` | `0xc000` | `0xa53ccffb` | `0xa53ccffb` | Match |

The checksum routine at `0x20738` is FNV-1a 32-bit: initial state `0x811c9dc5`, per-byte XOR, then multiply by `0x01000193` modulo 2^32. I independently recomputed both values from the captured bytes at file offsets `0x1000` and `0x11000`, respectively. Both candidate components pass the selector's captured-image integrity checks.

This establishes that SPL2 is a real, integrity-valid candidate in the captured outer Boot0 package. It does **not** establish that the selector chose it on the stock boot that produced the Linux inventory.

## 2. Runtime branch conditions visible in the selector

The selector's branch is conditional on hardware-visible state:

1. At `0x20534–0x20540`, it reads `0x700001f8`; if bit 16 is set, it takes the inner-Boot0 path.
2. Otherwise it verifies the SPL2 candidate hash. If that check fails, it returns the inner candidate.
3. It then reads the status word at `0x030090b8` (base pointer `0x030090b4`, offset `+4`). If bit 0 is set, it takes the inner path.
4. If that bit is clear, it performs a write/read verification sequence around `0x030090b4` / `0x030090b8`, including writing `1`, `0xb1`, and `0x14af` to the observed offsets and checking the readback.
5. It then reads two shared status words through helpers `0x207c0` / `0x20810` at `0x70000138` and `0x7000013c`. The SPL2 path requires the first word to match the inner candidate hash `0x8fb6d562`, then writes the ASCII magic `BSP1` (`0x42535031`) to the second word and verifies the pair.
6. Only the success path at `0x206e0–0x20718` changes the selected source from `0x21000` to `0x31000`. Other observed failure paths retain/select the inner candidate.

The semantics/ownership of these MMIO/status locations are not established by this static trace. Their values at the user's stock boot are not present in the archived capture. Do not infer that the checks are an update mode, secure state, or any named hardware feature without additional source-level evidence.

## 3. Handoff trampoline

After `0x204e0` returns:

- `0x20460–0x20480` maps selected source `0x21000` to size `0x10000`, or `0x31000` to size `0xc000`.
- `0x20488` jumps to literal target `0x50000`.
- The copy stub at `0x20840` is copied to `0x50000` by setup code at `0x20768`.
- The stub copies the selected `r0` source for `r1` bytes to `0x20000`, writes the saved boot-state byte to `0x20028`, restores saved CPSR/register context, and branches through the word at `0x20880`, whose value is `0x20000`.
- For the SPL2 candidate, its first word at `0x20000` is `0xea000016`, so the component's own entry branch targets `0x20060`.

This confirms the outer Boot0 contains an explicit SPL2 load-and-handoff path. It is not merely a disconnected embedded binary.

## 4. Conclusions and confidence

| Claim | Status | Basis |
|---|---|---|
| Captured outer Boot0 contains both inner Boot0 and SPL2 candidate components | **CONFIRMED** | Component ranges and outer selector code |
| Both captured candidate components pass the selector's FNV-1a checks | **CONFIRMED** | Independently recomputed values match embedded constants |
| Outer Boot0 has an explicit path to select SPL2 at `0x31000` | **CONFIRMED** | `0x204e0` success path sets `r4=0x31000` |
| Outer Boot0 has an explicit fallback/alternate path to inner Boot0 at `0x21000` | **CONFIRMED** | Default/failure paths retain `r4=0x21000` |
| SPL2 is selected on the captured stock boot | **UNKNOWN** | Requires runtime values of the MMIO/status predicates |
| SPL2's FIT loader callback actually ran on that stock boot | **UNKNOWN** | Requires SPL2 selection plus later runtime loader/device selection |
| SPL2 FIT fallback at `0x2559c` was reached | **UNKNOWN** | Still requires actual FIT source, parser success, and selected-configuration FDT lookup result |

## 5. P1 impact and next host-only work

The earlier statement that the outer selector's choice was wholly unobserved should be refined: the **selector algorithm and its two candidate branches are now statically known**. What remains unobserved is the actual runtime branch outcome.

This also sharpens the earlier sector-80 contradiction. The primary capture proves the SPL2 component is present and hash-valid, but it does not yet prove its FIT loader callback is selected or that its sector input maps to the same user-area namespace as Linux `mmcblk0`. Keep the source-sector/namespace issue separate from outer component selection.

Next bounded static work:
- Trace the meaning and producer/consumer chain of the `0x700001f8`, `0x030090b4/b8`, `0x70000138/13c` state predicates from existing Boot0/monitor code and archived package binaries.
- Continue resolving the SPL2 block-device indirect method target and the path by which its sector argument reaches the MMC command argument.
- Do not claim runtime selection without the relevant read-only runtime state.

## 6. Safety disposition

No hardware operation was performed. No device writes, MMIO, DMA, SRAM paint/canary, memory expansion, firmware changes, boot configuration changes, or payload execution. The static discovery of a valid SPL2 branch does not authorize executing it or changing any hardware gate.
