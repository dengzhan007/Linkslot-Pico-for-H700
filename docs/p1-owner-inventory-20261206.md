# P1 owner 清单（2026-12-06）

本文件只做**整理**，不产生新证据。目的：把 P1 已排除项、仍未知项和各自的证据边界列在一处，避免下一轮重复同一种扫描。

**总门状态：** `H700_MEMORY_LAYOUT_APPROVED = false`；32 KiB BL33 extent 的排他所有权**未证明**；禁止 canary、禁止 speculative MMIO。

## 一、已排除或已收窄（可复核）

| # | 结论 | 证据类型 | 证据出处 | 仍然不覆盖 |
|---|---|---|---|---|
| 1 | CPU0 的活动 BL33 执行路径在硅片上可持续工作 | **硅片** | P0 v3：心跳 1–47，跨度 159.674 s，无 stock 回退 | 不证明总线安静，不覆盖其他 master |
| 2 | 匹配 BL31 对活动 `[0x4a000000,0x4a008000)` 无显式内存操作候选 | host（重叠解码扫描） | 全镜像扫描，固定 monitor SHA `676bc020…`，0 个候选 | 间接地址、动态调用、其他 stage、DMA/IOMMU、secure world |
| 3 | 其余名义槽 `[0x4a008000,0x4a100000)` 的 2 个 raw-word 候选是 `EOR` 编码，不是内存引用 | host | 同上，逐条反汇编 | 同上 |
| 4 | native SPL 的 SD 数据搬运是 CPU/FIFO，不是 system-DMA 提交 | host（源码，source-only） | BaseOS pinned `native-boot.c` → U-Boot v2026.10 `sunxi_mmc`（`ACCESS_BY_AHB`） | 不覆盖 `sunxi_board_init()` 其他 helper、其他外设 |
| 5 | 只读采集的 stock SPL2 在 MMC 例程里用 CPU `ldr/str` 搬运 | host（反汇编） | SPL2 组件 SHA `cdfc6d48…`，`0x29f20/0x29f54` | 不覆盖其他 SPL helper 或 master |
| 6 | BL31 的 PSCI 回调只写 `DMA_IRQ_EN(0/1)`，未见 `DMA_ENABLE` 或 `DMA_LLI_ADDR` | host（跨函数实参传播） | CI #624/#626 | 不证明初始 handoff 时执行，不证明无其他 DMA 访问 |
| 7 | `PSCI_AFFINITY_INFO` 在匹配固件里会读改写 CPUCFG/DBG/AON 寄存器，**不是被动查询** | host | CI #614 | 因此不得调用它作为副核状态探针 |
| 8 | 匹配 BL31 的 GIC/CCU 回调写入落在 family layout 的 reserved / `PLL1_TUN` 区，语义未知 | host | CI #640/#642/#646 | family 资料 ≠ exact target silicon |
| 9 | 该 BL31 镜像内不存在可经实参传入的 IOMMU 基址构造 | host（MOVZ 扫描 + 调用边界传播） | 本地只读解码 2,520 条 MOVZ，0 条构造 `0x030f0000` | 不覆盖总线活动、表驱动路径、SPL |
| 10 | 入口 SCTLR 与 cache/scratch 相干性可复现 | **硅片** | P2：`DIAG_SCTLR=0x30c00822`、`MMU_TABLE_DEV=0`、`SCRATCH_*_BAD=0`，两次冷启动一致 | 仅 `0x7f000000` 4 KiB，不代表 32 KiB extent 或第二级窗口 |
| 11 | 已批准 scratch `0x7f000000` 4 KiB 两次冷启动零不一致 | **硅片** | P1 补充判据，约 170 s 持续区间 | 不等于所有权；不覆盖 DMA/secure world |
| 12 | **BootROM 保留 FEL**：无卡 + USB 上电时枚举出 `USB\VID_1F3A&PID_EFE8`（Allwinner FEL） | **硅片** | 2026-12-06 一次性上电，主机侧 PnP 枚举，设备处于 FEL 静止状态 | 只证明存在早期观测通道；不证明可读 DRAM/CPUCFG（需 xfel 加载载荷），也不构成任何所有权结论 |
| 13 | **FEL 时刻 DMA 全空**：`0x03002000/004/020`、通道 `0x03002100/140/180/1C0/200` 全部读为 `0x00000000` | **硅片**（xfel `read32`，只读，未执行载荷） | 2026-12-06，芯片 ID `0x00182300`；此刻尚未执行 SPL/BL31 | 仅代表“BootROM 停在 FEL 时”的基线；任何后续非零值必由 SPL/BL31/后续阶段产生，但尚未取得 BL33 入口时刻的对照 |
| 14 | CPUCFG 在 FEL 时刻：`0x09010040/44/48`、`C0/C4/C8`、`0x09010100/104/108` 均为 0；仅 `0x09010080 = 0x000e0000` 非零 | **硅片**（xfel `read32`，只读） | 同上 | **不能解读为“CPU1 状态”**：偏移量来自 A31 时代的 `cpucfg.h` 结构，未确认与 sun50iw9 布局一致；仅记为原始值，留作跨启动比对 |
| 15 | **BL33 入口时刻 DMA 读回全 0** | **硅片**（`MEM_READ`，只读） | 2026-12-06，镜像 `3c389187`；对照读 `0x4a000000 = 0xEA0003FE` 证明读通路有效 | **不能解释为“通道空闲”**：同一时刻 `dma_gate_reset(0x0300170C) = 0`，即 DMA 块未被开时钟；已有 #17 差分证据。该读数只能记为“块被门控时读到 0” |
| 17 | **CCU 门控差分**：`dma_gate_reset(0x0300170C)=0`、`iommu_gate_reset(0x030017BC)=0`，而作为对照的 `sd_gate_reset(0x0300184C)=0x00010001` | **硅片**（`MEM_READ`，只读） | 同上；SD 块当时正在读卡，必为已开时钟，因此 `0x00010001` 代表“已开启”的形态 | **据此修正 #15**：DMA/IOMMU 读回 0 是门控结果，不能当作“未启用”的证据；位定义未取得，只做差值判断 |
| 16 | CPUCFG 在 BL33 入口的原始值（按 32 字节步长） | **硅片**（`MEM_READ`，只读） | `0x09010000=0x13000100`、`0x09010010=0x80000000`、`0x09010018=0x00000010`、`0x09010020=0x22222222`、`0x09010024=0x0018001A`、`0x09010060..6C=0x107/0x106/0x106/0x106`；`0x09010004..0C`、`0x09010014/1C/28/2C`、`0x09010040..4B`、`0x09010100..10B` 均为 0 | 偏移来自 A31 结构，与 sun50iw9 不符（真实核块步长为 0x20），**仅记原始值，不做语义断言**；`MEM_READ` 单次上限 32 字节（64 返回 `BAD_ARG`） |

