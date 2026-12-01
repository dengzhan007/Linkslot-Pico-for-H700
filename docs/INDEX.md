# 仓库主索引（新接手必读）

> **这份文件是唯一入口。** 任何 agent（人或其他模型）接手本仓库时，读完本文件即可知道：
> 仓库是什么、任务目标是什么、方案怎么走、验收怎么算、现在到哪一步、下一步做什么、哪些文件别读。
>
> **必读四份（按序，全部必读）**
>
> | # | 文档 | 作用 |
> |---|---|---|
> | 1 | **本文件** | 目标 / 方案 / 验收 / 进度 / 导航 |
> | 2 | [CURRENT-STATE.md](CURRENT-STATE.md) | 单一事实源：阶段、安全门、已决策事项、阻断项 |
> | 3 | [**DOCUMENTATION-RULES.md**](DOCUMENTATION-RULES.md) | **强制**：改任何文档前必读，含"一个事实只写一处""结论变更必须就地更正" |
> | 4 | [DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md) | 工作轮次的边界与停止条件 |
>
> 动手前再读 [h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)。
>
> **⚠️ 第 3 份是硬性要求，不是参考材料。** 提交任何文档改动（含本文件、`README.md`、`docs/journal/`、`reports` 分支报告）前，必须满足其 R9「提交前检查」四项。

**更新：** 2026-11-29 23:29 (+08)　**工作分支：** `porting/linkslot-1.0.45-feasibility`

---

## 0. 30 秒读懂

| 问题 | 答案 |
|---|---|
| 这是什么 | 面向 **Anbernic RG34XX（非 SP）/ Allwinner H700 / Cortex-A53** 的**裸机**游戏平台：开机直接进 Linkslot 游戏库，不启动 Linux |
| 现在做什么 | **Milestone A：最小可诊断 LK 启动**（专用 TF 卡上点亮一个能输出字符的 LK，不是产品） |
| 做完了吗 | **没有。** 从未在真机上启动过自建镜像；所有结论目前都是 host/CI 级或静态审计级 |
| 还差什么 | 6,252 B 最小候选已完成 Unicorn 控制流/AAPCS、native/SPL/capsule 同代配对（36/36 + 2/2）、59-byte/9-range capsule semantic audit，以及 ELF32/ARM→raw byte-exact、entry/header/32 KiB extent、ELF/map/linker-script SHA provenance 核验（H700 minimal LK link regression #38）。仍缺硅片侧 BL33 slot ownership 资格化与可观测输出通道；执行授权仍独立关闭 |
| 最大风险 | 文档/审计产出远超固件代码（11-29 单日 620 提交里约 96% 是 docs/scripts/tools），"看起来在推进"但可上机的东西没增加 |
| 能不能上机 | **不能。** 四道安全门全关，任何实机写入/执行都需要用户逐次单独授权 |

---

## 1. 任务目标

### 1.1 产品目标（不变）

在 RG34XX 上做一个**不依赖 Linux 的低功耗裸机前端**：上电 → 直接进 Linkslot 游戏库 → 首期玩 GB/GBC/GBA → 关机只保存即时恢复状态（不待机、不重启 Linux）。完整边界见 [README.md](../README.md) 与 [architecture.md](architecture.md)。

### 1.2 里程碑与验收标准（唯一有效编号）

| 里程碑 | 内容 | 验收标准（必须可观测、可复现） | 状态 |
|---|---|---|---|
| **A** | 最小可诊断 LK 启动候选（专用 TF1 卡，非产品） | 真机上 LK 启动并**通过外部通道输出可读字符**；重复启动 ≥3 次行为一致；不破坏原厂启动链 | **进行中** |
| **B** | 平台运行时（GIC+10 ms tick、存储/VFS、heap、console、input、display、audio、RTC、Rust/newlib） | A 的重复启动证据成立后才开始 | 未开始 |
| **C** | Linkslot 产品（UI、三核心、存档/云同步、MOD、LAN、CPU 策略、LED） | B 完成后 | 未开始 |

