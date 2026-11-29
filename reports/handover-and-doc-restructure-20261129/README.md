# 接手报告：现状判定、文档结构重组与后续工作指令

**报告日期：** 2026-11-29 23:10 (+08)
**报告对象：** 接手本项目的 agent（含 ChatGPT 等模型）与项目所有者
**配套仓库：** `dengzhan007/Linkslot-Pico-for-H700`，工作分支 `porting/linkslot-1.0.45-feasibility`
**本轮结论落点：** porting `728761bb`（本报告写作时 CI 正在运行）

---

## 0. 怎么用这份报告

1. **先读本报告 §2（工作流变更），再读 §11（硬性要求）。** 这两节会改变你的工作方式，读别的之前必须知道。
2. 本报告只描述**判定**与**指令**。每个判定都有 §13 的可复现命令，不要凭本报告的数字记忆，跑一遍再引用。
3. 本报告**不代替**仓库内文档。权威顺序：`docs/INDEX.md` → `docs/CURRENT-STATE.md` → `docs/DOCUMENTATION-RULES.md` → 最新日期专题审计 → `docs/journal/<日期>.md` → 本报告。

---

## 1. 一句话现状

**方向没跑偏，但二十天里可上机的东西一件都没增加。** 仓库在"写审计、写文档、重构宿主脚本"上高速运转（11-29 单日 620 个提交，统计截点见 §3），而 Milestone A 的剩余缺口是：**最小 LK BL33 raw 与同一代 native SPL/firmware 的安全 host-only 配对**、**外部可观测输出通道资格化**。需明确范围：6,252 B 最小 LK host link 与 6,656 B host-only wrapper 已通过；完整正常 LK 86-object runtime graph/ELF 并非 Milestone A 前置条件，已按执行准则移至 Milestone B。

---

## 2. ⚠️ 工作流变更（本轮最重要的部分）

### 2.1 变更内容

| 变更前 | 变更后 |
|---|---|
| `docs/PROJECT-STATUS.md` 4,687 行 / 834 KB，H1 在第 584 行，结构化章节在第 1,353 行，倒序追加 | 231 行 / 39.9 KB，只留项目目标/基线/续接规则 + 索引 |
| `docs/roadmap.md` 1,389 行 / 204 KB，与上者重复记录同一批事件 | 389 行 / 82.7 KB，只留阶段路线 + 索引 |
| 无统一接手入口，新人要从 90 个 md 里自己找 | 新增 `docs/INDEX.md`（主索引，一页看完仓库/目标/方案/验收/进度/导航/接手步骤） |
| 无文档编写规则，结论靠"再追加一段"表达 | 新增 `docs/DOCUMENTATION-RULES.md`（强制规则，R0–R10） |
| 历史流水不可检索、不可按日回溯 | `docs/journal/2026-11-25.md` … `2026-11-29.md`，共 297 节，正文逐字保留 |

### 2.2 你必须遵守的三条（违反即视为无效改动）

1. **新进展写进当天日期文件** `docs/journal/YYYY-MM-DD.md`，**不要**再往 `PROJECT-STATUS.md` 或 `roadmap.md` 尾部追加。
2. **结论变了要在原处改**，禁止"在新位置写一条更正、旧位置原文不动"。这是本仓库历史上 9 类矛盾的全部成因。改成三种形式之一：就地改写并注明"（更正于 YYYY-MM-DD，原值 X）" / 旧段落顶部加"已作废 + 取代者链接" / 删除（仅当不构成证据链）。
3. **一个事实只写在一个地方。** 安全门、版本号、阻断项状态只允许在 `CURRENT-STATE.md`（正文）与 `INDEX.md`（速览）各出现一次，且两处必须一致。

### 2.3 更新触发器（什么时候必须改哪份）

