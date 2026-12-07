# BaseOS 上游相关性与实机前 host-only 工作计划（2026-12-07）

**目标仓库：** `dengzhan007/Linkslot-Pico-for-H700`  
**目标分支审计代码 HEAD：** `824152b69c38723a4bc3d057bfd672689b586f54`  
**上游：** `pvaibhav/BaseOS`  
**结论：** 有可利用的 H700 研究资料与验证方法，但没有应直接合并到本项目的 BaseOS 运行时或启动链代码。上游工作主要服务于 Linux / mainline Linux 交接；本项目仍以裸机 LK + Rust `no_std` Linkslot 为目标。

## 1. 上游版本基线

| 上游分支 | 审查基线 | 日期 | 重点 |
|---|---|---|---|
| `main` | `a3ff780d1c3978ed4784b696c7f5f95b7e013abd` | 2026-12-01 | BaseOS 1.6.x 开发线；最新提交为 Vulkan/PanVK 构建与依赖闭包检查 |
| `feature/mainline-kernel` | `2186792d4473e22a9538c5a8bd7ab2bdb6d8fffd` | 2026-11-06 | BaseOS 2 / mainline Linux 实验；包含 H700 SPL、native handoff、EL3 helper 与验证脚本 |

此外，`main` 在 2026-11-26 合入 `071f2ae12133e94105c020e32a26d3f51d705494`（v1.6.0-pre H700 boot speed optimizations）。这些是上游 Linux 启动链的优化记录，不等同于本项目裸机载荷启动路径的性能证明。

## 2. 哪些内容有帮助

### 2.1 可作为只读参考

