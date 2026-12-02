# 仓库索引与 Agent 接手指南

**更新：** 2026-12-02  
**活动分支：** `porting/linkslot-1.0.45-feasibility`（历史分支名；已验证 overlay 仍基于 main 1.0.49，最新 1.1.15/1.1.18 快照待定向导入）

> **接手先读：[CURRENT-STATE.md](CURRENT-STATE.md)**（当前状态、安全门与阻断项的唯一事实源），再按需读 [DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md)、[DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md) 和 [roadmap.md](roadmap.md)。[handoff-2026-12-01-diag-lk.md](handoff-2026-12-01-diag-lk.md) 是 2026-12-01 夜间的历史诊断快照，已由 2026-12-02 的 CURRENT-STATE 取代，只保留证据与操作背景；若冲突，以 CURRENT-STATE 为准。

## 30 秒项目概览

- **目标设备：** Anbernic RG34XX 非 SP，Allwinner H700，1 GiB DRAM。
- **产品目标：** 裸机启动后进入 Linkslot；仅显示和运行 GB / GBC / GBA，其他平台不进入 UI。
- **架构：** C/ARM 汇编平台层 + Rust `no_std` 前端 + C/C++ 静态模拟器核心。
- **当前里程碑：** A — 最小可诊断 LK BL33 启动；B/C 尚未开始。
- **首要硬阻断：** BL33 32 KiB 槽的硅片侧内存所有权与生命周期尚未证明。
- **安全状态：** 不可刷写、不可执行、未完成实机资格化；所有安全门保持关闭。

## 新 Agent 的固定接手顺序

1. 先核实分支和 HEAD：确认在活动分支，检查工作区、最近提交和分支是否已被其他 Agent 更新。
2. 阅读 [CURRENT-STATE.md](CURRENT-STATE.md)：它是当前状态、安全门和阻断项的唯一事实源。
3. 阅读 [DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md)：确认任务优先级、停止规则和授权边界。
4. 按任务读取对应专题文档；不要为了“了解全部历史”逐篇读完所有审计。
5. 查看当前 HEAD 对应的 GitHub Actions 结果。只报告有明确 run 和 commit 的验证结果。
6. 每轮只推进一个有界任务；完成后更新当日日志，并按文档规则同步受影响的现状或索引。

**修改任意文档前，必须先读 [DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md)。** 不要把 journal 当作现状源，也不要把 host CI 结果描述成实机通过。

## 当前里程碑

| 里程碑 | 范围 | 状态 |
|---|---|---|
| **A** | 最小 LK BL33 入口、UART proof-of-life、专用测试介质 | **进行中**；2026-12-02 实机完整诊断确认 capsule watchdog 在 BL33 入口仍 armed，16.756 s 后回退；stock 的 `baseos-update` 会回写 pinned loader；32 KiB 槽位 ownership 与重复冷启动仍未闭合，P0–P5 按 roadmap 推进 |
| **B** | scheduler / timer / GIC、heap / newlib、console、SD / VFS、输入、显示、音频、RTC | **未开始**；等待 A 的重复启动证据 |
| **C** | Linkslot UI、GB/GBC/GBA 核心、存档、同步、MOD、LAN 管理和发行 | **未开始** |

当前主要阻断与精确证据见 [CURRENT-STATE.md](CURRENT-STATE.md)，启动测试步骤见 [h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)。

