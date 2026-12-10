# 开发路线与阶段验收

本文只定义**未来阶段、依赖顺序和验收标准**。当前进度与具体阻断统一见 [CURRENT-STATE.md](CURRENT-STATE.md)；按日证据见 [journal/](journal/)。本文件不追加逐日流水。

## 总体原则

1. 先建立可复现、可恢复的最小 LK 交接（当前优先评估 SPL bypass-BL31 host candidate），再建设完整运行时，最后集成 Linkslot 产品。
2. 首台设备只针对 RG34XX 非 SP / H700；不把 MTK、H616 或 RG34XX SP 的寄存器、时钟和电源参数直接套用。
3. 上游 Linkslot 固定使用 main 1.0.49；上游升级通过独立快照、差异审计和可重复 overlay 完成。
4. host tests / cross-build / Unicorn 只证明其明确覆盖的范围，不替代实机资格化。
5. 任何设备写入、外设寄存器施加或 payload 执行都必须单独通过安全审查和授权。

## Milestone A — 最小可诊断 LK 启动

**目标：** 建立可审计、可恢复的 H700 SPL → AArch32 LK 最小交接，在不扩大 32 KiB loader 上限的前提下执行 pinned LK CRT0、异常向量和最小 kmain，通过 UART0 发出唯一成功标记，然后 halt。当前评估 TOC vendor-handoff 的 SPL direct ERET 路线。T1 已完成 MMC read-path 静态 trace（22 MMIO 点、6 出口、无 IDMAC）；T2 manifest v2 可独立复算，T9 已用 object + final SPL ELF 双重证据闭合 package FNV 比较（GCC `forwprop3` 使用模逆等价形式）；T3 将 2 MiB/4 MiB 矛盾判为 blocked；T4 完成 1,560 条 host recovery 序列；T10 解释 generation mode drift；T11 的 MMC source 仍未匹配设备 Build ID。T8 已校正 Boot0/SPL2 runtime ranges 与 file-offset/VMA；hash-pinned P4 shim ELF/map 已证明当前 direct-SPL BL33 `_end=0x4a007f88` 落在 32 KiB slot 内，但只余 120 B；旧 minimal-LK `_end=0x4a003efc` 是 reference-only，不代表当前 active shim；checksum-valid TOC1 与 binder 已确认 monitor/DTBO/DTB 的 package offset、size 和 runtime destination。stage map 已把 2 MiB second-stage 分成 loader-write 与 payload-execution 两个有源码证据的顺序阶段；两个阶段的排他物理 owner、cacheability/permissions 仍是 A 硬阻断。memory-contract 中 staging/descriptor 仅为测试 fixture / 未来 4 MiB 目标，不是当前活动区间。

