# M1 SPL linked-artifact and geometry isolation audit

Date: 2026-11-29

## Source and artifact baseline

- Pinned U-Boot source: v2026.10, commit \`5508406582f6f7120dce0c4b3059819a41788db2\`.
- Last completed full feasibility run: [#46254024923](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46254024923), commit \`d3b4eeee34b879f706e7141bb4a3166f683c8278\`, success.
- Review artifact: [linkslot-lk-rust-feasibility-46254024923.zip](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46254024923/artifacts/15308090233), SHA-256 \`2f51bda0cce9e3929702826a4bc9c95c28e82ac345b457039f216d24e0dd3fa1\`.

## Linked M1 preflight-only fixture

The actual preflight link measured:

| Item | Linked value |
|---|---:|
| SRAM-C window | \`0x28000..0x58000\` |
| Separate BSS | \`0x30000..0x313a8\` |
| BSS use / configured ceiling | 5,032 / 16,384 bytes |
| M1 GPT partition array | \`0x30000\`, 832 bytes |
| 4 KiB stream scratch | \`0x30340..0x31340\`, 64-byte aligned |
| SPL dlmalloc pool | \`0x34000..0x44000\`, 64 KiB |
| Initial stack pointer | \`0x52a00\` |
| Heap-end to stack gap | 59,904 bytes |

These are linked-layout facts, not proof of stack/heap high-water use or target memory ownership. Heap high-water remains unmeasured.

The linked \`board_init_f\` is **not inert**. Its reachable path includes BSS clear, SRAM/TZPC/timer/clock initialization and the early MMC/GPT preflight. The callgraph audit lists \`sunxi_sram_init\`, \`clock_init\`, \`timer_init\`, \`mmc_initialize\`, \`mmc_init\` and \`baseos_early_mmc\` as reachable. The build is not executed, and the zero FNV test sentinel rejects package planning before firmware payload reads. Nevertheless, the artifact is not a geometry-only image and must not be described as free of hardware access if executed. The callgraph tool is conservative and incomplete; it does not prove MMIO addresses or all indirect/system-register effects.

## Target GPT compatibility

The captured RG34XX inventory at \`reports/rg34xx-inventory-20261128-2356-bootfmt/gpt-fdisk.txt\` reports a GPT with **8 entry slots**, seven populated partitions, and the \`boot\` partition at LBA 303104 with 131072 sectors. The M1 adapter's eight-entry static array therefore matches the captured device's GPT entry count.

The host GPT and M1 adapter fixtures reproduce those partition bounds and names. The M1 adapter test verifies unique \`boot\` lookup, the p4+40 MiB package offset, bounded reads, and zero block writes. This is host-fixture evidence, not a physical MMC test.

## Geometry-only fixture: stronger isolation contract

The workflow already builds a second, separate geometry-only ELF from the same pinned U-Boot source. Its \`board_init_f\` is deliberately an inert branch loop; the M1 scratch and GPT objects are retained only through \`h700_m1_spl_geometry_anchor\`. The original workflow checked the manifest and BSS placement but did not independently inspect the linked entry callgraph or stores.

New guard:
- \`scripts/audit-m1-spl-geometry-only.py\`
- \`scripts/test-m1-spl-geometry-only.py\`

The guard requires:
- \`geometry_only=true\` and every execution/application flag false;
- callgraph rooted at \`board_init_f\`, with only that function reachable;
- zero reachable store instructions and zero known initialization/device-I/O paths;
- linked \`board_init_f\` containing only unconditional branches back into its own inert loop;
- the real M1 scratch, GPT array and geometry anchor symbols present in the ELF.

The workflow now runs this guard and stages the geometry-only ELF, raw image, map, symbols, disassembly, callgraph, manifest and contract report in the review artifact. This strengthens the *link-only geometry* proof; it does not make the separate preflight fixture safe to execute.

## Safety boundary

- No SPL ELF/raw was executed.
- No physical MMC or SD access was performed.
- No target MMIO, SMC/PSCI, firmware/media write, payload execution or hardware application occurred.
- The actual preflight fixture remains test-fingerprint-zero and non-installable.
- The geometry-only fixture remains non-installable.
- \`candidate_eligible=false\`, \`hardware_qualified=false\`, \`hardware_applied=0\`, \`H700_MEMORY_LAYOUT_APPROVED=false\`.

The new geometry-only CI guard is pending on the active feasibility branch; its final result must be recorded after the workflow completes.