| 变化 | 必须同步 |
|---|---|
| 里程碑状态改变 | `CURRENT-STATE.md` §2/§3 + `INDEX.md` §0/§1.2 + 当日 journal |
| 安全门任一值改变 | `CURRENT-STATE.md` §4 + `INDEX.md` §3.4 + 当日 journal（含授权来源） |
| A-blocker 闭合/新增 | `CURRENT-STATE.md` §3 + `INDEX.md` §3.2/§8 + 当日 journal |
| 上游基线变化 | `CURRENT-STATE.md` §5 + `INDEX.md` §3.5 + `upstream-baselines.md` + journal |
| 目录结构或 CI workflow 变化 | `INDEX.md` §4 |
| 结论被推翻 | 原文档就地标注 + 当日 journal |

完整规则（含提交前 4 项检查命令）见仓库 `docs/DOCUMENTATION-RULES.md`。

### 2.4 拆分是否损坏证据

没有。313 个旧小节 = **297 迁入 journal + 12 结构化章节留主文件 + 4 节跨文件完全重复去重**。逐节校验方式：把每个旧 H2 小节的正文（去首尾空白）作为字符串，在新文件集合中查找，**0 个未命中**。另有 2 节在两份文件中同名但正文有差异（`M1 read-only firmware package preflight`、`M1 SPL read-only adapter and bounded streaming`），两版都保留，未择一。

---

## 3. 仓库事实（写作时快照）

| 项 | 值 |
|---|---|
| 工作分支 HEAD | `6b728e99 docs-rules: add R10 visibility requirement` |
| 仓库默认分支 | 已改为 `porting/linkslot-1.0.45-feasibility`（原 `main` 是 36 文件骨架，只保留作历史） |
| 本轮提交 | `728761bb` 拆分+索引+规则 / `c9e20b50` 节数更正 / `b293a92c` 换行统一 LF / `59ad53fe` 决策登记 / `dcf0d4fa` 规则补决策触发器 / `57129220`+`6b728e99` 规则提升为一级入口 |
| `origin/main` | `17df6f64 test: cover M1 geometry-only SPL isolation audit` |
| 两分支关系 | main 有 2 个提交不在 porting；porting 有 2,790 个提交不在 main |
| 11-29 当日提交数 | **620** |
| 文档规模 | `docs/` 90 个 md；拆分前两主文件合计 6,076 行 / 1,038 KB |
| CI workflow | 11 个（清单见 `docs/INDEX.md` §4） |
| 上一提交 `8032773c` 的 CI | H700 boot audit / RG34XX BL31 memory audit 均 success |
| `728761bb` 的 CI | H700 boot audit / RG34XX BL31 memory audit / RG34XX target DTB LED 均 **success**；Linkslot LK Rust feasibility 写作时仍 `in_progress`（纯 docs 改动，因 `docs/**` 在 `paths:` 中被触发） |
| 换行规范 | 拆分脚本首次写出了 CRLF blob，与 `docs/` 其余文件的 LF 不一致，导致"改一行显示整文件重写"；已统一为 LF 并加 `*.md text eol=lf` 防复发 |
| 安全门 | `H700_MEMORY_LAYOUT_APPROVED=false`、`candidate_eligible=false`、`hardware_qualified=false`、`hardware_applied=0` |

---

## 4. 任务目标与验收标准（唯一有效编号）

| 里程碑 | 内容 | 验收标准 | 状态 |
|---|---|---|---|
| **A** | 最小可诊断 LK 启动候选（专用 TF1 卡，非产品） | 真机启动 + **外部通道输出可读字符**；重复 ≥3 次一致；不破坏原厂启动链 | **进行中** |
| **B** | 平台运行时（GIC+10ms tick、存储/VFS、heap、console、input、display、audio、RTC、Rust/newlib） | A 的重复启动证据成立后启动 | 未开始 |
| **C** | Linkslot 产品（UI、GB/GBC/GBA、存档/云同步、MOD、LAN、CPU 策略、LED） | B 完成后 | 未开始 |

`M0/M1/M2/M3`、`M1-T0…T4`、`M1-S0…S4` **全部是历史编号**，不得用于新任务。

---

## 5. 实施方案（现行）

```
原厂 Boot0/BL31（不改） → AArch32 BL33 ← 本项目产出（GammaOS LK 血统）
   → LK + H700 C HAL（platform/h700） → 窄 C ABI → Rust no_std Linkslot 前端
   → Core ABI → C/C++ 静态模拟器核心
```

