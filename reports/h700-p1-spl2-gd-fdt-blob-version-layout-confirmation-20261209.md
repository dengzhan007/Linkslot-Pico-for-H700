# H700 SPL2: confirm x18+0x10 as gd->fdt_blob from embedded U-Boot version (2026-12-09)

## Executive result

The vendor SPL2 payload itself contains the version string:

`U-Boot SPL 2026.10 (Oct 02 2026 - 00:00:00 +0000)`

The extracted 49,152-byte SPL2 payload SHA-256 is `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`. The version string is inside this exact payload, not inferred from a filename or Linux bootargs.

For upstream U-Boot v2026.10:

- AArch64 `DECLARE_GLOBAL_DATA_PTR` binds `gd` to register `x18`.
- The first four `struct global_data` members are unconditional and ordered:
  - `bd` at +0x00
  - `new_gd` at +0x08
  - `fdt_blob` at +0x10
  - `cur_serial_dev` at +0x18
- The first four members are before the `#ifndef CONFIG_XPL_BUILD` conditional fields, so the +0x10 offset is unchanged in XPL/SPL builds.

Therefore the best-supported interpretation for this vendor SPL2 is now **`x18+0x10 == gd->fdt_blob`**, not merely an unnamed context field. This supersedes the earlier uncertainty introduced by comparing U-Boot v2024.10 and older v2018.05 layouts. The vendor build can still carry local source changes, but its own version string and the matching upstream v2026.10 register/structure layout provide direct, mutually consistent evidence.

## Binary evidence

- Outer Boot0 primary: 131,072 bytes, SHA-256 `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`.
- Nested SPL2: file offset `0x11000`, length `0xc000`, SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- Embedded version string: `U-Boot SPL 2026.10 (Oct 02 2026 - 00:00:00 +0000)`.
- AArch64 entry setup at `0x24ad8–0x24af0`: `sp` and `x18` initially receive `0x508c8`.
- Global-data relocation at `0x251a4–0x251e0`: `memcpy(0x4fcffec0, 0x508c8, 0x138)`.
- FDT fallback at `0x2559c/0x255b4`: loads `[x18,#0x10]` and consumes it as an FDT blob pointer.

## Producer audit status

The full captured AArch64 disassembly shows the only direct `[x18,#0x10]` references are the two loads at `0x2559c` and `0x255b4`; no direct store to that member was found. The initial context field is copied unchanged from `0x508d8` to relocated `0x4fcffed0`.

The startup path calls `0x20460`, whose visible body clears BSS `[0x30000,0x304f0)`, runs early timer/clock and board initialization helpers, then continues into the SPL boot path. The full-image scan has not identified a direct store to `gd->fdt_blob`. This is a bounded static negative finding, not proof against an aliased indirect write.

Upstream v2026.10 `fdtdec_setup()` can populate `gd->fdt_blob` from a bloblist, embedded/separate DTB, or board hook; however the current binary audit has not established that this function is linked/reached in this SPL2 build. Its source-level behavior must not be mistaken for proof that this vendor SPL2 calls it.

Relevant upstream source references:
- `include/asm-generic/global_data.h` (v2026.10): https://github.com/u-boot/u-boot/blob/v2026.10/include/asm-generic/global_data.h
- `arch/arm/include/asm/global_data.h` (v2026.10): https://github.com/u-boot/u-boot/blob/v2026.10/arch/arm/include/asm/global_data.h
- `lib/fdtdec.c` (v2026.10): https://github.com/u-boot/u-boot/blob/v2026.10/lib/fdtdec.c
- `common/spl/spl.c` (v2026.10): https://github.com/u-boot/u-boot/blob/v2026.10/common/spl/spl.c

## Implication

The remaining question is now sharply defined: **who supplies the initial `gd->fdt_blob` value at old global-data address `0x508d8` before SPL2 entry?**

The normal outer Boot0 SPL2-selection/handoff path audited so far does not write that field. The SPL2 startup copies it; the no-`fdt` FIT fallback reads it. No conclusion can yet be made about its actual runtime value or whether the no-`fdt` FIT branch is selected on the stock device.

## Safety disposition

Read-only binary/source analysis only. No hardware access, MMIO, register write, firmware modification, image build/write, SRAM-C paint/canary, DMA, allocator expansion, or payload execution. All P1 memory ownership and safe-paint gates remain closed.
