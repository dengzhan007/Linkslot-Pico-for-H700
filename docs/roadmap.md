# 开发路线与阶段验收

本文只定义**未来阶段、依赖顺序和验收标准**。当前进度与具体阻断统一见 [CURRENT-STATE.md](CURRENT-STATE.md)；按日证据见 [journal/](journal/)。本文件不追加逐日流水。

## 总体原则

1. 先建立可复现、可恢复的最小 LK 交接（当前优先评估 SPL bypass-BL31 host candidate），再建设完整运行时，最后集成 Linkslot 产品。
2. 首台设备只针对 RG34XX 非 SP / H700；不把 MTK、H616 或 RG34XX SP 的寄存器、时钟和电源参数直接套用。
3. 上游 Linkslot 固定使用 main 1.0.49；上游升级通过独立快照、差异审计和可重复 overlay 完成。
4. host tests / cross-build / Unicorn 只证明其明确覆盖的范围，不替代实机资格化。
5. 任何设备写入、外设寄存器施加或 payload 执行都必须单独通过安全审查和授权。

## Milestone A — 最小可诊断 LK 启动

**目标：** 建立可审计、可恢复的 H700 SPL → AArch32 LK 最小交接，在不扩大 32 KiB loader 上限的前提下执行 pinned LK CRT0、异常向量和最小 kmain，通过 UART0 发出唯一成功标记，然后 halt。当前评估 TOC vendor-handoff 的 SPL direct ERET 路线。P0 stub 与 vendor handoff caller CFG 已有真实 SPL ELF/host 证据；P2 shim/TOC binding 已独立通过 host 检查，但尚未接入同一 direct SPL build；memory owner、MMC 内部 callback、durable recovery 与实际重复启动仍未闭合。

**A 范围内：**
- 真实 LK 入口和最小链接，不启动完整 scheduler。
- 有界、只写的 UART0 proof-of-life writer；仅依赖经证明的继承状态。
- 固定 native / SPL / capsule / loader 的输入身份、完整 hash、readback 和可重复 artifact。
- 对选定交接路线证明 loader/payload 的内存范围、owner 与生命周期；SPL bypass-BL31 只消除 BL31 这一特定 owner，不自动排除其它 CPU、secure-world、DMA/IOMMU 或第二级窗口。
- 精确 preflight、恢复步骤、单次授权和少量重复冷启动。

**A 不包括：** GIC/timer、scheduler、heap/newlib、SD/VFS、Rust 前端、显示、输入、音频、RTC 或模拟器核心。这些不应倒灌为首测前置条件。

**验收：**
1. host 侧构建与包裹/链接边界可重复，raw 不越过 32 KiB extent。
2. 选定路线的 memory ownership/lifetime 有足够证据；SPL bypass-BL31 只消除 BL31 这一 owner，不自动排除其它 CPU、secure-world、DMA/IOMMU 或第二级窗口。
3. UART marker 从实际 BL33 入口可观测；静默时有明确的失败归因路径。
4. 用户对精确镜像和单次测试明确授权；冷启动结果可重复。
5. 所有安全标志只有在对应证据闭合后才更新，不以构建成功替代硬件验收。

## A → B 过渡 — 从「能出字」到「能自举」

A 仍需闭合可重复交接与恢复。原 BL31 handoff 的 P1-B2 仍为 incomplete，不重复同类扫描。当前 SPL direct 的共享 ERET stub 与 vendor handoff caller CFG 子项已有真实 ELF/host 证据；但 CFG 未覆盖 `mmc_bread()` 内部 host ops callback。项目 shim 与 stock TOC1 item 的 host binding 已通过，但 direct SPL build 尚未消费该替换包。内存 owner、watchdog measured/recovery、generation/attempt/ack 和实际重复冷启动仍是 A 的阻断项。

P0 → P1 → P2 → P3 → P4 → P5 仍是历史验证编号的依赖顺序；P1 是路线相关的内存 owner 门，不得把 scratch 补充判据或 BL31 静态扫描结果当成 owner 批准。SPL direct candidate 通过 host tests 也不等于 A 闭合或 B 开始。

