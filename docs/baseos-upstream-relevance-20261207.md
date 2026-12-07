# BaseOS 上游相关性与实机前 host-only 工作计划（2026-12-07）

**目标仓库：** `dengzhan007/Linkslot-Pico-for-H700`  
**目标仓库最近已审计构建基线：** direct SPL build commit `924a8134ac687a20f0d81322647c9da69d068b54`；patch/audit commit `cf78863ad3a66c630c37cd729313c6d1c26b7a54`  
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

- 当前分支 HEAD 18f9df8e90d49124f6174ea96ab90444cf703796；最新 SPL 构建提交 924a8134ac687a20f0d81322647c9da69d068b54；patch/audit 代码 cf78863ad3a66c630c37cd729313c6d1c26b7a54。
- BL31 B2 仍 incomplete：1,849 reachable、0 extent findings、5 indirect unknown、0 decode gaps；停止同类扫描。
- BaseOS-MultiFrontend SPL pin cbe253a43f46cf551cc9a6c79a84015bde3686cf + U-Boot v2026.10 已由 Actions 真实构建。H700 direct SPL build audit #27 / run 47763807147 @ 924a8134ac687a20f0d81322647c9da69d068b54 success；artifact 包含 49,152 B SPL raw、ELF、map、audit JSON 和 hashes。ELF allocated span 45,608 B，BSS 0x30000..0x306c0，数值尺寸门通过。
- 当前 audit verdict=checked 不是 CFG：handoff_call 是全 executable image 搜索结果，未从 _start 证明可达；38 条 indirect branch 未解析且不触发 incomplete。
- patch 只覆盖 TOC vendor-handoff 路径；direct call 在 found==13 后发生，早于原 vendor header/FDT/watchdog 尾部操作；native-boot.c default path 未纳入本次构建。项目 Linkslot payload、entry/vector 与 TOC item 尚未 hash/symbol 绑定。
- SCR=0x31、A32 state ledger 和候选 stackless prologue 已有 host 检查；最终 SPL ERET 机器码与项目 LK payload 尚未证明使用同一实现。
- 32 KiB over-budget expected-rejection 已由 run #208/#1518 通过；4 MiB FAT32 生产 loader fixture 由 run 47738314003 @ 824152b69c38723a4bc3d057bfd672689b586f54 通过。
- second-stage window、staging、descriptor owner/cacheability 仍 unknown；watchdog measured=false；DMA disabled。

## 4. 下一步不需要实机的工作

| 顺序 | 工作 | 具体执行 | 验收与停止条件 |
|---|---|---|---|
| 1 | patcher / ERET 单一实现 | 修正真实 U-Boot worktree source/object 应用；统一 inline ERET 与共享 A32 stub；在最终 ELF 核验 SCR/SPSR/ELR/VBAR/ERET | stub 唯一且机器码通过；handoff 顺序明确 |
| 2 | SPL handoff CFG | 从 _start 追踪 payload load、TOC verify、错误路径和唯一 direct handoff；路径相关 indirect edges fail-closed | 证明 direct call 可达且唯一；unknown/gap → incomplete |
| 3 | 项目 payload binding | 将项目真实 32 KiB LK / second-stage ELF/raw、entry/vector symbols、TOC offsets 与 SHA/generation manifest 绑定 | host 端到端 fixture 校验入口、vector、hash/size；不产安装镜像 |
| 4 | memory/watchdog/recovery | 汇总 Boot0/SPL/SPL2/U-Boot/payload memory map；测试 watchdog reset、attempt pair、ack/vendor_resume 与 stock fallback | 所有 owner 有来源；unknown fail-closed；measured 保持 false |
| 5 | 定向 CI | direct SPL/A32/minimal link/Rust/P3/second-stage/FAT32 按 paths 运行 | 每个 run 有 run id + commit SHA；32 KiB hard cap 不变 |
| 6 | 低优先级 | Linux 4.9.170 #19 exact MMC identity 与 4 MiB 新错误边界 | 驱动身份未匹配前 DMA disabled；不重复基础 loader fixture |

已不再列为待办：真实 SPL ELF build、32 KiB expected-rejection、4 MiB FAT32 生产 loader 基础集成，均有上述 host CI 证据。

### 依赖与并行

- 先修 patcher 与唯一 ERET stub；CFG 必须基于该实际构建产物。
- payload binding 依赖入口地址和 vector symbols 固定。
- memory/watchdog/recovery host model 可并行，但不能打开 hardware gates。
- BaseOS 只作为 pinned SPL 技术来源和只读参考，不引入 Linux userspace、PanVK、mainline helper 或 RG SP 参数。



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