> **编号纪律：** 只使用 A/B/C。`M0/M1/M2/M3`、`M1-T0…T4`、`M1-S0…S4` 全部是**历史编号**，出现在旧文档里，不得用于新任务。`M1` 一词有两种历史含义（"SPL 只读预检"与"最小 LK 启动"），看到 `M1` 先判断语境。

---

## 2. 实施方案

### 2.1 主线

```
原厂 Boot0/BL31（不改）
      ↓  AArch32 BL33  ← 本项目产出（GammaOS LK 血统）
   LK + H700 C HAL（platform/h700）
      ↓  窄 C ABI / HAL 服务
   Rust no_std Linkslot 前端（integration/）
      ↓  Core ABI
   C/C++ 静态模拟器核心（mGBA 等）
```

**不改的东西：** 原厂 Boot0、TOC1、BL31、分区表。**改的东西：** 只替换 BL33（p4 分区 32 KiB 槽内的载荷）。

### 2.2 语言分工（硬约束）

| 层 | 语言 | 允许做的事 | 禁止 |
|---|---|---|---|
| 启动链 / LK / HAL | C + ARM 汇编 | 寄存器访问、入口、板级资源所有权 | — |
| 前端业务 | Rust `no_std` | 数据模型、输入状态机、UI、渲染命令 | Linux `std`、线程、动态 `.so` |
| 模拟器核心 | C/C++ 静态链接 | 通过 Core ABI 暴露 ROM/输入/视频/音频/存档 | 依赖某个前端或 HAL 内部实现 |
| 工具/审计/CI | Python/Shell | 只在开发机上运行 | **不得进入设备启动链或运行路径** |

### 2.3 硬性禁止（违反即回滚）

1. 不推测物理内存地址；不写 Boot/SD 启动区；不执行未经验证的 payload。
2. 任何硬件寄存器写入必须有精确板级证据 + 独立测试 + 用户授权。
3. 不得用"CI 绿了"代替"硬件已通过"。CI 只证明它实际执行的那几条检查。
4. 不得把 Linux Linkslot 的 ELF/线程/EGL/ALSA/evdev 直接搬进 LK。

---

## 3. 当前进度

### 3.1 已闭合（host/静态级，可复用，不要重复审计）

