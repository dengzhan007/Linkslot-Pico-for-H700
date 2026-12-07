# 开发路线与阶段验收

本文只定义**未来阶段、依赖顺序和验收标准**。当前进度与具体阻断统一见 [CURRENT-STATE.md](CURRENT-STATE.md)；按日证据见 [journal/](journal/)。本文件不追加逐日流水。

## 总体原则

1. 先证明最小 LK BL33 proof-of-life，再建设完整运行时，最后集成 Linkslot 产品。
2. 首台设备只针对 RG34XX 非 SP / H700；不把 MTK、H616 或 RG34XX SP 的寄存器、时钟和电源参数直接套用。
3. 上游 Linkslot 固定使用 main 1.0.49；上游升级通过独立快照、差异审计和可重复 overlay 完成。
4. host tests / cross-build / Unicorn 只证明其明确覆盖的范围，不替代实机资格化。
5. 任何设备写入、外设寄存器施加或 payload 执行都必须单独通过安全审查和授权。

## Milestone A — 最小可诊断 LK 启动

**目标：** 沿现有 stock Boot0 / SPL / vendor BL31 路径进入 32 KiB AArch32 BL33 loader extent，执行 pinned LK CRT0、异常向量和最小 `kmain`，通过 UART0 发出唯一成功标记，然后 halt。

**A 范围内：**
- 真实 LK 入口和最小链接，不启动完整 scheduler。
- 有界、只写的 UART0 proof-of-life writer；仅依赖经证明的继承状态。
- 固定 native / SPL / capsule / loader 的输入身份、完整 hash、readback 和可重复 artifact。
- 证明 loader slot 的 silicon ownership / lifetime；证明首测观测链在 BL33 阶段可用。
- 精确 preflight、恢复步骤、单次授权和少量重复冷启动。

**A 不包括：** GIC/timer、scheduler、heap/newlib、SD/VFS、Rust 前端、显示、输入、音频、RTC 或模拟器核心。这些不应倒灌为首测前置条件。

**验收：**
1. host 侧构建与包裹/链接边界可重复，raw 不越过 32 KiB extent。
2. memory ownership/lifetime 有足够硅片侧证据，候选范围不与 BL31/secure/DMA/其他 master 冲突。
3. UART marker 从实际 BL33 入口可观测；静默时有明确的失败归因路径。
4. 用户对精确镜像和单次测试明确授权；冷启动结果可重复。
5. 所有安全标志只有在对应证据闭合后才更新，不以构建成功替代硬件验收。

## A → B 过渡 — 从「能出字」到「能自举」

A 剩两条验收没闭合：**槽位的硅片侧生命周期**与**可重复冷启动**。B 的任何服务又都住不进 32 KiB loader extent。这一段专门处理这两件事，并在此之前先把"调试窗口"变成可用长度。

逻辑依赖固定为 P0 → P1 → P2 → P3 → P4 → P5；P1 的 32 KiB extent 排他所有权是 A → B 的硬门。后续阶段曾在单独授权的诊断/测试镜像中提前取证，不代表可以跳过 P1，也不构成 B 开始或产品硬件资格化。

**门槛解释：** P1 的 scratch 补充判据不等于 32 KiB BL33 extent 排他所有权；只有后者闭合，A 才能完成并允许 B 开始。