- **只替换 BL33**（p4 分区 32 KiB 槽内载荷），不动 Boot0/TOC1/BL31/分区表。
- 语言分工：C+ASM 管启动链/LK/HAL；Rust `no_std` 管前端业务；C/C++ 管模拟器核心；Python/Shell **只在开发机上**，禁止进入设备运行路径。
- 硬禁止：推测物理地址、写 Boot/SD 启动区、执行未验证 payload、无板级证据的寄存器写入、把 Linux 的 ELF/线程/EGL/ALSA/evdev 搬进 LK。

---

## 6. 进度评估（量化）

### 6.1 产出结构

11-29 共 620 个提交。以**13:32 发布《执行准则》的提交 `1c998420` 为分界**，之后仍有 **374 个提交**：

| 触点目录 | 变更次数 |
|---|---:|
| `docs/` | 214 |
| `scripts/` | 91 |
| `tools/` | 44 |
| `.github/workflows/` | 25 |
| `platform/` + `integration/` + `target/`（**真固件代码**） | **33** |

这 374 个提交对 `platform/ integration/ target/` 的净变更只有 **+354 / −47 行**，而同时新增了 214 次文档改动。**平均约 1 个提交对 1 行固件代码。**

### 6.2 方向漂移（可量化）

- 374 个提交中，**71 个**涉及 Boot0 / SPL2 / RVBAR / CPUCFG / RMR / eGON / selector。
- 只有 **52 个**涉及 Milestone A 相关词（minimal LK / BL33 / kmain / package）。
- 即：**准则文档写明"不把 A-risk 当 A-blocker"，发布后当晚 21:20–22:49 的主要工作仍是 Boot0/SPL2 手递手解码**（`SPL2 final vendor-BL31 handoff`、`primary outer-selector branch policy` 等）。这些对 CPU0-only 最小启动**不是前置条件**。

### 6.3 结论

**口径更正（2026-11-29）：** 本节原表把“BL33 配对打包”写成完全未做，过度概括了实际进展。现已完成的是 6,252 B 最小 LK host link 和 stub-linked raw → 固定 TOC1 header → 6,656 B wrapper/header/entry/extent 回归；未完成的是这份最小 raw 与同一代 native SPL/firmware constants/FNV/manifest 的安全 host-only 配对。完整正常 LK runtime object graph/ELF 不属于 Milestone A，已移至 Milestone B。

**进度判定：合规但低效。** 已经闭合的都是 host/静态级（极简 kmain 链接、BL31→BL33 入口寄存器、UART0 寄存器契约、打包工具就绪）。A 的两个阻断项一个都没动：

| 阻断项 | 11-25 状态 | 11-29 状态 | 变化 |
|---|---|---|---|
| Milestone A 最小 BL33/native 配对 | 未做 | 6,252 B 最小 LK raw + 6,656 B wrapper host-only 检查已通过；同一代 native SPL/firmware constants/FNV/manifest pairing 未做 | **最小镜像 host 包装闭合，native 配对仍阻塞** |
| 外部可观测通道（PI12 或 UART0 资格化） | 未做 | 未做 | **无** |

---

## 7. 最新提交差异（main 有、porting 没有）

`origin/main` 比 porting 多 2 个提交，都在加强 **M1 SPL geometry-only 契约**：

| 提交 | 内容 |
|---|---|
| `65c85159` | `audit: enforce inert M1 geometry-only SPL entry` — 审计脚本 60 行 → 121 行 |
| `17df6f64` | `test: cover M1 SPL geometry-only SPL isolation audit` — 6 个回归用例 |

**技术含义（重要，不是小事）：** 这条线已经不止"链接出 SPL"，而是**链接一个 entry 可证明为惰性循环的 SPL**——`board_init_f` 只允许由 `b` 指令自跳，零可达 store，零可达设备路径，强制 `execution_authorized=false`，CI 产出 `M1-GEOMETRY-CONTRACT.json`。目的仅是证明 SRAM/heap/GPT 表地址的**几何关系**，绝不执行。