**A 范围内：**
- 真实 LK 入口和最小链接，不启动完整 scheduler。
- 有界、只写的 UART0 proof-of-life writer；仅依赖经证明的继承状态。
- 固定 native / SPL / capsule / loader 的输入身份、完整 hash、readback 和可重复 artifact。
- 对选定交接路线证明 loader/payload 的内存范围、owner 与生命周期；SPL bypass-BL31 只消除 BL31 这一特定 owner，不自动排除其它 CPU、secure-world、DMA/IOMMU 或第二级窗口。
- 副核初始状态必须单独证明：H616 User Manual 默认 CPU[3:1] reset asserted；候选 ELF 只设置 CPU0 RVBAR，`smp_kick_all_cpus` 为 `ret`，未发现 secondary release path，因此 CPU1–CPU3 预期 held-reset。H700 与 H616 reset default 等价性仍需匹配 TRM/source 确认；不能用 Linux 接管后的 CPU online 信息替代。
- direct-SPL EL1 状态已有 v2 checkpoint31 实机快照：`SCTLR_EL1.M/C/I=0`、`TCR_EL1=0`；候选 A64 path 与 ERET stub 到首笔 UART 前无相关写入，因此首笔 UART 的 EL1 translation/cache 预期关闭。无需为同一问题重复采集 ERET snapshot；UART0 Non-secure permission / SPC attribution 仍未证明。pre-BL33 logger 的历史 host 构建过程如下。#145 / run `48002486863` 与 #146 / run `48002576832` 均 success：最终 ELF 证明 SPL cyclic callback 已注册、NS16550 仅在 LF 字节调用 `schedule()`；logger 已从 CRLF 改为 CR-only，no-LF 审计确认该 logger 路径不会运行 MMC cyclic callback，`snapshot_logger_console_path_fully_accounted=true`。 path-filter 更新后的 H700 direct SPL build audit #147 / run `48002595162` 仍全绿，复现相同 diagnostic raw SHA、CR-only 与 cyclic exclusion 证据。诊断 raw 固定 48 KiB、尾部 3,248 B，快照调用在 direct ERET 前；默认生产 raw SHA 仍与 pinned baseline 完全一致。命名 nested frames 合计 608 B / early-stack anchor gap 2,172 B；**logger 自身的串口路径已闭合**，但全局 early-stack maximum、其它早期回调路径与 silicon high-water 仍未证明。该段描述的是 v2 实机测试前的 host-only diagnostic variant，已被 2026-12-08 v2 snapshot-halt test-TF 结果取代；实际寄存器值与限制见 [CURRENT-STATE](CURRENT-STATE.md) 和 [v2 first-boot journal](journal/2026-12-08-snapshot-halt-v2-first-boot.md)。
- 精确 preflight、恢复步骤、单次授权和少量重复冷启动。

**A 不包括：** GIC/timer、scheduler、heap/newlib、SD/VFS、Rust 前端、显示、输入、音频、RTC 或模拟器核心。这些不应倒灌为首测前置条件。

**验收：**
1. host 侧构建与包裹/链接边界可重复，raw 不越过 32 KiB extent。
2. 选定路线的 memory ownership/lifetime 有足够证据；SPL bypass-BL31 只消除 BL31 这一 owner，不自动排除其它 CPU、secure-world、DMA/IOMMU 或第二级窗口。
3. UART marker 从实际 BL33 入口可观测；静默时有明确的失败归因路径。
4. 用户对精确镜像和单次测试明确授权；冷启动结果可重复。
5. 所有安全标志只有在对应证据闭合后才更新，不以构建成功替代硬件验收。

## A → B 过渡 — 从「能出字」到「能自举」

A 仍需闭合内存 owner 与可重复交接。T1 的 MMC read-path 静态 trace 已覆盖 22 个 MMIO 点与 6 个出口；不再把整个 `send_cmd_common()` 静态路径列为待办，FIFO/timeout 硬件语义仅保留为有界 A-risk。T2 manifest v2 已可复算；T9 已闭合 `BASEOS_TOC_FNV` 的 builder 参数、模逆元等价变换、object compare 与最终 SPL ELF compare 证据，H700 direct SPL build audit #111 / run `47980006285` @ `f15b48e7` success。T3 已将 2 MiB / 4 MiB 矛盾标为 blocked。T4 1,560 条 recovery host 序列已完成，但不证明持久化。T10 已确认 generation 漂移来自 raw-capsule/non-raw build-mode mismatch（policy + 13 input files），marker 不变且不重生成；T11 已确认 exact revision-string candidate，但 Build ID 未匹配，DMA 继续 disabled。stage map v7 已把 SPL early/relocated GD 与 malloc pools 纳入 runtime overlap 检查：Boot0 saved-state → SPL early malloc 是顺序复用，post-DRAM SPL malloc 与 second-stage 间隔 2 MiB；SPL stack-top extent 仍 unknown。#125 final ELF 已定位 TOC package 的 SPL-side 最后软件读取在 direct ERET 前，buffer 未清零/释放；不再重复扫描 SPL 自身 reader。CPU startup ELF audit 未发现当前 SPL config/弱钩子中有副核启动路径；H616 manual 默认 CPU[3:1] held-reset，候选无释放路径，因此预期 held-reset，但 H700 等价性/live status 仍待确认。首要 A-blocker 仍是 active P4 BL33 shim slot、TOC package buffer 与 2 MiB second-stage window 的排他 owner/lifetime/cacheability/permissions；P4 shim 在 2026-12-10 second-stage workflow run 48439524280 中 `_end=0x4a007c98`，占用 31,896/32,768 B，余 872 B（以该次精确源码/工具链为准）；production-LTO 已枚举 3,140 B 最大已知 stack path / 8,960 B reserve（余 5,820 B），但全局最大路径与本版本硅片 high-water 仍未证明；loader-write → payload-execution 的软件阶段已记录，但不证明其它 CPU、secure-world 或 bus master 不访问这些范围。

