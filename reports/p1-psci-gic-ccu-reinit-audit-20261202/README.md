# P1 matched-BL31 PSCI GIC and CCU reinitialization audit

Date: 2026-12-02
Target: RG34XX non-SP / Allwinner H700
Scope: host-only static analysis of the captured vendor monitor, with H700-family DTS and register-header cross-checks. No device SMC, MMIO, register access, payload execution, or boot-media write was performed.

## Inputs and CI

- Matched monitor: 107,216 bytes
- Monitor SHA-256: `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`
- Primary workflow: [H700 boot audit tools #640](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46868736199), success; it classifies the matched PSCI/GIC/CCU callbacks.
- Register-layout/source verification: [#642](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46870030511), success; it pins the PLL1_TUN family-layout offsets.
- Source-provenance/semantic-gap verification: [#646](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46871415330), success; its artifact [rg34xx-bl31-static-audit #15597238301](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46871415330/artifacts/15597238301) confirms the family header blobs and that the family clock implementation has no PLL1_TUN programming reference.
- The audit pins the on-finish helper call target and all 13 machine words from helper entry through `RET`, plus GIC distributor checks and the source-provenance boundary.

## 1. `pwr_domain_on_finish`: CCU/CPUX-space writes

The matched PSCI ops slot 4 callback (`pwr_domain_on_finish`, entry `0x48002680`) invokes helper `0x48002b9c` at callsite `0x480026b4`, when the preceding common on-finish helper result is not `-35`. It materializes `W0=0x03001000` as the helper base.

The complete helper is `[0x48002b9c,0x48002bd0)`:

| PC | Operation | Effective address | Value |
|---:|---|---:|---:|
| `0x48002bac` | 32-bit store | `0x03001080` | `0xffffffff` |
| `0x48002bc4` loop store, 8 iterations, stride 4 | `0x03001400..0x0300141c` | `0xa0a0a0a0` |

The instruction words are pinned in the audit workflow:

```text
0x48002b9c  0x11020001
0x48002ba0  0x12800002
0x48002ba4  0x52941403
0x48002ba8  0x72b41403
0x48002bac  0xb9000022
0x48002bb0  0x11100001
0x48002bb4  0x11108000
0x48002bb8  0x2a0103e2
0x48002bbc  0x11001021
0x48002bc0  0x6b00003f
0x48002bc4  0xb9000043
0x48002bc8  0x54ffff81
0x48002bcc  0xd65f03c0
```

The H700-family `sun50iw9p1-clk.dtsi` `allwinner,clk-init` node maps CPUX clock-controller space at `0x03001000`, size `0x1000`; the family `clk-sun50iw9.c` driver maps this node as its clock base. A second public family source provides more register-layout detail: U-Boot [`clock_sun50iw9.h`](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/u-boot-2018/arch/arm/include/asm/arch-sunxi/clock_sun50iw9.h) and SPL [`arch/clock.h`](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/spl/include/arch/clock.h) both identify offset `0x400` as `pll1_tun` (PLL1/CPUX tuning) and reserve `0x404..0x4ff`; the same structure places `0x080` inside the reserved gap `0x07c..0x10f`.

Accordingly, the eight `0xa0a0a0a0` stores split into one write to family-named `PLL1_TUN` at `0x03001400`, followed by seven writes to family-reserved words at `0x03001404..0x0300141c`. The `0xffffffff` write at `0x03001080` targets a family-reserved gap. This is more specific than calling all eight words unknown, but it remains **family-layout evidence only**: the public headers are not an exact source match for the stock RG34XX monitor/silicon, `PLL1_TUN` bit semantics are not established here, and reserved-area hardware behavior is unknown. Do not infer the electrical/tuning effect of the write or treat reserved words as harmless. The corresponding family implementation file `lichee/brandy-2.0/u-boot-2018/arch/arm/mach-sunxi/clock_sun50iw9.c` (blob `a40464482bfba02f8199834e07fa421ba514a98d`) contains no `pll1_tun` reference; the SPL and U-Boot structure headers likewise do not provide bit masks or programming semantics for it. Therefore the source gap is explicit: we can identify the register address/name from the family layout, but cannot determine what writing `0xa0a0a0a0` does to the H700 PLL.

## 2. `pwr_domain_suspend_finish`: GICv2 distributor path

The matched slot 5 suspend-finish callback (`0x480026c4`) reaches helper `0x48002a1c` through wrapper `0x48002bd0` only when target state is `2` and target `Aff0` is `0`. The helper constructs `0x03021000`, which matches `reg[0]` of the H700-family GIC node in `sun50iw9p1.dtsi` (`compatible = "arm,cortex-a15-gic", "arm,cortex-a9-gic"`). The standard GICv2 offsets below are cross-checked against the pinned family kernel header `include/linux/irqchip/arm-gic.h`.

| Register | Offset | Operation in matched helper |
|---|---:|---|
| `GICD_CTLR` | `0x000` | write 0 to disable distributor, final write 3 |
| `GICD_TYPER` | `0x004` | read `ITLinesNumber`; continue only if `(ITLinesNumber << 5) + 32 > 0x92` |
| `GICD_IGROUPR` | `0x080` | write `0xffffffff` to 10 words at `0x03021080..0x030210a4` |
| `GICD_ICENABLER` | `0x180` | write `0xffffffff` to words 1..4, clearing enable state for IDs 32..159 |
| `GICD_ICACTIVER` | `0x380` | write `0xffffffff` to words 1..4, clearing active state for IDs 32..159 |
| `GICD_IPRIORITYR` | `0x400` | write `0xa0a0a0a0` to 29 words at `0x03021420..0x03021490`, beginning at IRQ 32 |
| `GICD_ITARGETSR` | `0x800` | write `0x01010101` to 29 words at `0x03021820..0x03021890`, beginning at IRQ 32 |
| `GICD_ICFGR` | `0xc00` | write zero to 10 words at `0x03021c00..0x03021c24`, level-sensitive encoding for IDs 0..159 |

If the computed interrupt count is not greater than 146, control branches to `0x4800a710`; the exact logging/error semantics of that shared helper are not asserted here. The table-write path later writes `GICD_CTLR=3` (Group 0 and Group 1 enable bits). The address ranges above are recorded exactly; this is not a claim that every possible interrupt ID is reset or reconfigured.

## 3. Relationship to the DMA IRQ_EN audit

The preceding DMA callback audit remains unchanged: PSCI power callbacks modify `DMA_IRQ_EN(0/1)` at `0x03002000/0x03002004`, but the pinned callback/helper windows show no write to `DMA_ENABLE(channel)` or `DMA_LLI_ADDR(channel)`. The additional `0x03001100`, `0x03001180` and `0x03001400..0x0300141c` writes in the suspend-finish helper also lie within the H700-family CPUX clock-controller aperture; the public CCU header does not assign names to those particular offsets. They must not be labelled as DMA channel registers merely because the suspend-finish wrapper also updates DMA IRQ_EN.

## P1 interpretation

Both newly traced paths are request-driven PSCI callbacks. There is no evidence that `pwr_domain_on_finish` helper `0x48002b9c` or `pwr_domain_suspend_finish` GIC helper `0x48002a1c` ran during the initial BL31→BL33 handoff. Their register effects do not establish CPU1–CPU3 state, DMA traffic, or access to the 32 KiB loader extent.

`H700_MEMORY_LAYOUT_APPROVED=false`; no canary or scratch is approved. CPU1–CPU3, pre-BL33 DMA/IOMMU and other bus-master lifetimes, secure-world activity, and unknown CCU register semantics remain unresolved.

Related audit: [PSCI DMA IRQ_EN path audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/p1-psci-dma-irq-config-audit-20261202/README.md).