**两版差异：** porting 的版本（60 行）已做反汇编解析与自跳校验，但**没有**校验 `device_io_performed`、`media_write_performed`、`firmware_flash_performed`、`payload_executed`、`firmware_payload_read_at_runtime` 这 5 个 manifest 标志，也不校验 `board_init_f_behavior` 前缀。main 的 121 行版本**更严格**。

**建议：** 把这两个提交合入 porting（或等价加强 porting 的脚本）。这是目前唯一"main 领先 porting 且值得同步"的内容。

**同时必须记住：** 这条线**不是** Milestone A 的 blocker，**不能**算作 A 的进展。它已经吸收了 11-29 傍晚大部分工时。

---

## 8. 本轮文档矛盾修复（9 类，已就地更正）

上一轮审查发现一种稳定的坏模式：**新结论靠追加表达，旧段落原文留着、没有作废标记**，导致同一事实在库里有两个值。已修：

| # | 问题 | 错误值 → 正确值 |
|---|---|---|
| 1 | `README.md` 上游基线 | `test 1.0.49 与 main 一致` → **1.0.60 / 854 文件，已不同**；文件数 `872` → 875 |
| 2 | UART `+0x04` | `IER=0` → **DLAB=1 时是 DLH，该 trace 无 IER 写**（2 个文件） |
| 3 | CPU2/CPU3 helper VMA | `0x231e0/0x23224` → **`0x221e0/0x22224`** |
| 4 | Thumb RVBAR 入口 | `0x231a0` → **`0x23188`**（`0x231a0` 只是函数内续接点），同文档 4 处 |
| 5 | 目标 PMIC | "identifies AXP2101" → **`x-powers,axp2202`**（AXP2101 只是驱动命名） |
| 6 | Boot0 SHA-256 拼写 | `…ff876289f` → **`…ff319289f`**（全库另 22 处都是后者） |
| 7 | 相对链接 | `docs/pvaibhav-…` → `pvaibhav-…`（2 处死链） |
| 8 | 三份 11-25 上游快照自称"当前状态" | 标注为历史，归档 HEAD `241e7c` → `6122c8f` |
| 9 | 三份 `kernel19-*-task.md` 已完成未标状态 | 追加"已完成（历史派发单）" |

**未修但已显式标注（保留证据时序）：** `PROJECT-STATUS.md` 里的 `0x50060@0x50000` 旧 VMA、`M1/M2` 旧编号、SPL ELF 两个尺寸（`1,108,136` vs `1,108,296`，分属两次链接）。这些已随小节迁入 journal，并在主文件顶部与 `CURRENT-STATE.md` 给出"旧值→现行值"对照。

**新增矛盾（本轮发现，已在 `CURRENT-STATE.md` §2 显式登记，不掩盖）：** `CURRENT-STATE.md` 曾把 M1 路线整体归为"历史"，但 11-29 19:00 起 main 上仍有 3 个 M1 SPL 提交。已在 §2 增加"并行线（存在，但不计入 A 进度）"说明，避免下一个 agent 读到"历史"就往回搬。

---

## 9. 新文档结构

```
docs/
├── INDEX.md                  ← 唯一入口：目标/方案/验收/进度/仓库地图/接手步骤/误读清单
├── DOCUMENTATION-RULES.md    ← 强制编写与更新规则（R0–R10）
├── CURRENT-STATE.md          ← 单一事实源：阶段/安全门/阻断项/下一步
├── DEVELOPMENT-EXECUTION-PRINCIPLES.md
├── journal/
│   ├── 2026-11-25.md   (2 节)
│   ├── 2026-11-26.md   (52 节)
│   ├── 2026-11-27.md   (22 节)
│   ├── 2026-11-28.md   (93 节)
│   └── 2026-11-29.md   (128 节)
├── PROJECT-STATUS.md         ← 目标/基线/续接规则 + 索引（231 行）
├── roadmap.md                ← 阶段路线 + 索引（389 行）
└── *-<日期>.md               ← 专题审计（追溯来源用，不要当现状读）
```

工具（可重复执行，幂等）：- `scripts/split-doc-journal.py` — 按 `## ` 小节与标题内日期拆分，跨文件完全重复自动去重，同名不同正文两版都留
- `scripts/assemble-doc-masters.py` — 装配主文件，**每个保留小节都从 `git HEAD` 逐字取**，取不到即报错退出（防止静默丢内容）

