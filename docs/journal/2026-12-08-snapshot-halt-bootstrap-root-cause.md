# 2026-12-08 snapshot-halt bootstrap omission: root cause and v2 repair

## 1. Exact reason the first diagnostic image could not reach the snapshot

Audited artifacts:

- First test image: SHA-256 `5faee4af48e3273df32a2b56d67c110892385592d6c3117652b55184e1dbf46b`, artifact `16166441613`, run `48058668981`.
- Pinned BaseOS source image: SHA-256 `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`, source artifact `14609459432`.
- Source lineage: `dengzhan007/BaseOS-MultiFrontend` commit `cbe253a43f46cf551cc9a6c79a84015bde3686cf`, file `experiments/h700-boot-speed/spl/early-mmc.c`.

The exact source defines:

- `RESULT_SECTOR = 0x56000` (decimal 352256; p4 + 24 MiB).
- `SOURCE_SECTOR = RESULT_SECTOR + 1 = 0x56001`.
- `MIRROR_SECTOR = 0x56200`.
- `BOOT0_BYTES = 65536`.

The final diagnostic SPL ELF disassembly confirms that `baseos_early_mmc()`:

1. Initializes MMC device 0.
2. Reads one sector from LBA `0x56000`.
3. Requires the BOSP record: magic `0x50534f42`, version 1, mode 2, stage 10, and a valid FNV over the first 508 bytes. A failed read or any failed field check branches to the permanent `WFI` loop at `0x23554`.
4. Only after that record passes does it read 128 sectors from LBA `0x56001`, requiring the stock Boot0 header `0xea0004be`, size 64 KiB, and FNV `0x8fb6d562`. A failure branches to another permanent `WFI` loop at `0x23618`.
5. It then checkpoints and restores the stock Boot0 to LBA 16 when the bootstrap record requests `restore_primary=16`; after readback it enters `baseos_vendor_handoff()` when the record sets the handoff flag. The handoff requires EL3 and `result[46] == 16`, then runs `sunxi_board_init()`, checkpoint 31 and the snapshot logger.

The first test image builder changed only LBA 16. Direct inspection of the exact raw image showed:

| LBA | Required content | Actual first-image content |
|---|---|---|
| `0x56000` | 512-byte BOSP bootstrap record | 512 bytes of `0xFF` |
| `0x56001` | 64 KiB stock Boot0 source | 64 KiB of `0xFF` |

The first-image source image already contained the required stock Boot0 embedded at primary-image offset `0x1000..0x10fff`: SHA-256 `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b`, FNV `0x8fb6d562`. The old packager verified this embedded Boot0 but failed to stage it at `0x56001`, and it did not create the required BOSP record at `0x56000`.

Therefore the first diagnostic image was structurally incapable of reaching `sunxi_board_init()` or `EL1ENTRY` from its shipped media contents: the early-MMC validation path halts first (or earlier if MMC initialization/read fails). This explains the missing `DRAM:` and register output without attributing the result to DRAM training or UART loss.

The board entry arms the early watchdog before serial initialization. The early-MMC failure path parks in `WFI`; the two banners separated by about 16.7 seconds are consistent with watchdog-driven restart and another early failure, but the capture does not include a reset-cause record, so that remains an explanation rather than a proven reset diagnosis.

## 2. V2 packager correction

Updated:

- `scripts/build-h700-snapshot-halt-test-image.py`
- `scripts/test-h700-snapshot-halt-test-image.py`

The builder now seeds the three required host-side image regions:

| LBA | Sectors | Purpose |
|---|---:|---|
| 16 | 256 | Diagnostic primary eGON |
| `0x56000` | 1 | BOSP bootstrap/checkpoint record |
| `0x56001` | 128 | Pinned stock Boot0 restore source |

The bootstrap record matches the upstream `verify-early-mmc.py` fixture for the one-shot restore-primary vendor-handoff path:

- `result[0..3] = { BOSP, 1, 2, 10 }`
- `result[44] = 0` (no separate DRAM-control trial)
- `result[45] = 16` (restore stock Boot0 to primary LBA 16)
- `result[47] = 1` (request vendor handoff)
- `result[127]` is the FNV of the first 508 bytes.

The Boot0 source at LBA `0x56001` is copied from the verified source image's embedded 64 KiB Boot0. The builder checks its eGON header, SHA-256 and FNV against the diagnostic SPL build define. It also fails closed unless both reserved p4+24 MiB bootstrap extents are erased in the pinned source image.

The builder verifies all three output regions and byte-compares the complete image outside those declared regions. The preflight now explicitly discloses runtime test-card I/O:

- Read and validate LBA `0x56000`; read Boot0 from `0x56001`.
- Write/read back checkpoint records at LBA `0x56000` (stages 20, 21, 30 and 31).
- Restore the stock 64 KiB Boot0 to LBA 16 and read back every sector before the post-DRAM snapshot halt.

This is a one-shot, conditional restore path, not a no-write diagnostic. Restoration occurs only if all preceding checks pass. It does not authorize payload execution, and it must only be used on a separate replaceable test TF. The original system TF remains untouched.

## 3. V2 build result

- CI run: [#15](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48075457659), run ID `48075457659`, conclusion `success`.
- Artifact: `h700-snapshot-halt-test-image`, artifact ID `16173912370`.
- Image size: `1498415104` bytes.
- Raw image SHA-256: `97b8c37baa8482a33ff2ed9ddf2b18161640df0cbc98e0805770d651c1cbcdeb`.
- Compressed image SHA-256: `2f745878e98b82263b00e9af2d09c2b695895527929fb3447ca59780fbf957c5`.
- BOSP record SHA-256: `6d50b911a6decb187933125c707480ea68573e29370eb390ed0b0402bb91b2a4`.
- Boot0 restore source SHA-256: `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b`.
- The downloaded artifact was independently unpacked and checked: image SHA, BOSP fields/FNV, Boot0 bytes, and all three expected extents match the preflight.

The packager unit tests passed in CI, including eGON padding, artifact binding, BOSP record contents/FNV, and the three-region write-scope check. CI did not perform device I/O or qualify silicon bootability.

## 4. Next gate

Do not rewrite or reboot the old test card. The old image is missing its bootstrap and restore-source sectors. V2 is a different image with different runtime write behavior and SHA-256; it requires separate explicit user authorization before writing or powering on.

Before that authorization, continue host-only review of the v2 media contract and exact `early-mmc.c` call path. No change to P1 memory/cache/MMU/CPU/secure-world/DMA gates is implied.