**门槛解释：** P1 的 scratch 补充判据不等于 32 KiB BL33 extent 排他所有权；只有后者闭合，A 才能完成并允许 B 开始。

| 步 | 目标 | 通过判据 | 明确不做 |
|---|---|---|---|
| **P0** 有界喂狗（**2026-12-02 通过**） | h700_minimal_boot() 在诊断块之后进入计数有界的循环；每轮**先**经独立喂狗原语重启 watchdog，**再**经已验证 UART 输出本轮序号，最后执行有界 CPU 延迟。单步延迟必须远小于一个 capsule 窗口（~16.7 s），整个序列必须跨越它——否则"序列跑完"与"喂狗根本没用"在捕获上无法区分 | **Host 前置判据：** 默认 Make 配置不链接 WDT writer；合法 opt-in 配置启用有限参数；缺 UART/非最小启动/非法 feed count/delay 均 fail-closed；opt-in A32 ELF/raw 无未解析符号且 raw 与 runtime/BSS 均在 32 KiB 槽内；host seam 精确验证单次 keyed CTRL write；Unicorn 合成模型验证 heartbeat 1..N 与恰好 N 次 WDT_CTRL 写入、无其他 SoC 写；Windows firstboot fixture 验证有效序列接受、跳号序列拒绝、legacy capture 兼容，以及"完整序列但首末跨度不足一个窗口"必须拒绝（`-P0MinimumSequenceSpanSeconds`，默认 16.7）。**硅片判据：** N 条心跳连续递增全部出现（当前 N=48，单步 4,000,000 次迭代），且第 1 条与第 N 条的时间戳跨度 ≥ 16.7 s → 阳性，喂狗确实在延展窗口；若序列在第 N 条之前断裂、且断点距入口约一个窗口（16.7 s）→ 阴性，喂狗未生效，停在 P0，断点位置同时给出真实速率标定（≈16.7 s / 断点序号）；若序列连续但采集窗口比最后一条早 3 个窗口以上、且 LK marker 之后没有 stock 标记 → **截断档阳性**（`PASS_P0_FEED_EXTENDS_WINDOW`，`-P0TruncatedMinimumSpanWindows`，默认 3），必须同时打印观测条数与期望条数，缺失的尾条只能记为缺失、不得推断；提高 feed 上限时序列跨度随之变长；同一配置两次冷启动心跳数一致（±1） | 不做无界喂狗；喂狗原语只向 WDT_CTRL 单次写入，不读改写 CTRL、不写 CFG/MODE、不碰其他 MMIO；不依赖未经 BL33 资格化的 timer；host 测试参数不是硅片时序校准值；不得用"单步延迟长到吃满窗口"的配置去凑心跳数（750,000,000 与 150,000,000 两轮均只出 1 条心跳，现已定量归因：实测 ≈1.15 M 次迭代/秒，两者分别需要 ≈650 s 与 ≈130 s 才够第 2 条）；延迟量级必须由实测速率反推，不得用下界反推的估算 |
| **P1** loader extent 生命周期与 owner（A→B 硬门） | 原 BL31 B2 为 incomplete；direct caller CFG 子项与共享 stub 已有证据；`mmc_bread()` 内部 callback、统一 payload/SPL package build 与 memory owner 尚未闭合 | 从 SPL _start 证明到唯一 direct ERET 的 caller CFG（当前子项已有证据）；解析 `mmc_bread()` 内部与 TOC read 可达的 MMC host callbacks；确认同一项目 shim/TOC package/SPL build 的 hash 与 entry/vector/generation 绑定；核对 handoff 前 cache/watchdog/参数契约；32 KiB extent 与其它 runtime 区域的 owner/lifetime 可追溯 | 不重复 BL31 同类扫描；不做 canary；不启用 DMA；不放宽 32 KiB；host build 不等于 hardware owner 闭合 |
| **P2** 入口 MMU/cache（**2026-12-03 完成**） | 先只读打印 SCTLR，确认 M/C 位与 BL31 留下的映射窗口；仅在 P1 已批准的独立 scratch 范围内做 cache 行为测试 | SCTLR 的 M/C 位取值确定且两次冷启动一致；scratch 写后回读及必要的受控 invalidate/clean 对照能解释 cache 命中与直通 | 不在这一步 install 自己的 MMU，不改 vendor BL31；不复用执行区或未经 P1 批准的地址 |
| **P3** SDC0 只读 + 身份比对 | BL33 内只读初始化 SDC0，读取 CID/CSD 并验证目标数据分区中的已知字节 | CID/CSD 与 RG34XX 板级 profile 一致；实际 FAT32 载荷文件通过长度及双 CRC 校验，可作为比原定 LBA16 单点读取更贴近产品的只读数据路径证据。无需为形式重复单独读取 LBA16 capsule | 不发写命令、不写卡；DMA 读必须先声明并单独评估 |
| **P4** 二级装载与运行时入口（架构分界） | BL33 保持为不超过 32 KiB 的最小 shim；从固定 FAT32 boot 分区读取 `lk-payload.bin` 到独立第二级窗口，校验后跳转。完整 LK/H700 runtime、Rust 前端和模拟器核心不得塞入 BL33 slot | payload 版本标识、双 CRC、fail-closed 跳转和长时服务已在此前测试镜像上实测；性能门仍要求 **4 MiB 冷启动加载 ≤ 1.5 s、读速保底 ≥ 3 MB/s（目标 ≥ 15 MB/s）、AArch32 CRC32 ≥ 50 MB/s**。目标窗口属性必须明确为 Normal-cacheable，或通过单独设计评审证明 uncached 路径满足性能与指令一致性要求。DMA 仅在 ownership/cache 守卫全绿且实测 ≥ PIO + 30% 后才可切换（见 [载荷加载预算](h700-payload-load-budget-20261204.md)） | 校验未通过不得跳转；shim 内不做文件系统写；不以扩大 32 KiB slot 解决链接超限 |
| **P5** 开发循环、恢复与发行封装 | 分离测试载体恢复、最终产品启动链更新和普通 payload A/B 更新；产品镜像不包含 BaseOS `baseos-update` | 整卡重刷路径有 SHA/readback/恢复步骤；设备侧恢复只有在写路径、原子提交、掉电一致性和可信源均闭合后才实施；native-attempt 闩锁按正式 generation/capsule 流程处理 | 不伪造 generation、不篡改 attempt pair、不写 RTC/GP 以绕过测试载体状态 |