## 二、仍未知（P1 的核心未闭合项）

| # | 未知项 | 为什么现在答不了 | 可推进的方式（host 优先） |
|---|---|---|---|
| 1 | 32 KiB extent 的**排他所有权** | 现有证据全部是 CPU 侧；无总线 trace | 只接受新的、能回答具体 owner 的证据；不重复扫描 |
| 2 | CPU1–CPU3 在 BL33 entry 的状态 | 匹配 BL31 有 `CPU_ON` 回调，但无证据表明 handoff 时执行 | 已确认 FEL 可用（本表 #12），可经 FEL 早期视角读取；不得调用 SMC 探针 |
| 3 | secure world / TEE 在 BL33 时刻的活动 | `CONFIG_TEE/OPTEE=y`，但只有 Linux-time 证据 | 需要早期捕获或匹配固件路径分析 |
| 4 | DMA 是否真的发生过 transfer | 只证到寄存器写入，无 LLI 提交与通道 enable 的正向证据 | 静态追踪 `DMA_ENABLE`/`LLI_ADDR` 写入路径 |
| 5 | IOMMU context / 页表在 BL33 时刻的状态 | 只有 aperture 基址不可构造的负向证据 | 追踪 context 描述符写入路径 |
| 6 | 其他 master（DE/VE/CSI/G2D）是否访问该窗口 | 静态扫描只覆盖 CPU 指令流 | 需要总线级证据 |
| 7 | 间接地址 / 动态调用路径 | 重叠解码不是完整 CFG | 需要更完整的符号化/CFG 分析 |
| 8 | exact stock kernel source 与 BL31 构建身份 | build ID 已解出 `a1d211f8…`，source commit 未匹配 | 继续匹配来源，不拿 family 冒充 |
| 9 | 第二级窗口 `0x50000000` 的 owner / 属性 / 执行一致性 | P4 遗留 | 等 P1 或架构决策；当前不得当作可用 DRAM |
| 10 | PFN `0x40000`、`0x60000`、`[0x7ec00000,0x7fc00000)` 的 owner | 三次采样互不一致，本身即说明状态在变 | 记录为不一致，不作结论 |

## 三、下一轮的工作约束

1. 只做能回答上表具体行的问题；不做"再扫一遍同样范围"。
2. 每条新证据必须标注：**硅片 / host / family-reference**，并写明不覆盖什么。
3. 不写 canary、不调用 SMC/PSCI 探针、不读未证明语义的 MMIO。
4. 上机只在出现"必须硅片才能回答"的具体问题时安排，且多个观测点合并进同一镜像。

## 四、与 P4 的接口

P4 的性能门已判定未达成（PIO 上限约 0.47 MB/s，详见 [p4-acceptance-status](p4-acceptance-status-20261206.md)）。其遗留项不在本文件推进，仅登记：

- 第二级载荷构建目标（CI 分层）；
- 第二级窗口 owner/属性；
- IDMAC 在真实镜像中的落位（描述符契约已完成，`h700_mmc_dma_desc.h`）。