P0 → P1 → P2 → P3 → P4 → P5 仍是历史验证编号的依赖顺序；P1 是路线相关的内存 owner 门，不得把 scratch 补充判据或 BL31 静态扫描结果当成 owner 批准。SPL direct candidate 通过 host tests 也不等于 A 闭合或 B 开始。

**门槛解释：** P1 的 scratch 补充判据不等于 32 KiB BL33 extent 排他所有权；只有后者闭合，A 才能完成并允许 B 开始。

| 步 | 目标 | 通过判据 | 明确不做 |
|---|---|---|---|
| **P0** 有界喂狗（**2026-12-02 通过**） | h700_minimal_boot() 在诊断块之后进入计数有界的循环；每轮**先**经独立喂狗原语重启 watchdog，**再**经已验证 UART 输出本轮序号，最后执行有界 CPU 延迟。单步延迟必须远小于一个 capsule 窗口（~16.7 s），整个序列必须跨越它——否则"序列跑完"与"喂狗根本没用"在捕获上无法区分 | **Host 前置判据：** 默认 Make 配置不链接 WDT writer；合法 opt-in 配置启用有限参数；缺 UART/非最小启动/非法 feed count/delay 均 fail-closed；opt-in A32 ELF/raw 无未解析符号且 raw 与 runtime/BSS 均在 32 KiB 槽内；host seam 精确验证单次 keyed CTRL write；Unicorn 合成模型验证 heartbeat 1..N 与恰好 N 次 WDT_CTRL 写入、无其他 SoC 写；Windows firstboot fixture 验证有效序列接受、跳号序列拒绝、legacy capture 兼容，以及"完整序列但首末跨度不足一个窗口"必须拒绝（`-P0MinimumSequenceSpanSeconds`，默认 16.7）。**硅片判据：** N 条心跳连续递增全部出现（当前 N=48，单步 4,000,000 次迭代），且第 1 条与第 N 条的时间戳跨度 ≥ 16.7 s → 阳性，喂狗确实在延展窗口；若序列在第 N 条之前断裂、且断点距入口约一个窗口（16.7 s）→ 阴性，喂狗未生效，停在 P0，断点位置同时给出真实速率标定（≈16.7 s / 断点序号）；若序列连续但采集窗口比最后一条早 3 个窗口以上、且 LK marker 之后没有 stock 标记 → **截断档阳性**（`PASS_P0_FEED_EXTENDS_WINDOW`，`-P0TruncatedMinimumSpanWindows`，默认 3），必须同时打印观测条数与期望条数，缺失的尾条只能记为缺失、不得推断；提高 feed 上限时序列跨度随之变长；同一配置两次冷启动心跳数一致（±1） | 不做无界喂狗；喂狗原语只向 WDT_CTRL 单次写入，不读改写 CTRL、不写 CFG/MODE、不碰其他 MMIO；不依赖未经 BL33 资格化的 timer；host 测试参数不是硅片时序校准值；不得用"单步延迟长到吃满窗口"的配置去凑心跳数（750,000,000 与 150,000,000 两轮均只出 1 条心跳，现已定量归因：实测 ≈1.15 M 次迭代/秒，两者分别需要 ≈650 s 与 ≈130 s 才够第 2 条）；延迟量级必须由实测速率反推，不得用下界反推的估算 |
| **P1** loader extent 生命周期与 owner（A→B 硬门） | T8 已确定 outer Boot0 `[0x20000,0x40000)`、trampoline `0x50000/0x44`、saved-state `0x52000/0x48` 与 inner Boot0/SPL2 阶段复用；hash-pinned active P4 shim ELF/map 证明当前 direct-SPL BL33 `_end=0x4a007f88` 落在 32 KiB slot 内，仅余 120 B；旧 minimal-LK `_end=0x4a003efc` 仅作 reference；production-LTO 已枚举 3,140 B 最大已知 stack path（reserve 8,960 B，余 5,820 B），非全局最大/硅片 high-water 证明；checksum-valid TOC1 + binder 确认 monitor `0x1a2d0`、DTBO `0x920`、DTB `0x23400` 的 offset/size/destination。TOC package 的 SPL-side last-use 已定位到 direct ERET 前但未释放，物理 owner/其他访问者 unknown；BL33/second-stage 的排他 owner 与属性仍未闭合；direct-SPL CPU startup 未发现副核启动路径但 live CPU state unknown；monitor/DTBO/DTB 是 vendor-handoff-only，direct-SPL patch 保留 item 识别并跳过非 u-boot 项；early-led diagnostic profile 超出 32 KiB，不作为 BL33 候选 | 每个运行区间有可复核来源；重叠只允许显式声明不同 phase 且附来源的复用；所有 owner/lifetime/cacheability/permissions 有来源；未知保持 incomplete | 不重复 BL31 同类扫描；不做 canary；不启用 DMA；不放宽 32 KiB；host build 不等于 hardware owner 闭合 |
| **P1 静态启动链补充（2026-12-09）** | outer Boot0 的 GP14/GP15 hash+`BSP1` attempt marker 已追踪；SPL2 clean-cold source candidate sector 80 已证明进入 SD CMD17/18 argument。RG34XX 无 eMMC、从 TF1 启动；controller 0/base `0x04020000` 匹配 Linux SDHC `sdc0/mmcblk0`，且 SPL2 使用 card-level descriptor、未见 partition/GPT start 加法，因此 whole-TF1 user-area LBA 映射强支持。sector 80 落在 primary Boot0（LBA16–271）内部且该区域无 FIT/legacy image magic，故在此映射下成功 SPL2 FIT 装载与采集介质内容矛盾；raw fallback 768 KiB 中有 160 KiB 的 primary/declared-secondary Boot0 bytes 在 11-28/12-02 间 hash 一致；secondary 128 KiB full-capture hash 差异来自其声明 64 KiB 镜像之后的额外 64 KiB；再有 64 KiB secondary tail 未单独 hash 交叉验证、544 KiB gaps 未采集（共 608 KiB 未由匹配原始字节验证），尚不能完全排除；历史启动是否选中 SPL2 仍 UNKNOWN。live DTB 的 RTC GPR 配置为 offset `0x100` / len `8` / cur_pos `6`；若 vendor driver 匹配 upstream H6 4.9 `CONFIG_SUNXI_BOOTUP_EXTEND` 路径且该选项启用，reboot notifier 只写 GP6，不清 GP14/15；vendor config/source 仍未知。详见 [source-sector/Boot0 对照](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-source-sector-vs-boot0-placement-20261209.md) 与 [marker clear audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-outer-boot0-gp14-gp15-marker-clear-audit-20261209.md)。**此静态结论不关闭 P1 owner gate，不授权实机写入或 payload execution。** | 仅作启动路径证据；不得推断历史分支结果或修改 attempt pair | 不读写 RTC/MMIO；不改写卡；不执行 SPL2 payload |