| 项 | 结论 |
|---|---|
| 极简 `kmain` 链接（`H700_MINIMAL_BOOT`） | 与 pinned LK CRT0/异常向量同一链接，无未解析符号 |
| 32 KiB 槽内布局 | raw 6,252 B；`_end=0x4a003894`；8 KiB 栈 `[0x4a001870,0x4a003870)`；至槽末余量 18,284 B |
| VBAR 前一指令 | 改 PC 相对 `adr`，链接后反汇编确认 MCR→ISB |
| BL31→BL33 EL1 交接（模拟） | `SCR_EL3=0x31`、`SPSR_EL3=0x1d3`、`ELR_EL3=0x4a000000`、`SCTLR_EL1=0x30c00820`、`VBAR_EL1=0` |
| UART0 寄存器契约（源码级） | `USR=0x7c`/`TFNF=bit1`；**DLAB=1 时 `+0x04` 是 DLH 不是 IER**；DLL=13、FCR=7、LCR=3、MCR=3 |
| BL33 minimal raw 与 native/SPL/capsule 配对 | 当前 6,252 B raw SHA `40c6ad62...` 已通过 Unicorn reset-to-halt/AAPCS 检查及 pinned native/SPL/capsule 同代配对；59-byte / 9-range capsule delta 全部映射到派生校验/代际字段，stock payload byte-exact；默认镜像未链接 UART0 writer，`_dputs()` backend 静默，故当前候选即使进入 LK 也不会输出串口启动日志；该镜像仍是 minimal/stub-linked host artifact，NON-INSTALLABLE；另有 `H700_UART0_DEBUG_ENABLE=1` 的独立 link-only 变体通过最小链接回归 #43 / run [#46371354858](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46371354858)，`_end=0x4a00393c`，未执行/未打包；不改变默认 raw |
| Milestone A 最小候选 ELF/raw/map provenance | run #46354681574 @ `0a269d1873dc754add2425a5165f2f48116781c4`：ELF32/ARM、entry `0x4a000000`、必需符号、map/linker script 与 package manifest 已检查；ELF→raw byte-exact；artifact #15348180371 含逐文件 SHA-256 清单。该产物是 Milestone A minimal-kmain 候选，不是完整 LK 产品镜像 |
| H700 Linkslot 1.0.49 + mGBA 静态集成（host） | no_std Frontend/business crates、slot-retro VFS v3、真实 mGBA 静态库经 Rust API 表链接；H700 CMD17→GPT→FAT32/exFAT 与 VFS host regressions 通过。Linkslot LK Rust feasibility #1231 / run [#46359082887](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46359082887) @ `68d04b0cee9ebba7904ada34d04e97ce8fc7d8c3`，105/105 steps。仅 host/cross-compile 证据，不代表 Milestone B 已开始或设备运行已验证 |
| 原厂 native/SPL/capsule 同代基线 | BaseOS run #45301188593 @ `448d7f4f` 用 pinned source `cbe253a43f46cf551cc9a6c79a84015bde3686cf` 重建；capsule SHA `bf886995...` 与当前 Boot0 primary capture 完全相同，firmware SHA/size/FNV 与 reports manifest 一致；36 个 Unicorn host cases 和 byte-exact reference comparison 通过；hardware/durable-install 均 false | BaseOS artifact #14877904442 |

### 3.1.1 真机级已闭合（不是 host 模拟，不要与前表混读）

| 项 | 结论 |
|---|---|
| RG34XX 非 SP 主板 PH0/TX 焊盘映射 | 2026-11-30 实机：**P3 = PH0/TX**。CH340 receive-only、115200 8N1、TX 悬空、不接 VCC，解出 879 B 完整 BaseOS 启动文本：`U-Boot SPL 2026.10` → `DRAM: 1024 MiB` → `BL3-1 f30a720` → `Next image address = 0x4a000000` / `spsr = 0x1d3` → `Linux 4.9.170 #19` → `rg34xx login:`（+5.922 s）。P2 同条件 60 s 仅 36 B 零值/噪声。第二次冷启动（同日 20:51）复现同样 17 行文本、逐行零差异，**重复性已闭合**。**只证明板级 net 与适配器链路**；不证明 BL33 入口 UART0 时钟/SPC/fuse，不证明候选可启动 |

### 3.2 未闭合（阻塞 A 或构成 A-risk）