| 步 | 目标 | 通过判据 | 明确不做 |
|---|---|---|---|
| **P0** 有界喂狗（**2026-12-02 通过**） | h700_minimal_boot() 在诊断块之后进入计数有界的循环；每轮**先**经独立喂狗原语重启 watchdog，**再**经已验证 UART 输出本轮序号，最后执行有界 CPU 延迟。单步延迟必须远小于一个 capsule 窗口（~16.7 s），整个序列必须跨越它——否则"序列跑完"与"喂狗根本没用"在捕获上无法区分 | **Host 前置判据：** 默认 Make 配置不链接 WDT writer；合法 opt-in 配置启用有限参数；缺 UART/非最小启动/非法 feed count/delay 均 fail-closed；opt-in A32 ELF/raw 无未解析符号且 raw 与 runtime/BSS 均在 32 KiB 槽内；host seam 精确验证单次 keyed CTRL write；Unicorn 合成模型验证 heartbeat 1..N 与恰好 N 次 WDT_CTRL 写入、无其他 SoC 写；Windows firstboot fixture 验证有效序列接受、跳号序列拒绝、legacy capture 兼容，以及"完整序列但首末跨度不足一个窗口"必须拒绝（`-P0MinimumSequenceSpanSeconds`，默认 16.7）。**硅片判据：** N 条心跳连续递增全部出现（当前 N=48，单步 4,000,000 次迭代），且第 1 条与第 N 条的时间戳跨度 ≥ 16.7 s → 阳性，喂狗确实在延展窗口；若序列在第 N 条之前断裂、且断点距入口约一个窗口（16.7 s）→ 阴性，喂狗未生效，停在 P0，断点位置同时给出真实速率标定（≈16.7 s / 断点序号）；若序列连续但采集窗口比最后一条早 3 个窗口以上、且 LK marker 之后没有 stock 标记 → **截断档阳性**（`PASS_P0_FEED_EXTENDS_WINDOW`，`-P0TruncatedMinimumSpanWindows`，默认 3），必须同时打印观测条数与期望条数，缺失的尾条只能记为缺失、不得推断；提高 feed 上限时序列跨度随之变长；同一配置两次冷启动心跳数一致（±1） | 不做无界喂狗；喂狗原语只向 WDT_CTRL 单次写入，不读改写 CTRL、不写 CFG/MODE、不碰其他 MMIO；不依赖未经 BL33 资格化的 timer；host 测试参数不是硅片时序校准值；不得用"单步延迟长到吃满窗口"的配置去凑心跳数（750,000,000 与 150,000,000 两轮均只出 1 条心跳，现已定量归因：实测 ≈1.15 M 次迭代/秒，两者分别需要 ≈650 s 与 ≈130 s 才够第 2 条）；延迟量级必须由实测速率反推，不得用下界反推的估算 |
| **P1** extent 生命周期（A → B 硬门） | 对 32 KiB loader extent 建立 BL31、secure world、CPU1–CPU3、DMA/IOMMU/其他 bus master 的逐 owner 生命周期证据。先匹配 RG34XX exact kernel/source/config 与 Boot0/native SPL/BL31 路径；只有独立证据足以批准具体写入窗口后，才可另行授权 canary。已将 native SPL `blk_dread()` 对应的 pinned U-Boot v2026.10 sunxi-MMC 路径追到 CPU/FIFO 搬运，缩小这一条 SD DMA 疑点；只读捕获的 stock clean-cold SPL2 机器码（非项目 native SPL payload）也独立显示 MMC FIFO 与 buffer 间由 CPU `ldr/str` 搬运（[反汇编报告](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-spl2-mmc-pio-20261202/README.md)） | **前置判据：** 逐项证明候选写入范围在整个测试区间无其他 owner/consumer，且与执行代码、栈、BSS、向量表和页表完全不重叠；若任一主设备所有权未知则停步。当前已从 `/sys/kernel/notes` 解出 RG34XX linked-kernel GNU build ID `a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68`，但 exact stock kernel source commit 仍未匹配；新增 root-ADB inventory 只补 Linux-time config/driver binding，不替代 BL33 handoff 证据。MMC PIO 结论只限该驱动路径，不排除 `sunxi_board_init()` 其他访问、其他 master、BL31 或 secure-world。**补充测试：** 仅在获批独立 scratch 区持续 ≥60 s 零不一致、两次冷启动一致后才可继续 | 不得把写 canary 当作所有权探针；不得覆盖 live BL33 code/stack/BSS/page table；不得把 Linux-time online/driver binding 视为 BL33 时刻证明；不得把 family kernel map 当作 exact target semantics；不得写入未获批 loader extent 或猜测 DRAM 窗口 |
| **P2** 入口 MMU/cache（**2026-12-03 完成**） | 先只读打印 SCTLR，确认 M/C 位与 BL31 留下的映射窗口；仅在 P1 已批准的独立 scratch 范围内做 cache 行为测试 | SCTLR 的 M/C 位取值确定且两次冷启动一致；scratch 写后回读及必要的受控 invalidate/clean 对照能解释 cache 命中与直通 | 不在这一步 install 自己的 MMU，不改 vendor BL31；不复用执行区或未经 P1 批准的地址 |
| **P3** SDC0 只读 + 身份比对 | BL33 内只读初始化 SDC0，读取 CID/CSD 并验证目标数据分区中的已知字节 | CID/CSD 与 RG34XX 板级 profile 一致；实际 FAT32 载荷文件通过长度及双 CRC 校验，可作为比原定 LBA16 单点读取更贴近产品的只读数据路径证据。无需为形式重复单独读取 LBA16 capsule | 不发写命令、不写卡；DMA 读必须先声明并单独评估 |
| **P4** 二级装载与运行时入口（架构分界） | BL33 保持为不超过 32 KiB 的最小 shim；从固定 FAT32 boot 分区读取 `lk-payload.bin` 到独立第二级窗口，校验后跳转。完整 LK/H700 runtime、Rust 前端和模拟器核心不得塞入 BL33 slot | payload 版本标识、双 CRC、fail-closed 跳转和长时服务已在此前测试镜像上实测；性能门仍要求 **4 MiB 冷启动加载 ≤ 1.5 s、读速保底 ≥ 3 MB/s（目标 ≥ 15 MB/s）、AArch32 CRC32 ≥ 50 MB/s**。目标窗口属性必须明确为 Normal-cacheable，或通过单独设计评审证明 uncached 路径满足性能与指令一致性要求。DMA 仅在 ownership/cache 守卫全绿且实测 ≥ PIO + 30% 后才可切换（见 [载荷加载预算](h700-payload-load-budget-20261204.md)） | 校验未通过不得跳转；shim 内不做文件系统写；不以扩大 32 KiB slot 解决链接超限 |
| **P5** 开发循环、恢复与发行封装 | 分离测试载体恢复、最终产品启动链更新和普通 payload A/B 更新；产品镜像不包含 BaseOS `baseos-update` | 整卡重刷路径有 SHA/readback/恢复步骤；设备侧恢复只有在写路径、原子提交、掉电一致性和可信源均闭合后才实施；native-attempt 闩锁按正式 generation/capsule 流程处理 | 不伪造 generation、不篡改 attempt pair、不写 RTC/GP 以绕过测试载体状态 |