**P1 attempt-marker 注意：** GP14/GP15 位于 H616-compatible RTC GPR 地址区（H700 具体保持行为仍以芯片文档为准），是 SoC 状态而非 TF 卡数据。更换测试 TF 不会清除这两个寄存器；若 RTC-VIO 持续供电，标记可能跨复位保留。不得假定“换测试卡”会重新触发 SPL2 clean-cold 分支；在单独授权前不读取、不写入、不清除 GP14/GP15，也不以改 marker 绕过启动选择。

| **P2** 入口 MMU/cache（**2026-12-03 已完成：旧 vendor-BL31 入口 profile；不代表当前 direct-SPL 路线通过**） | 旧 BL31 profile 的只读 SCTLR / 映射窗口 / 独立 scratch 行为检查 | 仅对旧 BL31 profile 的 M/C 与映射状态成立；当前 direct-SPL 入口必须独立核对，不继承该结论 | 不在旧 P2 证据上推断 direct-SPL；不复用执行区或未经 P1 批准的地址 |
| **P3** SDC0 只读 + 身份比对 | BL33 内只读初始化 SDC0，读取 CID/CSD 并验证目标数据分区中的已知字节 | CID/CSD 与 RG34XX 板级 profile 一致；实际 FAT32 载荷文件通过长度及双 CRC 校验，可作为比原定 LBA16 单点读取更贴近产品的只读数据路径证据。无需为形式重复单独读取 LBA16 capsule | 不发写命令、不写卡；DMA 读必须先声明并单独评估 |
| **P4** 二级装载与运行时入口（架构分界） | BL33 保持为不超过 32 KiB 的最小 shim；从固定 FAT32 boot 分区读取 `lk-payload.bin` 到独立第二级窗口，校验后跳转。完整 LK/H700 runtime、Rust 前端和模拟器核心不得塞入 BL33 slot | payload 版本标识、双 CRC、fail-closed 跳转和长时服务已在此前测试镜像上实测；性能门仍要求 **4 MiB 冷启动加载 ≤ 1.5 s、读速保底 ≥ 3 MB/s（目标 ≥ 15 MB/s）、AArch32 CRC32 ≥ 50 MB/s**。目标窗口属性必须明确为 Normal-cacheable，或通过单独设计评审证明 uncached 路径满足性能与指令一致性要求。DMA 仅在 ownership/cache 守卫全绿且实测 ≥ PIO + 30% 后才可切换（见 [载荷加载预算](h700-payload-load-budget-20261204.md)） | 校验未通过不得跳转；shim 内不做文件系统写；不以扩大 32 KiB slot 解决链接超限 |
| **P5** 开发循环、恢复与发行封装 | 分离测试载体恢复、最终产品启动链更新和普通 payload A/B 更新；产品镜像不包含 BaseOS `baseos-update` | 整卡重刷路径有 SHA/readback/恢复步骤；设备侧恢复只有在写路径、原子提交、掉电一致性和可信源均闭合后才实施；native-attempt 闩锁按正式 generation/capsule 流程处理 | 不伪造 generation、不篡改 attempt pair、不写 RTC/GP 以绕过测试载体状态 |


