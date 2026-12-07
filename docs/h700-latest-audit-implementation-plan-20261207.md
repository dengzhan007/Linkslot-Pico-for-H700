# H700 直启最新审计与实施方案（2026-12-07）

**仓库 / 分支：** `dengzhan007/Linkslot-Pico-for-H700` / `porting/linkslot-1.0.45-feasibility`
**当前 HEAD：** `1c2a2b8d2eb27dcd2e54a833f84d54470aed3d70`（T7 文档收口；较上一轮 `444847ed` 前进 21 个提交，其中 T1–T6 有代码/契约变更）
**最新代码/契约证据：** T1 `47821641452` @ `1c3e0de9`；T2 `47822337377` @ `70f0f9f1`；T3 `47823346990` @ `cb1a7244`；T4 `47824669578` @ `637997b3`；T5 `47826297546` @ `0ed5720`；T6 `47827054740` @ `98a78e6f`。
**HEAD CI：** T7 收口提交 `00436b7f` 的 5 个受影响 workflow 均已完成 success：run `47827534646`、`47827534464`、`47827534429`、`47827534377`、`47827534547`。当前 HEAD `1c2a2b8d` 是 docs-only，未触发新 CI；不能称为 HEAD 全量构建通过。
**目标：** RG34XX 非 SP / Allwinner H700 / 1 GiB DRAM。**范围：** 代码、静态审计、host tests、CI、构建产物和文档；没有设备 I/O。

## 1. 本轮审计结论

| 项 | 当前状态 | 证据和边界 |
|---|---|---|
| P0 / P0a | host/ELF 子项已闭合 | ERET stub 机器码与 direct caller CFG 已验证；不构成 silicon handoff 资格化 |
| P1 MMC read CFG | 静态读取路径审计已闭合 | T1 记录 `sunxi_mmc_send_cmd_common()` 读取路径 22 个 MMIO 点、6 个出口，无 IDMAC 访问；FIFO 水位、超时计数单位等硬件行为及故障注入实测仍未知 |
| P1 memory ownership | **A 硬阻断，进行中** | BL33 32 KiB slot、Boot0 runtime、second-stage/staging/descriptor owner、lifetime、cacheability、permissions 未闭合；`H700_MEMORY_LAYOUT_APPROVED=false` |
| P2 build provenance | manifest v2 已闭合其声明范围 | T2 可从归档文件独立重算并归档 `toc-project.bin`；仍缺构建时 `BASEOS_TOC_FNV` 的 ELF 取证和 builder 参数结构化记录 |
| P3 payload window | 4 MiB 目标明确 blocked | T3 checker 强制 2 MiB 窗口不能被宣称为 4 MiB；尚未设计合规窗口策略 |
| P3 recovery | host fault-injection 子项已闭合 | T4 对真实 recovery policy 做 1,560 条序列测试；不证明 RTC/GP 持久化、掉电原子性、watchdog 硅片窗口或 stock cold boot |
| P4 generation | 差异范围缩小，仍进行中 | T5 已排除 image/Boot0/PIN hash 差异，剩余候选为 policy serialization 或 inputs bytes；尚无具体字段归因 |
| P5 MMC source | candidate，非 matched | T6 找到版本串逐字匹配的公开 source candidate，但未证明其归属于设备 build ID；DMA disabled |
| P6 CI | 定向矩阵已核对 | T7 触发的 5 个 workflow 全部 success；成功只证明各自 host/compile 检查，不解除以上硬门 |

## 2. T1–T6 变更核实

### T1 — MMC read-path register trace
- 代码提交 `1c3e0de9`，run `47821641452`；已将读取路径审计转成机器可检查记录。
- 记录 22 个 MMIO 点、6 个出口、无 IDMAC 访问；这关闭的是静态读取路径覆盖缺口。
- 不把 FIFO 水位、超时计数单位或错误恢复行为写成已实测事实。没有真实寄存器/故障注入验证。

### T2 — 可复算 build manifest
- 代码提交 `70f0f9f1`，run `47822337377`；manifest v2 对归档文件执行独立重算，`toc-project.bin` 已进入归档。
- 未闭合字段：构建时实际 `BASEOS_TOC_FNV` 的 ELF 取证、builder 参数结构化记录。不能把“manifest 可复算”扩大解释为所有构建输入都已可追溯。

