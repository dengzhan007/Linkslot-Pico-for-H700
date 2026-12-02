# RG34XX clean-cold SPL2 MMC transfer: CPU/FIFO path (2026-12-02)

## Result

The captured RG34XX Boot0 primary image contains a 48 KiB **stock clean-cold SPL2** component selected by the reviewed Boot0 selector path. Its AArch64 MMC data-transfer routine moves data with CPU loads/stores between the caller buffer and the MMC controller FIFO. The inspected routine does not submit a system-DMA LLI/descriptor chain.

This is binary-level evidence for the stock SPL2 MMC path and is consistent with the pinned U-Boot v2026.10 `sunxi_mmc` implementation used in the native SPL source analysis. **It is not the project-built BaseOS native SPL payload itself**, so it does not independently prove the latter's exact binary composition or compile configuration; that caller/driver chain remains established by the pinned BaseOS and U-Boot source. This narrows **one specific suspected DMA owner**; it does not close P1 or establish that the complete SPL, BL31, secure world, or other peripherals are DMA-free.

## Capture identity

| Item | Value |
|---|---|
| Source | GitHub Actions read-only Boot0 source-capture artifact #15578122281, workflow run [#586](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46827522608) |
| Captured outer Boot0 primary | 131,072 B; SHA-256 `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f` |
| SPL2 component | outer capture offset `0x11000`, length `0x0c000` (49,152 B) |
| SPL2 SHA-256 | `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570` |
| Embedded platform string | `allwinner/sun50i-h700-anbernic-rg35xx-2024` (build identity string; not a claim that the physical unit is an RG35XX) |
| Embedded build string | `U-Boot SPL 2026.10 (Oct 02 2026 - 00:00:00 +0000)` |
| AArch64 decode region | SPL2 component offset `0x188` onward; disassembly VMA begins at `0x20188` |
| Disassembler | LLVM `llvm-objdump` 17.0.0 |

The outer Boot0 capture SHA and SPL2 component hash match the saved read-only capture. The Boot0 startup audit identifies the normal clean-cold selector path as selecting this 48 KiB SPL2 component; inner stock Boot0 is the alternate resume/recovery path.

## Instruction-level evidence

At `0x2a160`, the SPL2 code constructs `0x04020000` and stores it as the MMC controller base pointer in the host descriptor. The transfer routine at `0x29d1c` later obtains this base through `[x19, #0x30]`.

Representative instructions from the transfer routine:

```asm
# write-to-card direction: caller buffer -> MMC FIFO
0x29f20: ldr  w2, [x25, w28, uxtw #2]
0x29f2c: str  w2, [x1, #0x200]

# read-from-card direction: MMC FIFO -> caller buffer
0x29f54: ldr  w1, [x1, #0x200]
0x29f58: str  w1, [x25, w28, uxtw #2]
```

The surrounding routine programs MMC block size, byte count, argument and command through controller-relative offsets `+0x10`, `+0x14`, `+0x1c` and `+0x18`, then polls status at `+0x38`. The buffer index is advanced by CPU instructions. The inspected transfer routine contains no LLI programming or system-DMA channel ENABLE/START submission.

## Interpretation and limits

- **Supported:** the captured clean-cold SPL2's inspected MMC data-transfer routine uses CPU loads/stores to move data through the MMC FIFO, not a system-DMA LLI submission path.
- **Not supported:** “the entire SPL never uses DMA”, “all DMA engines are idle”, “IOMMU is disabled”, or “the 32 KiB BL33 extent is exclusively owned”. Other SPL helpers, display/video engines, BL31, secure-world services, other masters, CPU1–CPU3 and post-handoff activity are outside this routine-level result.
- The raw-binary AArch64 decode has no ELF symbols or relocations; the routine is identified by controller register setup, FIFO access pattern and the embedded U-Boot version. No physical bus trace or runtime DMA state was captured.
- No MMIO read, `/dev/mem` access, SMC/PSCI call, register write, storage write, payload execution or hardware experiment was performed. This is offline analysis of an already-captured binary.

`H700_MEMORY_LAYOUT_APPROVED=false`; the full 32 KiB BL33 loader extent remains non-allocatable. CPU1–CPU3, DMA/IOMMU overall and secure-world owners remain UNKNOWN. Do not use a canary in the active loader extent.

## Reproduction outline

1. Download artifact #15578122281 from workflow run #586 linked above.
2. Extract `boot0-primary.bin` and slice bytes `[0x11000, 0x1d000)` to obtain `spl2.bin`.
3. Verify the SPL2 SHA-256 above.
4. Slice `spl2.bin[0x188:]` as the candidate AArch64 region and disassemble it as AArch64 with VMA `0x20188`.
5. Inspect the host-base setup at `0x2a160` and the transfer routine around `0x29d1c–0x2a05c`; confirm the FIFO accesses at `0x29f20`, `0x29f2c`, `0x29f54` and `0x29f58`.

This result complements, rather than replaces, the pinned source analysis recorded in `docs/h700-bl33-memory-ownership.md`.