### P4 实施顺序与架构边界

1. **BL33 与第二级分离。** BL33 只做最小入口、SD 识别、只读 FAT32 文件读取、容器校验和跳转；保持 32 KiB 链接/运行时/BSS 断言。完整 GammaOS LK/H700 runtime 与 Linkslot overlay 应以第二级 payload 构建，拥有独立 linker script、装载地址、内存范围 manifest 和尺寸预算。综合 CI 若把完整 LK overlay 链入 32 KiB 槽，属于测试目标分层错误，不能通过扩大槽位修复。
2. **读卡优化逐项资格化。** CMD18 已改为显式 build-time opt-in，默认恢复为已在硅片验证的 CMD17；8 扇区 CMD18/CMD12 host 用例已加入（不等于硅片资格化）。下一步检查 stop-response、R1/FIFO timeout、controller recovery 与失败后状态复位；CMD18 在新的单次硅片资格化前保持实验配置。
3. **时钟与读回。** 24 MHz HOSC 派生数据时钟的 CCU MMC0 clock config 与 CLKCR 均已在 shim 中读回，且已有硅片值；这两项只证明当前配置路径，不等于所有更高时钟档位已资格化。保留失败降档路径，未经单独验证不得提升到 50 MHz。
4. **性能计量。** host benchmark 不代表 A53。4 MiB GPT/FAT32 fixture 已通过真实 `h700_shim_load_and_jump()` host 集成（run 47738314003 @ `824152b69c38723a4bc3d057bfd672689b586f54`）；不重复基础装载测试。目标计量继续分别报告 read bytes/sectors、read elapsed CNTPCT、CRC elapsed CNTPCT、最终 CRC 与总加载时间。2 MiB staging window 不得承载整体 4 MiB 文件。
5. **内存属性（direct-SPL 路线增量，2026-12-09）：** 旧 P2（2026-12-03）是 vendor-BL31 入口诊断，不能移植为当前 direct-SPL 的入口状态。v2 checkpoint31 实测 `SCTLR_EL1.M/C/I=0`、`TCR_EL1=0`；候选 A64 path 与 ERET stub 在首笔 UART0 poll/write 前没有相关写入，因此首笔 UART 时 EL1 translation/cache 预期关闭（不是 ERET 边界直接采样）。P4 ELF 无 DC/IC/TLBI/cache clean-invalidate；A32 Boot0/FEL→RMR 前 cache state 与 dirty-line/PoC visibility 仍继承自 BootROM。v2 UART 输出发生在 Secure EL3，不是 P4 shim 的 Non-secure EL1 实测；部署链匹配 vendor BL31 的主入口可达静态审计已见 14 个 SPC decode-port SET writes、CCU/R_PRCM security-switch writes 与 DMA_SEC=`0xfff`，但不是 live readback，SPC fuse erratum 与 UART0 port mapping 仍未解决，且主入口安全例程未见已知 SMC master/region attribution 写入；另有非主入口 SMC aperture `+0xa0/+0xa4/+0xa8` 访问未分类。当前 direct-SPL 绕过 BL31，自身未见等价安全配置；故 UART0 NS permission 与 DRAM attribution 仍 blocked，详见 [NS security setup gap](h700-p1-ns-security-setup-gap-20261209.md)。第二级窗口的 owner、属性、cacheability 与跳转约定仍须按 direct-SPL 路线独立闭合；见 [direct-SPL state-transfer timeline](h700-p1-direct-spl-state-transfer-20261209.md) 与 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md)。
6. **DMA 暂缓。** 保持 AHB/PIO 为默认；H616 reference manual 的 `DMA_SEC_REG=0x03002020` 默认值为 0（所有通道 Secure），候选 ELF 未发现 Non-secure DMA security 配置。IDMAC builder 已按固定 Linux 主线 H616-family 来源修正地址 shift、next pointer、64 KiB 长度编码、末项标志与 barrier，并有独立 golden tests；RG34XX Linux 4.9.170 #19 的精确 `sunxi-mmc.c`/`sunxi_mmc_cfg` 仍未匹配。ownership/IOMMU/cache/descriptor 生命周期未分别闭合前不启用 DMA；来源无法匹配则维持 PIO，不猜测配置。即使这些门通过，也必须在同一 4 MiB workload 上实测达到 PIO 的 1.3 倍吞吐后才可提出切换。