## 安全门

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false   (全局门)
hardware_applied            = 2         (2026-12-01 88d6ec75…；2026-12-02 91e08006…；两次一次性授权均已消费)
```

任何硬件写入或 payload 执行都需要针对精确镜像、介质、观测方案和恢复步骤单独审核，并获得用户明确授权。Linux-time ADB 采集不能证明 BL33 handoff 时的内存所有权。2026-12-01 那次一次性执行授权**不延续**到第二次冷启动，也不延续到任何其他镜像。

## 分支地图与清理状态

| 分支 | 处理 |
|---|---|
| `porting/linkslot-1.0.45-feasibility` | **当前工作分支，保留** |
| `upstream/linkslot` | 最新三分支只读源码归档（main/test 1.1.15、DEV 1.1.18）；H700 已验证 overlay pin 独立固定为 1.0.49，保留 |
| `reports` | 专项审计报告与证据归档，保留 |
| `main` | 独立的 geometry-only SPL 历史/验证线，含当前分支没有的提交，保留 |
| `audit/rg34xx-ion-drm-followup-20261122` | 有 23 个当前分支未包含的提交，PR #14 仍开，暂保留 |
| `porting/rg34xx-stock-bootimg-path-20261122` | 有 84 个当前分支未包含的提交，PR #15 仍开，暂保留 |
| `audit/inspect-rg34xx-report-20261122` | 临时报告检查线；清理前文件树与当前分支相同、无 PR；当前差异仅为本次文档整理，另有 9 个独有历史提交；**冗余删除候选，删除前确认无需保留提交链** |
| `porting/linkslot-1.0.36-feasibility` | 当前分支的祖先，独有提交 0；PR #16 已因 1.0.36 基线过时而关闭，**冗余删除候选** |

最后两条远端 ref 在本次整理时仍存在；当前 GitHub 连接仅提供读取/提交文件及更新 ref 的能力，没有删除分支的操作，因此尚未实际删除。确认后可在仓库本地执行：

```sh
git push origin --delete audit/inspect-rg34xx-report-20261122
git push origin --delete porting/linkslot-1.0.36-feasibility
```

不要删除 `reports` 或 `upstream/linkslot`，也不要在未审查 PR #14/#15 的独有提交前删除对应分支。

## 仓库地图

| 路径 | 内容 |
|---|---|
| `platform/h700/` | H700 平台代码、启动入口和 HAL |
| `integration/linkslot/` | 固定上游快照、overlay 与适配层 |
| `scripts/`, `tools/`, `ci/` | 主机工具、静态审计、构建与测试 |
| `.github/workflows/` | GitHub Actions 自动化 |
| `docs/journal/YYYY-MM-DD.md` | 每日过程记录、结论、CI、证据边界 |
| `docs/` | 当前状态、路线、设计决策和专项审计 |
| `reports` 分支 | 大型脱敏审计结果、原始证据索引和构建报告 |

## 权威文档（按需阅读）

**接手与规则**
- [当前状态](CURRENT-STATE.md)
- [执行准则](DEVELOPMENT-EXECUTION-PRINCIPLES.md)
- [文档规则](DOCUMENTATION-RULES.md)
- [设计决策](decisions.md)
- [总体架构](architecture.md)
- [开发路线](roadmap.md)

**Milestone A：启动与安全**
- [最小 LK 首测计划](h700-minimal-lk-first-boot-plan.md)
- [BL33 内存所有权](h700-bl33-memory-ownership.md)
- [BL33 镜像格式](h700-bl33-image-format.md)
- [RG34XX 启动交接审计](rg34xx-boot-handoff-audit.md)
- [测试 TF 镜像预检](test-tf-card-preflight.md)
- [候选镜像组装方案](h700-control-image-plan.md)
- [UART / BL31 handoff](rg34xx-uart-bl31-handoff-audit.md)

**平台专项**
- [LK 项目与运行时](h700-lk-project.md)
- [newlib 运行时](h700-newlib-runtime.md)
- [CPU Performance Service](h700-cpu-performance-service.md)
- [CPU 时钟源审计](h700-cpux-clock-source-audit.md)
- [显示刷新策略](h700-display-refresh-policy.md)
- [RG34XX 硬件基线](rg34xx-hardware-profile.md)

**上游与产品**
- [Linkslot 上游基线](upstream-baselines.md)
- [Linkslot 1.1.15 / DEV 1.1.18 对 H700 三平台移植影响审计](linkslot-1.1.15-target-impact-20261201.md)
- [Linkslot H700 runtime 架构](linkslot-h700-runtime-architecture.md)
- [模拟器存档兼容性](emulator-save-compatibility.md)

## CI 导航

按具体改动检查对应 workflow，不要无差别重跑全部 CI。paths 只列出 job 实际读取、编译或测试的输入；纯文档修改不触发固件、交叉编译或静态审计，文档链接与格式检查应由轻量文档检查单独承担：

- `h700-boot-audit-tools.yml`：只读采集工具、解析器与主机回归（Linux / Windows）；包含 firstboot P0 heartbeat 序列判读、非法序列失败和 legacy capture 兼容 fixture。
- `h700-bl31-memory-audit.yml`：匹配 BL31 / Boot0 的静态内存审计。
- `h700-minimal-link-regression.yml`：最小 BL33 链接布局与 Unicorn 控制流回归；P0 WDT 默认关闭/合法 opt-in/非法配置 Make dry-run、A32/A64 writer 编译、32 KiB opt-in link、host 单写和 Unicorn heartbeat/WDT 合成模型。
- `h700-uart-native-reproduction.yml`：native / SPL / capsule 配对和候选镜像 host artifact。
- `linkslot-lk-rust-feasibility.yml`：Linkslot / LK / mGBA 的 host 与交叉编译可行性；Linkslot 上游按集中 SHA 固定检出。
- `h700-linkslot-runtime.yml`：H700 no_std 业务层、渲染 overlay、完整 Frontend 编译、三平台可见性与 C input ABI host 回归。

历史运行号与证据应写入当日日志；当前 run 结论必须对照当前 HEAD，不可从旧 run 推断。

## 不要重复的工作

除非新证据直接改变结论，否则不要重复：
- Linkslot 1.0.49 的 host / cross-build feasibility；
- 最小 LK CRT0 / vector / kmain 链接与 Unicorn reset-to-halt 测试；
- 32 KiB 候选 raw、native / SPL / capsule 配对和整卡 artifact readback；
- 59-byte / 9-range capsule semantic audit；
- 已闭合的 UART0 源码寄存器契约、P3 焊盘识别和宽范围 DRAM / DMA 扫描；
- **"BL33 入口 UART0 到底能不能写"这一类推测**：2026-12-01 实机已证首字节可写，只需查 [journal/2026-12-01.md](journal/2026-12-01.md)，不要再用静态审计去论证它；
- **"RTC attempt 状态决定 native 能否进入"这一整条线**：已完全关闭。2026-12-01 21:42 在"刷入候选后首次启动"这一条件下重刷实测，marker 重现且与 19:30 **逐字节相同**（3737 B vs 3739 B，差的就是开头一个噪声字节）。状态从来不是阻断点。

**里程碑 A 已达成且可复现（2026-12-01 21:42）。** `H700_MINIMAL_LK_ENTRY` 在两次独立刷入、两次冷启动中都在 `+2.600 s` 出现，两次采集逐字节一致。随后 16.739 s 静默**不是故障**：`target/rg34xx_h700/init.c` 的 `h700_minimal_boot()` 就是 `_dputs(marker); platform_halt();`，capsule 布防的看门狗 16.7 s 后复位 → BOOT0 → stock boot-pkg → Linux。这是设计的 fail-closed 恢复路径。

**"一次机会"的机制：每次 stock 启动都会把候选换回 pinned。** 执行者是 `/usr/sbin/baseos-update`（rcS 的 `baseos-update boot-check` 触发），它先备份再写回。设备上 `/data/boot-native-v1/` 留有字节级证据：`firmware-before.bin` = `37af672c…`（= 候选镜像 firmware）、`primary-before.bin` = `a7ede232…`（= 候选镜像 capsule）、`secondary-before.bin` = `b6edbf39…`（stock boot0，未改）；`install.log` 逐行记录了 `writing firmware / capsule body / capsule header` 与 `stock latch held (f7bed1c8 42535031)`。

**因此 `GP14/GP15` 是 `baseos-update` 写卡期间的瞬时互锁，不是"已消耗"标记。** 20:55 读到 `(0,0)` 是它写完清除后的正常状态。"一次性 capsule""掉电后成垃圾非零 pair""写 GP14/GP15 恢复 native"三条结论全部作废，**不要再写任何 RTC/GP 寄存器，也不要再拔电池**。

**下一步（真正有价值的）**：让 `h700_minimal_boot()` 从"打印后停机"变成"在 16.7 s 窗口内输出诊断"，即扩展 minimal LK 的观测能力；若需要更长窗口，再考虑在 LK 内喂狗。要重复一次 marker 不必重刷 1.5 GB 镜像——`/data/boot-native-v1/{firmware,primary}-before.bin` 就是候选原件，`dd` 回原位即可重新武装（写卡，需单独授权）。详见 [journal/2026-12-01.md](journal/2026-12-01.md) 21:42 条目。

历史过程查 [journal](journal/)，技术结论查对应专项文档；不要从旧任务单继续派生工作。
