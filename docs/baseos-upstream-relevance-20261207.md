# BaseOS 上游相关性与实机前 host-only 工作计划（2026-12-07）

**目标仓库：** `dengzhan007/Linkslot-Pico-for-H700`  
**目标分支 HEAD：** `5f6d742fc9b7704dc0826219917ec94234eb072e`  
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

- 当前 HEAD：`5f6d742fc9b7704dc0826219917ec94234eb072e`，最新改动集中于 BL31 extent 静态控制流分析与五条间接边的来源分类。
- [BL31 static memory audit #650](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47730878701) / run `47730878701`：success。成功表示 audit 程序、匹配输入身份与 host 测试按预期运行；分析结果仍是 `incomplete`，并非 P1 通过。
- 匹配 monitor：107,216 B，SHA-256 `676bc020…`；可达 1,849 条指令，extent memory findings=0、地址 getter materialization=1、未解析运行期间接边=5、decode gaps=0。五条边的目标来自 BSS 函数指针、参数跳转表、上下文/返回寄存器或结构体成员；仅靠立即数和常量表分析无法闭合。
- 已有 host 产物：H616-family IDMAC descriptor builder/golden tests、独立 32 KiB shim 与第二级构建、4 MiB GPT/FAT32 碎片链 fixture、分段计量、初始 memory-range manifest、generation lock 校验。它们各自的设备匹配与硅片边界仍按对应专题文档处理。

## 4. 下一步不需要实机的工作

优先完成能为 Milestone A 降低硬阻断的工作；P4 和载体工作可并行，但不能替代 P1。

| 顺序 | 工作 | 具体执行 | 验收与停止条件 |
|---|---|---|---|
| 1 | **P1-B2：BL31 间接边数据流分析** | 以固定 monitor SHA 为输入，追踪五个调用点的 caller 参数、BSS/结构体初始化写入、函数返回值、dispatch table 和上下文来源；增加 AArch64 指令/内存状态分析，输出每条边的目标集合与证据链 | 每个目标都必须有有界、完整来源；未知内存写入、外部状态或未建模指令均 fail-closed。新增合成测试覆盖 BSS、表项、函数指针、返回结构体和未知写入。若数据流无法静态闭合，明确结论为 INCOMPLETE，转做替代 handoff 可行性分析，不继续重复同类扫描 |
| 2 | **恢复 Linux 4.9.170 #19 MMC 驱动身份** | 仅从已有报告、固件/内核工件、模块元数据、符号和已存档源码追踪精确 kernel build/source fingerprint；与 `sunxi_mmc_cfg`、descriptor shift、DMA/cache/barrier 路径比对 | 必须把具体 source revision / binary identity / 配置联系起来。无法精确匹配就记录缺失并维持 DMA disabled；Linux 主线 H616 和 RG SP U-Boot 均只能作为 family 对照 |
| 3 | **测试载体协议可重复构建与拒绝路径** | 在 host 上对正式 generation/capsule builder 做 clean rebuild、源 hash 冻结和产物 compare；覆盖 generation mismatch、vendor resume、native attempt pair、Linux ack 缺失/存在、损坏/部分写入模型 | 只生成/验证文件和状态机，不施加 RTC/GP/WDT/MMIO 写入，不伪造 generation，不改变当前 source lock；产物不能标记 durable-install 或 hardware-qualified |
| 4 | **4 MiB FAT32 fixture 接入生产 loader 路径** | 现有 fixture 已验证 4 MiB 碎片 FAT32 与 64 KiB 分块；下一步检查测试是否真正调用 shim 的生产 loader/plan/read 接口，补齐 GPT absolute LBA、64 B header、分块 CRC、簇链错误与 staging 边界的端到端组合用例 | 不能只测试独立 FAT adapter 或自造算法；测试必须复用生产解析/加载代码。2 MiB 窗口整体装入 4 MiB 必须拒绝；分块模型仅证明软件算法，不批准真实 DRAM 地址 |
| 5 | **扩展第二级 memory manifest** | 在已有 `config/h700-memory-ranges.json` 和 `tools/h700-memory-contract.py` 基础上，核对 ELF 的 text/rodata/data/BSS、stack、heap、page tables、payload/staging、descriptor 与 DMA buffer 是否全部入账；为 owner、memory type、cacheability、execution 权限和来源增加显式 UNKNOWN/证据字段 | 重叠、越窗、缺字段、未 pinned 或 UNKNOWN owner 一律拒绝；`memory_layout_approved` 永远由独立证据门控，host manifest 通过不能置 true |
| 6 | **AArch32 计量工具补强** | 对现有 CNTPCT read/CRC/other 分段计量做 A32 反汇编/交叉编译核验；补计数回绕、零长度、缺失标签、分段总和和扇区一致性的 host 测试 | 只验计量代码和解析器；x86/Unicorn 结果不作为 Cortex-A53 实际吞吐结论，真实速率保留到获批实机测试 |

### 依赖与并行

- 第 1 项是 A 阶段最优先事项；其结果决定当前 BL33 extent 的静态软件访问路径是否还能证明。
- 第 2、3 项相互独立，可并行；第 2 项若无法恢复精确驱动，不要为了“让 DMA 可用”猜测配置。
- 第 4、5、6 项可在 host/CI 并行推进，但都不改变 P1 或内存 owner 门。
- 上游 BaseOS 只作为只读参考；没有必要为了 PanVK 或 mainline Linux helper 新建移植分支。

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