P4 的 host 优化、第二级 overlay 编译和 P1 owner 审查可以并行推进；但它们都不能提前打开 A/B/C 的安全门。下一次硅片测试需在 P1 的 32 KiB extent owner gate 与 P4 第二级窗口 owner/属性/执行一致性 gate 均闭合、且取得精确 SHA 的独立授权后进行，并将 4 MiB 吞吐、CRC 速率、MMC clock readback、CMD18、双 CRC、服务通道和供电域观察合并到同一镜像。


### 2026-12-07 T1–T7 收敛后的执行顺序

T1–T6 已按各自范围完成，T7 已同步单一事实源。不要重复执行 MMC read-path 静态 trace、manifest v2 独立复算、recovery 1,560 序列或 generation 已排除项；除非输入源码/配置发生变化。

1. **T8 — P1 memory owner（首要 A-blocker）：** stage map v7 已固定 Boot0/SPL2 阶段复用、active P4 BL33 runtime footprint、checksum-valid TOC1 item extents，并新增 SPL early/relocated GD 与 malloc runtime ranges；Boot0 saved-state 与 SPL early malloc 的 overlap 已证明为顺序复用，post-DRAM SPL malloc pool 与 2 MiB second-stage 窗口之间有 2 MiB gap；SPL stack-top anchors extent unknown，仍需保留 stack-overflow / low-address overlap 风险；不再重复扫描 SPL package reader；继续闭合 direct-SPL 活动路径中 BL33 slot 与 second-stage 的排他 owner、其他访问者与 lifetime；monitor/DTBO/DTB 只在保留 vendor fallback 时纳入该 profile 的 owner 审查。2 MiB/4 MiB 窗口仍 blocked；未知保持 incomplete，不做 canary。
2. **T9 — manifest 收尾（host/ELF 范围已闭合）：** TOC1 checksum 生成已修复；`0x6cc4b53f` 是期望 FNV compare 常量 `0x78a9522d` 在 `hash = (hash ^ byte) * 16777619 mod 2^32` 后，由奇数乘数的模逆元将比较等价变换到乘法前得到的常量。GCC `forwprop3` 做了合法变换；host tests、object disassembly 与最终 SPL ELF compare 均验证该等价关系，不能再把 `0x6cc4b53f` 误判为源码常量损坏。expected package FNV 仍是 `0x78a9522d`，没有放宽断言。
3. **T10 — generation drift（根因已解释）：** deployed workflow 使用 `raw_capsule=True`，Linkslot rebuild 使用默认 `False`；两者 policy 多 2 个键、generation inputs 多 13 个源文件。marker 保持不同、checker exit 3；不重生成、不部署。
4. **T11 — MMC source attribution：** 从 candidate 追踪设备 Build ID 的 SDK/source/config；未匹配前 DMA disabled。
5. **T12 — 首测 preflight：** 只在 T8 经独立审查后准备精确 artifact、介质、观测与恢复文档；不在此步骤执行设备操作。

