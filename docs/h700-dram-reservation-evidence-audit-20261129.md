# RG34XX H700 DRAM/reservation evidence audit — 2026-11-29

## Evidence source and scope

Read-only Linux inventory on the `reports` branch:

- `reports/rg34xx-inventory-20261128-2356-bootfmt/memory-map-report.json`
- `reports/rg34xx-inventory-20261128-2356-bootfmt/iomem.txt`

This is a live Linux memory-map snapshot. It is not a BL31 handoff map and is not a candidate LK/BL33 linker layout.

## Confirmed Linux-visible DRAM window

The report's memblock memory map contains one System RAM range:

- Start: `0x40000000`
- End inclusive: `0x7fffffff`
- Size: 1,073,741,824 bytes (1 GiB)

The captured `/proc/iomem` reports `40000000-7fffffff : System RAM`, with a nested `Kernel data` region at `40fb0000-411b7fff`.

## Selected memblock reservations

The report includes, among others, these reserved extents:

| Start | End exclusive | Size | Ownership |
|---|---:|---:|---|
| `0x40080000` | `0x411b5000` | 17.21 MiB (reported 17,620 KiB) | unresolved from this capture |
| `0x411b6000` | `0x411b8000` | 8 KiB | unresolved |
| `0x42000000` | `0x42001000` | 4 KiB | unresolved |
| `0x44000000` | `0x44023240` | 143,936 bytes | unresolved |
| `0x48000000` | `0x49000000` | 16 MiB | unresolved |
| `0x77c00000` | `0x7bc00000` | 64 MiB | unresolved |
| `0x7ec00000` | `0x7fc00000` | 16 MiB | unresolved |
| `0x7fd65000` | `0x7ff49000` | 1,982,464 bytes | unresolved |

The report also lists numerous small metadata reservations near the top of DRAM. The extents above are selected examples, not an exhaustive map.

The `/proc/iomem` capture does not label these selected ranges with trustworthy firmware/secure-world ownership. Do not infer that the 64 MiB or 16 MiB extents are OP-TEE, CMA, video, or another particular owner without matching FDT reserved-memory nodes and bootloader/BL31 source.

## Engineering implications

1. The Linux runtime sees a 1 GiB DRAM window, but this does not approve the entire range for BL33/LK use.
2. Linux memblock reservations are evidence of ranges unavailable to Linux allocation in this boot. They do not prove that the same addresses are reserved identically at BL31→BL33 handoff.
3. A candidate LK linker region must be derived from the actual BL31 handoff contract, image placement, secure/firmware carve-outs, live FDT and all memory consumers. Never choose a convenient hole solely because Linux `/proc/iomem` calls the parent range System RAM.
4. Do not use the selected reserved extents as free RAM or repurpose them as LK heap, framebuffer, stack, page tables or Rust allocator space.
5. The project memory-approval gate remains false. A future approval requires owner attribution for every overlapping carve-out and a verified no-overlap proof for the complete image, BSS, stacks, heap, page tables, framebuffer and DMA buffers.

## Safety boundary

This is analysis of read-only Linux inventory only. No linker address, DRAM base/size, reserved range or physical-memory provider is approved by this report. No firmware/TF write, payload execution, MMIO/SMC, or hardware test is authorized.
