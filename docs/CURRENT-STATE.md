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

- 它**不是** Milestone A 的 A-blocker，也**不能**算作 A 的进展；A 的 LK stub raw → native firmware → SPL → capsule host-only 配对链现已跑通，但 stub 不可启动且 capsule 59-byte delta 未分类，因此仍不能进入可启动候选验收。A 的其余关键缺口是可用的最小 LK payload 与外部可观测通道资格化，见第 3 节。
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
| Milestone A 最小 BL33 镜像与 native 配对 | **A-blocker（最小 LK host link 与 wrapper 已闭合）** | 原厂 v2 stock 基线已通过 byte-exact 复现。stub-LK raw → native firmware → SPL → capsule 的 host-only 配对链也已执行成功（BaseOS pinned source 仅作外部构建器；Linkslot 负责 payload、patcher、集成策略与验收）。LK raw 6,248 B，SHA-256 `a2d2168842d3c631405ce3501ba60b770b9caef7fb35d5f3cb05d3f816a17515`；native generation `e4f81fcae50e05b9f909249c6ae2a88619d792139da3f4f4d9db519238bdbba5`；firmware 287,232 B / SHA `42e265d99f7178eda2f0b06ab364ebe415b8804536430964356be0aecb6120cb` / FNV `0x93b888df`；loader extent 32,768 B；SPL 49,152 B；36/36 capsule proofs 与 2/2 entry checks 通过。raw SHA 已绑定 generation/source manifest。**配对构建已闭合（host 级），但配对验收未闭合**：capsule SHA `ec12fd2d759f5e14a0ec17f8a933b331ced2c9d8e289e76d67761757d86e8502` 与 stock reference SHA `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f` 不同，比较器报告 59 bytes 不同。下载并检查了 paired artifact #15338324190 与 stock baseline artifact #14877904442，两者都未包含 capsule 二进制，因此具体偏移无法从现有证据恢复；不得猜测。Linkslot delta reporter 与 CLI JSON 输出回归已在 Capsule delta audit #4 / run `46336079614` @ `4a601851` 通过；此前发现并修复了 JSON 末尾换行转义及测试断言转义问题。等待两份原始 capsule 输入后分类。当前 raw 仍为 stub-linked、`bootable=false`，产物仅 NON-INSTALLABLE。**完整 LK 正常运行时对象图/ELF 不属于 Milestone A**。WDT 跨 RMR3 与外层早期拒绝恢复仍未证明。 |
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

1. **纠正 59-byte capsule mismatch**：现有端到端 run #46333086185 已经完成 raw → native → SPL → capsule 配对，Linkslot patcher 本身正常，generation/source hash 绑定正确，32 KiB extent 保持，36/36 + 2/2 host proofs 通过。失败/未通过项是与 stock capture 的 capsule byte-exact 比较：59 bytes 不同；同时 firmware/generation/loader hash 按预期因 LK substitution 而改变。下一步从 artifact #15338324190 取回完整原始/生成 capsule，定位 59 个 offset，区分 header/derived checksum/generation cookie/SPL 内容；修正比较基准或真实构建问题，不能简单豁免差异。
2. **可观测通道资格化**（择一，静态优先）：UART0 先核对 Boot0→native SPL→BL31 的输入时钟与 PH0/PH1 pad/mux 继承证据；PI12 只有在 APB1/PIO handoff 值 + SPC decode-port/fuse 结论有来源时才继续。禁止猜焊盘、猜 APB1/SPC 写入或进行硬件探测。
3. **B-deferred：**完整 LK 正常运行时 86-object compile-only、逐对象 `arm-none-eabi-nm -u`、scheduler/GIC/timer provider 审计，等 Milestone B 开始后再做；不阻塞最小 A。
4. 上述任一完成后再评估：是否需要用户批准一次独立的、可观测的实机测试。

**停止规则**：不再扩大审计范围到与 Milestone A 无关的子系统；已闭合项（极简 kmain 链接、BL31 入口寄存器、UART0 寄存器契约）不得重复审计。



### 2026-11-30 workflow availability correction

The historical BaseOS native-generation reproduction result remains valid, but its workflow is not present on current BaseOS `main`: it was removed by commit `30bcc4d83a8d2b77ec0ca580ea330be72b2ee42c`. The current BaseOS tree also does not contain the previously referenced `patch-baseos-native-lk-override.py`. Treat both as historical references, not executable current infrastructure. The immediate engineering task is to restore a pinned, host-only reproduction path on a dedicated BaseOS audit branch, add a reviewed LK-raw substitution interface, and first reproduce the stock capsule byte-for-byte before attempting the non-installable LK-paired build. This correction changes workflow availability, not the validity of historical #45301188593 evidence or any hardware safety gate.



### BaseOS stock-only reproduction workflow restored (2026-11-30)

- Restored the historical stock-only workflow on BaseOS branch `audit/rg34xx-native-reproduction-restore-20261130`, commit `aad2d090ce8140179c399d4ac1cae0267a4cff6e`.
- Run `46331498020` is executing the pinned host-only reproduction. The workflow is deliberately stock-only: no LK raw override, no device access, no firmware application and no payload execution.
- Architecture correction: BaseOS `native/build.py` builds its own AArch32 Linux handoff loader. Linkslot's current 6,252-byte minimal LK output is explicitly marked non-bootable/non-installable. Do not pass it to the BaseOS native builder as if that were an established BL33 substitution path.
- After stock byte-exact regression passes, design a separate LK-as-BL33 host builder with an explicit BL31 entry contract and non-installable output. All hardware safety gates remain false.