**停止条件：** 任何 owner/address/cacheability/permission 只能依赖推断时，checker 保持 incomplete；若证明需要设备写入或 payload execution，停止等待独立审查和用户授权。T1–T6 的 CI 绿灯不打开安全门。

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


### 2026-12-09 P1/T8 evidence reconciliation — active direct-SPL vs stock alternate path

- Stock outer-Boot0/SPL2 has now been traced as a separate alternate profile: outer selector branches and GP14/GP15 attempt marker are statically decoded; SPL2's inherited GD FDT pointer, fallback trigger, FIT arena, image destination and MMC sector-to-command path are documented. Historical selection and actual transfer remain unobserved. Candidate LBA 80 strongly conflicts with the captured primary Boot0 bytes under the supported TF1 user-area mapping; raw fallback coverage is incomplete. Do not infer that the historical device boot executed SPL2 or watchdog-reset into inner Boot0.
- These stock findings are consolidated in [P1 memory-owner breakdown, §8](h700-p1-memory-owner-breakdown-20261208.md). They do not change stage-map v7 or the direct-SPL active memory set.
- Current direct-SPL evidence remains bounded: CPU1–CPU3 are expected held-reset only under H616 reset-default reference plus the candidate's no-release path; production SPL #171 has DMA/IOMMU disabled and no identified SPC/SMC/security setup; no DE/VE BGR writes were found in the reviewed active early clock path. These findings do not establish H700 live reset state, DRAM security attribution, cacheability, physical exclusive ownership, or other-master quiescence.
- **Next P1 work:** keep focus on the active direct-SPL intervals (TOC package, 32 KiB BL33 slot, second-stage window). Reconcile the exact EL3/NS handoff with H700-specific SPC/DRAM attribution evidence, then enumerate all active-range readers/writers and last-use/first-use boundaries. Do not reopen broad stock BL31/SPL2 tracing unless new direct-path evidence requires it.
- **Gate:** stage-map v7 memory_layout_approved=false; candidate remains ineligible, not hardware-qualified, not bootable/installable; payload execution unauthorized; DMA disabled; no SRAM-C paint/canary or allocator expansion. No device action is requested by this reconciliation.



