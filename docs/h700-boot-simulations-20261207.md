# H700 启动仿真 A/B/C（2026-12-07）

**范围：** 纯 host 仿真，无设备访问、不产镜像、不执行 payload。  
**工具：** `scripts/sim-h700-boot.py`（Unicorn 2.1.3 + Capstone 5.0.6）。

## A. 直启 prologue（ARM32）

- 输入：`h700_a32_prologue.S` 汇编产物；
- Unicorn 以 `0x4a000000` 映射执行；
- 结果：`ordered=true`，事件顺序为 mask-irq → set-sp → icache-invalidate → 清 M/C → set-sctlr → set-vbar → clear-bss → call-c；
- `mmio_writes=[]`：调用 C 之前没有任何 UART/MMIO 写；
- verdict：**pass**。

## B. 出厂 SPL2 片段（AArch64）

- 从 `boot0-primary.bin` 提取 SPL2，映射 `0x50000`，从 `+0x188` 开始；
- Unicorn 不支持 EL3 系统寄存器，已把 16 处 `mrs/msr`（`currentel`、`scr_el3`、`hcr_el2` 等）替换为 NOP；
- 实际执行 2 条指令后于一条未映射写（地址 `0xffffffe1`）失败；
- 根因：Unicorn 2.1.3 的 `X0/X18` 寄存器常量已是 no-op（id 199/217），无法播种入口上下文；这不是 SPL2 代码问题；
- verdict：**partial**。结论：Unicorn 无法在缺少 EL3 与入口寄存器模型的情况下解析装载表消费者，需要硬件只读捕获或更完整的模型。

## C. 真实 TOC1 包驱动的交接状态机

输入：归档 `toc1-package.bin`（`0x140000`，1,310,720 B）。

| item | offset | size | sha256（前 16） |
|---|---:|---:|---|
| u-boot | 0x800 | 0x100000 | `4d60a22ff13eac00` |
| monitor | 0x100800 | 0x1a2d0 | `676bc0206e3c9a7f` |
| dtbo | 0x11ac00 | 0x920 | `4bee281701610f96` |
| dtb | 0x11b800 | 0x23400 | `c28c87380ffab001` |

状态机事件全部通过：preload(`0x140000`) → verify(hash) → cache-ready → handoff(`0x4a000000`) → commit；  
SPL2 装载表中的 `0x48000000`/`0x4a000000` 与 package 的 monitor/u-boot 目标一致（`spl2_table_matches=true`）。  
verdict：**pass**。

## C-native. 用重建产物跑完整 capsule 路径（GitHub Actions）

`.github/workflows/h700-native-artifacts-rebuild.yml` 在重建成功后直接运行 `scripts/sim-h700-native.py`，对重建的 `manifest.json` 与四个产物做一致性校验，并跑 preload→verify→cache→handoff→commit。

- run **47752374418** @ `4da86455`；运行页注解 `SIMC`：
  - `generation = 4056a2de0685b8c1098897868b551842a29be621447c58dcb4d9a2f360cd1310`
  - `package_matches = true`
  - `verdict = pass`
  - 文件 SHA-256 前缀：loader `1067b58bbb19f7ef`、image `d71e5bd87b23fb40`、firmware `dfbfd9fae8a6ad51`、native-generated.h `e80553837af77dc7`

**边界：** `package_matches` 指的是重建链内部的 package 一致；尚未与设备现场部署的 native generation marker 对比。

## 结论与边界

- A、C 给出了可重复的 host 证据；B 只证明了 SPL2 入口流程可进入，未证明表消费；
- 所有结果都不改变硬件门：`H700_MEMORY_LAYOUT_APPROVED=false`、`payload_execution_authorized=false`、DMA disabled；
- 下一步若要闭合 B，需要入口寄存器/SRAM 只读捕获，或能建模 EL3 与 X0/X18 上下文的环境。

运行：

```
python3 scripts/sim-h700-boot.py \
  --prologue build/a32-prologue.o \
  --boot0 build/boot0-primary.bin \
  --package build/toc1-package.bin \
  --spl2-report build/spl2-audit.json \
  --out build/sim
```
