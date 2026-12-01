# 当前状态（单一事实源）

**更新：** 2026-11-30　**分支：** `porting/linkslot-1.0.45-feasibility`（分支名为历史遗留，目标源码基线为 Linkslot main 1.0.49）
**用途：** 本文件回答"现在处于哪个阶段、还差什么、下一步做什么"。**新接手请先读 [INDEX.md](INDEX.md)**（仓库主索引：目标、方案、验收、进度、目录导航），**改文档前必读 [DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md)**。历史变更流水见 [docs/journal/](journal/)，路线与阶段验收见 [roadmap.md](roadmap.md)，执行准则见 [DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md)。

> 说明：历史流水已于 2026-11-29 **按日拆分**到 `docs/journal/YYYY-MM-DD.md`，`PROJECT-STATUS.md` 与 `roadmap.md` 只保留结构化章节 + 索引。journal 是**过程与证据记录**，旧段落未就地更正；**任何冲突以本文件 + 最新日期的专题审计为准。**


## 1. 项目目标（不变）

面向 Anbernic RG34XX（非 SP）/ Allwinner H700 的低功耗裸机游戏平台：开机直接进 Linkslot 游戏库，首期 GB/GBC/GBA；不依赖 Linux 待机；关机只保存即时恢复状态。完整定义见 [README.md](../README.md)。

## 2. 现行里程碑体系（唯一有效编号）

自 2026-11-29 起，项目只使用 **Milestone A / B / C** 三级编号（见 [DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md)）：

| 里程碑 | 内容 | 状态 |
|---|---|---|
| **A** | 最小可诊断 LK 启动候选（专用 TF 卡，不是完整产品） | **进行中** |
| **B** | 平台运行时（scheduler timer/GIC、存储/VFS、heap、console、input、display、audio、RTC、Rust/newlib） | 未开始，等待 A 的重复启动证据 |
| **C** | Linkslot 产品（UI、GB/GBC/GBA 核心、存档/云同步、MOD、LAN 管理、CPU 策略、LED） | 未开始 |

**历史编号（仍出现在旧文档中，不再用于新任务）：**

- `M0 / M1 / M2 / M3`（见 PROJECT-STATUS 旧段落）：M1 曾指"SPL 只读预检路径"，M2 才是"BL33/LK 最小启动"。
- `M1-T0…T4`（roadmap 旧章节）、`M1-S0…S4`（[m1-bl33-diagnostic.md](m1-bl33-diagnostic.md)）：指"自建 A32 诊断 payload + 独立 TF1 实测"这一旧交付路线。
- 出现 "M1" 时先判断语境：**讨论 SPL/capsule/诊断 payload 的是历史路线；讨论最小 LK 启动的是当前 Milestone A。**

**并行线（存在，但不计入 Milestone A 进度）：** M1 自建 SPL 路线并未终止，2026-11-29 19:00 起在 `main` 上以 **geometry-only 契约**继续推进——链接出 entry 为"非返回空循环、零可达 store、零可达设备路径"的 SPL，用于证明 SRAM/heap/GPT 表地址几何关系；审计强制 `execution_authorized=false`，CI 只产出 `M1-GEOMETRY-CONTRACT.json`。

- 它**不是** Milestone A 的 A-blocker，也**不能**算作 A 的进展；LK stub raw → native firmware → SPL → capsule 的 host-only 配对与 59-byte capsule delta 分类均已完成。该 delta 全部映射到派生校验值/生成代际字段，64 KiB stock payload 完全不变。host-level 的最小启动代码与异常/故障路径资格化现已闭合；当前没有待修复的 A 级源代码 blocker。剩余是 A-risk/硬件门：外部观测通道、精确 BL33 槽的硅片侧 ownership 及授权测试条件。6,252 B raw 仍非 bootable/installable。
- 该线的价值在于：一旦 A 需要"真 SPL"，几何关系已有可复用结论。风险在于：它持续吸收工时（11-29 原则文档发布后仍有 71 个提交涉及 Boot0/SPL2/RVBAR），容易再次压过 A。


## 3. Milestone A 当前状态

**已闭合（host 级）：**