### P4 实施顺序与架构边界

1. **BL33 与第二级分离。** BL33 只做最小入口、SD 识别、只读 FAT32 文件读取、容器校验和跳转；保持 32 KiB 链接/运行时/BSS 断言。完整 GammaOS LK/H700 runtime 与 Linkslot overlay 应以第二级 payload 构建，拥有独立 linker script、装载地址、内存范围 manifest 和尺寸预算。综合 CI 若把完整 LK overlay 链入 32 KiB 槽，属于测试目标分层错误，不能通过扩大槽位修复。
2. **读卡优化逐项资格化。** CMD18 已改为显式 build-time opt-in，默认恢复为已在硅片验证的 CMD17；8 扇区 CMD18/CMD12 host 用例已加入（不等于硅片资格化）。下一步检查 stop-response、R1/FIFO timeout、controller recovery 与失败后状态复位；CMD18 在新的单次硅片资格化前保持实验配置。
3. **时钟与读回。** 24 MHz HOSC 派生数据时钟的 CCU MMC0 clock config 与 CLKCR 均已在 shim 中读回，且已有硅片值；这两项只证明当前配置路径，不等于所有更高时钟档位已资格化。保留失败降档路径，未经单独验证不得提升到 50 MHz。
4. **性能计量。** host benchmark 不代表 A53。4 MiB GPT/FAT32 fixture 已通过真实 `h700_shim_load_and_jump()` host 集成（run 47738314003 @ `824152b69c38723a4bc3d057bfd672689b586f54`）；不重复基础装载测试。目标计量继续分别报告 read bytes/sectors、read elapsed CNTPCT、CRC elapsed CNTPCT、最终 CRC 与总加载时间。2 MiB staging window 不得承载整体 4 MiB 文件。
5. **内存属性。** 当前 shim 明确在 MMU 关闭状态下进行物理访问；P2 的 cache/scratch 证据来自另一诊断镜像，不能当成 P4 payload window 已是 Normal-cacheable 的证据。第二级窗口的 owner、地址范围、页表属性、I-cache 同步和跳转约定必须独立闭合。
6. **DMA 暂缓。** 保持 AHB/PIO 为默认。IDMAC builder 已按固定 Linux 主线 H616-family 来源修正地址 shift、next pointer、64 KiB 长度编码、末项标志与 barrier，并有独立 golden tests；RG34XX Linux 4.9.170 #19 的精确 `sunxi-mmc.c`/`sunxi_mmc_cfg` 仍未匹配。ownership/IOMMU/cache/descriptor 生命周期未分别闭合前不启用 DMA；来源无法匹配则维持 PIO，不猜测配置。即使这些门通过，也必须在同一 4 MiB workload 上实测达到 PIO 的 1.3 倍吞吐后才可提出切换。