---

### 9.1 这些文件在哪个分支（重要）

`INDEX.md`、`DOCUMENTATION-RULES.md`、`docs/journal/` **只在工作分支**
`porting/linkslot-1.0.45-feasibility` 上：

- https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/porting/linkslot-1.0.45-feasibility/docs/INDEX.md
- https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/porting/linkslot-1.0.45-feasibility/docs/DOCUMENTATION-RULES.md
- https://github.com/dengzhan007/Linkslot-Pico-for-H700/tree/porting/linkslot-1.0.45-feasibility/docs/journal

`main` 分支是**另一个、更旧的树**：只有 12 个 docs 文件，且**没有** `docs/PROJECT-STATUS.md`。
在 `main` 上找不到本报告描述的文档，属于预期行为，不代表未上传。
远端 `6b728e99` 与本地逐文件 SHA-256 一致；仓库**默认分支已切换为 porting**，因此打开仓库首页即可看到 README 顶部必读表。

### 9.2 `DOCUMENTATION-RULES.md` 的可见性（本轮补做）

**此前该规则文件只存在于 `docs/` 目录内，`README.md` 全文 0 处提及**，仓库首页读不到它——文件存在但入口不可见，等同不存在。已在 `57129220` 修正：

- `README.md` 顶部改为**「接手本仓库：先读这四份」四行表格**：主索引 / 当前状态 / **文档规则（标强制）** / 执行准则；「重要设计文档」章节同样把这四项置顶。
- `docs/INDEX.md` 顶部改为**「必读四份（按序）」表格**，并写明提交前须满足 R9 四项检查。
- `docs/CURRENT-STATE.md` 头部与 §7 文档地图均收录规则条目。
- 规则自身 `R10` 新增**可见性条款**：本文件必须同时出现在上述两张顶部表格且标注强制，不得移除——防止后续提交把它挪回目录深处。
- 附带修正一处矛盾：`m1-owner-policy-audit-20261128.md` 原被整体列入「历史/已完成（不要据此推进）」，但其 `Owner decisions` 段是两项现行决策的出处；已拆为单独条目并标注"混合性质，只取决策"。

未采用根目录符号链接方案：本机 `core.symlinks=false`，提交后会退化成含路径的普通文本文件。

---

## 10. 两项策略决策：已于 2026-11-28 决策（不是待办）

本节原来写成"仍未决策"，**这是本报告的一处错误，已更正**。两项在 2026-11-28 已由用户决定，并记录在 `docs/m1-owner-policy-audit-20261128.md` 第 7 行"Owner decisions"；只是 `CURRENT-STATE.md` 与 `INDEX.md` 当时没有登记，导致接手方看不到。已补登记（`59ad53fe`）。

| 决策 | 已选 | 边界（关键） |
|---|---|---|
| M1 SPL profile | **Profile A**：复用现网 board-init，只保留**由 pinned stock 源与设备描述证明为必需**的 PMIC/TWI 初始化操作；每项都要 provenance（源文件+不可变版本+精确调用路径、控制器基址与时钟/复位/pinmux 前提、PMIC compatible/总线地址/寄存器地址/宽度/掩码值/读写语义、相对 DRAM training 的顺序、超时与 NACK/重试/fail-closed、必要性证据） | 不是 B（严格 no-PMIC）；禁止猜的 PMIC 寄存器写、投机改压、无限总线扫描、运行期电源管理扩展 |
| stock 原生 RTC/WDT 协议 | **接受**，但仅在**受审计的专用 test-TF 工作流**内 | attempt-pair 非原子（先 cookie 后 marker + 读回检测），需独占固件所有权 + 一个串行化监督者；**不是通用 RTC scratch**；必须定义成功与中断两种清理回滚，不得把设备卡进重启/看门狗循环 |

已定位地址（来自 raw-capsule-v2 静态证据）：RTC GP14 `0x07000138`（attempt cookie）、GP15 `0x0700013c`（attempt marker）、RTC retention `0x070001f8`（bit16 选 outer capsule 恢复）、WDT control `0x030090b0`（reload `0x14af`）、config `0x030090b4`（置/读回 1）、mode `0x030090b8`（置/读回 `0xb1`）。