### T3 — payload window contract
- 代码提交 `cb1a7244`，run `47823346990`；checker 将 2 MiB window / 4 MiB payload 需求不匹配强制判为 `blocked`。
- 4 MiB FAT32 fixture 证明 host 文件系统读取路径，不证明 4 MiB payload 能装入现有 2 MiB staging window。窗口策略仍待设计与内存 owner 证明。

### T4 — recovery policy fault injection
- 代码提交 `637997b3`，run `47824669578`；针对真实 recovery policy 执行 1,560 条序列测试。
- 这是 host policy/state-transition 证据；真实 attempt pair/ack 持久化、掉电一致性、watchdog 时间与 stock cold-boot fallback 仍未验证。

### T5 — generation drift narrowing
- 代码提交 `0ed5720`，run `47826297546`；generation lock workflow success。
- 通过 artifact 比较已排除 image / Boot0 / source PIN 的 hash 差异；当前剩余候选为 policy 序列化或输入字节。具体差异仍未知，需要导出两次构建的 policy 与 inputs 并做逐字节 diff。

### T6 — exact-revision MMC source candidate
- 代码提交 `98a78e6f`，run `47827054740`；找到公开树中 `DRIVER_RIVISION "v3.35 2019-12-11 14:29"` 逐字匹配的 candidate。
- candidate 不等于设备实际 build source matched；设备 Build ID `a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68` 尚未与该树建立归属。厂商 IDMAC 语义与 mainline descriptor contract 不同源，DMA 继续 disabled。

## 3. 当前 A 硬阻断与 A-risk

**A-blocker：**
1. BL33 32 KiB extent、Boot0 runtime、SPL2/SPL、TOC staging、second-stage 与 descriptor 的地址范围、owner、lifetime、cacheability、permissions 仍未形成可批准的闭环。
2. 当前 2 MiB staging window 无法满足 4 MiB payload 目标；必须设计受内存 owner 约束的连续窗口或可证明安全的分块方案，不能仅放宽 checker。
3. 真实启动链恢复与重复冷启动仍没有本轮新的硅片证据；所有一次性授权均不自动延续。

**A-risk（有界，不得无限扩展）：**
- MMC FIFO 水位、timeout tick 单位、错误清理路径的硬件语义未实测；在 memory gate 关闭期间不通过猜测推进。
- generation drift 的 policy/input 字节归因尚未完成。
- MMC source candidate 尚未与设备 build ID 归属匹配。

## 4. 下一阶段实施方案

遵循 `docs/DEVELOPMENT-EXECUTION-PRINCIPLES.md`：优先解除 A-blocker；不得继续堆叠与首个最小 LK boot 无直接关系的外围审计。

### T8 — P1 memory ownership closure（首要任务）
- 输入：Boot0/SPL2/SPL 的精确 source/build pins、TOC package 布局、stage map schema v2、已归档的 BL33 与 second-stage ELF/map。
- 逐阶段列出：物理地址区间、来源（source/symbol/ELF/map/firmware contract）、写入者、读取者、执行者、owner、开始/结束生命周期、cacheability、permissions、重叠区间与复用点。
- 优先解释 `boot0-code` runtime range、32 KiB BL33 slot owner，以及 TOC staging / second-stage / descriptor 区间；不能从文件 offset 推导 runtime address。
- 2 MiB / 4 MiB 决策作为同一内存契约：若连续 4 MiB 无法证明，评估双窗口/分块装载，但必须包含 I-cache/D-cache 同步、失败回滚与不覆盖活动代码的证明。
- 验收：每个区间均有可复核来源、owner/lifetime/cacheability/permissions 完整、无非法 overlap；checker 对真实配置输出 `complete` 才能申请重新评审。未知项保持 unknown，不做 canary，不改 `H700_MEMORY_LAYOUT_APPROVED=false`。
- 停止条件：任何地址/owner 只能靠推断、需要设备写入或执行 payload 才能证明时，停止该项并明确标注待独立硬件授权，不伪造静态结论。

### T9 — P2 build manifest 最后两项
- 从最终 SPL ELF / map / symbols / link command 取证构建时 `BASEOS_TOC_FNV` 的实际值；把 builder 参数以结构化字段归档（不得仅保存 shell 命令摘要）。
- 独立 checker 从归档文件和 ELF 重新计算/核对；对实际 SPL builder package 输入做 SHA 对照。
- 验收：manifest 能从原始输入复现 TOC replacement 与 direct SPL build 的关键绑定；无手填值。

