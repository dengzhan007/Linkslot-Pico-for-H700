# H700 direct-SPL production ELF: DMA / IOMMU / security-controller linkage audit (2026-12-09)

## Pinned input

Read-only review of the exact production direct-SPL artifact from H700 direct SPL build audit #171 / run `48220501916`.

- Build commit: `8248b8aa877d015b69ec1ac9f05b9f5e83230da9`.
- Final SPL ELF: 916,416 B; SHA-256 `bf36cf9e4b1ee06a71ef48666ce861062358d2b87fcf3a7b8774c164d64436d1`.
- Raw SPL: 49,152 B; SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`.
- ELF: AArch64, entry `0x20060`; `.text` starts `0x20060`, `.rodata` `0x2a248`, `.data` `0x2b110`, `.bss` `0x30000`.

## Results

1. The pinned `spl.config` has `# CONFIG_DMA is not set`, `# CONFIG_DMA_LEGACY is not set`, and `# CONFIG_IOMMU is not set`. `CONFIG_DMA_ADDR_T_64BIT=y` is only the DMA address type-width option; it does not enable the DMA subsystem.
2. The linked ELF symbol table has no DMA, IOMMU, TZPC, SPC, SMC, or security-setup implementation symbols. The only relevant weak hooks are `sunxi_sram_init` and `gtbus_init` (both already confirmed as RET stubs); `clock_init_sec` is also a RET stub.
3. Full `llvm-objdump -d` scan found no direct immediate/literal construction or memory-operation operand for the known DMA/IOMMU/SPC/SMC controller bases and windows reviewed here: DMA `0x03002000` / `0x03002020`, IOMMU `0x030f0000`, SPC `0x03008000`, and SMC `0x03007000`. The active clock path contains the already catalogued CCU/PRCM addresses only.
4. `readelf -r` reports no ELF relocations in this final SPL ELF. This is separate from the stock AArch32 BL33's own `R_ARM_RELATIVE` table discussed in the DE/VE report.
5. Strings/debug metadata contain tokens such as `tzpc.h`, `tzpc_init`, `UCLASS_DMA`, `UCLASS_IOMMU`, and `dmac`, but none corresponds to a linked function/symbol or an enabled config in this artifact. Do not treat debug strings as executable driver evidence.

## Disposition and limits

This provides bounded negative evidence that the current production direct-SPL build does not link or enable the U-Boot DMA/IOMMU subsystems and has no direct static setup path for the reviewed DMA/IOMMU/SPC/SMC apertures. It is consistent with the project's current `DMA=disabled` policy and the CPU/FIFO PIO MMC path.

It does **not** prove that BootROM/Boot0, BL31 (which this candidate bypasses), another CPU, secure-world firmware, a bus master, or inherited hardware state cannot access the active DRAM ranges. It also does not exclude an undocumented/dynamic MMIO base or code outside this exact ELF. No hardware register readback, device test, MMIO, firmware write, payload execution, DMA, IOMMU, or allocator operation was performed.

**Gate unchanged:** `H700_MEMORY_LAYOUT_APPROVED=false`; `NO_SAFE_PAINT_RANGE_PROVEN`; DMA remains disabled; no SRAM-C paint/canary, allocator expansion, or payload execution.