### 2026-11-30 restored stock-only pipeline passed

- BaseOS branch: `audit/rg34xx-native-reproduction-restore-20261130`; commit `aad2d090ce8140179c399d4ac1cae0267a4cff6e`.
- Workflow run: [#46331498020](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46331498020), success. Artifact: #15337764650.
- Native generation reproduced exact: generation `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee`; image SHA `d71e5bd87b23fb409d7a837cf90d153ae117af518fe6ee330a96d2c7a5f76fc3`; firmware 287,232 B SHA `dc9dc3ae66b30244911e7054ca66136991626cabb0d59c796c4b253a126f28e9` / FNV `0xaf0018cb`; loader 32,768 B SHA `48b2a837ac5d8daad8f524c976f2b3911d26a838f8b68fa695e3283412dd8590` / FNV `0x36686aad`.
- SPL: 49,152 B SHA `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`; raw capsule 131,072 B SHA `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`; byte-exact match, zero differing bytes.
- Host verification: 36/36 capsule cases passed; 2/2 entry-verification cases passed. The entry report explicitly says physical reset/WDT retention is not proven. `hardware_qualified=false`, `durable_install_eligible=false`.
- Interpretation: this closes the repeatability check for the stock BaseOS native chain only. It does not close the LK BL33 packaging/integration blocker and must not be counted as Linkslot LK boot validation.



### 2026-11-30 LK override patcher re-found and verified

The earlier statement that `scripts/patch-baseos-native-lk-override.py` was absent is corrected: it exists in the current Linkslot branch, together with `scripts/test-baseos-native-lk-override.py`. Linkslot LK Rust feasibility #1211 / run `46328368467` passed the patcher test and pinned BaseOS apply/check/restore steps. The patcher is the intended narrow substitution mechanism; it preserves the vendor header and active 32 KiB loader extent and binds the LK raw into generation/source hashes. The remaining gap is a full actual raw → native → SPL → capsule host pairing run, not implementation of a new override interface. The current 6,252 B raw remains stub-linked and non-bootable.



### 2026-11-30 端到端 stub-LK 配对结果（本项目主线记录）

- 项目主仓仍为 `dengzhan007/Linkslot-Pico-for-H700`。BaseOS 仓库仅作为 pinned native/SPL/capsule 构建器与原厂输入/参考的外部依赖；本轮不是 BaseOS 产品开发，也没有修改 BaseOS main。
- 外部 host-only CI run [#46333086185](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46333086185)，审计分支提交 `59f7b52be30f247dbbc4a53e7718d98de495ad5a`，artifact #15338324190（SHA-256 `20f6366406262e871b12658d8b6c4ef81848243af9878af467c0ffd7647ef0f1`）。
- LK raw: 6,248 B, SHA-256 `a2d2168842d3c631405ce3501ba60b770b9caef7fb35d5f3cb05d3f816a17515`; Linkslot source pin `636099699f56f402ecfa9e7848f5618b431639bc`; GammaOS LK pin `9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`.
- Native: generation `e4f81fcae50e05b9f909249c6ae2a88619d792139da3f4f4d9db519238bdbba5`; firmware 287,232 B SHA `42e265d99f7178eda2f0b06ab364ebe415b8804536430964356be0aecb6120cb`, FNV decimal `2478344415`; final loader 32,768 B SHA `771564f435bc1a2531fc351aad90738222b103299f3e7aa24447fee1f280fb50`. Manifest confirms raw SHA source binding and template ELF/map are not misrepresented as final LK loader metadata.
- SPL 49,152 B. Capsule 131,072 B SHA `ec12fd2d759f5e14a0ec17f8a933b331ced2c9d8e289e76d67761757d86e8502`. 36/36 host/Unicorn cases and 2/2 entry cases passed. However, capsule differs from pinned stock capsule at 59 bytes (expected stock SHA `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f)); therefore byte-exact comparison is false. This is not a regression by itself because LK substitution changes the loader/generation, but the exact differing offsets and expected-field policy must be audited before treating pairing as closed.
- Artifact classification: `bootable=false`, `installable=false`, `hardware_qualified=false`, `device_io_performed=false`. No media write, firmware install, or payload execution.
- **Artifact gap confirmed:** I downloaded and inspected artifact #15338324190. It contains manifests, reports, LK raw, SPL manifest and capsule verification JSON, but **neither the generated 131,072-byte capsule nor the 131,072-byte stock reference capsule**. Therefore the 59 differing offsets cannot be recovered from this artifact; do not invent or infer them from the count/hash. Linkslot now has `scripts/audit-capsule-delta.py` and deterministic tests. The tool emits all contiguous changed ranges with exact old/new hex and SHA-256, rejects length mismatch, and deliberately leaves classification `UNCLASSIFIED` / acceptance `NOT_EVALUATED`. Linkslot CI run #46334901470 passed. Next input requirement is the two exact capsule binaries from the same pinned build/reference; once present, run the tool, classify all ranges, then add explicit expected-change policy and invariant-byte assertions.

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