### T10 — P4 generation policy/input diff
- 导出 deployed 与 rebuild 两端可用的 policy serialization 和 input manifest；对 image/Boot0/PIN 已排除项保持固定，不重新生成、不部署。
- 对 policy 字节、排序、默认值、schema 版本、输入文件顺序/归一化、时间字段参与规则做逐项 diff。
- 验收：定位到具体字段或明确证明现有归档缺少哪一端的原始输入；不能以修改 marker 消除 mismatch。

### T11 — P5 MMC source attribution（有界）
- 使用公开 candidate 作为检索起点，寻找与设备 kernel Build ID 对应的 SDK、构建产物、符号/源文件路径或厂商归档。
- 验收必须把设备 Build ID 与精确源码/配置建立可复核映射；仅版本字符串匹配仍为 candidate。
- 未匹配前 DMA disabled；不移植 mainline IDMAC descriptor 语义。

### T12 — A 首测 preflight 准备（不执行）
- 只有 T8 的内存门完成并经独立审查后，才整理精确 artifact SHA、卡介质身份、只读/写入动作边界、UART/ADB 观测方案、失败恢复步骤。
- 本任务只产 preflight 文档，不写卡、不上电、不执行 payload；任何真实设备操作需用户针对精确 artifact 另行明确授权。

**执行优先级：** T8 → T9；T10/T11 仅在可从归档输入完成时并行；T12 等待 T8 的 memory gate。T1–T6 不重复重跑，除非相关源文件/配置发生变化。

## 5. 最近 CI 证据

| 任务 | Workflow / run | Commit | 结果 |
|---|---|---|---|
| T1 read-path trace | H700 MMC read-path audit / `47821641452` | `1c3e0de9` | success；22 MMIO points / 6 exits / no IDMAC |
| T2 manifest v2 | H700 direct SPL build audit / `47822337377` | `70f0f9f1` | success；manifest independently reproducible |
| T3 window contract | H700 P3 boot contract / `47823346990` | `cb1a7244` | success；2 MiB vs 4 MiB remains blocked |
| T4 recovery sequences | H700 P3 boot contract / `47824669578` | `637997b3` | success；1,560 host sequences |
| T5 generation lock | H700 generation lock / `47826297546` | `0ed5720` | success；drift remains narrowed, not resolved |
| T6 MMC identity | H700 MMC identity / `47827054740` | `98a78e6f` | success；candidate only, source unmatched |
| T7 HEAD-close workflows | 5 workflows / `47827534646`, `47827534464`, `47827534429`, `47827534377`, `47827534547` | `00436b7f` | all success; docs-only HEAD `1c2a2b8d` did not trigger CI |

另有失败后修复的尝试：generation lock `47825891513` @ `fefad227` failure，后续修正 `0ed57208` 的 run `47826297546` success；P3 contract `47824414331` @ `322707dc` failure，后续 `637997b3` 的 run `47824669578` success。不要只引用最终绿灯而丢失失败修复记录。

## 6. 安全门与停止条件

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                          = disabled
```

本轮未写卡、未上电、未运行 FEL/MMIO/SMC/PSCI、未写 RTC/GP/WDT、未启用 DMA、未执行 payload。Host/ELF/CI 通过不得表述为硬件通过。T8 完成也只允许重新审查，不自动授权设备操作。

## 7. 接手入口

- [CURRENT-STATE.md](CURRENT-STATE.md)
- [roadmap.md](roadmap.md)
- [INDEX.md](INDEX.md)
- [Development execution principles](DEVELOPMENT-EXECUTION-PRINCIPLES.md)
- [P1a MMC trace](h700-p1a-mmc-callback-trace-20261207.md)
- [P2 binding status](h700-p2-binding-status-20261207.md)
- [P3a recovery mapping](h700-p3a-recovery-mapping-20261207.md)
- [P3b stage attributes](h700-p3b-stage-attributes-20261207.md)
- [P4 generation provenance](h700-p4-generation-provenance-20261207.md)
- [P5 MMC source match](h700-p5-source-match-20261207.md)
- [P6 CI matrix](h700-p6-ci-matrix-20261207.md)