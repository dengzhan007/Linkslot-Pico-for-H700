# 2026-12-08 snapshot-halt UART report review

## Source report

- Report: `reports/snapshot-halt-first-boot-20261208-211216.md` on branch `reports`.
- BIN: 107 bytes, SHA-256 `f3fd7cb891e8cf26fb0daadc99ff9966c648639519667f109be946177af60c9f`.
- LOG: 626 bytes, SHA-256 `5cfdafa3a141b740fac97aa8d64d67b2384d8b4e8a0dfe82ea832d8ee1db23f0`.
- UART: COM3, 115200 8N1, no flow control; DTR/RTS not driven.
- Two identical SPL banners arrived at +26.866 s and +43.584 s. The report explicitly does not classify them as separate boots.
- No `DRAM:`, `MiB`, `EL1ENTRY`, `ERROR`, `hang`, or `MMC` strings occurred.
- Raw BIN/LOG were not uploaded; the report contains the complete BIN hex and decoded LOG. The byte-level summary is reviewable, but raw-file integrity cannot be independently rechecked from the reports branch.

## Interpretation

The prior classification remains `SPL_OUTPUT_PRESENT_SNAPSHOT_NOT_OBSERVED`, with a more precise boundary: there is no observed output from the `sunxi_board_init()` DRAM print path either. This does **not** prove that DRAM initialization was never entered; UART output may have stopped, or execution may have stopped before or during that function. The two banners alone do not distinguish reset, repeated banner emission, or another control-flow explanation.

The patcher `scripts/patch-h700-spl-direct.py` inserts the snapshot-halt logger immediately after `baseos_checkpoint(card, 31)`; the previously audited pinned native-boot source places this checkpoint after `sunxi_board_init()`. Therefore the current evidence does not justify moving the logger earlier or rebuilding immediately.

## Next host-only audit

1. Reconstruct the exact SPL startup call chain from the final diagnostic ELF: banner emission, early init, call into `baseos_vendor_handoff()`, and the call/return path through `sunxi_board_init()` to checkpoint 31.
2. Verify the final ELF's branch targets and any early-return/hang paths before the checkpoint; compare against the pinned source and build inputs for the exact image SHA `5faee4af48e3273df32a2b56d67c110892385592d6c3117652b55184e1dbf46b`.
3. Audit UART console lifetime and any pinmux/clock/serial reinitialization before and during `sunxi_board_init()`; do not treat absence of `DRAM:` as proof of a DRAM failure.
4. Check whether the two banner emission sites are genuinely the same final-ELF path or whether the SPL image contains multiple startup/banner paths. Do not infer two boots from timing alone.
5. Only after this source/ELF audit decide whether a new diagnostic variant is warranted. Any changed image requires a new hash, preflight, risk boundary, and separate user authorization.

## Safety boundary

No device access, write, reboot, or new image build is authorized by this report upload. Keep the existing test TF unchanged and the original system TF untouched. Do not enable payload execution, allocator, DMA, or close any P1 memory/cache/MMU gate based on this observation.