| 项 | 分类 | 具体缺口 |
|---|---|---|
| BL33 slot 硅片侧 ownership / handoff 资格化 | **A-risk** | 当前最小候选 raw、ELF/map provenance、vendor header 与 native/SPL/capsule host pairing 已闭合；匹配 BL31 Unicorn first-ERET 前 47,799 次 DRAM data accesses 对 `[0x4a000000,0x4a008000)` 为 0 read/0 write（fixture #46348323115）。matched BL31 primary-entry path 另有一条 `0x48002cc0 → 0x03002020=0x00000fff` DMA security-attribution 写入；它不是 DMA transfer 证据，DMA channel-register window 未发现 decoded access candidates。仍不能排除间接 DMA、其他 bus master、cache alias、secure-world 异步活动或真实硅片差异；不得将 host trace 当作物理 ownership 授权。详见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md) 与 run [#46356379045](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46356379045)。`H700_MEMORY_LAYOUT_APPROVED=false`，`bootable=false/installable=false/hardware_qualified=false` |
| 外部可观测通道（板级 net 已映射） | **A-risk（已收窄）** | UART0 的 SPL→BL31 静态链已闭合：匹配 SPL source/link map 支持 UART0 early setup，精确 BL31 binary 有 enabled-gate reuse 分支并尝试 SPC non-secure setup；但 fuse effectiveness、BL33-entry live access state 与 PH0/PH1 实际板级 net 未证明。FCC RG34XX/SP commonality letter 和 SP-side参考仅支持型号/SoC映射；FCC internal photos 没有 PH0/PH1 pad/net 标注，未找到非SP具体 PCB revision 的可追溯 PH0/PH1→test-pad 资料。PI12 虽由精确目标 DTB 标为 work_led，但 pinned native SPL panel sequence 实际设置的是 PI14/PI15，matched BL31 PIO scan 只发现 PH 寄存器访问；没有证据证明 PI12 在 BL33 handoff 时已配置/翻转，原厂 kernel consumer 与电气极性未知。PI11 是 low-power LED，不得复用。marker 仍只在 BSS 内；停止重复寄存器逆向，等待新的物理板级证据或另行批准的只读观测。**2026-11-30 实机更新（部分闭合）**：P3 已确认为 PH0/TX 板级 net（115200 8N1 解出 879 B stock 文本，P2 未观测到 TX）。缺口收窄为两项：BL33 入口 UART0 的 live 访问状态（时钟/SPC/fuse）、PH1/RX 的 net 归属。实测显示 BL33 阶段零输出、内核阶段近乎静默，故 marker 若要外部可见，必须由候选 LK 自己初始化并打印，不能指望继承内核已配好的 console。证据见 [journal/2026-11-30.md](journal/2026-11-30.md) |
| 完整 LK 正常运行时对象编译/符号审计 | B-deferred | 默认与 `H700_MINIMAL_BOOT=yes` 两份图已捕获；最小宏只切换 `kmain` 编译路径，不裁剪 86 个对象。A 的独立最小链接已无未解析符号；全对象 compile-only / `nm -u` 属于 B，不阻塞 A |
| DRAM 所有权完整映射 | B-deferred | BL31 Unicorn trace 对当前 32 KiB BL33 slot 观察到 0 CPU data read/write，但 DMA/secure-world/cache alias/secondary-core 与全 DRAM PFN owner 未闭合；`0x4a0e0000`、32 KiB 都是**策略上限，不是分配授权** |
| GIC/tick/heap/newlib/RTC/SDC0 与完整运行时 | B-deferred | Linkslot 1.0.49 no_std Frontend + 真实 mGBA 静态 API/VFS v3 cross-link、H700 CMD17→GPT→FAT32/exFAT host regressions 在 Linkslot LK Rust feasibility #1231 / run [#46359082887](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46359082887) @ `68d04b0cee9ebba7904ada34d04e97ce8fc7d8c3` 105/105 通过；未执行 ROM 生命周期或设备运行。LK scheduler 是单核全局状态，其他 A53 核 BL33 handoff 状态 UNKNOWN，必须在 B 运行时前资格化；不阻塞 CPU0-only Milestone A minimal `kmain` |

### 3.3 并行线（存在，但不计入 A 进度）

**M1 自建 SPL 路线未终止**，2026-11-29 起在 `main` 上以 **geometry-only 契约**推进：链接一个 entry 为"非返回空循环、零可达 store、零可达设备路径"的 SPL，仅用于证明 SRAM/heap/GPT 表地址几何关系。审计**强制** `execution_authorized=false`，CI 产出 `M1-GEOMETRY-CONTRACT.json`。

- 它**不是** A 的 blocker，**不能**算作 A 的进展。
- 风险：该线持续吸收工时（11-29 原则文档 13:32 发布后仍有 71 个提交涉及 Boot0/SPL2/RVBAR）。
- 已知差异：`main` 的审计脚本（121 行）比工作分支（60 行）**更严格**（额外校验 5 个 manifest 标志与 `board_init_f_behavior` 前缀），尚未合并回工作分支。

