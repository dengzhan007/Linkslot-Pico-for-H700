# H700 P1 — direct-SPL early stack bound audit (2026-12-09)

## Status

**OPEN / incomplete.** The existing 528 B figure is a diagnostic logger-path sum only. It is not the maximum early-SPL stack depth, and it cannot be used as a stack budget or global call-graph bound.

This report is restricted to host-side ELF, disassembly, GCC stack-usage metadata and CI build provenance. No device read, card write, MMIO access, security-register write, firmware execution or payload execution was performed.

## Exact production artifact baseline

Direct SPL audit #168, workflow run [48207589943](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48207589943), artifact #16237764228:

- production raw SPL: 49,152 B; SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`
- production ELF SHA-256 `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`
- SPL entry `0x20060`; ELF code range `[0x20060,0x2b2e0)`
- `CONFIG_SPL_STACK=0x52a00`; early stack top after `board_init_f_alloc_reserve` is `0x508c0`
- early GD `[0x508c0,0x50a00)`; early malloc-f `[0x50a00,0x52a00)`
- SPL BSS `[0x30000,0x306c0)`

Production ELF prologue sizes directly decoded from the exact #168 ELF:

| Function | Stack allocation |
|---|---:|
| `board_init_f` | 32 B |
| `preloader_console_init` | 16 B |
| `baseos_early_mmc` | 64 B |
| `baseos_vendor_handoff` | 112 B |

The relevant production path includes `board_init_f -> preloader_console_init`, then `board_init_f -> baseos_early_mmc`. The MMC path contains `mmc_initialize`, `mmc_init`, block reads and indirect block-device callbacks. The vendor handoff path calls `sunxi_board_init`, reads the TOC package via `mmc_bread`, parses/copies the selected u-boot item, then calls the direct handoff. The above four frames are anchors, not the total nested path.

## Diagnostic .su evidence is not interchangeable with production

The paired snapshot-halt diagnostic artifact #16237694260 (same run #168) contains 114 `.su` files / 1,048 function records. It reports `baseos_vendor_handoff=32 B`. However, the diagnostic ELF itself has a 32 B prologue, while the paired production ELF #168 has a 112 B prologue for the same symbol. The snapshot-halt source variant changes the handoff function's control-flow/body and therefore changes its frame.

Consequently:
- the diagnostic `.su` records are valid for that diagnostic ELF only;
- the 528 B snapshot logger path is valid only for its bounded diagnostic call chain;
- those records cannot prove the production direct-SPL early stack maximum.

This is a material limitation in the previous stack accounting. Do not reuse the 528 B number as a production stack-depth estimate.

## Exact-production stack-usage instrumentation added

The direct-SPL build driver now accepts `--stack-usage`, which injects GCC `-fstack-usage` into the exact production SPL compile command without enabling the snapshot-halt source patch. The direct SPL CI workflow now:

1. invokes the production build with `--stack-usage`;
2. verifies that production SPL `.su` files exist;
3. uploads the production `.su` inventory alongside the exact ELF/map/raw artifacts.

The instrumentation is reporting-only. The new CI artifact must still prove that the raw SPL hash remains the known production hash above; if the raw differs, the new `.su` data must not be paired with the old production ELF.

CI run [48211193150](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48211193150) is the first run with this instrumentation and is pending at the time of this report.

## What remains unproven

- Maximum nested stack depth from the first SPL instruction through all reachable early MMC, DRAM and vendor handoff paths.
- Complete indirect-call targets, including block-device callbacks and any runtime-selected callbacks.
- Whole-program recursion/cycle bounds and compiler-generated helper edges.
- Stack guard / lower bound and silicon high-water.
- Whether all possible board-init and failure/recovery paths are represented by the source-grounded call graph.

The diagnostic `.su` inventory lists six dynamic-stack functions, but their reachability from the direct-SPL early path must be resolved rather than globally summing unrelated functions. The direct production `.su` set will permit a more faithful call-graph bound; unresolved indirect edges must remain explicit gaps.

## Next action

After run #170 completes:
1. verify raw SPL SHA and ELF/map identity against the production baseline;
2. compare production `.su` frame values against the exact production ELF prologues for key functions;
3. construct a source/ELF-backed call graph from `board_init_f` through `baseos_early_mmc`, `sunxi_dram_init`, `baseos_vendor_handoff` and direct ERET;
4. resolve or enumerate each indirect edge and calculate bounded maximum known paths;
5. keep the global stack gate open wherever a call target, recursion bound, lower limit or hardware high-water remains unknown.

## Decision

No stack-space reuse, payload placement, allocator expansion, DMA enablement or hardware application is authorized by this audit. P1 remains **BLOCKED**.