> **决策 ≠ 授权。** 两项均不授权执行、不授权物理施加、不授权固件写入、不授权 payload 启动；四个安全门与四道门**仍然全关**。
>
> **因此：** 后续 agent **不得**再询问这两项，也不得因"已决策"就认为可以写 PMIC/WDT 或上机。Profile A 的下一步是**静态**产物（逐操作 allowlist + 禁用清单 + ELF 级可达性证明），不是运行时改动。

---

## 11. 给接手 agent 的硬性要求

### 必须做

0. **改任何文档之前先读 `docs/DOCUMENTATION-RULES.md`**（强制）：一个事实只写一处、结论变更必须就地更正、状态只能用四词、提交前跑 R9 四项检查。它已列在 `README.md` 与 `docs/INDEX.md` 顶部必读表里。
1. 动手前跑 §13 的复现命令，**自己确认** HEAD、分支、CI，不要引用本报告的数字当现状。
2. 从 `CURRENT-STATE.md` §6 / `INDEX.md` §8 的**有界任务**里挑一项做，产出必须带 pass/fail。
3. 每个审计**先写下它要回答的那一个问题**，答完即停。
4. 采集与审计默认**只读**：不写 `mmcblk0`、不读 `/dev/mem`、不做 MMIO/SMC、不挂 `debugfs`、不打开 I2C、不读 PMIC 寄存器。
5. 采集脚本任何改动，提交前 `git diff` 逐行复审"是否只读"。
6. 上传任何报告前按 `REDACTION.md` 脱敏，**连自己写的 README/说明文字一起扫**（本项目曾因自写 README 泄露设备序列号被抓到）。

### 禁止做

1. 禁止用"CI 全绿"表述为"硬件通过"。CI 只证明它实际执行的那几步；`h700-boot-audit-tools` 里 Boot0 反汇编步骤可能被 skip。
2. 禁止把 `1 MiB 槽` / `0x4a0e0000` / `32 KiB` / `0xe0000` 混为一谈——四个不同约束。
3. 禁止混用 `0x20400`（外层 selector）/ `0x21300`（inner/standalone）/ `0x20060`（SPL2）/ `0x20188`（SPL2 AArch64 区起点）。
4. 禁止在旧文档里"再追加一段更正"而不动原文。
5. 禁止把 A-risk（SMP、CPU2/CPU3、RVBAR 别名、Boot0 手递手细节）当 A-blocker 做。
6. 禁止声称任何安全门已开启。

---

## 12. 下一步（有界任务，按优先级，每项都有 pass/fail）

### 任务 1：Milestone A 最小 BL33 / native SPL 配对（A-blocker，最高优先）

- **已闭合的子项：** 最小 LK host link 6,252 B（真实 pinned CRT0/异常向量/`arch_disable_ints`）→ 固定 1,596 B TOC1 header → `scripts/package-h700-bl33.py` 输出 6,656 B host-only 包；entry/vector/header SHA/512 B alignment/32 KiB loader extent 均通过。该包 non-installable、not hardware validated。
- **剩余问题：** 这份最小 raw 是否能通过受审计的 BaseOS native builder，与同一代 native SPL、firmware size/FNV/header hash 和 package manifest 配对。不得把完整正常 LK 86-object runtime graph/ELF 作为 A 的前置条件。
- **做法：** 静态审查 pinned BaseOS `build.py` / `build-release.py` / SPL builder：raw-capsule v2 外层 capsule 负责 GP14/GP15 attempt commit 与 WDT arm，内层 `BASEOS_RAW_CAPSULE` SPL 只验证 pair/WDT 并采用 payload；核对 failure/recovery 未闭合项是否满足用户已接受的“仅限专用 test-TF 工作流”及健康监督者要求。然后决定能否在 disposable checkout 生成 NON-INSTALLABLE host artifact，或需独立 M1 one-shot builder；不写设备、不执行 payload。内存布局与执行安全门仍独立关闭。
- **pass：** 最小 raw/header/entry/32 KiB extent、native SPL 编译常量、firmware FNV/size、generation ID 与 manifest 同一代一致；产物仍标注 NON-INSTALLABLE / NOT FOR DEVICE。
- **fail：** loader extent 越界、native constants/FNV/size 不一致、manifest generation mismatch，或必须修改 BL31/loader 元数据才能通过。