### 3.4 安全门（全关，任何文档不得声称已开启）

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
hardware_applied            = 0
H700_RG34XX_PI12_EARLY_ACCESS_ENABLE = 0
H700_UART0_DEBUG_ENABLE             = 未编译
```

首次上机必须另过四道门（artifact / memory / observation / execution），见 [m1-observation-channel-decision-20261129.md](m1-observation-channel-decision-20261129.md)。

### 3.4.1 已决策事项（**不是待办，不要重复询问**）

| 决策 | 已选 | 边界 |
|---|---|---|
| M1 SPL profile | **Profile A**（复用现网 board-init，仅保留有 provenance 证明为必需的 PMIC/TWI 操作） | 不是 B（严格 no-PMIC）；禁止猜寄存器/投机改压/总线扫描 |
| stock 原生 RTC/WDT 协议 | **接受**，但仅在受审计的专用 test-TF 工作流内 | attempt-pair 非原子，需独占固件所有权 + 串行化监督者；不是通用 RTC scratch |

完整约束与已定位地址（RTC GP14 `0x07000138` / GP15 `0x0700013c` / retention `0x070001f8`、WDT `0x030090b0/b4/b8`）见 [m1-owner-policy-audit-20261128.md](m1-owner-policy-audit-20261128.md)。

> **决策 ≠ 授权。** 上述两项不授权执行、不授权物理施加、不授权固件写入、不授权 payload 启动，安全门仍全关。


### 3.5 上游基线

| 分支 | 版本 | 文件数 | 用途 |
|---|---:|---:|---|
| `upstream/linkslot/`（main） | 1.0.49 | 851 | **首期移植基线** |
| `upstream/linkslot/DEV/` | 1.1.0 | 875 | 下一代参考（Arcade/NeoGeo/FBNeo），首期不引入 |
| `upstream/linkslot/test/` | 1.0.60 | 854 | 差异审查；**已不等同于 main** |

归档 HEAD `6122c8f`，来源 GitCode `luguiyi691/linkslot`，2026-11-27 20:47 同步。权威记录：[upstream-baselines.md](upstream-baselines.md)。

---

## 4. 仓库地图

| 目录 | 文件数 | 职责 | 能不能改 |
|---|---:|---|---|
| `docs/` | 94 | 目标、方案、审计报告、按日日志 | 可改（遵守第 5 节规则） |
| `platform/h700/` | 131 | **真正的固件代码**：HAL、display、power、storage、runtime、UART | 改了必须过 `h700-arch-check` |
| `scripts/` | 128 | 只读采集、审计、打包、构建编排 | 可加；**采集脚本改动必须逐行复审确保只读** |
| `tools/` | 36 | host 侧解析器（FDT/GPT/TOC1/PFN）与单测 | 可改 |
| `integration/` | 45 | Linkslot 前端与 mGBA 的 host/CI 集成 | 可改 |
| `ci/` | 1 | Boot0 反汇编流水 | 慎改（证据链） |
| `tests/` | 11 | host-only 测试：镜像预检、candidate/control 组装、各类 CI 断言 | 可加；不得接触块设备 |
| `.github/workflows/` | 14 | CI 定义 | 加检查必须同时加 `paths:`，否则不会触发 |
| `build/` | — | 采集输出、临时产物 | **不入库** |

**14 个 CI workflow：** `h700-arch-check`、`h700-bl31-memory-audit`、`h700-boot-audit-tools`、`h700-linkslot-runtime`、`h700-minimal-link-regression`、`h700-monitor-entry-state`、`h700-newlib-adapter`、`h700-software-renderer`、`h700-uart0-source-audit`、`h700-uart-native-reproduction`（UART raw → native loader/firmware/image → matched SPL → 128 KiB capsule + verifier，全流程 host-only）、`linkslot-lk-rust-feasibility`、`rg34xx-target-dtb-led-audit`、`capsule-delta-audit`、`h700-test-tf-image-preflight`。

---

## 5. 工作流规则（2026-11-29 起生效）

### 5.1 日志按日拆分（重要变更）

**强制规则全文见 [DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md)。** 要点：

```
docs/INDEX.md            ← 本文件，唯一入口
docs/DOCUMENTATION-RULES.md ← 文档编写与更新规则（强制）
docs/CURRENT-STATE.md    ← 单一事实源：阶段/安全门/阻断项/下一步
docs/journal/YYYY-MM-DD.md  ← 每天的流水与证据（旧的在下面，新的追加到当天文件）
docs/PROJECT-STATUS.md   ← 只剩 项目目标/基线/续接规则 + 索引
docs/roadmap.md          ← 只剩 阶段路线 + 索引
```

**规则：**

1. **新进展写到当天日期文件**，不要往 `PROJECT-STATUS.md` 尾部追加。跨天就新建文件。
2. 一天内一个主题一节，节标题以日期开头：`## 2026-11-30 SPL2 ...`。
3. 结论变了**不要只追加新段落**——在旧段落里就地标注 `> 已被 <新文件> 更正：<新值>`。这是本仓库历史上最大的问题来源。
4. `CURRENT-STATE.md` 只在**阶段/安全门/阻断项/下一步**变化时改。