### 2026-12-10 P1: direct-SPL watchdog lifecycle

- Exact production build recipe pins BaseOS-MultiFrontend cbe253a43f46cf551cc9a6c79a84015bde3686cf and imports its build-early-mmc.py with ordinary non-persistent/non-raw mode. That builder inserts watchdog CFG=1, MODE=0xb1 and keyed CTRL reload 0x14af at the beginning of SPL board_init_f, before BSS clear and early MMC/DRAM work.
- The direct TOC handoff patch issues another keyed CTRL reload 0x14af immediately before baseos_direct_handoff() / ERET. H616-family reference semantics identify this as a 16-second whole-system-reset watchdog (OSC24M/750; interval code 0xb = 512,000 cycles; CFG=1 whole-system reset). H700-specific TRM remains unavailable; however reports-branch P0 v1/v2/v3 silicon captures read back CFG=1/MODE=0xb1 and v3 proves the keyed 0x14af strobe extends the watchdog window for 159.674 s. Those captures are an earlier P0 image, not the current direct-SPL build.
- P4 shim SD/FAT/CRC path has no watchdog feed. The --payload product variant links payload V4, whose h700_service_step() polls/reloads at nominal 0.5-second intervals. Therefore the current contract requires shim-to-payload handoff before the 16-second deadline; no worst-case shim latency bound is currently proven.
- Full details: [direct-SPL watchdog handoff contract](h700-p1-watchdog-handoff-contract-20261210.md). This classifies existing MMIO behavior only; no new register write or runtime action was added.
- **Watchdog timing audit and host implementation (2026-12-10):** the global fail-closed deadline is now implemented across the P4 path. The entry CNTPCT sample is captured after private stack/VBAR setup and before UART diagnostics/BSS clear; CNTFRQ is read and sanity-checked; a 65,536-read stagnation latch invalidates the timer. The shared abort predicate is wired through SD identify, MMC clock, PIO waits/recovery, P4 setup/FAT boundaries, payload reads, CRC chunks and the final jump. Timer fault or expiry blocks the jump. Host regression #15 / run 48453599771 covers the extracted timer state machine, MMC/SD/PIO abort paths, payload read expiry and the final CRC-to-jump boundary. AArch32/AArch64 compile + Unicorn + full storage-host regression #1110 / run 48453128365, second-stage #76 / run 48453128183, payload binding #78 / run 48453599664 and minimal LK #285 / run 48453599761 passed. The redundant FAT diagnostic open was removed; exact BL33 use is now 31,920/32,768 B (848 B free); payload use is 7,840 B; manifest memory approval remains false. The map artifact shows .text 15,140 B, .rodata 1,696 B, .data 12 B, .bss 1,984 B and stack 8,960 B. **Timing is not closed:** the 14-second software abort budget starts at the shim sample, while SPL's last watchdog reload precedes ERET and the pre-shim interval is unmeasured. H700 watchdog semantics and current-image entry-to-payload latency remain unqualified. Do not add WDT feeds or claim a proven watchdog margin. Next host-only work: audit CPU-only FAT traversal and phase boundaries for deadline bypasses; retain a feature freeze with 848 B headroom. Device timing remains a separately authorized evidence task. Memory ownership/security gates remain unchanged.
