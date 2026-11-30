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

- 它**不是** Milestone A 的 A-blocker，也**不能**算作 A 的进展；LK stub raw → native firmware → SPL → capsule 的 host-only 配对与 59-byte capsule delta 分类均已完成。该 delta 全部映射到派生校验值/生成代际字段，64 KiB stock payload 完全不变。当前真正的 A-blocker 已从入口代码转移为外部可观测通道与最小内存/异常环境资格化；6,252 B raw 已完成 Unicorn 执行和 pinned native/SPL/capsule host-only 配对，仍非 bootable/installable。
- 该线的价值在于：一旦 A 需要"真 SPL"，几何关系已有可复用结论。风险在于：它持续吸收工时（11-29 原则文档发布后仍有 71 个提交涉及 Boot0/SPL2/RVBAR），容易再次压过 A。


## 3. Milestone A 当前状态

**已闭合（host 级）：**

| 项目 | 结果 | 证据 |
|---|---|---|
| 极简 `kmain` 分支（`H700_MINIMAL_BOOT`） | 与 pinned LK CRT0/异常向量/真实 `arch_disable_ints` 同一链接，无未解析符号，仅 heap 生命周期回调为桩 | H700 minimal LK link regression #2 |
| 32 KiB 槽内布局 | raw 6,252 B；`_end=0x4a003890`；8 KiB 异常/SVC 栈 `[0x4a00186c,0x4a00386c)`；余量 26,516 B | 同上 |
| VBAR 前无数据访问 | 改为 PC 相对 `adr`，链接后反汇编确认 MCR→ISB 序列 | [minimal LK plan](h700-minimal-lk-first-boot-plan.md) |
| BL31→BL33 EL1 交接（模拟级） | `SCR_EL3=0x31`、`SPSR_EL3=0x1d3`、`ELR_EL3=0x4a000000`、`SCTLR_EL1=0x30c00820`（M/C/I=0）、`VBAR_EL1=0` | 入口状态审计 #16 |
| BL31 数据访问边界（模拟级） | 47,799 次访问全部落在 `[0x48000000,0x49000000)`，无一落在 `[0x40080000,0x42000000)` | 入口状态审计 #14 |
| UART0 寄存器契约（源码级） | `USR=0x7c`/`TFNF=bit1`/`THR=0x00`；DLAB=1 时 `+0x04` 是 DLH 而非 IER；DLL=13、FCR=7、LCR=3、MCR=3 | UART0 source audit #9 |
| 通用 LK 对象去 MTK 化 | `kmain`/`debug.c` 的 MTK GPT/RTC/ram-console 依赖已条件排除，H700 提供静默 `_dputc` 与非返回 `platform_halt` | [h700-lk-project.md](h700-lk-project.md) |
| BaseOS raw-capsule v2 专用 test-TF 协议（源码/假 MMIO 级） | 外层拥有 GP14/GP15 + WDT commit；内层仅 adopt/read；Linux `native-health` 使用共享 `flock`、先健康检查后写入、清 pair 后停 WDT；source audit 与实际 health C fake-MMIO 回归通过 | Linkslot LK Rust feasibility run #46328368467 @ `60ae4517350857eb5b763acb3609fc2f2318e243`，steps 11–12 |
| 原厂 RG34XX native/SPL/capsule 基线同代复现 | BaseOS raw-capsule v2 host build generation `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee`；firmware 287,232 B / SHA-256 `dc9dc3ae66b30244911e7054ca66136991626cabb0d59c796c4b253a126f28e9` / FNV `0xaf0018cb`；SPL 49,152 B / SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`；capsule 131,072 B / SHA-256 `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`，与当前 Boot0 primary capture 完全相同；36 个 Unicorn cases passed，byte-exact match to committed reference | BaseOS native generation reproduction run #45301188593，artifact #14877904442；BaseOS source pinned at `cbe253a43f46cf551cc9a6c79a84015bde3686cf`；`hardware_qualified=false` / `durable_install_eligible=false` |

**未闭合（阻塞 Milestone A 或构成 A-risk）：**

| 项目 | 分类 | 缺口 |
|---|---|---|
| Milestone A 最小 BL33 镜像与 native 配对 | **A-blocker：外部观测与最小内存/异常环境资格化未闭合** | 此前 6,252 B raw（SHA `7fcbfd76…c7feb3`）的 native/SPL/capsule 配对与 58-byte semantic audit 已通过，但随后增加的 Unicorn stack instrumentation 发现测试 linker script 将 BSS 仅按 4 字节对齐，导致 early SVC stack top `0x4a00386c` 不满足 AAPCS 8-byte alignment。已修正测试 linker script：BSS 改为 8 字节对齐，并在 Unicorn 中对 `kmain`、`h700_minimal_boot`、`_dputs`、`platform_halt` 入口检查 SP 范围与 8-byte alignment。最新 raw 仍为 6,252 B，SHA-256 `40c6ad62d8058a17ce975dd7f1a25754efd2a350b5dd1a0a20e2d6553b08a491`；link regression [#46346077675](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46346077675) 成功，runtime span 14,484 B，stack `[0x4a001870,0x4a003870)` 为 8 KiB，四个 C 函数入口 SP 均在栈界内且 8-byte aligned，观察到 SP 范围 `0x4a003860..0x4a003870`，0 次外部内存/MMIO 访问。此对齐变化改变了 raw 内的地址常量，**旧 raw 的 native/capsule pairing 与 58-byte audit 不可复用**；外部 fixture 已 pin 新 Linkslot commit `7def27e3d73b5071964bde8e45eaf3ef4b17db43`，run [#46346224098](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346224098) 成功：最新 raw SHA `40c6ad62d8058a17ce975dd7f1a25754efd2a350b5dd1a0a20e2d6553b08a491` 已完成 native/SPL/capsule 同代配对，generation `7f27078b518cd6ec7853b6c3715fe9d8bf7e9d1ca8d5e3d4d59722b52b51c3d7`；loader 32,768 B SHA `695189f54c1acb41febbcd9b076ff3075def437f7ad15933661f4b75ceed9e88`，firmware 287,232 B SHA `845b601993717c4e2c4b9602d4be1492f0f2d02280adda8ad73d3cbfbc257ded`，SPL 49,152 B SHA `b9ffa2396b6b5153e3e37a38311dc3eb1cec953c98ef3c506b12296e42cf0c69`，capsule 131,072 B SHA `55c62e4f469b578dcfb73937809dee51c620ba359e66d4028810940f26deb569`。新 generation 精确差异为 **59 bytes / 9 ranges**，`HOST_SEMANTIC_AUDIT_PASS`；9 个语义字段全部分类，stock 64 KiB byte-exact；36/36 capsule cases、2/2 entry cases 通过。artifact #15344337039。随后 fixture run [#46346670420](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420) 仅修正 manifest 的 `unicorn_entry_run` 证据链接，最终 artifact #15344845895 再次确认同一 raw/capsule、59/9 semantic PASS，且正确指向 AAPCS stack-verified Linkslot run #46346077675。当前 remaining A-blocker 已收敛为外部可观测 marker、BL31 handoff/内存所有权及异常路径资格化；仍 `bootable=false/installable=false/hardware_qualified=false`。该 fixture run 的构建/验证阶段全部通过；最终清理步骤曾因对整个工作树执行 `git status`、把预期的未跟踪构建产物误判为污染而失败。已将检查收窄到唯一被临时 patch 的 `native/build.py`，fixture rerun [#46343461127](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46343461127) 与带 stock capsule binary 的 rerun [#46343989297](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46343989297) 均成功。后一 artifact #15342868633 同时保留了 pinned stock reference capsule 与 Linkslot candidate capsule。精确 delta 已取得：相对 pinned stock capsule SHA `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`，新 capsule SHA `2b27827eeeabf24d14776d648a7eece8ff0463ecb1e0535a8d0486041c17ff5d` 有 **58 个变化字节 / 9 个连续区间**；全部落在已审查的 checksum/FNV/cookie/MOVZ-MOVK/generation 字段，stock 64 KiB 不变。首次 semantic run #46344347904 只因旧 auditor 固定要求 59 bytes 而失败；Linkslot 已改为动态按实际 changed offsets 验收，并增加变长差异与 stock 不变量测试，CI #8 / [run #46345081153](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46345081153) 通过。外部 fixture 已 pin 新 auditor commit `430ef0f61d29155460b2f9dc2f2de17fb011d9c8`，run [#46345145361](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46345145361) 成功：`HOST_SEMANTIC_AUDIT_PASS`，58/58 changed bytes、9/9 ranges 均分类，9 个语义字段全部被验证，stock 64 KiB byte-exact。报告见 reports 分支 `minimal-bl33-capsule-semantic-audit-20261130/README.md`。**当前 debug backend 仍静默，marker 不可外部观测；Unicorn 没有执行 BL31 ERET，也不模拟 MMU/cache、DMA、SPC/fuse、时钟、pad 或真实 UART/PI12**。因此仍 `bootable=false`、`installable=false`、`hardware_qualified=false`；内存/观测/执行安全门保持关闭。下一步：先修正 fixture manifest 中指向旧 Unicorn run 的证据 URL，再设计只基于已证实继承状态的外部 marker 方案；并继续核查 BL31 对 32 KiB BL33 子区间的运行期保留与异常栈语义。不得通过试写 UART/PI12 来“探测”硬件。完整 LK 正常运行时对象图/ELF 属于 B-deferred；WDT 跨 RMR3 与外层早期拒绝恢复仍未证明。 |
| 外部可观测通道 | **A-risk** | PI12 首选、UART0 备用，两者都缺"物理焊盘/网络 + BL33 入口时钟与访问权限"证据；当前 marker 只在 BSS 内，不可外部观测 |
| 完整 LK 正常运行时对象图编译/符号审计 | **B-deferred** | 默认与 `H700_MINIMAL_BOOT=yes` 两份 Make 图均已在 host CI 捕获；最小宏进入 `DEFINES`，但 86 个对象列表不变，说明它只切换 `kmain` 编译路径，不裁剪全局对象图。Milestone A 的独立最小链接已含真实 CRT0/异常向量/`arch_disable_ints` 且无未解析符号；编译完整 86 对象及 `nm -u` 清单属于 Milestone B 正常 LK runtime，不得继续作为 A 前置条件。run #46282726803 @ `a8c778e3` step 21 passed |
| DRAM 所有权完整映射 | B-deferred（minimal A 不需要） | 低 DRAM 应用区未获批准；`0x4a0e0000` 与 32 KiB 都是策略上限，不是分配授权 |
| GIC + 10 ms 调度 tick、heap、newlib、RTC、SDC0/VFS、Rust 运行时 | B-deferred | 被极简 `kmain` 绕过 |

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

按优先级，且每项都必须能给出 pass/fail：

1. **Capsule delta 分类已闭合（host 语义级）**：外部 fixture run #46338288190 / artifact #15340029722 保留了两份原始 capsule，并调用固定 Linkslot semantic auditor。报告确认 59 个不同字节分布在 9 个范围，全部映射到派生校验值或 generation-bound 字段；64 KiB stock payload byte-exact，外层 128 KiB 与内层 48 KiB eGON checksum 均通过。详细逐偏移证据见 reports 分支 `capsule-delta-semantic-audit-20261130/README.md`。此项不代表 payload 可启动或硬件资格化。
2. **可观测通道资格化**（择一，静态优先）：UART0 先核对 Boot0→native SPL→BL31 的输入时钟与 PH0/PH1 pad/mux 继承证据；PI12 只有在 APB1/PIO handoff 值 + SPC decode-port/fuse 结论有来源时才继续。禁止猜焊盘、猜 APB1/SPC 写入或进行硬件探测。
3. **B-deferred：**完整 LK 正常运行时 86-object compile-only、逐对象 `arm-none-eabi-nm -u`、scheduler/GIC/timer provider 审计，等 Milestone B 开始后再做；不阻塞最小 A。
4. 上述任一完成后再评估：是否需要用户批准一次独立的、可观测的实机测试。

**停止规则**：不再扩大审计范围到与 Milestone A 无关的子系统；已闭合项（极简 kmain 链接、BL31 入口寄存器、UART0 寄存器契约）不得重复审计。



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
- Workflow overall marked failure only at final restore hygiene check: the patcher restored the sole tracked source file, but broad `git status --porcelain` also rejected expected untracked build outputs in this disposable CI workspace. Fixture workflow commit `71e69d54caa49fa222119517a8c9a94be0553fa4` scopes cleanliness validation to the patched `experiments/h700-boot-speed/native/build.py` only; rerun is pending.
- Artifact now retains the exact new capsule binary. Stock baseline artifact #15337764650 retains only its manifest/comparison (stock capsule SHA `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`), not the binary; therefore exact offsets for this new generation's capsule delta remain uncomputed. Next fixture change should retain a same-input stock capsule binary alongside the Linkslot capsule, then invoke Linkslot's delta/semantic auditor. Do not infer offsets from the previous 59-byte audit.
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
- **Next input:** obtain the exact generated capsule and exact stock reference capsule from the same pinned pairing build. Then generate offset/range report and review each changed byte against the capsule format, generation/cookie, SPL/native payload and outer checksum. Only after that may a narrowly scoped invariant/expected-change verifier be defined.