1. **RG SP U-Boot MMC 静态分析：** [`uboot-mmc-rgsp.md`](https://github.com/pvaibhav/BaseOS/blob/a3ff780d1c3978ed4784b696c7f5f95b7e013abd/experiments/h700-boot-speed/uboot-trace-notes/uboot-mmc-rgsp.md) 记录了该 RG SP U-Boot 的 SMHC0、CMD16/CMD17/CMD18/CMD12、IDMA descriptor 链、缓存 flush 和 CNTPCT 计量方式。它适合用作命令/错误处理核对清单；对象是 **RG SP 的 U-Boot 二进制**，不是 RG34XX 非 SP 的 Linux 4.9.170 #19 驱动或寄存器资格证据。尤其不能据此确定本机 IDMAC shift、descriptor 所有权或 DMA 可启用。
2. **Native capsule / attempt 状态机：** [capsule README](https://github.com/pvaibhav/BaseOS/blob/2186792d4473e22a9538c5a8bd7ab2bdb6d8fffd/experiments/h700-boot-speed/native/capsule/README.md) 与 [native-attempt.h](https://github.com/pvaibhav/BaseOS/blob/a3ff780d1c3978ed4784b696c7f5f95b7e013abd/src/native-attempt.h) 可作 generation、stock fallback、拒绝路径和重试协议的交叉参考。其协议使用 RTC retention 字段和其自身的 capsule 布局；必须与本仓库 pin、vendor_resume、Linux attempt_ack 和现有载体协议逐项比较，**不得复制寄存器写入或绕过当前 generation 锁**。
3. **H700 SPL / BL31 handoff 资料：** [SPL README](https://github.com/pvaibhav/BaseOS/blob/2186792d4473e22a9538c5a8bd7ab2bdb6d8fffd/experiments/h700-boot-speed/spl/README.md) 记录 vendor monitor、AArch32 BL33 交接、SRAM 区域和 SPL 测试边界；[mainline helper README](https://github.com/pvaibhav/BaseOS/blob/2186792d4473e22a9538c5a8bd7ab2bdb6d8fffd/experiments/h700-mainline/helper/README.md) 说明 EL3 helper 如何把系统交给 mainline Linux。它们可帮助定位资料和设计 host 测试，但 helper 的目的、内存记录、FDT 与交接协议均不同，不可直接替换本项目 LK 第二级方案。

### 2.2 暂不移植

- **PanVK / Vulkan（`main` 最新提交）：** 运行在 Linux 的 stock `mali_kbase` 驱动和 fbdev 上；本项目当前没有 Linux kernel、kbase 驱动或 fbdev。它是后期显示/图形研究素材，不是裸机 GPU HAL，当前不引入。
- **BaseOS 1.6 启动优化：** squashfs block size、Linux initcall、延后 USB/SDIO 模块、kernel/FDT 修改和 boot userspace 优化都依赖 BaseOS 的 Linux 路径。可以学习测量纪律，但不能拿这些改动优化 LK/BL33 裸机链。
- **BaseOS 2 EL3 helper：** 目标是构造 mainline Linux 的 Android/BOL4 + FDT 交接；本项目的第二级目标是 LK/H700 runtime + Linkslot。架构不同，不复制其 handoff record、地址或布局。
- **RG SP 参数：** 不将 RG34XX SP 的 panel、GPIO、MMC、时钟或内存参数套用到 RG34XX 非 SP。

## 3. 本仓库最新状态

- 当前审计代码 HEAD：`824152b69c38723a4bc3d057bfd672689b586f54`；该代码提交之后新增了 SPL direct-boot candidate 与真实 loader fixture 集成。
- **RG34XX BL31 static memory audit #651 / run [47732759767](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47732759767) @ `a461e6b5a1ca9f2c660700a837cc4cfaa05ea3a8`：** workflow success；匹配 monitor 107,216 B、SHA-256 `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`，1,849 reachable、0 extent findings、1 getter、5 indirect unknown、0 decode gaps，B2 结果 `incomplete`，P1 未闭合。
- 替代 handoff 分析不再推荐继续堆叠 BL31 静态分析；当前优先评估 pinned SPL 直启并跳过 BL31。BaseOS SPL pin 为 `cbe253a43f46cf551cc9a6c79a84015bde3686cf`；现有文本 scanner 仅是源码初筛，下一步必须使用真实链接 SPL ELF/map/objdump/CFG。
- AArch32 entry stub 当前写 `SCR_EL3=0x1`；Cortex-A53 TRM 的 SCR_EL3 [5:4] 为 RES1，目标 MIDR/Revision 尚需精确核对。入口 stack/MMU/cache/VBAR/timer/GIC/watchdog 状态也未形成完整 ledger。
- **H700 4 MiB FAT32 host fixture #3 / run [47738314003](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47738314003) @ `824152b69c38723a4bc3d057bfd672689b586f54`：** success；fixture 已通过真实 shim loader，不再列为待接入生产 loader 的任务。
- H616-family IDMAC golden tests、generation lock、memory manifest 与计量工具仍按各自证据范围使用；这些 host 产物不改变设备资格门。

## 4. 下一步不需要实机的工作

按最新 P1 判断，host/source/CI 实施顺序如下；详细通过/停止判据见 [H700 最新启动链审计与实施方案](h700-latest-audit-implementation-plan-20261207.md)。

| 顺序 | 工作 | 具体执行 | 验收与停止条件 |
|---|---|---|---|
| 1 | **修正 EL3→AArch32 SCR 与入口契约** | 先锁定 H700 CPU MIDR/Revision 与 Cortex-A53 TRM；根据 RES1/RES0 重推 SCR_EL3；同步 header、assembly、tests、checker、manifest | 当前 `0x1` 不合格；`0x31` 仅为候选。CPU 身份或寄存器依据不明即停止，不猜常量 |
| 2 | **完成 A32 初始状态 ledger / stackless prologue** | 核对 SCTLR_EL1/MMU/cache、VBAR alias、SVC SP、CPACR/FPEXC、timer、GIC、watchdog 和寄存器 ABI；SP 初始化前无栈依赖，mapping 未知前无 UART/MMIO | 每项有来源、初态和初始化策略；未知项明确 UNKNOWN，不依赖 BL31 继承状态 |
| 3 | **真实 SPL ELF/map/CFG 审计** | 对固定 SPL pin 做可复现 host build，在 payload preload/verify 后替换 monitor handoff；验证唯一最终入口、间接边、状态设置、watchdog 和 stock fallback | 使用真实链接产物而不是 regex 文本扫描；未知分支/解码缺口 fail-closed；SPL code < `0x2c000`、BSS < `0x34000` |
| 4 | **payload / memory / recovery host 状态机** | 统一 loader、payload、stack、BSS、vectors、staging、descriptor memory manifest；覆盖 generation/native attempt pair/ack/vendor_resume、失败恢复和 watchdog 交接 | 不写 RTC/GP/WDT，不伪造 generation；unknown owner 拒绝；候选不标记可安装 |
| 5 | **修复 32 KiB build CI** | P3 hardware-opt-in 超限变体改为预期拒绝测试，或把服务移到二级构建 | 保持 32 KiB 不放宽；Rust workflow 不得因预期 size rejection 而跳过无关检查 |
| 6 | **MMC source identity / DMA** | 尝试恢复现场 Linux 4.9.170 #19 精确 driver fingerprint 和配置 | 未精确匹配前 DMA disabled；此项不阻塞使用 SPL native preload 做 host feasibility |
| 7 | **既有 4 MiB loader fixture 只补具体缺口** | 生产 loader 集成已完成；只在发现新的 absolute LBA/header/CRC/fragment/staging/error edge 时补测试 | 不重复基础 fixture；host 结果不批准实际 DRAM 窗口或硅片性能 |

### 依赖与并行

- 第 1 项是入口修正的前置条件；第 2 项紧随其后。
- 第 3 项依赖 A32 entry contract 与最小状态 ledger 已审定；真实 ELF 构建可提前准备，但不得把未定案 stub 链入候选 payload。
- 第 4、5 项可并行；第 6、7 项为低优先级独立工作。
- 上游 BaseOS 只作为只读参考，不整套合并 PanVK、mainline Linux helper 或 RG SP 参数。

## 5. 安全与范围边界

本计划为 host / source analysis / CI only。**不进行**写卡、上电、FEL、MMIO、SMC/PSCI、RTC/GP/WDT 写入、DMA 启用或 payload 执行。不得把 BaseOS mainline / RG SP 的资料解释为 RG34XX 非 SP 硬件资格证据。

以下状态保持不变：

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                          = disabled
```

P1 的代码静态分析即使得到完整的 `no_reference`，也仅覆盖匹配 BL31 镜像中被分析的 CPU 代码；它不能独立排除 secondary CPU、secure-world、DMA/IOMMU 或其他 bus master 的写入，因此不能单独批准 32 KiB extent。