### P4 实施顺序与架构边界

1. **BL33 与第二级分离。** BL33 只做最小入口、SD 识别、只读 FAT32 文件读取、容器校验和跳转；保持 32 KiB 链接/运行时/BSS 断言。完整 GammaOS LK/H700 runtime 与 Linkslot overlay 应以第二级 payload 构建，拥有独立 linker script、装载地址、内存范围 manifest 和尺寸预算。综合 CI 若把完整 LK overlay 链入 32 KiB 槽，属于测试目标分层错误，不能通过扩大槽位修复。
2. **读卡优化逐项资格化。** CMD18 已改为显式 build-time opt-in，默认恢复为已在硅片验证的 CMD17；8 扇区 CMD18/CMD12 host 用例已加入（不等于硅片资格化）。下一步检查 stop-response、R1/FIFO timeout、controller recovery 与失败后状态复位；CMD18 在新的单次硅片资格化前保持实验配置。
3. **时钟与读回。** 24 MHz HOSC 派生数据时钟的 CCU MMC0 clock config 与 CLKCR 均已在 shim 中读回，且已有硅片值；这两项只证明当前配置路径，不等于所有更高时钟档位已资格化。保留失败降档路径，未经单独验证不得提升到 50 MHz。
4. **性能计量。** host benchmark 不代表 A53。现有 4 MiB GPT/FAT32 fixture 已覆盖绝对分区 LBA、碎片簇链、64 KiB 分块、CRC 与损坏拒绝；下一步是确认其端到端复用生产 shim loader 路径。目标计量继续分别报告 read bytes/sectors、read elapsed CNTPCT、CRC elapsed CNTPCT、最终 CRC 与总加载时间。现有 2 MiB staging window 不得承载整体 4 MiB 文件，除非未来另有经证明的窗口。
5. **内存属性。** 当前 shim 明确在 MMU 关闭状态下进行物理访问；P2 的 cache/scratch 证据来自另一诊断镜像，不能当成 P4 payload window 已是 Normal-cacheable 的证据。第二级窗口的 owner、地址范围、页表属性、I-cache 同步和跳转约定必须独立闭合。
6. **DMA 暂缓。** 保持 AHB/PIO 为默认。IDMAC builder 已按固定 Linux 主线 H616-family 来源修正地址 shift、next pointer、64 KiB 长度编码、末项标志与 barrier，并有独立 golden tests；RG34XX Linux 4.9.170 #19 的精确 `sunxi-mmc.c`/`sunxi_mmc_cfg` 仍未匹配。ownership/IOMMU/cache/descriptor 生命周期未分别闭合前不启用 DMA；来源无法匹配则维持 PIO，不猜测配置。即使这些门通过，也必须在同一 4 MiB workload 上实测达到 PIO 的 1.3 倍吞吐后才可提出切换。

P4 的 host 优化、第二级 overlay 编译和 P1 owner 审查可以并行推进；但它们都不能提前打开 A/B/C 的安全门。下一次硅片测试需在 P1 的 32 KiB extent owner gate 与 P4 第二级窗口 owner/属性/执行一致性 gate 均闭合、且取得精确 SHA 的独立授权后进行，并将 4 MiB 吞吐、CRC 速率、MMC clock readback、CMD18、双 CRC、服务通道和供电域观察合并到同一镜像。


### 2026-12-07 实机前收敛顺序

截至 2026-12-07，原审计任务 1–7 的第一轮 host 实现已经落地：IDMAC family-reference builder/golden tests、独立 shim/第二级构建、4 MiB GPT/FAT32 fixture、分段计量、初始 memory manifest、generation lock 与 P1 观测决策。对应结论见 [H700 最终目标可行性审计](h700-final-goal-prehardware-audit-20261207.md)、[任务 2/3](h700-prehardware-tasks-2-3-20261207.md)、[任务 4/6](h700-meter-memory-contract-20261207.md) 和 [P1 观测路径决策](h700-p1-observation-decision-20261207.md)。