### 任务 2：可观测通道资格化（A-risk，静态优先，二选一）

- **问题：** PI12 或 UART0，哪一条在 BL33 入口时**确实**可用且有物理通路？
- **pass（PI12）：** APB1/PIO handoff 值 + SPC decode-port/fuse 结论，且能指出具体焊盘。
- **pass（UART0）：** BL33 入口时钟配置 + PH0/PH1 mux 与物理焊盘证据。
- **fail：** 需要猜焊盘或猜 APB1/SPC 写入。
- 注：这是 A 验收标准"外部通道输出可读字符"的前提，**没有它 A 无法判定通过**。

### 任务 3：完整 LK 正常运行时对象图 compile-only / undefined-symbol 审计（B-deferred）

- **Milestone A 相关结论已闭合：** Linkslot LK Rust feasibility #46282726803 @ `a8c778e3` 的 project-guard step 21 同时捕获默认与 `H700_MINIMAL_BOOT=yes` 图；artifact `15318244557` 中最小图 SHA-256 为 `f9475950dd4df8b59ac03ac65c382236d89567e925d8ba5f5740724020bafc47`。宏进入 `DEFINES`，但 85 个 `OBJS`、1 个 `BOOTOBJS`、86 个 `ALLOBJS`、5 个 `ALLMODULES` 完全不变。它只切换 `kmain` 编译路径，不裁剪完整对象图。
- **为什么不再阻塞 A：** A 的 reduced link 已独立包含真实 pinned CRT0、异常向量、H700 board hook、logger/debug backend 与 `arch_disable_ints`，无未解析符号；全对象 compile-only 和 `nm -u` 只服务于 Milestone B 正常 scheduler/timer/GIC/runtime。
- **后续：** Milestone B 启动时再 compile-only 构建 86 个对象，生成逐对象 undefined/defined symbol inventory 并分类 provider、MTK residual、generic LK dependency、unsupported/unknown。当前不继续此项，也不做最终 link。

### 附带建议（不占主线）

- 同步 main 的 2 个几何契约加强提交（§7）。
- 决定 `dram-retention-pfn.txt`（工作区未跟踪，11-27 采集输出，含设备 PFN）归档到 `build/` 还是删除。

---

## 13. 复现命令

```bash
git -C Linkslot-Pico-for-H700 fetch --all --prune
git -C Linkslot-Pico-for-H700 log -1 --oneline
git -C Linkslot-Pico-for-H700 rev-list --left-right --count origin/main...origin/porting/linkslot-1.0.45-feasibility
gh run list --branch porting/linkslot-1.0.45-feasibility --limit 10

# 产出结构（§6.1）
git rev-list --count --since='2026-11-29 00:00' HEAD                # 620
git rev-list --count 1c998420..HEAD                                 # 374
for c in $(git rev-list 1c998420..HEAD); do git show --name-only --format='' $c; done \
  | grep -v '^$' | sed 's|/[^/]*$||' | sort | uniq -c | sort -rn
git diff --numstat 1c998420..HEAD -- platform integration target | awk '{a+=$1;d+=$2} END{print "+"a" -"d}'

# 拆分完整性（§2.4）
python scripts/split-doc-journal.py --root .        # dry-run，输出统计
```

---

## 14. 本报告的证据边界

- 本轮**只读**：未写设备、未挂载、未做 MMIO/SMC、未打开 I2C、未读 PMIC 寄存器、未执行任何 payload。
- 未在真机上验证任何内容；所有"已闭合"均为 host/CI/静态结论。
- `728761bb` 的 CI 在本报告写作时仍在运行，未取得最终结论；不在本报告中声称其通过。
- 文档拆分只移动位置，未改写任何证据正文；journal 内旧值按历史快照保留，未就地更正。