### 5.2 只读审计纪律

- 采集与审计默认**只读**：不写 `mmcblk0`、不读 `/dev/mem`、不做 MMIO/SMC、不挂载 debugfs、不打开 I2C、不读 PMIC 寄存器。
- 采集脚本任何改动，提交前必须 `git diff` 逐行复审"是否只读"。
- 报告中出现设备序列号/MAC/本机绝对路径必须脱敏，**连自己写的 README 也要扫**。规范与可复用脚本见 `reports` 分支各采集目录下的 `REDACTION.md`，以及本仓库 `build/redact-inventory-20261127.py`。

### 5.3 停止规则

- 一个审计必须**先写下它要回答的那一个问题**，答完即停。
- 已闭合项（第 3.1 节）不得重复审计。
- 不把 A-risk 当 A-blocker 做；SMP/CPU2/CPU3/RVBAR 别名对 CPU0-only 最小启动**不是前置条件**。

---

## 6. 接手步骤（按序执行）

```bash
# 0. 确认分支与状态（不要在其他分支上动手）
git fetch --all --prune
git checkout porting/linkslot-1.0.45-feasibility
git pull --ff-only

# 1. 读三份文件：INDEX.md（本文件）→ CURRENT-STATE.md → DEVELOPMENT-EXECUTION-PRINCIPLES.md

# 2. 看最近一天发生了什么
ls docs/journal/

# 3. 看 CI 是否真的绿（不要凭记忆）
gh run list --branch porting/linkslot-1.0.45-feasibility --limit 10

# 4. 只读采集（确认设备在线，脚本只读，26 s 完成）
powershell -ExecutionPolicy Bypass -File .\scripts\run-rg34xx-inventory.ps1
#    输出在 build/rg34xx-inventory-<时间戳>/，上传前必须按 REDACTION.md 脱敏

# 5. 只从第 3.2 节里挑一项做，产出必须带 pass/fail
```

**本机注意：** 没有真 Python，用 `.workbuddy/binaries/python/versions/3.13.12/python.exe`；推送需要代理（Clash `127.0.0.1:7897`）或 `env -u *_proxy` 直连。

---

## 7. 术语与常见误读

| 说法 | 正确理解 |
|---|---|
| "CI 全绿" | 只代表本次 workflow **实际执行的那几步**通过；Boot0 反汇编等步骤可能被 skip |
| "1 MiB 槽" | `1 MiB 槽` / `0x4a0e0000`（896 KiB 链接上界）/ `32 KiB`（文件上限）/ `0xe0000`（探针界）是**四个不同约束** |
| "`_end` 是 0x4a003890" | `_end` 有 5 个历史值，各自对应不同链接配置，不是同一产物的多次记录 |
| "Boot0 entry 0x20400" | `0x20400`（外层 selector）、`0x21300`（inner/standalone）、`0x20060`（SPL2）、`0x20188`（SPL2 AArch64 区起点）是**四个不同对象** |
| "UART +0x04 = IER = 0" | DLAB=1 时该地址是 **DLH**；该 trace 里没有 IER 写 |
| "PMIC 是 AXP2101" | 运行时绑定的是 **`x-powers,axp2202`**（TWI5 / `5-0034`）；AXP2101 只是内核驱动/配置命名 |
| "`test` 分支和 main 一样" | **不一样**：test 1.0.60 / 854 文件，main 1.0.49 / 851 |
| "文档说已完成" | 先看日期，再看是否被 `CURRENT-STATE.md` 或更新的专题审计取代 |