P4 的 host 优化、第二级 overlay 编译和 P1 owner 审查可以并行推进；但它们都不能提前打开 A/B/C 的安全门。下一次硅片测试需在 P1 的 32 KiB extent owner gate 与 P4 第二级窗口 owner/属性/执行一致性 gate 均闭合、且取得精确 SHA 的独立授权后进行，并将 4 MiB 吞吐、CRC 速率、MMC clock readback、CMD18、双 CRC、服务通道和供电域观察合并到同一镜像。


### 2026-12-07 direct-SPL host 收敛顺序

当前执行细节和精确 CI 证据统一见 [H700 最新直启审计与实施方案](h700-latest-audit-implementation-plan-20261207.md)。后续按以下顺序推进，不要求设备操作：

1. **P0a — patch/CI 一致性：** 修复 synthetic patch workflow 中过期的 `found==13` 条件；移除旧 inline ERET 死代码；补齐 direct SPL workflow 的 stub/adapter path triggers；把 `.config`、toolchain、TOC/Boot0 输入哈希纳入 artifact。
2. **P1a — MMC caller dataflow：** 从真实 SPL `.config` 和链接对象追踪 `mmc_bread → mmc_read_blocks → mmc_send_cmd → sunxi host ops`，解析 TOC read 可达的回调目标。vendor caller CFG 通过不等于整条 MMC 路径无间接边。
3. **P2 — 一体化项目 payload pipeline：** 在同一 CI workflow 内构建 32 KiB shim、替换 stock TOC1 `u-boot` item、验证 entry/vector/SHA，再把同一个 `toc-project.bin` 传给 direct SPL build；输出 package FNV 与所有 artifact hashes 的总 manifest。
4. **P3a/P3b — recovery 与 memory contract：** 基于正式 capsule/update-flow 语义做 attempt pair/ack/generation/reset fault injection；同步收敛 Boot0/SPL2/SPL/TOC/BL33/second-stage owner 与生命周期。未知值必须保持 UNKNOWN。
5. **P4 — generation provenance：** 对真实 deployed marker 与 rebuild manifest 建立来源锁，定位两者差异，不通过生成新 generation 绕过 mismatch。
6. **P5 — MMC source：** 精确匹配 kernel Build ID 对应的 `sunxi-mmc` 源码和配置；匹配前 DMA disabled。
7. **P6 — 定向 CI：** 只按变更 paths 运行 direct SPL、patch、A32、minimal link、payload binding、P3、generation、MMC workflows。docs-only HEAD 不得表述为全量 CI 已通过。

**设备边界：** 以上仅为 source/host/CI。任何写卡、FEL/MMIO/SMC/PSCI、RTC/GP/WDT 写入、DMA 与 payload execution 均须精确 artifact、介质、观测方案、恢复路径和新的单次明确授权。P0/P1/P2 host 通过不代表 memory owner 获批或 Milestone A 完成。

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
