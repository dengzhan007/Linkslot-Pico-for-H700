# P1 matched-BL31 PSCI DMA IRQ_EN path audit

Date: 2026-12-02
Target: RG34XX non-SP / Allwinner H700
Scope: host-only static analysis of the captured vendor monitor with a pinned H700-family DMA driver cross-check. No device SMC, MMIO, register access, payload execution, or boot-media write was performed.

## Inputs and CI

- Matched monitor: 107,216 bytes
- Monitor SHA-256: `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`
- Full workflow: [H700 boot audit tools #624](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46848297251), success
- Artifact: [rg34xx-bl31-static-audit #15587203174](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46848297251/artifacts/15587203174)
- The workflow pins the PSCI callback callsites, DMA base materialization, helper branch gates, exact instruction words, and final IRQ_EN writes.

## Family register contract used for labels

The pinned reference `qiaoweibiao/T507_Kernel@98fcc7d3f112e51b0edfb71536da89cb2115106f`, `drivers/dma/sunxi-dma.c`, defines:

- `DMA_IRQ_EN(x) = base + 0x000 + 4*x` — interrupt-enable registers.
- `DMA_ENABLE(channel) = base + 0x100 + 0x40*channel` — channel-enable register.
- `DMA_LLI_ADDR(channel) = base + 0x108 + 0x40*channel` — LLI descriptor-address register.

The RG34XX Linux-time inventory shows `CONFIG_DMA_SUNXI=y` and a bound `sunxi_dmac` device, but the exact stock-kernel source revision/build match has not been recovered. The public driver is therefore a H700-family reference for register naming, not a byte-identical source match or silicon qualification.

## Matched BL31 call paths

The matched BL31 uses `0x03002000` as a DMA base argument in four PSCI power-management callbacks:

| PSCI member | Entry | Conditional call | Helper |
|---|---:|---|---:|
| `pwr_domain_off` (ops slot 2) | `0x4800264c` | common off helper result is not `-35` | `0x48002a04` |
| `pwr_domain_suspend` (ops slot 3) | `0x48002878` | affinity level matches and target state is not `2` | `0x48002a04` |
| `pwr_domain_on_finish` (ops slot 4) | `0x48002680` | common on-finish helper result is not `-35` | `0x480029e8` |
| `pwr_domain_suspend_finish` (ops slot 5) | `0x480026c4` | target state is `2` and target `Aff0` is `0` | `0x48002bd0` → `0x48002b24` |

### Off and suspend update

`pwr_domain_off` and `pwr_domain_suspend` materialize `0x03002000` in `W0` and call `0x48002a04`. The helper performs:

```text
ldr  w1, [x0]          ; read DMA base + 0x00
and  w1, w1, #0xfffffffc
orr  w1, w1, #0x1e0
str  w1, [x0]          ; write DMA base + 0x00
```

Under the family driver map, the address is `DMA_IRQ_EN(0)`. The audit records the bitwise operation exactly; it does not infer the target interrupt-channel meanings of mask `0x1e0`.

### On-finish restore

`pwr_domain_on_finish` passes `0x03002000` to `0x480029e8`, which writes:

- `0xff` to `0x03002004` (`DMA_IRQ_EN(1)` under the family map).
- `0x1e9` to `0x03002000` (`DMA_IRQ_EN(0)` under the family map).

The callback also calls a separate helper with base `0x03001000`; that path is outside the DMA IRQ_EN mapping described here.

### Suspend-finish resume sequence

`pwr_domain_suspend_finish` calls `0x48002bd0` only when target state is `2` and target `Aff0` is `0`. The helper passes `0x03002000` to `0x48002b24`. The latter sequence includes:

1. Transiently writes `0` to `0x03002000` (`DMA_IRQ_EN(0)` under the family map).
2. Writes to `0x03001180`, `0x03001100`, and `0x03001400..0x0300141c`. These are not assigned DMA-register meanings by the cited family DMA register map; their ownership/semantics are left unclassified.
3. Writes `0xf0` to `0x03002004` (`DMA_IRQ_EN(1)` under the family map).
4. Writes `0x0b` to `0x03002000` (`DMA_IRQ_EN(0)` under the family map). This is the final write to IRQ_EN0 in this helper; the earlier zero is not the final state.

## What this proves, and what it does not

- It proves that the matched monitor contains request-driven PSCI power callbacks that can update the two DMA interrupt-enable words at `0x03002000` and `0x03002004`.
- It does **not** prove any of these callbacks ran during initial BL31→BL33 handoff. They are PSCI power-state transition paths.
- Within the audited callback/helper windows, there is no observed write to `DMA_ENABLE(channel)` and no observed write to `DMA_LLI_ADDR(channel)`. Therefore these paths show IRQ_EN configuration, not an LLI submission or a DMA channel start.
- It does not prove there are no DMA transfers elsewhere in BL31, native SPL, other peripherals, Linux, or secure-world. It also does not prove any DMA path can or cannot target the 32 KiB BL33 extent.
- The earlier whole-image MMIO scanner's zero candidate count for channel-enable/LLI windows did not include these dynamically passed base-argument accesses to IRQ_EN. This audit closes that specific static-analysis blind spot.
- Exact target H700 semantics for masks `0x1e0`, `0x1e9`, `0xf0`, and `0x0b` are not independently qualified; the family map establishes only the register offsets/names.

## P1 disposition

This narrows the matched-BL31 power-management path: it configures DMA interrupt-enable registers but does not show channel START or LLI descriptor submission. It does not close DMA/IOMMU ownership, secondary-core state, secure-world activity, or the 32 KiB loader extent lifetime.

`H700_MEMORY_LAYOUT_APPROVED=false`. No scratch or canary is approved. No hardware I/O was performed.

Related documents:
- [Current project state](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/porting/linkslot-1.0.45-feasibility/docs/CURRENT-STATE.md)
- [BL33 memory ownership audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/porting/linkslot-1.0.45-feasibility/docs/h700-bl33-memory-ownership.md)
- [P1 roadmap](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/porting/linkslot-1.0.45-feasibility/docs/roadmap.md)