| 项目 | 结果 | 证据 |
|---|---|---|
| 极简 `kmain` 分支（`H700_MINIMAL_BOOT`） | 与 pinned LK CRT0/异常向量/真实 `arch_disable_ints` 同一链接，无未解析符号，仅 heap 生命周期回调为桩 | H700 minimal LK link regression #2 |
| 32 KiB 槽内布局 | raw 6,252 B；`_end=0x4a003894`；8 KiB abort/initial stack `[0x4a001870,0x4a003870)`，栈顶 8-byte aligned；链接期 `ASSERT(_end <= 0x4a008000)` + post-link/Unicorn 边界检查均约束到 active slot；raw 文件填充余量 26,516 B，按 runtime `_end` 计算的槽内余量为 18,284 B | H700 minimal LK link regression #40 / run [#46359082896](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46359082896) @ `68d04b0cee9ebba7904ada34d04e97ce8fc7d8c3` |
| VBAR 前无数据访问 | 改为 PC 相对 `adr`，链接后反汇编确认 MCR→ISB 序列 | [minimal LK plan](h700-minimal-lk-first-boot-plan.md) |
| BL31→BL33 EL1 交接（模拟级） | `SCR_EL3=0x31`、`SPSR_EL3=0x1d3`、`ELR_EL3=0x4a000000`、`SCTLR_EL1=0x30c00820`（M/C/I=0）、`VBAR_EL1=0` | 入口状态审计 #16 |
| BL31 数据访问边界（模拟级） | 47,799 次访问全部落在 `[0x48000000,0x49000000)`，无一落在 `[0x40080000,0x42000000)` | 入口状态审计 #14 |
| BL31→BL33 secondary CPU 状态（静态证据） | **PROBABLE hold-off，非实机证明**：clean-cold 路径进入 SPL2 A32→A64 warm-reset handoff；该路径只写 primary RVBAR。inner stock Boot0 的 CPU2/CPU3 reset helper 仅受 `0x03006248 bit29` 未知 gate 控制；H616 参考 reset-default 表示 CPU1–CPU3 asserted，但 H700 alias/reset 语义与实时状态未知。新增 matched BL31 PSCI audit 证实存在 `affinst_on`→CPU_ON helper（`0x48002d78`），但这只是后续回调能力，不证明初始 handoff 自动释放副核；其 RVBAR bank 选择与 SPL 仅在 `VER_REG[2:0]` 为 0 或 2 时一致，live selector 未读。不得启用 SMP 或修改共享 CPUX PLL | BL31 static memory audit #141 / run [#46372381883](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46372381883)，artifact [#15354757753](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46372381883/artifacts/15354757753)，`BOOT0-CPU-STARTUP.md` |
| BL31→候选 BL33 槽数据访问（模拟级） | 最终 32 KiB Linkslot loader 预载入匹配 BL31；从 monitor entry 到 first ERET 共 47,799 次 DRAM data accesses（22,513 read / 25,286 write），对 `[0x4a000000,0x4a008000)` **0 read / 0 write**；ERET `PC=0x4a000000/SPSR=0x1d3` | external host-only fixture run [#46348323115](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46348323115)，artifact #15345655180；报告在 reports 分支 `reports/minimal-bl33-bl31-memory-audit-20261130/README.md` |
| Milestone A 最小候选 ELF/raw/map provenance | **host Artifact Gate（最小候选范围）已闭合**：ELF32/ARM、entry `0x4a000000`、必要符号、linker map/script、vendor header package manifest 均核验；从 ELF 重新 objcopy 的 raw 与 6,252 B 候选 raw byte-exact；所有关键产物记录 SHA-256 | H700 minimal LK link regression #38 / run [#46354681574](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46354681574) @ `0a269d1873dc754add2425a5165f2f48116781c4`；artifact [#15348180371](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46354681574/artifacts/15348180371)，`minimal-lk-artifact-provenance.json` |
| UART0 寄存器契约（源码级） | `USR=0x7c`/`TFNF=bit1`/`THR=0x00`；DLAB=1 时 `+0x04` 是 DLH 而非 IER；DLL=13、FCR=7、LCR=3、MCR=3 | UART0 source audit #9 |
| Data Abort 异常路径（host/链接/模拟级） | 最终链接反汇编断言确认 8-byte C-call SP、68-byte frame、recover-only SPSR/GPR/PC restore、unmatched fault 自环；seeded-ABT Unicorn 分别执行 recover-return 与 fail-stop 均通过 | H700 minimal LK link regression run [#46351526336](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46351526336) @ `996f7505fd128efb7a801a4fa2536cd1522084b0`（显式日志 `PASS: seeded-ABT Data Abort vector recover-return and fail-stop`） |
| BaseOS raw-capsule v2 专用 test-TF 协议（源码/假 MMIO 级） | 外层拥有 GP14/GP15 + WDT commit；内层仅 adopt/read；Linux `native-health` 使用共享 `flock`、先健康检查后写入、清 pair 后停 WDT；source audit 与实际 health C fake-MMIO 回归通过 | Linkslot LK Rust feasibility run #46328368467 @ `60ae4517350857eb5b763acb3609fc2f2318e243`，steps 11–12 |
| 原厂 RG34XX native/SPL/capsule 基线同代复现 | BaseOS raw-capsule v2 host build generation `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee`；firmware 287,232 B / SHA-256 `dc9dc3ae66b30244911e7054ca66136991626cabb0d59c796c4b253a126f28e9` / FNV `0xaf0018cb`；SPL 49,152 B / SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`；capsule 131,072 B / SHA-256 `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`，与当前 Boot0 primary capture 完全相同；36 个 Unicorn cases passed，byte-exact match to committed reference | BaseOS native generation reproduction run #45301188593，artifact #14877904442；BaseOS source pinned at `cbe253a43f46cf551cc9a6c79a84015bde3686cf`；`hardware_qualified=false` / `durable_install_eligible=false` |
| 专用测试 TF 候选镜像组装器 | **候选镜像已生成；不代表可启动/可写卡** | 从 BaseOS-MultiFrontend 最新成功 RG34XX test-image workflow run [#44694656416](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/44694656416) / artifact #14609459432 获取完整 1,498,415,104 B 镜像，build commit `d2003a0543ab9d5508bb2be890d7e4d1d8b9a745`；源镜像 SHA-256 `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`。验证 GPT 主/备 CRC、`boot` 分区 LBA 303104/131072 sectors、secondary Boot0 SHA `b6edbf39...`、源 primary 128 KiB eGON、p4+40 MiB 原 firmware SHA `dc9dc3ae...`、p4+48 MiB BOL4 SHA `d71e5bd8...` 均符合 pinned generation。基于配对 artifact #15344845895 的 LK raw 6,252 B、capsule 128 KiB、firmware 287,232 B 组装候选镜像，只改 LBA16 起 128 KiB capsule 与 p4+40 MiB 287,232 B firmware；全镜像逐字节范围比较及 readback 全通过。候选 SHA-256 `9f8d607878d6488e6b44e80fae93f94d83950f863890b7bfba23cfa33c30b18b`；压缩包 SHA-256 `a60a82538b3e1cec8fb02f9197c325bd5fbf0b5138b2dfb6466b548c7e6d62c8`。**当前配对 raw 不包含 UART0 输出器**：最小链接回归明确断言 `h700_uart0_putc_inherited` 未进入默认镜像；`h700_minimal_boot()` 的 `_dputs()` 仍走静默 backend，因此即使进入 LK，当前候选也不会产生 UART 启动日志。另在同一最小链接回归中增加了**独立 UART0 opt-in link-only 变体**：以 `H700_UART0_DEBUG_ENABLE=1` 分别编译真实 `_dputc` backend 与 writer，并完成无未解析符号链接；`_end=0x4a00393c`，仍低于 32 KiB loader 上界 `0x4a008000`。run [#46371354858](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46371354858) 成功，artifact #15354801277 内含 opt-in ELF/map。该 ELF **仅编译和链接，未执行、未打包**；默认 6,252 B raw SHA 不变，默认 backend 仍静默。 **另已增加独立 host mock-MMIO 回归**：`scripts/test-h700-uart0-inherited.py` 分别测试 debug disabled/enabled，覆盖关闭时 0 次寄存器访问、启用时 USR.TFNF 轮询/THR 单字节写入/超时不写；run [#46370376143](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46370376143) 的 Linux 与 Windows jobs 均成功。此回归只验证软件访问序列，不验证 UART handoff/时钟/SPC/物理引脚，也不改变默认关闭状态。组装器现支持经校验的 128 KiB BaseOS primary eGON；7/7 host tests 通过 run [#46368256947](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46368256947)。Boot-ROM capsule lookup、UART、BL33 memory ownership 和实机执行仍未资格化；候选保持 `bootable=false/installable=false/hardware_qualified=false/device_io_performed=false/payload_execution_authorized=false`。详见 [test-tf-card-preflight.md](test-tf-card-preflight.md)。 |

**未闭合（阻塞 Milestone A 或构成 A-risk）：**

| 项目 | 分类 | 缺口 |
|---|---|---|
| BL33 slot 硅片侧 ownership / handoff 资格化 | **A-risk** | 当前 6,252 B raw SHA-256 `40c6ad62d8058a17ce975dd7f1a25754efd2a350b5dd1a0a20e2d6553b08a491`；`crt0.S` 原始 `.align 2` 仅保证 4-byte 对齐，已在 pinned LK overlay 中对 abort/initial stack 改为 `.align 3`，保持 8 KiB。最小链接回归 #21 / run [#46346598293](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46346598293) @ `257e6f902d82dbb391c3e3b0b5eb6f3c137ca106` 成功：stack `[0x4a001870,0x4a003870)`，8 KiB，栈顶 8-byte aligned；Unicorn reset-to-halt 全路径通过，0 次外部内存/MMIO 访问。raw 与已完成 native/SPL/capsule 配对的 `40c6ad62...` 完全相同，因此配对及 59-byte/9-range semantic audit 仍适用于此 raw。AArch32/AArch64 compile check run [#46346598374](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46346598374) @ `257e6f902d82dbb391c3e3b0b5eb6f3c137ca106` 成功。综合 feasibility run [#46346598367](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46346598367) 已成功：cross-compile job 105/105 steps passed。注意：先前将根因归为 synthetic linker BSS 起点对齐不足的描述不准确；根因是 pinned `crt0.S` 的源级 `.align 2` 不足，现已修正。匹配 BL31 的 Unicorn DRAM trace 在 first ERET 前对最终候选 32 KiB BL33 slot 无 CPU data read/write（#46348323115）。新 whole-image/primary-entry 交叉审计发现 BL31 启动路径在 PC `0x48002cc0` 向 DMA security register `0x03002020` 写入 `0x00000fff`；这是低 12 个 DMA 通道的安全属性配置，不是 DMA transfer 证据。扫描对 DMA channel-register window `[0x03002100,0x03002500)` 得到 0 个 decoded candidates；仍不能排除间接 DMA、其他 bus master、secure-world、cache alias 或硅片差异。RG34XX BL31 static memory audit #436 / run [#46356379045](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46356379045) @ `83c8a664c6be55be4705c8764f1fe7da4990d121`，artifact #15348442911；详见 [h700-bl33-memory-ownership.md](h700-bl33-memory-ownership.md)。异常向量源码、C matcher 单元测试及链接闭合已通过；最终链接反汇编断言 run [#46350220235](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46350220235) 与 seeded-ABT Unicorn vector execution run [#46351526336](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46351526336) 均成功：恢复路径检查 C handler SP 8-byte aligned、68-byte frame、SPSR/GPR/PC 和 SVC SP/LR 恢复；unmatched 路径验证保留 fault frame 并停在自环。该项只模拟已构造的 ABT architectural state，不是硅片异常注入。外部观测通道不属于 A-blocker，单独归为 A-risk。EL1 MMU/cache 初始状态由 matched BL31 binary Unicorn trace #46235758510 证明显式写入 `SCTLR_EL1=0x30c00820`（M/C/I clear），但不是硅片 readback；保持 `bootable=false/installable=false/hardware_qualified=false/device_io_performed=false`。不得据此进行固件写入或真机应用。 |
| 外部可观测通道（P3/PH0/TX 已实机确认） | **板级路径 PASS；BL33 handoff access 仍为 A-risk** | 2026-11-30 用户在 RG34XX MB V0.2 实板上用 CH340 receive-only、GND=P1、RX=P3、TX 悬空、无 VCC、115200 8N1 完成两次独立冷启动采集：首轮 879 B、复测 881 B，17 行启动文本逐行一致，零行差异。内容包含 U-Boot SPL、BL31、实机 ATF 自述 `Next image address=0x4a000000`/`spsr=0x1d3`、Linux 与 `rg34xx login:`。因此 **P3 = PH0/UART0 TX 板级 net**，适配器链路及重复性 PASS；P2 未观测到 TX，不推断为 RX。注意 BL33 阶段 SPL/BL31 后、Linux 前仍无输出，故 BL33 入口 UART0 MMIO/SPC/fuse 权限及 APB2/波特率连续性未证实。精确 SPL 源码审计已闭合 PH0/PH1 mux、APB2 OSC24M、UART gate/reset 与 24 MHz/115200 divisor=13 的 source-level 初始化链；精确 BL31 二进制含 UART gate reuse path，且 seeded Unicorn trace 不重写 gate/APB2/DLL/DLH，但 seed 是合成状态，不是实机读回。**下一步不再调查焊盘或重复源级审计**：独立 UART-enabled diagnostic variant 的 ELF→raw→vendor-header host-only 产物链已通过 [CI #46425097087](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46424192484)：ELF 75,820 B、raw 6,420 B、包装后 6,656 B，runtime `_end=0x4a00393c`；SHA 与边界详见 [first-boot plan](h700-minimal-lk-first-boot-plan.md)。不生成 SPL/capsule/TF 镜像。剩余资格化重点是 BL33 入口 UART 可访问性、secondary CPU 状态与 BL33 槽 ownership。详见 [UART handoff audit](rg34xx-uart-bl31-handoff-audit.md)、[first-boot plan](h700-minimal-lk-first-boot-plan.md)、[2026-11-30 journal](journal/2026-11-30.md)。
| 完整 LK 正常运行时对象图编译/符号审计 | **B-deferred** | 默认与 `H700_MINIMAL_BOOT=yes` 两份 Make 图均已在 host CI 捕获；最小宏进入 `DEFINES`，但 86 个对象列表不变，说明它只切换 `kmain` 编译路径，不裁剪全局对象图。Milestone A 的独立最小链接已含真实 CRT0/异常向量/`arch_disable_ints` 且无未解析符号；编译完整 86 对象及 `nm -u` 清单属于 Milestone B 正常 LK runtime，不得继续作为 A 前置条件。run #46282726803 @ `a8c778e3` step 21 passed |
| DRAM 所有权完整映射 | B-deferred（minimal A 不需要外部应用 arena） | 新的 matched-BL31 静态审计确认该 monitor 对应的无条件 EL3 map 为 `[0x48000000,0x48041000)`；header `+0x18=0` 且 pinned SPL 无该字段写入，因此条件 30 MiB map 分支对该精确镜像跳过。保留 `[0x48000000,0x48041000)` 为 BL31-owned/excluded；未发现对候选 `[0x40080000,0x42000000)` 的直接静态引用，但这**不是**可分配/可访问证明。间接调用、动态地址、DMA、cache alias、secure-world/runtime scratch、secondary-core 活动及 PFN owner 仍未闭合；`H700_MEMORY_LAYOUT_APPROVED=false`。证据：RG34XX BL31 static memory audit run [#46347386066](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46347386066) @ `4f3506cc4b0010481ad494740f5e708540f53550`，artifact #15344682450。 |
| GIC + 10 ms 调度 tick、heap、newlib、RTC、SDC0/VFS、Rust 运行时与多核资格化 | B-deferred | Linkslot 1.0.49 no_std Frontend/business crates、VFS v3、真实 mGBA archive→Rust static API cross-link 及 H700 CMD17→GPT→FAT32/exFAT host regressions 已在 Linkslot LK Rust feasibility #1231 / run [#46359082887](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46359082887) @ `68d04b0cee9ebba7904ada34d04e97ce8fc7d8c3` 105/105 steps 通过；这不代表 Milestone B 已开始：没有执行 ROM init/load/run/serialize 生命周期，没有设备 newlib 服务或完整 LK scheduler。该 pinned LK scheduler 是单核全局状态设计，`arch_disable_ints` 只屏蔽当前核；BL31→BL33 时其他 Cortex-A53 核的 reset/park 状态仍 UNKNOWN，故在后续 B 运行时前必须有精确启动链证据证明 secondary cores 被保持停机，或完成独立 SMP 设计与验证。Milestone A minimal `kmain` 不启动 scheduler；不把该 B 风险倒灌为 A 的额外静态审计任务 |

## 4. 安全门（全部关闭，任何文档不得声称已开启）

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
hardware_applied            = 0
```

补充默认值：`H700_RG34XX_PI12_EARLY_ACCESS_ENABLE=0`、`H700_UART0_DEBUG_ENABLE` 默认不编译。

任何首次上机测试必须另行通过四道门（见 [m1-observation-channel-decision-20261129.md](m1-observation-channel-decision-20261129.md)）：artifact gate / memory gate / observation gate / execution gate，并获得用户单独授权。

## 4.1 已决策事项（不是待办，不要重复询问）

两项长期悬置的策略问题已于 **2026-11-28 由用户决策**，完整约束见 [m1-owner-policy-audit-20261128.md](m1-owner-policy-audit-20261128.md)。

| 决策 | 内容 | 边界（关键） |
|---|---|---|
| **SPL Profile A**（已选 A，不是 B） | 允许保留**仅由 pinned stock H700/Boot0/SPL 源与设备描述证明为必需**的 PMIC/TWI 初始化操作；每一项都需 provenance 记录（源文件+不可变版本+精确调用路径、控制器实例/基址与时钟复位 pinmux 前提、PMIC compatible/总线地址/寄存器地址/宽度/掩码值/读写语义、相对 DRAM training 的顺序、超时与 NACK/重试/fail-closed、必要性证据） | 禁止猜测的 PMIC 寄存器写、投机改压、无限总线扫描、运行期电源管理扩展。当前 M1 preflight ELF **仍是无 PMIC/TWI 的只读夹具**，不得被当作 Profile A 的 DRAM/上电初始化 SPL |
| **接受 stock 原生 RTC/WDT 协议** | 仅在**受审计的专用 test-TF 工作流**内接受。已定位：RTC GP14 `0x07000138`（attempt cookie）、GP15 `0x0700013c`（attempt marker）、RTC retention `0x070001f8`（bit16 选择 outer capsule 恢复）、WDT control `0x030090b0`（reload `0x14af`）、config `0x030090b4`（置/读回 1）、mode `0x030090b8`（置/读回 `0xb1`） | 该 attempt-pair 实现**非原子**（先 cookie 后 marker + 读回检测），要求独占固件所有权 + 一个串行化 Linux 健康监督者；**不是通用 RTC scratch**。禁止把设备卡在反复重启或看门狗循环里，必须定义成功与中断两种清理回滚 |

> **这两项是策略决策，不是执行授权。** 它们不授权执行、不授权物理施加、不授权固件写入、不授权 payload 启动。第 4 节四道门与四个安全门**仍然全关**。


## 5. 上游基线

| 分支 | 版本 | 文件数 | 用途 |
|---|---:|---:|---|
| `upstream/linkslot/` 根（main） | 1.0.49 | 851 | **首期移植基线** |
| `upstream/linkslot/DEV/` | 1.1.0 | 875 | 下一代功能参考（Arcade/NeoGeo/FBNeo、platform-pack），首期不引入 |
| `upstream/linkslot/test/` | 1.0.60 | 854 | 差异审查来源；**已不等同于 main** |

归档分支 HEAD `6122c8f`，来源 GitCode `luguiyi691/linkslot`，同步于 2026-11-27 20:47 (+08)。权威记录见 [upstream-baselines.md](upstream-baselines.md)。

## 6. 下一步（有界任务）

候选镜像已由仓库现有 CI 产物生成，不再等待用户提供整张 TF 卡或完整源盘镜像。

1. **外部观测通道（UART0，板级 TX 已闭合；BL33 输出待首测）**：首测验收为 P3 上捕获到 LK 自己打印的 `H700_MINIMAL_LK_ENTRY`。P3=PH0/UART0 TX 已由两次独立冷启动确认，115200 8N1，17 行 SPL→BL31→Linux 文本逐行一致；适配器为 receive-only、3.3 V TTL、GND=P1，适配器 TX 悬空且不接 VCC。**PH1/RX 与 P2 身份不是单向 proof-of-life 的前置条件**；本轮不再为此停工，也不向 P2 驱动信号。当前 `H700_UART0_DEBUG_ENABLE=1` writer 只轮询 `USR.TFNF` 并写 `THR`，不重配 DLL/DLH/LCR/FCR/MCR、CCU、reset 或 pinmux；这是最小风险的输出探针。仍未闭合的是 BL33 入口时 APB2/UART 时钟连续性及 SPC/fuse 访问权限。若继承状态可用，UART 可在一次启动内给出成功标记，显著缩短黑屏排查；若无输出，单次静默不能区分未进入 LK、MMIO 被拒、时钟停止或适配器设置问题。
2. **BootROM 媒体位置（A-risk 已收敛，不再单独阻塞）**：当前候选仍放在 stock primary LBA16（8 KiB）位置，源镜像和 capsule 的 primary eGON header/checksum 均已校验。独立 H700-family ROM 分析报告 128 KiB image load，并在 LBA16 primary checksum failure 时 retry LBA512；报告使用 RG34XX-SP 与 RG40XX V 的 ROM dumps / fallback controls，但原始 dumps 未公开，故不是本机非 SP 的直接硅片证明。结合 KNULLI 的 H700 stock 8 KiB 位置记录，现有证据支持保留 LBA16，不应因通用 Allwinner 文档提及 LBA256 而把候选移位。只有出现本机反证或新的精确 ROM dump，才重开此项。
3. **BL33 槽硅片侧 ownership（A-risk）**：保留现有匹配 BL31 47,799 次 DRAM data access trace、DMA_SEC 安全属性写入和有限 channel-register 扫描结论；不重复全 DRAM/DMA 审计。最新 run [#46425422353](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46425422353) 的 artifact #15380602042 进一步确认：第一 retention source page `[0x40000000,0x40001000)` 的 PFN `0x40000` 为 `LINUX_ACTIVE_ANON_MAPPED_PAGE`（KPF_UPTODATE/LRU/ACTIVE/MMAP/ANON/SWAPBACKED，mapcount=1，非 buddy、非 reserved），绝不能当作空闲 scratch；第二窗口 `[0x60000000,0x60000140)` 的 PFN 元数据仍未采集，ownership 未证明。两者继续排除于 LK 分配。候选 `[0x40080000,0x42000000)` 仍无直接静态引用，但没有硅片 ownership 许可。只有新出现具体 runtime consumer、descriptor/start、secure-world 或其他 bus-master 证据时才做针对性审查。测试卡可换/原卡不碰仅是介质可恢复性策略，不等于 `H700_MEMORY_LAYOUT_APPROVED=true`。
4. **候选镜像交付与写卡前检查**：默认静默 raw（6,252 B）的旧候选镜像不能作为 UART 首测镜像。UART opt-in raw（6,420 B，SHA-256 `3ce4ce1e5a9c147e47b8a3a38a188e65dab933a31b26e93181a9ec587fdae41a`）已在 Linkslot workflow run [#46425097087](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46425097087) / artifact #15381031129 中恢复并独立核验；vendor-header 包 6,656 B。此前错误使用的 BaseOS test image artifact #14609459432（run #44694656416）与 pinned boot profile 不匹配，已确认不能用于该构建，现已不再作为 boot source。**正确输入路径已恢复**：从 BaseOS prepared bundle release `prepared-20260914` 下载 180,359,757 B bundle，验证 SHA-256 `86a0186b5ac8ab907dc1d5c24220c9fcd94f38dd9dc3fddb7fb5cf59d4c7719f`，并按 pinned commit `cbe253a43f46cf551cc9a6c79a84015bde3686cf` 的 `manifest/prepared/rg34xx.json` 恢复 222,298,112 B boot-prefix；prefix SHA-256 `fb75bc4c835fa74ff41c0a1fdbe79b8871a960fc249716847fb7be529835c3c3`。Linkslot CI run [#46437938201](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46437938201) 成功：Boot0（65,536 B）、TOC1 package（1,310,720 B）、Android boot partition（67,108,864 B）三项 component pins 全部匹配；GPT header/table CRC 与 env CRC 通过；`kernel_gzip.py prepare` 生成 boot-package（1,310,720 B，SHA-256 `56371d984e29e74db63009ce27f829eb0a55ce9007ee5e40c52479b22418af3d`）和 boot.img（7,161,856 B，SHA-256 `5b1e30930a9b0e7642da39ce5c699cfdb03970346c6f2757dcfb063bfc8a0b51`），prepared-source inventory 已生成。diagnostic artifact #15388506390。**当前阶段（Run #46440156588，commit `0d2605eb83da972773f8be5a90bbf6ec334cba90`，success）：source + boot-gzip + inventory + UART raw + native loader/firmware/image 已闭合。** prepared prefix SHA-256 `fb75bc4c835fa74ff41c0a1fdbe79b8871a960fc249716847fb7be529835c3c3`；Boot0/TOC1/Android boot 三个 component pins 全匹配。raw 6,420 B SHA-256 `3ce4ce1e5a9c147e47b8a3a38a188e65dab933a31b26e93181a9ec587fdae41a`；native generation `f401d3d8e45fe19a092aa29c1bbaecd5d32bf71f96cf77e20cddb5fa4055e99d`；loader 32,768 B SHA-256 `8dd0c56949959f41d050bf406e5f588b2307a86ab0f5ae0cc95aa42873810228`；firmware 287,232 B SHA-256 `37af672c5aa2e0e06832d67894aa2afeeb1d3cc1b7a39e21eaf5dee06380b52c`；native image 8,556,544 B SHA-256 `d71e5bd87b23fb409d7a837cf90d153ae117af518fe6ee330a96d2c7a5f76fc3`。**后续已闭合（run [#46447020942](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46447020942)，commit `618ae6fd5cefcf8844689eed72dc9402d4d608db`，success）：matched SPL 与 128 KiB outer capsule 已按 pinned capsule README 顺序构建并通过 capsule verifier。** stock Boot0 64 KiB SHA-256 `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b`（与 pinned profile 一致）；matched SPL 49,152 B SHA-256 `52c0b9399b58ac8f7a2c7c9efd1a87d092471d261bcbf8cfb277eed1df33fc9d`；outer capsule 131,072 B SHA-256 `a7ede232742e76ee754a863d34f66d58c593523b985b612c402fe3f8bb9ff4dc`；artifact #15392866409。工具链偏差：pinned `ghcr.io/loveretro/h700-toolchain` 镜像缺 `aarch64-linux-gnu-gcc`/`bison`，本轮在 `ubuntu:24.04` + 发行版交叉工具链中构建，故 SPL 不与历史 pinned 工具链逐字节等价。**剩余：整卡 TF 镜像组装（缺与 pinned profile 匹配的 rootfs 源）与完整镜像 byte-level 差分**；不得混用旧 6,252 B raw 配对，不得复用 Boot0/TOC1/boot 与 pin 不符的 artifact #14609459432。manifest 仍标记 `device_execution_verified=false`、`hardware_qualified=false`、`durable_install_eligible=false`；所有安全门保持关闭。
4.0 **候选镜像已组装（2026-12-01，host-only 证据）**：源镜像 = BaseOS-MultiFrontend artifact `#14609459432`（run `#44694656416`，build commit `d2003a0`，解包 `baseos-rg34xx-1.5.3-multi-frontend-test.img.zip` SHA-256 `5d35655c4273c25b789c8f1f53b05ec2c0f4c236d3e29299661c95280ea905a4`），整卡 1,498,415,104 B，SHA-256 `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`。`scripts/verify-h700-source-image.py` 六项 pin 全通过（GPT 主/备 CRC、`boot` LBA 303104/131072、LBA16 有效 128 KiB eGON = stock capsule `bf886995…`、LBA512 Boot0 `b6edbf39…`、p4+40 MiB firmware `dc9dc3ae…`、p4+48 MiB BOL4 `d71e5bd8…`）。**该 artifact 此前被判“不可用”是误判**：它不满足的是另一条 boot 分区组件 pin（BaseOS 自己的 kernel），而组装器只需要引导链区域，从不校验 boot 分区内容。用 run [#46447020942](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46447020942) 的三份 manifest 派生出 candidate profile 后组装成功：只改 LBA16 128 KiB capsule（`a7ede232…`）与 p4+40 MiB firmware（`37af672c…`，内含 6,420 B UART opt-in raw `3ce4ce1e…`），输出 `rg34xx-h700-test-candidate.img` 1,498,415,104 B，SHA-256 `88d6ec7501379c6caa769a20dcc60047065154481a70f38ff842e228536b8918`；readback 五项（capsule 精确、firmware 精确、secondary Boot0 未动、BOL4 未动、声明范围外逐字节未变）全 true，源镜像 SHA 未变。状态仍为 `bootable=false`/`installable=false`/`hardware_qualified=false`/`device_io_performed=false`：这是 host 侧组装证据，不是可启动结论，也未经任何设备执行。
4.1 **对照组镜像：结论是不需要单独构建（2026-12-01，host-only）**。CI 两轮跑通后实测：不打 LK 补丁、由 BaseOS 源码重建出的整条链与 pinned 厂商 release **逐字节相同**——capsule `bf886995…`、SPL `cdfc6d48…`、firmware `dc9dc3ae…`、loader `48b2a837…`、image `d71e5bd8…`、generation `022f0d88…` 全部一致。因此 control 镜像恒等于源镜像，组装器按设计拒绝（`control capsule equals the source capsule; nothing would be tested`）；对照组就是**未修改的源镜像**。同时这条实测**否掉了先前登记的“SPL 不与 pinned 逐字节等价”风险**（pinned 容器缺 `aarch64-linux-gnu-gcc` 的偏差在字节层面没有留下痕迹）。**candidate 与源镜像的实测差异**：capsule 段 **59 字节**（与既有 59-byte delta 分类一致），firmware 内 **19,582 字节且全部落在 32 KiB loader extent 内**（extent 外 0 字节），全盘其余 **0 字节**。首测真实变量只剩 BL33 那 32 KiB。工具：`scripts/make-h700-image-profile.py`、`scripts/build-h700-test-tf-image.py`（control/candidate 双模式，门禁保留作回归）、`scripts/compare-h700-test-images.py`（差异必须落在 capsule ∪ loader 内）、`scripts/check-workflow-embedded-python.py`。本地 20 项 host 测试通过。详见 [control image plan](h700-control-image-plan.md)。 **CI 全绿并自证（run [#46555467756](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46555467756)，27/27 步，artifact #15443052807）**：`control-vs-pinned.json` 自己报 `control_capsule_differs_from_pinned=false`、`control_firmware_byte_exact_to_pinned=true`、`control_loader_byte_exact_to_pinned=true`；同轮 `boot-components.json` 的 UART 代际仍是 SPL `52c0b939…`、capsule `a7ede232…`、stock Boot0 `b6edbf39…`，与本地组装 candidate 所用输入完全一致，说明流水线可重复。
4.2 **写卡对象已冻结、基线已实机观测，下一步只写候选（2026-12-01）**：两份镜像 hash、写入范围与读回结论单点记录在 [test-tf-card-preflight.md](test-tf-card-preflight.md) §3.5，本轮不再重新组装。基线（未修改源镜像）**不需要再写一次**：2026-11-30 两次冷启动已在 P3 上跑到 `rg34xx login:`，且当时那张卡的 `boot` 分区与 LBA16 capsule 与本镜像逐字节相同（身份对照见 [control image plan](h700-control-image-plan.md) §3.2）。候选 = 已组装的 candidate，与源镜像只差 capsule 59 B + firmware 内 19,582 B（全在 32 KiB loader extent 内）；它不会走到 Linux，成功标记只有 P3 上的 `H700_MINIMAL_LK_ENTRY`。若候选静默需要更强归因，再回写基线做对照。整盘读回用只读方式（PowerShell 只以 `Read` 权限打开整盘 + 分块 SHA-256），必须与镜像 hash 一致才上机。执行门仍是 §5 的 memory gate 与 execution gate：本轮只固定了写卡对象，**没有**写卡、没有上机、没有 UART 实测，`device_io_performed=false` 不变。

5. **执行门**：首次 UART proof-of-life 目前只剩两个实际阻断：①memory gate：BL33 32 KiB loader slot 的硅片侧 owner/lifetime 与 BL31/secure-world/DMA/cache 交互未完全证明，`H700_MEMORY_LAYOUT_APPROVED=false`；②artifact gate：**已关闭（更正于 2026-12-01，原值“UART opt-in 包还未完成同代配对与专用镜像审计”）**——UART opt-in 包（6,420 B `3ce4ce1e…`）已完成 native/SPL/capsule 同代配对，并组装出专用整卡镜像、通过 readback 与差异边界检查（见 §4.0/§4.1）；③execution gate：尚无针对该精确镜像的单次实机启动授权。observation gate 的 P3 TX 物理路径已闭合，BL33 inherited UART 权限/时钟仍需通过精确交接证据或首测验证。**不需要等待完整 LK、GIC/timer、存储、Rust、显示或输入**；这些属于 B/C。只有上述各项逐项关闭后，才写入专用测试卡并上机；原卡及 Boot0/TOC1 原始备份保持不动。
6. **B-deferred**：完整 LK scheduler/GIC/timer、heap/newlib、存储/VFS 与 Linkslot runtime 不得倒灌为 A 前置条件。

### 首次上机测试距离（2026-11-30）

首次目标不是完整 Linkslot，而是**最小 LK proof-of-life**：stock SPL/BL31 之后进入 32 KiB BL33 slot，运行真实 CRT0/向量与最小 `kmain`，通过 P3/UART0 输出一行标记，然后 halt。它不需要 scheduler、GIC/timer、heap、SD、Rust、显示或模拟器核心。

| Gate | 当前状态 | 首测前剩余工作 |
|---|---|---|
| Artifact | 进行中 | UART opt-in raw/header 已 host 包装；尚未与 pinned native firmware/SPL/capsule 同代配对，也未生成 UART 版专用 TF 镜像 |
| Memory | 未闭合（硬阻断） | 必须有足够的 BL33 loader-slot ownership/lifetime 证据；现有 0-read/0-write Unicorn trace 与 Linux PFN 采样都不能单独批准硅片地址 |
| Observation | 部分已闭合 | P3=PH0/TX、3.3 V receive-only 接法和重复性已闭合；BL33-entry UART 访问/时钟连续性仍是 A-risk。P2/PH1/RX 不阻挡单向 TX 测试 |
| Execution | 未授权 | UART 版精确候选与 hash 审核后，用户对该次专用 TF 冷启动单独授权 |

**距离判断：**不是“还差完整系统”，而是 **1 个 host 配对/镜像审计任务 + 1 个尚未关闭的硬件内存 ownership gate + 1 次精确镜像授权**。其中 memory gate 是不确定性最大、不能用 UART 绕过的唯一硬阻断；若新证据不能证明 slot 可用，必须继续停在 host-only。按工作量估计，UART 配对属于短链 CI 工程任务；内存 ownership 不能可靠换算成天数，取决于能否从匹配 BL31/Boot0/安全世界契约找到闭合证据，而非多跑几次 CI。

**UART 加速判断：**能加速“观察与定位”，不能加速“内存安全许可”。P3 是被动接收端，设备只需输出 TX；PH1 RX 不必接。LK 入口 marker 可以一次性回答“CPU 是否到达最小 kmain”。后续若 marker 成功，可再增加少量阶段码；若静默，则需要先核对 3.3 V TTL、115200 8N1 与候选是否确实使用 opt-in writer，不能直接判定 BL33 未执行。UART writer 不得自行初始化/重置 UART 或修改 pinmux/clock/security 寄存器。

### 2026-11-30 matched BL31 ownership / CPU_ON follow-up

- Latest matched static audit: BL31 run [#46425422353](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46425422353), artifact #15380602042; H700 boot audit run [#46425422423](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46425422423). Both completed successfully.
- The first BL31 retention source page 0x40000000–0x40001000 is not merely unreserved System RAM: PFN 0x40000 is LINUX_ACTIVE_ANON_MAPPED_PAGE, KPF_UPTODATE/LRU/ACTIVE/MMAP/ANON/SWAPBACKED, mapcount 1, not on buddy and not reserved. It is live Linux anonymous mapped memory in the captured sample. Keep the entire retention source interval [0x40000000,0x40000140) excluded. This does not by itself prove BL31 snapshot/restore corrupts it; exact save/restore ordering and CPU/DMA/cache quiescence remain unproven.
- The conditional 1-GiB midpoint page at 0x60000000 has no PFN metadata, zoneinfo, buddyinfo, pagetypeinfo, iomem or meminfo capture. Keep [0x60000000,0x60000140) excluded; do not infer it is free.
- The whole-payload context-slot scan found 11 possible read/other hits at legacy source-coordinate 0x48014668, zero candidate writes and zero call arguments. Relocation-aware analysis shows standby runtime slot 0x28668 backed by source qword 0x48014888; overlapping decode hits may include data/literal false positives. No positive BL33-slot consumer was established, but this is not ownership approval.
- Matched BL31 exposes a legacy PSCI affinst_on callback and CPU_ON helper 0x48002d78. This proves a later CPU_ON-capable path exists, not automatic release during initial BL31→BL33 handoff. Its per-core RVBAR bank rule differs from native SPL for selector values 1,3,4,5,6,7; both agree only for VER_REG[2:0] 0 or 2. Live selector and CPU state remain unknown. Keep CPU1–CPU3 hold-off classified PROBABLE, not device-verified; no SMP and no shared CPUX PLL writes. A bounded Linux-time capture helper `scripts/read-h700-cpu-state-readonly.py` is now available: O_RDONLY + pread only for VER_REG, C0 reset/status, both candidate RVBAR banks and DBG_REG0/1; no mmap, writes or fallback. Host CI [#46427440131](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46427440131) passed on Linux and Windows; the helper has not been run on-device and cannot prove pre-BL33 state.
- No hardware MMIO, device readback, card write, flash, suspend/resume or payload execution occurred. H700_MEMORY_LAYOUT_APPROVED=false; all execution gates remain closed.
**停止规则**：不重复已闭合的 ELF/raw/map provenance、capsule 59-byte/9-range semantic audit、Data Abort host execution、UART0 寄存器契约或宽范围 DRAM/DMA 扫描。后续每轮必须推进具体外部观测证据或独立安全门之一。

### 2026-11-30 workflow availability correction

Historical note (superseded): BaseOS `main` does not contain the restored reproduction workflow; the pinned host-only workflow and LK substitution path are maintained only on the dedicated BaseOS audit branch. The audit fixture now retains both capsule binaries and emits a semantic report. The 59-byte delta is fully mapped to derived/generation-bound fields in run #46338288190. This is external test infrastructure, not BaseOS product development.



### BaseOS stock-only reproduction workflow restored (2026-11-30)

- Restored the historical stock-only workflow on BaseOS branch `audit/rg34xx-native-reproduction-restore-20261130`, commit `aad2d090ce8140179c399d4ac1cae0267a4cff6e`.
- Run `46331498020` is executing the pinned host-only reproduction. The workflow is deliberately stock-only: no LK raw override, no device access, no firmware application and no payload execution.
- Architecture correction: BaseOS `native/build.py` builds its own AArch32 Linux handoff loader; the separately audited reversible fixture patcher now replaces only the final 32 KiB loader slot with Linkslot's exact 6,252-byte raw while preserving the vendor header and extent. This is a host-only pairing mechanism, not proof of physical BL33 handoff or a bootable image.
- After stock byte-exact regression passes, design a separate LK-as-BL33 host builder with an explicit BL31 entry contract and non-installable output. All hardware safety gates remain false.



### 2026-11-30 restored stock-only pipeline passed

- BaseOS branch: `audit/rg34xx-native-reproduction-restore-20261130`; commit `aad2d090ce8140179c399d4ac1cae0267a4cff6e`.
- Workflow run: [#46331498020](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46331498020), success. Artifact: #15337764650.
- Native generation reproduced exact: generation `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee`; image SHA `d71e5bd87b23fb409d7a837cf90d153ae117af518fe6ee330a96d2c7a5f76fc3`; firmware 287,232 B SHA `dc9dc3ae66b30244911e7054ca66136991626cabb0d59c796c4b253a126f28e9` / FNV `0xaf0018cb`; loader 32,768 B SHA `48b2a837ac5d8daad8f524c976f2b3911d26a838f8b68fa695e3283412dd8590` / FNV `0x36686aad`.
- SPL: 49,152 B SHA `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`; raw capsule 131,072 B SHA `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`; byte-exact match, zero differing bytes.
- Host verification: 36/36 capsule cases passed; 2/2 entry-verification cases passed. The entry report explicitly says physical reset/WDT retention is not proven. `hardware_qualified=false`, `durable_install_eligible=false`.
- Interpretation: this closes the repeatability check for the stock BaseOS native chain only. It does not close the LK BL33 packaging/integration blocker and must not be counted as Linkslot LK boot validation.



### 2026-11-30 LK override patcher re-found and verified

Historical note (superseded): the original 6,248 B stub raw pairing is no longer the active integration evidence. The 6,252 B real minimal-entry raw now completes Unicorn control flow and pinned native/SPL/capsule host-only pairing; it remains non-bootable/non-installable and has no qualified external observation channel.



### 2026-11-30 端到端 stub-LK 配对结果（本项目主线记录）

- 项目主仓仍为 `dengzhan007/Linkslot-Pico-for-H700`。BaseOS 仓库仅作为 pinned native/SPL/capsule 构建器与原厂输入/参考的外部依赖；本轮不是 BaseOS 产品开发，也没有修改 BaseOS main。
- 外部 host-only CI run [#46333086185](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46333086185)，审计分支提交 `59f7b52be30f247dbbc4a53e7718d98de495ad5a`，artifact #15338324190（SHA-256 `20f6366406262e871b12658d8b6c4ef81848243af9878af467c0ffd7647ef0f1`）。
- LK raw: 6,248 B, SHA-256 `a2d2168842d3c631405ce3501ba60b770b9caef7fb35d5f3cb05d3f816a17515`; Linkslot source pin `636099699f56f402ecfa9e7848f5618b431639bc`; GammaOS LK pin `9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`.
- Native: generation `e4f81fcae50e05b9f909249c6ae2a88619d792139da3f4f4d9db519238bdbba5`; firmware 287,232 B SHA `42e265d99f7178eda2f0b06ab364ebe415b8804536430964356be0aecb6120cb`, FNV decimal `2478344415`; final loader 32,768 B SHA `771564f435bc1a2531fc351aad90738222b103299f3e7aa24447fee1f280fb50`. Manifest confirms raw SHA source binding and template ELF/map are not misrepresented as final LK loader metadata.
- SPL 49,152 B. Capsule 131,072 B SHA `ec12fd2d759f5e14a0ec17f8a933b331ced2c9d8e289e76d67761757d86e8502`. 36/36 host/Unicorn cases and 2/2 entry cases passed. The 59-byte delta from stock SHA `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f` is fully mapped: outer checksum, capsule native-FNV/cookie, inner SPL checksum, SPL cookie/firmware-FNV immediates, and embedded generation. The 64 KiB stock payload is unchanged. See the semantic audit report; byte-exact whole-capsule comparison is expected to be false after LK substitution, not an unexplained mismatch.
- Artifact classification: `bootable=false`, `installable=false`, `hardware_qualified=false`, `device_io_performed=false`. No media write, firmware install, or payload execution.
- **Capsule semantic audit complete:** corrected external fixture workflow commit `ca91ac38228c54cc312f64116b5d488331e8f00f` ran successfully as #46338288190. Artifact #15340029722 includes both capsule binaries, delta JSON and semantic audit JSON. Linkslot semantic auditor commit `5a56030f7fd53b824cd5c158fa93756e61251b32` independently checked both generations/manifests, stock-payload invariance, FNV literals, AArch64 MOVZ/MOVK constants and outer/inner eGON checksums. Result: 59/59 changed bytes classified, 9/9 ranges mapped, no unexpected changed offsets. The result remains host-only and NON-INSTALLABLE.



### 2026-11-30 最小 BL33 入口的 Unicorn 执行与 CRT0 重定位修复

- Linkslot commit `fed590d08fa06c3f5261a5bda078ca6b2120dc65` 修正 `scripts/apply-h700-lk-overlay.py`：旧补丁在 `mov r0, pc` 后插入 offset `ldr`，使 `.Laddr` 比 ARM PC+8 多 4 B，计算得到 `0x49fffffc`；改为 `adr r0, .Laddr` 后再扣除 `.Laddr - _start`。源码回归断言已加入 `scripts/test-h700-lk-overlay.py`。
- 新增 `scripts/test-h700-minimal-entry-unicorn.py`，在 32 KiB 映射窗口中执行链接后的 raw image；默认 H700 debug backend 静默、UART0 writer 不链接，所有越界内存/MMIO 访问均 fail-closed。
- H700 minimal LK link regression #17 / run [#46341851889](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46341851889) passed。真实执行顺序 `_start → lk_bl33_entry → kmain → h700_minimal_boot → _dputs → platform_halt`，每个符号恰好命中一次；raw 6,252 B；0 次外部内存/MMIO 访问。32 KiB 包装、header 提取和 BL33 package regression 随后完成；artifact #15342138906。
- 这是 host Unicorn 控制流证据，不是 bootability 或硅片资格化：模拟器没有执行 BL31 ERET，只将 `CPSR=0x1d3` 作为已审计交接状态输入；未模拟 SPC/fuse、缓存一致性、DMA、时钟、引脚或 UART/PI12 物理通路。`_dputs` 仍静默，不能证明用户可观察的开机成功。
- **状态纠正：** 可执行的最小 AArch32 控制流已在 host 模拟器内闭合；下一阻塞从“缺少入口代码”转为“新 6,252 B raw 尚未与 pinned native/SPL/capsule 同代配对，且外部观测通道/内存门未闭合”。不得把旧 6,248 B stub 配对结果套用到新 raw。
- 无 BaseOS `main` 修改；无设备 I/O、Boot0/TOC1/TF 写入、固件安装或目标 payload 执行。所有安全门保持 false。



### 2026-11-30 6,252 B minimal BL33 native/SPL/capsule host pairing

- External fixture run [#46342928259](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46342928259), audit branch `audit/rg34xx-native-reproduction-restore-20261130`, commit `15100de929c5f8d980f14648d6f77b8cd3b4a4b0`; artifact [#15342209640](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46342928259/artifacts/15342209640).
- Exact Linkslot raw: 6,252 B SHA-256 `7fcbfd7630595122dbaccc2b0dfb83c35763b64c24684d2ac5f5825927c6feb3`. Native generation `86fe8be885d81d3c43fc54486be67e926c8575fa0d30af3ab4aa017808e9c235`, cookie `1457909245`.
- Final loader: 32,768 B SHA-256 `5861cffdcf56f68fe9a35d1a76861e7f3c09587d34c8332112608c3088dbaf68`; firmware: 287,232 B SHA-256 `9cdba42d217835d1440decc3d5a12ac8abdf0d8d9b651246f7abb35662218ec2`, FNV `1558394801`; SPL: 49,152 B SHA-256 `1502668d570149dca6b9925ab71b4917a38e0c2076e7b64152e8e2f36a540303`; capsule: 131,072 B SHA-256 `2b27827eeeabf24d14776d648a7eece8ff0463ecb1e0535a8d0486041c17ff5d`.
- Host checks: exact Linkslot raw binding, preserved vendor header, 32 KiB loader extent, native generation/cookie consistency, 36/36 capsule cases, and 2/2 entry cases passed. Pairing classification says `bootable=false`, `installable=false`, `hardware_qualified=false`, `device_io_performed=false`, `payload_execution_performed=false`, `external_observation_qualified=false`.
> **已作废（2026-11-30）**：本段描述的是 AAPCS 栈修正前的中间配对状态。清理检查修正后的同代配对与来源字段复核已由外部 fixture run [#46346670420](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420) 完成；最终 artifact [#15344845895](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420/artifacts/15344845895) 对应 raw `40c6ad62d8058a17ce975dd7f1a25754efd2a350b5dd1a0a20e2d6553b08a491`、capsule `55c62e4f469b578dcfb73937809dee51c620ba359e66d4028810940f26deb569`，59 bytes / 9 ranges 均已分类，stock 64 KiB payload byte-exact。不得再按“rerun pending”推进。
> **已作废（2026-11-30）**：同代 stock capsule binary 已纳入后续 artifact，delta 与 semantic classification 已闭合；不要再按“缺少 stock capsule binary”推进。
- No BaseOS `main` changes, device I/O, media writes, firmware installation or payload execution. This is external host-only test infrastructure.

## 7. 文档地图

**现行权威（读这些即可）：**
- **接手入口：[INDEX.md](INDEX.md)**（仓库主索引：目标/方案/验收/进度/导航）
- **文档规则（强制）：[DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md)** — 改任何文档前必读
- 目标与边界：[README.md](../README.md)、[architecture.md](architecture.md)、[decisions.md](decisions.md)
- 执行准则：[DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md)
- 当前状态：本文件
- Milestone A 计划：[h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)
- 启动链真相：[h700-bl33-memory-ownership.md](h700-bl33-memory-ownership.md)、[h700-bl33-image-format.md](h700-bl33-image-format.md)、[rg34xx-boot-handoff-audit.md](rg34xx-boot-handoff-audit.md)
- LK 运行时：[h700-lk-project.md](h700-lk-project.md)、[h700-newlib-runtime.md](h700-newlib-runtime.md)
- 上游基线：[upstream-baselines.md](upstream-baselines.md)

**按日日志（过程与证据）：** [docs/journal/](journal/) — 2026-11-25…11-29，共 297 节，正文逐字保留。查"某个结论是哪天、哪次 CI 得出的"用它；查"现在是什么状态"用本文件。


**专题审计（按日期，仅供追溯结论来源）：** `*-20261128.md`、`*-20261129.md`、`rg34xx-*-audit.md`、`h700-*-audit.md`。

**历史/已完成（不要据此推进新任务）：**
- [kernel19-display-reverse-task.md](kernel19-display-reverse-task.md)、[kernel19-display-reverse-followup-task.md](kernel19-display-reverse-followup-task.md)、[kernel19-clock-factor-table-audit-task.md](kernel19-clock-factor-table-audit-task.md)：120 Hz 逆向的一次性派发单，已完成。
- [linkslot-1.0.36-portability-audit.md](linkslot-1.0.36-portability-audit.md)、[linkslot-1.0.45-portability-update.md](linkslot-1.0.45-portability-update.md)、[linkslot-1.0.45-feature-preservation-matrix.md](linkslot-1.0.45-feature-preservation-matrix.md)：旧版本移植记录。
- [m1-oneshot-capsule-audit.md](m1-oneshot-capsule-audit.md)、[m1-candidate-artifact-accounting.md](m1-candidate-artifact-accounting.md)、[m1-bl33-diagnostic.md](m1-bl33-diagnostic.md)：旧 M1 路线（自建 SPL/capsule/诊断 payload），路线本身已不推进。
- [m1-owner-policy-audit-20261128.md](m1-owner-policy-audit-20261128.md)：**注意它是混合性质**——文档前半的 M1 路线已作废，但其中 "Owner decisions" 一段（SPL Profile A、接受 stock RTC/WDT）**仍然有效**，是 §4.1 的出处。只取决策，不要按其 M1 路线推进。
- [rg34xx-live-inventory-2026-11-22.md](rg34xx-live-inventory-2026-11-22.md)、[pvaibhav-slot-rg34xx-live-capture-2026-11-25.md](pvaibhav-slot-rg34xx-live-capture-2026-11-25.md)、[rg34xx-cpux-live-audit-2026-11-25.md](rg34xx-cpux-live-audit-2026-11-25.md)：早期实机只读采集，部分结论已被后续审计收窄。

## 8. 已知的文档级口径差异（不是工程矛盾，勿误读）

- `1 MiB 槽` / `0x4a0e0000`（896 KiB 链接上界）/ `32 KiB`（文件上限）/ `0xe0000`（探针链接界）是四个不同约束，任何一个单独引用都不代表"槽大小"。
- UART 的 `387 次有序写` 含 7 次配置写 + 380 次 THR 写；`115200` 是配置请求值，`DLL=13 @ 24 MHz` 的实际速率约 115384.6。
- `_end` 有多个值（`0x4a00343c` / `0x4a0036d0` / `0x4a003748` / `0x4a003890` / `0x4a00c024`），分别对应不同链接配置，不是同一产物的不同记录。
- Boot0 的 `0x20400`（外层 selector）、`0x21300`（inner/standalone Boot0）、`0x20060`（SPL2）、`0x20188`（SPL2 AArch64 区起点）是四个不同对象。


### 2026-11-30 capsule delta audit tooling

- Downloaded and inspected the full external pairing artifact #15338324190 (20 files, 290,949 uncompressed bytes). It does **not** include either `build/native-capsule/capsule.egon.bin` or the pinned stock reference capsule binary; only the comparison JSON (59 differing bytes) and verification/manifest outputs are present. Therefore no exact offsets can be stated from the available evidence.
- Added Linkslot-owned `scripts/audit-capsule-delta.py`: compares equal-length binaries, records SHA-256, every contiguous differing range, byte count and exact old/new hex. It fails closed on length mismatch and makes no semantic classification.
- Added `scripts/test-capsule-delta-audit.py` covering grouped offsets, exact bytes, SHA fields and unequal-length rejection; workflow `.github/workflows/capsule-delta-audit.yml` passed run [#46334901470](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46334901470).
- Current tool output intentionally remains `classification=UNCLASSIFIED`, `acceptance=NOT_EVALUATED`, `hardware_qualified=false`, `installable=false`. No arbitrary allowed ranges or blanket exemptions have been added.
> **已作废（2026-11-30）**：上述输入缺口已由同代 fixture artifact [#15344845895](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420/artifacts/15344845895) 与 semantic audit 闭合；当前 59-byte / 9-range 审计通过。此处仅保留工具最初建立时的历史记录，不再作为待办。
