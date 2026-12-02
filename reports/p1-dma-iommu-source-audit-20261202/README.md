# P1 DMA / IOMMU owner source audit

Date: 2026-12-02  
Scope: RG34XX non-SP / H700; host-only review of the captured vendor BL31 and H700-family DMA/IOMMU source maps.

## Conclusion

The P1 DMA/IOMMU review has advanced, but **the owners remain UNKNOWN** and
`H700_MEMORY_LAYOUT_APPROVED` remains false.

The actual RG34XX runtime inventory identifies Linux `4.9.170 #19` and live
FDT compatibles `allwinner,h616` / `arm,sun50iw9p1`. A public H700-family
`sun50iw9p1` vendor tree supplies useful controller definitions, but the
saved RG34XX provenance does not identify the complete kernel source revision
or the full DMA/IOMMU-related kernel configuration. It is therefore a family
reference, not proof that the exact running kernel uses the same driver code.

## Source map cross-check

Source repository: [qiaoweibiao/T507_Kernel](https://github.com/qiaoweibiao/T507_Kernel)

- [`sun50iw9p1.dtsi`](https://github.com/qiaoweibiao/T507_Kernel/blob/main/arch/arm64/boot/dts/sunxi/sun50iw9p1.dtsi#L420-L438)
  declares an Allwinner IOMMU at `0x030f0000`, aperture `0x1000`.
  The DMA node uses base `0x03002000`, aperture `0x1000`
  ([lines 2975–2986](https://github.com/qiaoweibiao/T507_Kernel/blob/main/arch/arm64/boot/dts/sunxi/sun50iw9p1.dtsi#L2975-L2986)).
- [`drivers/dma/sunxi-dma.c`](https://github.com/qiaoweibiao/T507_Kernel/blob/main/drivers/dma/sunxi-dma.c#L44-L100)
  defines `NR_MAX_CHAN=16` under `CONFIG_ARCH_SUN50IW9`, with
  `0x40` channel stride and per-channel offsets
  `ENABLE/PAUSE/LLI/CFG/CUR_SRC/CUR_DST/CNT/PARA = 0x100..0x11c`.
  `DMA_SECU` is at +`0x20`; the driver writes `0xff` during its hardware
  init ([line 1161](https://github.com/qiaoweibiao/T507_Kernel/blob/main/drivers/dma/sunxi-dma.c#L1158-L1162)).
- [`drivers/iommu/sunxi-iommu.h`](https://github.com/qiaoweibiao/T507_Kernel/blob/main/drivers/iommu/sunxi-iommu.h#L16-L48)
  defines IOMMU reset, enable, bypass, translation-table, TLB and interrupt
  registers. Its SUN50IW9 master map lists DE, DI, VE_R, VE, CSI0, CSI1 and
  G2D as IDs 0–6 ([lines 342–363](https://github.com/qiaoweibiao/T507_Kernel/blob/main/drivers/iommu/sunxi-iommu.h#L342-L363)).
- The family DTS attaches IOMMU specifiers to VE/VP9/G2D/display/CSI-family
  nodes. These are possible DMA-capable masters, not proof they were enabled
  or accessed the BL33 slot during this boot.

The DTS has no `dma-channels` property; the channel count above comes from
the driver conditional, not from `#dma-cells`. The RG34XX exact kernel build
is not yet source-pinned.

## Matched-BL31 scan

The audit scanner now includes the full IOMMU aperture
`[0x030f0000,0x03100000)`, labels source-known IOMMU control registers and
the 16-channel family DMA register layout, and has synthetic regression tests
for DMA channels 0/15 plus IOMMU ENABLE/BYPASS/TTB accesses.

- Matched monitor: 107,216 bytes at `0x48000000`
- SHA-256: `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`
- Workflow: [#586, commit `f8020ac`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46827522608), success
- Artifact: [#15577419190](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46827522608/artifacts/15577419190)

| Candidate set | Result |
|---|---:|
| DMA channel-register candidates in `[0x03002100,0x03002500)` | 0 |
| All decoded IOMMU-aperture candidates | 0 |
| Labelled IOMMU control-register candidates | 0 |
| Primary-entry-reachable DMA security-attribute store | 1, at PC `0x48002cc0` |

The sole DMA hit is a reachable `str w1,[x0]` to `DMA_SEC=0x03002020`,
with value `0x00000fff`. It configures channel security attribution in the
family register map; it is not a channel-enable or descriptor write and does
not establish a DMA transfer. Do not equate it with the family driver's
`0xff` initialization value: target bitfield semantics and the distinct
execution contexts are not yet reconciled.

## Evidence limits

The scanner uses overlapping AArch64 decode windows and bounded local register
tracking. It may decode data as instructions, does not construct a complete
call graph, and cannot prove absence of indirect or secure-world accesses.
This result covers the captured BL31 binary only; it does not cover pre-BL31
Boot0/native SPL activity, runtime bus transactions, other bus masters,
asynchronous secure-world activity, or cache/alias effects.

No device MMIO was read or written. No boot media was modified. No payload was
executed. No canary or scratch region was authorised.

## Next P1 work

1. Recover and pin the exact RG34XX kernel source/config provenance (the
   collected `4.9.170 #19` report only contains a filtered config excerpt).
2. Apply the same source-constrained DMA/IOMMU owner review to the captured
   Boot0 and native SPL stages, then compare against the exact BaseOS native
   SPL source pinned in the project workflow.
3. Keep CPU1–CPU3 and secure-world ownership separate; a zero BL31 DMA/IOMMU
   candidate count does not close those owners.

Until independent evidence closes the remaining owners,
`H700_MEMORY_LAYOUT_APPROVED=false` and all execution/qualification gates
remain false.

## Exact RG34XX kernel-source provenance

The captured RG34XX inventory identifies Linux `4.9.170 #19`, build date 2026-05-26, and live FDT `arm,sun50iw9p1` / `allwinner,h616`. The saved provenance does not pin the full source revision, build ID or complete kernel config. KNULLI's [RG34XX developer notes](https://knulli.org/pl/devices/anbernic/rg34xx/) state that Anbernic has not published this device's kernel/U-Boot source and that their release uses stock-extracted binaries. The public [`qiaoweibiao/T507_Kernel`](https://github.com/qiaoweibiao/T507_Kernel/tree/98fcc7d3f112e51b0edfb71536da89cb2115106f) is therefore an H700-family reference, not an exact stock-source match.

The family DMA driver defines 16 channels for `CONFIG_ARCH_SUN50IW9`, with `0x40` stride and ENABLE/PAUSE/LLI/CFG/CUR_SRC/CUR_DST/CNT/PARA offsets from `0x100` through `0x11c`. Its descriptor submit path writes LLI then channel ENABLE/START. The optional `CONFIG_SUNXI_SMC` initialization path uses an SMC-mediated DMA security-attribute write. The family IOMMU driver registers an OF provider and bus IOMMU ops for the `0x030f0000` aperture. These source paths show what must be matched; they do not prove the target kernel uses or has bound/enabled these drivers, or that any transfer touches BL33.

The inventory collector now records post-boot Linux DMA/IOMMU/CPUCFG config flags, platform device/driver/of_node links, module names and existing dmesg lines in `kernel-driver-provenance.txt`. It uses only `/proc`, `/sys` and existing dmesg. It does not read `/dev/mem`, map or read MMIO, call SMC/PSCI, or write registers. The new safety regressions passed in [H700 boot audit tools #2644](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46831493654) (Linux and Windows jobs).

This creates a safe next observation when root ADB is available: run the existing inventory and compare the live Linux config/bindings with the family source. A Linux-time result cannot reconstruct BL33-entry state or prove absence of asynchronous DMA/secure-world access. DMA/IOMMU, CPU1–CPU3 and secure-world owners remain UNKNOWN; no scratch or canary is approved.

## Native SPL SD path cross-check: the pinned MMC driver uses CPU/FIFO

The exact BaseOS native-SPL source at `cbe253a43f46cf551cc9a6c79a84015bde3686cf` calls `blk_dread()` in `read_polled()` for firmware-package and Android-image reads. The BaseOS build notes pin U-Boot v2026.10 archive SHA-256 `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`.

In U-Boot v2026.10, `MMC_SUNXI` defaults to `y` when `ARCH_SUNXI` is selected and `drivers/mmc/Makefile` maps it to `sunxi_mmc.o`. The Anbernic H700 defconfig selects `ARCH_SUNXI`, H616 and SPL. The sunxi MMC `send_cmd` path calls `mmc_trans_data_by_cpu()`, sets `SUNXI_MMC_GCTRL_ACCESS_BY_AHB`, and copies data between the caller's buffer and the MMC FIFO via CPU loads/stores. It does not submit a system DMA LLI for the data transfer path.

Sources: [BaseOS native-boot.c](https://github.com/dengzhan007/BaseOS-MultiFrontend/blob/cbe253a43f46cf551cc9a6c79a84015bde3686cf/experiments/h700-boot-speed/spl/native-boot.c), [U-Boot v2026.10 sunxi_mmc.c](https://github.com/u-boot/u-boot/blob/v2026.10/drivers/mmc/sunxi_mmc.c), [MMC Kconfig](https://github.com/u-boot/u-boot/blob/v2026.10/drivers/mmc/Kconfig), [MMC Makefile](https://github.com/u-boot/u-boot/blob/v2026.10/drivers/mmc/Makefile), [Anbernic H700 defconfig](https://github.com/u-boot/u-boot/blob/v2026.10/configs/anbernic_rg35xx_h700_defconfig).

Disposition: this narrows the *native SPL SD-card transfer* path only. It is not a bus trace and does not rule out DMA/other masters in `sunxi_board_init()`, display/VE/DE, other peripheral paths, BL31 or secure world. It does not identify Linux's exact runtime kernel driver. No target access occurred, and no owner gate changes.
