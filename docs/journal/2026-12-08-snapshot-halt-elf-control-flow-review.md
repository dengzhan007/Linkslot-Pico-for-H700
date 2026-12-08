# 2026-12-08 snapshot-halt final-ELF control-flow review

## Artifact and scope

- Inspected the existing host-built diagnostic artifact `16163179915` (`h700-snapshot-diagnostic.zip`), not the later test-image artifact.
- Diagnostic SPL ELF SHA-256: `d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326`.
- ELF is the same diagnostic SPL bound into test image SHA-256 `5faee4af48e3273df32a2b56d67c110892385592d6c3117652b55184e1dbf46b`.
- This is a static host disassembly review only. No device access, image modification, rebuild, or reboot.

## Reconstructed path

1. `board_init_f` at 0x20460 initializes SRAM/timer/clock and GPIO pin state, calls `spl_early_init`, then `preloader_console_init` at 0x2051c. The latter calls `serial_init` and emits the U-Boot SPL banner via `puts`.
2. The same `board_init_f` then runs `i2c_init_board`, `i2c_init`, and `baseos_early_mmc` at 0x20534.
3. `baseos_early_mmc` performs MMC initialization and validates the on-card state, Boot0 handoff record, package header/hash, and block reads. Several failure paths are deliberate permanent `wfi` loops (including the MMC init/read/hash validation branches); they do not print an error.
4. Only after the final early-MMC validation does the function inspect the handoff-enable field at `[x19 + 0xbc]`. If it is nonzero, it calls `baseos_vendor_handoff` at 0x236d4. If zero, it follows the alternate path. The caller parks in a `wfi` loop if vendor handoff returns.
5. `baseos_vendor_handoff` checks `CurrentEL == 0xc` (EL3) and the handoff result field at `[result + 0xb8] == 0x10`. If either predicate fails, it returns -1; otherwise it records checkpoint 30 and calls `sunxi_board_init`.
6. In this exact ELF, `sunxi_board_init` first requests/configures GPIO 0x10c, calls `axp_init`, then configures DCDC2 and DCDC3. Only after those operations does it call `printf("DRAM:")`, enter `sunxi_dram_init`, print the capacity, and potentially hang if the returned size is zero.
7. On successful return, `baseos_vendor_handoff` records checkpoint 31 and calls the snapshot logger at 0x23cc8, then parks in EL3.

## What the UART report now establishes

- The report contains two SPL banners but no `DRAM:`, no `MiB`, and no `EL1ENTRY`.
- The banner is emitted before `baseos_early_mmc`; therefore banner reception does not prove that the early-MMC path passed its checks or reached `baseos_vendor_handoff`.
- The missing `DRAM:` does not isolate a DRAM training failure. In this ELF the DRAM print is after GPIO and PMIC/regulator operations. It could be absent because execution never reaches the vendor-handoff branch, an earlier silent wait loop is taken, an operation before the print does not return, or the serial output path is no longer usable. Current evidence does not distinguish these possibilities.
- The two identical banners are not enough to establish whether there were two resets/boots or another emission mechanism.

## Next host-only work

- Map the handoff-enable field and result field to their exact producer/source semantics, then compare the diagnostic ELF with the pinned source and the image's Boot0/package inputs. Avoid treating a nonzero/zero gate as self-explanatory.
- Audit each early-MMC permanent-wait branch against the known test-image inputs and the existing checkpoint/telemetry layout. Do not add speculative MMIO or writes.
- Inspect the GPIO/PMIC calls before the first DRAM print, including whether any code changes UART pinmux, clock, or console state. A potential conflict is a hypothesis until the exact GPIO mapping and runtime behavior are established.
- Prefer a host-only disassembly/source audit first. If a further observation is eventually necessary, design a narrowly scoped diagnostic with explicit stage markers and a new image SHA; request separate authorization before any new test-TF write or power-on.

## Safety boundary

The current test TF remains unchanged. The original system TF remains untouched. No authorization is implied for another boot, image rewrite, payload execution, register write, allocator, DMA, or P1 gate closure.