1. **P1-B2 静态数据流分析（第一优先级）。** 当前匹配 BL31 的可达 CFG 分析为 1,849 条指令、0 个已识别 extent 访存、1 个地址 getter、5 条运行期间接边、0 gaps，结论仍为 `incomplete`。下一步追踪 BSS 函数指针、参数 dispatch table、上下文/返回值和结构体成员的初始化与写入；未解析的运行期输入必须 fail-closed。若 B2 无法静态闭合，停止重复相似扫描并评估替代 handoff。即使得到代码级 `no_reference`，也不能单独证明 DMA、secondary CPU、secure-world 或其他 bus master 不写该内存。
2. **恢复精确目标 MMC 驱动身份。** 仅从已存档 inventory、reports、内核/模块工件和源码镜像恢复 Linux 4.9.170 #19 的精确 build/source fingerprint 与 `sunxi_mmc_cfg`。无法匹配则 DMA 继续禁用；Linux 主线 H616 和 BaseOS RG SP U-Boot 都只能作为对照。
3. **测试载体正式 generation/capsule 重建。** 完成 clean rebuild、源 hash 冻结、generation 与完整产物比对，并覆盖 resume、attempt pair、ack 缺失/存在、损坏/部分写入的 host 状态机。禁止真实 RTC/GP/WDT/MMIO 写入或伪造 generation。
4. **4 MiB FAT32 fixture 接入生产 loader 路径。** 已有 fixture 验证 GPT、合法 FAT32、碎片链、4 MiB 64 KiB 分块读取及 CRC/损坏拒绝；下一步核实其调用实际 shim loader/plan/read 代码，并补齐 64 B header、CRC、绝对 LBA 与 staging window 边界组合。
5. **扩展第二级 memory manifest。** 将 ELF text/rodata/data/BSS、stack、heap、页表、payload/staging、descriptor/DMA buffer 统一纳入范围/权限/来源契约；UNKNOWN owner、memory type、cacheability 或 execution 属性必须拒绝，不得由 host 测试自动批准。
6. **AArch32 计量核验。** 对现有 CNTPCT read/CRC/other 计量作 A32 反汇编/交叉编译检查，补回绕、零长度、缺失字段和分段守恒 host tests。真实 A53 速率仍只由未来获批的硅片测量确定。

**并行关系：** 第 1 项对应 A 的硬门；第 2、3 项可独立并行；第 4–6 项可在 host/CI 并行，但不能替代 P1。上游 BaseOS 的适用范围与参考清单见 [BaseOS 上游相关性审查](baseos-upstream-relevance-20261207.md)。

**下一次实机准入：** P1 extent owner、第二级窗口 owner/属性/执行一致性、host 测试、二级构建、可恢复载体和精确 artifact preflight 必须分别通过，并取得针对精确 SHA 的新单次授权。DMA 默认关闭。


**P0 实测结论（2026-12-02 14:17 +08，镜像 `9733a861…`，48 × 4,000,000）：** 心跳 `0x01`–`0x2f` 从 `+16.962 s` 连续打印到 `+176.636 s`，间隔稳定在 3.429–3.522 s，**LK marker 之后没有任何 stock 标记**。armed watchdog 若不被 reload，第 1 次喂狗后 16.7 s（`+33.7 s`）必复位，`+33.7 s` 之后不可能再出现 40 余条心跳；实际跑了近 10 个窗口 → **`CTRL=0x000014af` 确实 reload 看门狗，P0 成立**。观测 47/48 条是因为序列需要 `16.962 + 47×3.471 ≈ 180.1 s` 而采集窗口只有 180 s，属窗口预算错误，由截断档记录，不推断缺失尾条。同一次实测给出速率标定 ≈1.15 M 次迭代/秒，据此 v1/v2 的 1 条心跳得到定量解释，此前的"喂狗是否生效"歧义闭合。**本次不闭合 P1**：喂狗延展窗口与 BL33 槽位所有权无关。


**P1 进度更新（2026-12-02，P0 v3 硅片运行证据已归档）：**