---

### 2026-11-30 配对构建状态更新

Linkslot 主仓拥有 LK overlay、native override patcher、集成验收和项目决策。BaseOS 仅作为 pinned 外部构建器/输入来源；最新 6,252 B raw 已完成 Unicorn 控制流/AAPCS stack、native/SPL/capsule 配对和 59-byte/9-range semantic audit。匹配 BL31 到 first ERET 的 47,799 次 DRAM data accesses 中，候选 32 KiB BL33 slot 为 0 read/0 write（#46348323115）。仍非 bootable/installable，debug backend 静默；Data Abort host gate 已闭合，硅片侧物理观测与 DMA/secure-world/cache ownership 风险仍未闭合。公开 RG34XX boot/pinctrl capture 佐证 Linux 后 PH0/PH1 复用 UART0，但不证明 PCB 测试点或 BL33-entry 状态。详见 [CURRENT-STATE.md](CURRENT-STATE.md) 与 [h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)。这不是 BaseOS 产品开发，也不授权任何硬件操作。

## 8. 下一步（有界任务，按优先级）

1. **UART0 + Boot-ROM lookup**：UART0 可读字符仍是首测验收口径。PH0/TX 到 RG34XX 非 SP 主板焊盘的映射已于 2026-11-30 实机闭合（**P3**）。剩余两项：确认 128 KiB capsule 的 ROM 查找/加载路径；确认 BL33 入口 UART0 的 live 访问条件（APB2 时钟/SPC/fuse）。实测已证明 BL33 阶段不继承可用 console，候选 LK 必须自行初始化 UART0 才可能产生首测可见字符。2026-11-30 起**启动组件已构建**：matched SPL 49,152 B SHA-256 `52c0b9399b58ac8f7a2c7c9efd1a87d092471d261bcbf8cfb277eed1df33fc9d`、outer capsule 128 KiB SHA-256 `a7ede232742e76ee754a863d34f66d58c593523b985b612c402fe3f8bb9ff4dc`，capsule verifier 通过，run [#46447020942](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46447020942)。剩余：整卡 TF 镜像组装（缺匹配 pinned profile 的 rootfs 源）、memory gate、单次 execution 授权。
2. **BL33 硅片侧 memory ownership**：仅在出现新的具体 runtime consumer、DMA descriptor/start、secure-world 或其他 bus-master 证据时做针对性审查；不重复已完成的宽范围 DRAM/DMA 扫描。
3. **对照组镜像（2026-12-01）**：control 与 candidate 只在 32 KiB BL33 loader extent 不同，其余字节一致。profile 由 `scripts/make-h700-image-profile.py` 从三份 manifest 派生（不再硬编码 hash），组装器两种模式都写 LBA16 capsule + p4+40 MiB firmware（更正：control 不再要求 firmware 与源镜像相同——BaseOS 镜像写的是 stock native release，与重建代际的 capsule FNV 不匹配）。CI 在打 LK 补丁之前先构建 control generation，输出 `control-vs-pinned.json`。源镜像路径已定位到 BaseOS-MultiFrontend 的 `RG34XX-MultiFrontend-Test-<sha>` artifact（native release / prepared bundle / 偏移与 pin 逐项一致）。源镜像已落地并通过六项 pin 校验（`6edf7e98…`），candidate 镜像已组装（`88d6ec75…`）。详见 [control image plan](h700-control-image-plan.md)。**写卡对象已冻结（2026-12-01）**：基线已实机观测（2026-11-30 两次冷启动到 `rg34xx login:`，身份对照见 [control image plan](h700-control-image-plan.md) §3.2），因此可直接写候选；两份镜像 hash、写卡、整盘读回与失败归因见 [test-tf-card-preflight.md](test-tf-card-preflight.md) §3.5–§4.6。
4. **测试介质候选（2026-12-01 重新生成）**：源镜像 BaseOS artifact `#14609459432`（`6edf7e98…`，1,498,415,104 B）经 `verify-h700-source-image.py` 六项 pin 校验通过；用 run `#46447020942` 的三份 manifest 派生 profile 组装出 `rg34xx-h700-test-candidate.img`（`88d6ec75…`），只改 LBA16 capsule 与 p4+40 MiB firmware，readback 五项全 true。旧的 `9f8d6078…` 候选基于已被 pin gate 拒绝的同一 artifact 作为 **boot 组件来源**，其 boot 组件结论无效；作为**组装源**该 artifact 本身没有问题。仍 `bootable=false`/`installable=false`。
5. ~~**测试介质候选已生成（旧）**~~：上述候选镜像基于 artifact #14609459432，该 artifact 的 Boot0/TOC1/boot 三项已被 boot-component pin gate 拒绝（2026-11-30），且 6,252 B 静默 raw 已被 6,420 B UART opt-in raw 取代；旧候选 SHA `9f8d6078…` 及其 hash 清单**不再有效**，不得用于首测。BaseOS-MultiFrontend test image run [#44694656416](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/44694656416) / artifact #14609459432 与 LK pairing artifact #15344845895 已配对；候选镜像 SHA-256 `9f8d607878d6488e6b44e80fae93f94d83950f863890b7bfba23cfa33c30b18b`，全量变更范围比较和 readback 通过；7/7 host tests run [#46368256947](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46368256947)。镜像保持 non-bootable/non-installable，不等于已获写卡或执行授权。
6. **执行门**：artifact、memory、observation、execution 四道门分别闭合，并由用户对该次实机启动单独授权后，才写专用测试卡并执行；原卡、Boot0/TOC1 备份保持不动。
7. **B-deferred**：scheduler/GIC/timer、heap/newlib、完整存储/VFS 与 Linkslot runtime 不得阻塞最小 A。
---

## 9. 文档导航

**必读（5 份）：** 本文件 · [DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md) · [CURRENT-STATE.md](CURRENT-STATE.md) · [DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md) · [h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)

**启动链与测试介质：** [h700-bl33-memory-ownership.md](h700-bl33-memory-ownership.md) · [h700-bl33-image-format.md](h700-bl33-image-format.md) · [rg34xx-boot-handoff-audit.md](rg34xx-boot-handoff-audit.md) · [h700-boot-image-packaging.md](h700-boot-image-packaging.md) · [test-tf-card-preflight.md](test-tf-card-preflight.md)

**按日日志：** [journal/2026-11-25](journal/2026-11-25.md) · [11-26](journal/2026-11-26.md) · [11-27](journal/2026-11-27.md) · [11-28](journal/2026-11-28.md) · [11-29](journal/2026-11-29.md)（共 297 节）

**专题审计（追溯结论来源用，不要当现状读）：** `*-20261128.md`、`*-20261129.md`、`rg34xx-*-audit.md`、`h700-*-audit.md`

**历史/已作废（不要据此推进）：** 三份 `kernel19-*-task.md`（120 Hz 一次性派发单，已完成）· `m1-oneshot-capsule-audit.md` 等旧 M1 路线文档 · `linkslot-1.0.36/1.0.45-*`（旧版本移植记录）· `linkslot-upstream-sync.md` / `linkslot-1.0.49-1.1.0-refresh.md`（2026-11-25 快照，已被 11-27 取代）