- P0 v3 实际在 RG34XX 非 SP 上运行：`DIAG_SP=0x4a003edc`（位于活动 32 KiB extent 内），心跳 1–47 连续跨越 **159.674 s**，无 stock 回退标记。详见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md) 的 2026-12-02 小节及 reports 分支的 `p0-wdt-heartbeat-v3-20261202`。
- 这把“CPU0 的活动 BL33 路径在硅片上持续工作”从纯 host 推演提升为一次真实设备观察；它没有总线读写跟踪，也没有观察副核、DMA 或 secure-world，不能证明 32 KiB extent 的排他所有权。
- 当前 owner 判断：CPU0 的 BL33 执行路径已有 159.674 s 运行样本；CPU1–CPU3 交接状态仍未知（匹配 BL31 有 PSCI CPU_ON 回调，但这不等于启动时自动释放副核）；DMA 仅确认 BL31 对 DMA_SEC 的安全归属写入，未证明 DMA transfer 是否发生；secure-world/异步访问仍未知。
- **P1 下一步不是 canary。** 先只针对 CPUCFG 副核状态与 DMA channel enable/status/descriptor 的 H700 目标寄存器契约，做有来源约束的只读路径审查；若无法从匹配固件/目标资料证明寄存器语义和安全访问方式，就保留 UNKNOWN，不添加盲目 MMIO 读取。只有在这两类 owner 与其他 bus master 有独立证据后，才重新评估是否存在隔离 scratch。当前没有获批 scratch，也没有新的实机授权。
- 已完成的 BL31 first-ERET CPU trace 和全镜像 DMA 字面量扫描达到其声明边界；不重复相同扫描来制造“进度”。不写活动 loader extent，不推进 P2。
- **DMA map refinement：** H700-family `sun50iw9p1.dtsi` 将 DMA 节点描述为 `allwinner,sun50i-dma`、base `0x03002000`、size `0x1000`，但没有 `dma-channels` 属性；同一树还声明 IOMMU `0x030f0000`，VE 节点引用该 IOMMU。故原 `[0x03002100,0x03002500)` 扫描只能作为有限候选窗口，不能宣称已排除全部 H700 DMA channel / IOMMU master。下一项 host-only 任务收敛为匹配 exact H700 DMA IP/driver，并追踪 BL31/SPL 的 enable、descriptor、IOMMU-context 与 master submit 路径。来源及限制已写入 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)；若 exact IP/driver 无法匹配，保留 UNKNOWN，不做 speculative MMIO。
- **P1 DMA/IOMMU 扩展静态扫描（2026-12-02）：** H700-family `CONFIG_ARCH_SUN50IW9` vendor driver 定义 16 个 DMA channel、每通道 `0x40` stride，既有 `[0x03002100,0x03002500)` 正好覆盖这 16 个 block；2026-12-02 RG34XX inventory 已确认本机 Linux `CONFIG_DMA_SUNXI=y` / `CONFIG_SUNXI_IOMMU=y`，并分别绑定 `sunxi_dmac` / `sunxi-iommu`，但 exact kernel source/build 对应关系仍未匹配。匹配 BL31 的扩展扫描新增 IOMMU aperture `[0x030f0000,0x03100000)`，CI [#586](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46827522608) 通过：DMA channel 候选 0、IOMMU 候选 0，该扫描直接地址候选中识别到入口可达的 DMA_SEC store；它没有传播跨函数动态基址，不能用作 BL31 无其他 DMA 控制寄存器访问的结论。该扫描是启发式 CPU 反汇编候选，不证明硬件无 DMA/IOMMU 活动；DMA/IOMMU 整体 owner 继续 UNKNOWN。具体来源与限制见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。
- **P1 Linux-time runtime inventory（2026-12-02，已完成）：** 第二轮 root-ADB 只读采集确认目标 Linux `4.9.170 #19` 的过滤配置含 `CONFIG_DMA_SUNXI=y`、`CONFIG_SUNXI_IOMMU=y`、`CONFIG_IOMMU_DMA=y`；sysfs 将 `3002000.dma-controller` 绑定到 `sunxi_dmac`，将 `30f0000.iommu` 绑定到 `sunxi-iommu`，display runtime 报告 `iommu[1]`。这是首个目标机 Linux 阶段驱动绑定实测，收窄了“Linux 是否实际注册这些 driver”的未知项；不证明 BL33/BL31 阶段状态、没有 DMA transfer、或任何 master 不会写 loader extent。CPU0–CPU3 只在 Linux 时点全部 online；SID speed cell `0x6c00` 不匹配 pinned vendor literal set，OPP 仍不批准。报告：[rg34xx-inventory-20261202](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-inventory-20261202/README.md)。CMA 本轮没有物理基址，PFN 无映射样本仍 fail-closed；所有 owner/gate 保持未闭合。
- **P1 BL31 whole-image BL33 extent scan（2026-12-02，host-only，CI 通过）：** [workflow #591](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46840179359) 对 matched monitor SHA `676bc020…` 的全镜像扫描分别检查活动 32 KiB loader `[0x4a000000,0x4a008000)` 与剩余名义槽 `[0x4a008000,0x4a100000)`。两者均为 0 个解码内存操作候选；前者 0 个 raw-word-value 候选，后者 2 个 raw-word-value 候选均经单字反汇编确认为 EOR 指令编码而非地址引用。合成读写/EOR 回归通过。此证据仅降低匹配 BL31 中显式直接引用的候选；重叠反汇编不是完整 CFG，不能排除间接地址、动态 dispatch、其他固件阶段、DMA/IOMMU 或 secure-world。P1 所有权闸门不变，不能写 canary。
- **P1 BL31 PSCI AFFINITY_INFO side-effect audit（2026-12-02，host-only，CI #614 通过）：** matched monitor 的 SMC64 FID `0xC4000004` 在 fast-call table index 3（表字节 `0x04`）分派到 `0x480097e0`；handler 参数经 remap 后从 target MPIDR 提取 Aff0，并调用 helper `0x48002eb8–0x48002f98`。有效路径会轮询 `C0_CPU_STATUS`，并读改写 `DBG_REG0`、`AON_CLAMP`、`C0_RST_CTRL`，以及 `0x09010060+4*core`、`0x07000470+4*core`、`0x70000450+4*core` 三组 per-core word。后面三组字段的 H700 语义仍未确认。尽管接口名为 AFFINITY_INFO，这个匹配固件实现不是被动查询，**不得调用它作为副核状态探针**。没有证据表明此 SMC 在初始 BL33 handoff 时执行；CPU1–CPU3 仍 UNKNOWN，P1 所有权闸门不变。详情见 [single-core startup audit §6.3](h700-a53-single-core-startup-audit.md)。 [CI #614](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46844534953) / artifact [#15586280716](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46844534953/artifacts/15586280716)。
- **P1 PSCI DMA IRQ_EN 动态基址审计（2026-12-02，host-only，CI #624/#626 通过）：** 对 matched BL31 追踪 `pwr_domain_off`、`pwr_domain_suspend`、`pwr_domain_on_finish` 和 `pwr_domain_suspend_finish`。前两者对 DMA base `0x03002000` 的 `+0` 执行 `old & 0xfffffffc | 0x1e0`；on-finish 写 IRQ_EN1=`0xff`、IRQ_EN0=`0x1e9`；suspend-finish 先暂时清 IRQ_EN0，随后写 IRQ_EN1=`0xf0`、IRQ_EN0=`0x0b`。H700-family driver 定义 base+0/+4 为 `DMA_IRQ_EN(0/1)`。回调窗口内未见 `DMA_ENABLE` 或 `DMA_LLI_ADDR`，所以这是中断使能配置，不是通道启动/descriptor 提交；回调是否在初始 handoff 执行没有证据。此审计还补上 #591 没有跨函数传播动态寄存器基址的覆盖缺口。详细报告：[p1-psci-dma-irq-config-audit-20261202](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/p1-psci-dma-irq-config-audit-20261202/README.md)，JSON 同目录 `dma-irq-paths.json`，CI [#624](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46848297251) / [#626](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46848774414)。
- **P1 PSCI GIC/CCU callback cross-check（2026-12-02，host-only，CI #640/#642/#646 通过）：** `pwr_domain_suspend_finish` 的 `0x48002a1c` helper 对 GICD base `0x03021000` 执行 distributor reinitialization；寄存器 offset 来自标准 GICv2 header，并由 H700-family GIC DTS 定位。`pwr_domain_on_finish` 另调用 `0x48002b9c`：对 CPUX/CCU aperture `0x03001000` 的 `+0x80` 写值落在 family layout reserved gap；`+0x400` 被公开 sun50iw9 U-Boot/SPL layout 命名为 `PLL1_TUN`（PLL1/CPUX tuning），后七个 `+0x404..+0x41c` 落在 family layout reserved 区。family U-Boot/SPL source：[clock_sun50iw9.h](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/u-boot-2018/arch/arm/include/asm/arch-sunxi/clock_sun50iw9.h) / [SPL arch/clock.h](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/spl/include/arch/clock.h)。此为 family layout evidence，非 RG34XX 精确 source/silicon match；对应 family `clock_sun50iw9.c` 未发现 `pll1_tun` 编程引用；U-Boot/SPL header 仅提供结构命名和 reserved 范围，没有可用 bit mask。故写入 `0xa0a0a0a0` 对 PLL1 的效果及 reserved word 硬件行为仍 UNKNOWN。上述 CCU 写入不是 DMA channel `ENABLE/LLI`。两条路径都是按需 PSCI callback，不证明初始 handoff 执行；不得据此推断 DMA traffic 或关闭 P1 gate。`H700_MEMORY_LAYOUT_APPROVED=false`、CPU1–CPU3 UNKNOWN、scratch/canary 禁止状态均保持不变。报告：[p1-psci-gic-ccu-reinit-audit-20261202](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/p1-psci-gic-ccu-reinit-audit-20261202/README.md)，JSON 同目录 `gic-ccu-reinit.json`，CI [#640](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46868736199) / [#642](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46870030511) / [#646](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46871415330)，来源语义缺口核验 artifact [#15597238301](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46871415330/artifacts/15597238301)。


**P5 的判断依据是产品形态，不是测试便利。** 最终镜像不包含 BaseOS，还原问题是开发期脚手架独有的，不该为它引入长期的兼容负担。

**本段共同约束：**

1. 每一步都是一次独立授权的设备操作；产物仍为 `bootable=false`、`installable=false`、`hardware_qualified=false`。
2. 每一步都必须有可读的失败归因：最后打印出的那一行就是失败点，不允许出现"静默到底"。
3. 判据不成立就停在该步，不带病往下一步推。
4. 本段完成后，A 的验收第 2 条（ownership/lifetime）与第 4 条（冷启动可重复）才算闭合，B 才可开始。

## Milestone B — H700 平台运行时

只有 A 的最小入口完成重复启动后才开始。优先顺序：

1. 异常与故障日志、单核初始化、generic timer 和 GIC 基本路径。
2. 明确内存布局后建立 heap / newlib；先单核运行，不默认启用 SMP。
3. UART/console、SDC0 只读 block path、GPT、FAT mount 与只读 VFS；写入能力需另行建立 flush、atomic replace 和掉电一致性契约。
4. 输入、显示、音频、RTC、关机和电源服务，逐项按板级 profile 验证。
5. 证明 CPU1–CPU3 初始状态与锁语义，之后才决定是否支持多核。

B 阶段的验收对象是独立平台服务与生命周期，不是完整游戏产品。

## Milestone C — Linkslot 产品层

在所需 B 服务具备可用实现后逐项接入：

- Rust `no_std` Linkslot 游戏库、菜单、配置、语言、输入映射和用户工作流。
- GB / GBC / GBA 三类核心；核心以静态 C/C++ 库接入版本化 Core ABI。GBA 首选 mGBA；只有存档格式或性能验证不满足要求时再评估 gpSP / armGBA。
- 电池存档与即时状态分开管理；手动电池存档/云同步，长按电源仅写即时恢复状态，不自动联网同步。
- 家庭 LAN Web 管理、MOD、调试入口和安全的更新/恢复流程。
- 完整真实 ROM 回归：输入、视频、音频、即时状态、电池存档、掉电行为和长时间稳定性。

具体用户可见行为以 [decisions.md](decisions.md) 为准。

## 后续性能与显示策略

CPU 频率模式、Boost、120/60 Hz 场景切换和 LED 生命周期属于后续硬件功能，不是 A/B 的替代目标。任何此类功能必须先建立 RG34XX 精确板级 profile、时钟/电压/热约束、写入顺序、readback、超时和 rollback；不得照搬其他 SoC 或其他面板数值。在所需证据齐备前保持 display-only / unavailable，不启用硬件 writer。

## 验证与交付

每个任务必须声明：
- 目标里程碑及它解除的具体依赖；
- 输入源码、设备/板型和不可变版本；
- 可复现命令或 workflow；
- pass/fail 判据和失败后的停止条件；
- host 结果、静态证据和实机证据的边界；
- 是否涉及设备 I/O、寄存器施加、存储写入或 payload execution。

历史编号和过程记录不再写入本路线图；查过去某天做过什么，请读 [journal](journal/) 与对应专题报告。

- **P1 跨函数实参传播审计（2026-12-02，host-only，CI 通过）：** 新增 `scripts/audit-rg34xx-bl31-caller-arg-propagation.py`，把 #624 的手工跨函数 DMA base 推导变成机械检查：遍历匹配 BL31 的每个 `bl`，若 `x0`–`x7` 已持有被标注窗口的地址，则以该值重新走查被调函数。回归测试内置两个正向对照（DMA `0x03002000`、IOMMU `0x030f0000` 各一）、未标注基址负向对照、被调函数内 `add` 偏移与调用边界清寄存器对照。[run 46876370848](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46876370848) @ `5860905c` 通过。对同一 monitor 的独立本地只读解码另给出：2,520 条 `MOVZ` 中无一条构造 IOMMU aperture 地址，镜像内无等于 `0x030f0000` 的对齐 32 位字面量，`0x03000000` 仅 3 处构造且只写 SYS_CFG `+0/+4`。它只说明该镜像内不存在可经实参传入的 IOMMU 基址，不覆盖总线活动、secure-world、SPL 或表驱动路径；P1 闸门不变，仍禁止 canary。
- **P1 补充判据已满足（2026-12-02 21:41）：** 独立 scratch 窗口 `0x7f000000` 4 KiB 在两次冷启动（同镜像 `f27f0b2a…`，各自 96 s 整盘重写并读回校验）中均 `SCRATCH_WRITE_BAD=0` / `SCRATCH_RECHECK_BAD=0`，持续区间约 170 s，心跳与复位时序未受影响。按本节"补充测试"条款，P1 可继续推进；**下一小步是 P2 的只读部分**（打印 SCTLR，确认 M/C 位与 BL31 留下的映射），cache 行为测试仅限该已批准 scratch 范围。注意：32 KiB extent 排他所有权仍未证明，canary 仍禁止，`H700_MEMORY_LAYOUT_APPROVED=false`。
- **P2 映射与 cache 使能已首次成功（2026-12-03 20:20）：** 显式 1 MiB section 映射（DRAM Normal WB/WA、SoC 与 UART Device/XN、其余 fault）在 BL33 内安装并生效：`MMU_TABLE_DEV=0`、M/C/I 全部置位、canary 原值回读、scratch 在开 cache 后仍 `0/0`。**待补：** 同一镜像第二次冷启动（判据要求两次一致）；随后才谈 scratch 窗口内的 clean/invalidate 对照。
- **P2 前半段已闭合（2026-12-03 21:00）：** 同镜像两次冷启动的 `DIAG_SCTLR`(0x30c00822)、`DIAG_SCTLR_MMU`(0x30c01827)、`MMU_TABLE_DEV`(0)、`DIAG_P2_BRANCH`(cached)、`MMU_CANARY`(0x5a5a1234)、`SCRATCH_*_BAD`(0) 全部逐值一致，心跳 48/48。**下一步：**在 `0x7f000000` scratch 窗口内做 clean/invalidate 对照，需把 `h700_p2_mmu_cache` 接进 LK 并单独授权；启动权与 32 KiB extent 所有权仍未闭合。
- **P2 机制已验证（2026-12-03 21:48）：** 在 `0x7f000000` 4 KiB 内执行 write→clean(to PoC)→invalidate→回读，`SCRATCH_COHERENT_BAD=0`，同轮 `MMU_CANARY` 与 MMU 五项读数复现，心跳 48/48。cache 命中与直通因此可以区分：本轮一致来自 DRAM 而非缓存副本。**剩余：**该镜像的第二次冷启动（可选，用于确认该行可复现）；P2 之后进入 P3（SDC0 只读 + CID/CSD 身份比对），需要为 `0x04000000` 增加 Device 映射并单独评审。
- **P2 完成（2026-12-03 22:01）：** 入口状态（M/C 位、建表自检、canary）与相干性（clean→invalidate 后回读）分别在同镜像的两次冷启动中逐值复现，判据"取值确定且两次冷启动一致"与"cache 命中/直通可解释"均满足。**下一阶段 P3：**SDC0 只读读 CID/CSD 并与板级 profile 比对；需新增 `0x04000000` Device 映射与独立评审，仍未证明 extent 所有权。
- **P3 第一步通过（2026-12-04 23:04）：** SDC0 只读识别在硅片上成功（`SD_STAGE=0`、CID/CSD 完整、容量 62,333,952 扇区 = 29.7 GiB、无块读写）。关键修复是 OCR 等待窗口 1 s → 3 s（由 `RESP0` 的 READY=1 证据定位）。**P3 剩余：** 用实测值填板级期望值并启用身份比对；LBA16 capsule 字节比对与块读仍未做。
- **P3 状态更新（2026-12-04）：** 只读识别已成功（`12cb3034…`，`SD_STAGE=0`，CID/CSD 完整、29.7 GiB、无块读写）。**镜像内 profile 比对不可行**——32 KiB 诊断为满（链接器拒绝）。**下一步：**P4 shim 形态（SD 初始化 + PIO 读 + FAT32 + 载荷跳转，host 侧 28,317 B / 余 4,451 B），它同时承担 P3 的"读卡上已知字节"；若要先闭合 P3，则裁剪诊断段后再加最小单块读，能否装下由 CI 实测。
### P4 装载器形态定案（2026-12-05）

**结论：测试期与首个产品形态用 A（固定 boot 分区 LBA + 完整载荷契约），C（两级载荷）作为后续替换形态，切换需满足明确判据。**

理由（均为实测）：shim 加 SDC0 识别后占 13,704 / 32,768 B；再加 GPT + FAT + 载荷交接后为 35,056 B（已在 `-Oz -flto --icf=all` 下），**超 2,288 B**。A 是唯一"删代码换空间"的选项，不新增正确性风险面。

**A 阶段的契约（切换时保持不变）：**
- 载荷头仍为 64 B + 双 CRC32，窗口仍不得与 `[0x4a000000,0x4a008000)` 重叠；
- 校验失败一律 fail-closed：只打印原因，不跳转；
- 分区 LBA 是**数据**（板级 profile 常量表），不是散落在代码里的字面量。

**A 阶段的三道护栏：**
1. 读错 LBA → 头部 CRC 失败 → `NO_SOURCE`，不跳转；
2. 分区 LBA 与板级 profile 不一致时，host 打包阶段直接失败；
3. 该常量必须与镜像布局版本绑定，布局变更必须同时产出新 shim。

**切 C 的判据（满足任一）：**
- 二级载荷需要承载 B 阶段服务（GIC/timer/heap/VFS），32 KiB 无法容纳；
- 需要 exFAT / 长文件名 / 更新 UI 等装载器侧功能；
- P1 取得 DRAM 窗口的排他所有权证据（C 的二级代码要落在该窗口，目前只有 `0x7f000000` 4 KiB 的"可读写稳定"证据，不等于所有权）。

**性能说明：** A 与 C 的差别仅为"多一次读 + 一次跳转"（毫秒级）；启动耗时主体是 2 MiB payload 的 PIO 读取，与 A/B/C 的选择无关。