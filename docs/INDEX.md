# 仓库索引与 Agent 接手指南

**P1 第 6 部分已完成来源交叉取证（2026-12-08）：** Knulli monitor 与实机采集 monitor 一致，配套 DTS 的 secure 参数 / IOMMU provider 不能证明 stock TOC1 DTB 已生效。实机 secure-status ioctl=0 只表示驱动报告 not Secure Boot，不证明 SPC/DRAM attribution 或其他 master 权限。未找到匹配 H700 revision 的公开 TRM；不从相邻 SoC 推导 MMIO。该来源调查不再是当前主任务。详见 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md)。

**Snapshot-halt 实机结果与 direct-SPL 候选状态关联（2026-12-09）：** v2 独立 test-TF 执行的是基于 `vendor-handoff.c` 的候选 direct-SPL 诊断镜像，实测取得五个 EL1 寄存器，checkpoint31 的 `SCTLR_EL1=0x00c50838`（M/C/I=0）、`TCR_EL1=0`；诊断代码随后在 EL3 park，之后的 stock BOOT0 / Linux kernel boot 输出属于 watchdog 后续恢复链，不是候选镜像继续执行。设备已部署的正常冷启动链是 outer capsule→SPL2/`native-boot.c`→vendor BL31→A32 loader。候选 direct-SPL 生产 ELF #125 未发现 checkpoint31 后至 ERET 的 EL1 translation/cache 控制寄存器写入或 cache/TLB maintenance，因此该值是候选路径的高置信同路径基线，但不是 ERET 边界直接采样，也不能用于推断部署链 `native-boot.c` 状态。P1 仍 blocked；无需为同一问题重复刷卡。详见 [direct-SPL state-transfer timeline](h700-p1-direct-spl-state-transfer-20261209.md) 与 [snapshot journal](journal/2026-12-08-snapshot-halt-v2-first-boot.md)。

**P1 memory-owner 五部分结论（2026-12-08）：** 静态拆解完成，但 P1 blocker 未关闭；22 个 stage 的 cacheability/permissions 全 unknown，无 owner approval。现有 snapshot 只覆盖候选 direct-SPL diagnostic 路径的 CPU0 EL1 translation/cache state，不能代表部署链 `native-boot.c`，也不能证明副核、TrustZone、IOMMU 或其他 bus master。下一步只针对匹配 silicon revision 的可信 TRM/vendor source 做寄存器来源核对，不重复通用扫描、不猜 MMIO 地址。详见 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md)。

**P1 memory-owner 当前进度（2026-12-09）：** 第 1–6 部分静态审计与来源交叉取证已完成；候选 direct-SPL cache/MMU 状态已关联到 checkpoint31 实测基线，但 first UART permission、DRAM owner/cacheability、CPU1–CPU3、secure attribution、IOMMU/DMA 仍未闭合。当前 MMC DMA 未启用，PIO 是唯一允许路径。下一步审计候选 direct-SPL peripheral security 与活动 DRAM actor 生命周期，并独立审计部署链 `native-boot.c` 的状态传递；不重复通用扫描或已完成的 snapshot 测试。详见 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md) 和 [state-transfer timeline](h700-p1-direct-spl-state-transfer-20261209.md)。

**更新：** 2026-12-08 (+08)  
**活动分支：** `porting/linkslot-1.0.45-feasibility`（历史分支名）  
**最新代码基线：** `10ad044eb1d9ddadb357a6dec63f756946044e21`（快照 logger CR-only，审计确认 LF 才触发 schedule，避免 SPL MMC cyclic callback）  
**最近定向 CI：** H700 P3 boot contract #48 / run `48012125432` @ `e869c4981b0d91c76e165aced721a86c24018bfc` success（stage-map conditional reader schema + mutation tests）；H700 payload binding #39 / run `48011787879` @ `06dc6406d2327007e809c7a86dba7903cc68ed36` success；H700 direct SPL build audit #148 / run `48011787886` @ `06dc6406d2327007e809c7a86dba7903cc68ed36` success。前序 P3 #47 / run `48011787627` 的唯一失败是 mutation test 没有清除继承的 condition 字段；修复后 #48 全绿。 H700 P3 boot contract #44 / run `47989330254`、direct SPL build audit #122 / run `47989330259`、payload binding #33 / run `47989330272` 均在 `68fa64b0` success；stage-map v7 runtime allocation ranges + overlap/phase-reuse mutations 通过。 Direct SPL build audit #125 / run `47990149265` @ `65252e93` success（CPU startup ELF audit `checked`，artifact `16136422188`）；boot audit tools #2721 / run `47989956368` @ `f8002bae` success（RVBAR 低 8 位全量分类测试，Linux/Windows）。 由 P4 startup 注释提交 `c6c4e8fe` 触发的 H700 AArch32/AArch64 compile check #1049 / run `47991602743`、minimal LK link regression #224 / run `47991602737`、payload binding #34 / run `47991602685`、second-stage build split #22 / run `47991602815` 均 success；P0 watchdog #226 / run `47991602575` 后续 success；Linkslot Rust feasibility #1534 / run `47991602616` 的 `cross-compile` job 后续 success。 H700 pre-BL33 entry snapshot ABI [#1 / run `47993544725`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47993544725) @ `de7b63ce` success，artifact `16137779453`。 H700 pre-BL33 entry snapshot ABI [#4 / run `47994511431`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994511431) @ `3ad36973` success，`%016lx` logger object 32 B text / 73 B rodata / 0 B own stack。Direct SPL build audit [#127 / run `47994893298`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994893298) @ `c06614b3` success，artifact `16138389234` 的 console path audit `checked`，current 48 KiB raw tail capacity `3,360 B`。 Direct SPL build audit [#141 / run `47997933090`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47997933090) @ `54e6a154` success，artifact `16140186366` 的 diagnostic logger/ELF/raw/map/stack audit `checked`；默认生产 raw SHA 不变，诊断 raw tail `3,248 B`，已知 nested frames `608 B`，global early-stack maximum / silicon high-water 仍 unknown。 H700 direct SPL build audit [#145 / run `48002486863`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48002486863) 与 [#146 / run `48002576832`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48002576832) 均 success；诊断 raw SHA `6777146e...44e2ec3`，日志改为 CR-only，SPL cyclic 已注册但 logger 无 LF，因此不会触发 `schedule()` / MMC cyclic callback；`snapshot_logger_console_path_fully_accounted=true`。H700 direct SPL build audit [#147 / run `48002595162`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48002595162) success，artifact `16141612370` 再次复现 no-LF/cyclic exclusion 审计。global early-stack maximum / silicon high-water 仍 unknown。 去重后的 direct SPL build audit [#142 / run `47998522012`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47998522012) @ `69156ad` 再次 success，diagnostic artifact `16139693547` 复现同一 SHA/layout/stack 结果。P4 stack analyzer #120 / run `47986510065` success：production-LTO 最大已枚举路径 3,140 B，stack reserve 8,960 B，剩余 5,820 B；no-LTO `.su` 119 项。全局最大调用链与硅片 high-water 仍未证明。前序 #118/#119 因把 LTO 内联的 FAT mount helper 当独立符号而 fail，#120 修正路径模型并覆盖 PIO recovery 后通过。T9 已闭合：`0x6cc4b53f` 是 `0x78a9522d` 经 FNV prime `16777619` 的模 `2^32` 逆元变换，object 与最终 SPL ELF 均验证该比较，manifest recompute 与 artifact hash 步骤通过。

> **接手先读：[CURRENT-STATE.md](CURRENT-STATE.md)**（当前状态、安全门与阻断项的唯一事实源），再按需读 [DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md)、[DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md) 和 [roadmap.md](roadmap.md)。[handoff-2026-12-01-diag-lk.md](handoff-2026-12-01-diag-lk.md) 是 2026-12-01 夜间的历史诊断快照，已由 2026-12-02 的 CURRENT-STATE 取代，只保留证据与操作背景；若冲突，以 CURRENT-STATE 为准。

## 30 秒项目概览

- **目标设备：** Anbernic RG34XX 非 SP，Allwinner H700，1 GiB DRAM。
- **产品目标：** 裸机启动后进入 Linkslot；仅显示和运行 GB / GBC / GBA，其他平台不进入 UI。
- **架构：** C/ARM 汇编平台层 + Rust `no_std` 前端 + C/C++ 静态模拟器核心。
- **当前里程碑：** Milestone A 进行中；B/C 未开始。4 MiB FAT32 loader 集成目前有 host fixture 证据，不代表当前 direct-BL31-bypass 候选已通过实机验证。
- **首要硬阻断：** T8 已纠正 Boot0/SPL2 的 file offset 与 runtime VMA；hash-pinned active P4 shim ELF/map 证明 `_end=0x4a007f88` 在 32 KiB slot 内、仅余 120 B；minimal-LK `_end=0x4a003efc` 是 reference-only；checksum-valid TOC1 + binder 已确认 monitor/DTBO/DTB 的 offset/size/destination。direct-SPL 活动路径中的 BL33 slot 与 2 MiB second-stage window 物理排他 owner/lifetime 仍未证明；第 3 部分静态属性审计确认 EL3→A32 未建立 EL1 translation/cache contract，首笔 UART MMIO 早于 M/C 清除，loader→payload 无可见 cache maintenance；checkpoint31 的 SCTLR_EL1/TCR_EL1 已实测（M/C/I=0、TCR=0），但 ERET 边界状态仍是同路径静态关联而非直接采样；TTBR/MAIR 不证明活动映射，Device/Normal memory 属性与权限仍 unknown；第 2 部分 source audit 确认 UART `H700_CMD_MEM_READ` 只在 second-stage `--payload` diagnostic/demo variant 中；当前 32 KiB P4 `--bl33` shim 不链接该 service。若选用该 demo payload，它可条件式读取 `[0x03000000,0x50200000)`，覆盖 TOC package、BL33 slot、second-stage 与 SPL relocated GD/malloc；不是 DRAM writer 或后台扫描，但 aperture 包含 MMIO，部分读取可能有硬件副作用。TOC package 的 SPL-side 最后软件读取已在 #125 final ELF 中定位于 direct ERET 前，但 buffer 未清零/释放，物理 owner 与可复用性仍 unknown，A 未闭合；direct-SPL CPU startup ELF audit 未发现 SPL 主动拉起副核的配置或弱启动钩子，但 CPU1–CPU3 在 BL33 入口的实时 reset/power/parking 状态仍 unknown，详见 [CPU startup audit](h700-direct-spl-cpu-startup-audit-20261208.md)；second-stage 已按源码拆为 loader-write / payload-execution 两个顺序阶段。memory-contract 的 staging/descriptor 是 fixture/未来 4 MiB 目标，不是当前活动范围；monitor/DTBO/DTB 是 vendor-handoff-only，direct-SPL 会跳过。
- **当前工程状态：** T1–T7 保持各自范围结论；T8 stage map v7 已确定 outer Boot0、inner Boot0、SPL2、trampoline 与 helper 的地址/阶段复用，并加入 SPL early/relocated GD 与 malloc runtime ranges；Boot0 saved-state 与 early malloc 的 0x48 B overlap 已按 trampoline-consume → SPL allocator 的顺序复用建模；relocated malloc pool 结束于 0x4fe00000，second-stage 从 0x50000000 开始，中间有 2 MiB gap；旧 minimal-LK BL33 reference `_end=0x4a003efc` 落在 32 KiB slot 内（不是当前 active shim）；checksum-valid TOC1 + stage-map binder 确认 monitor `0x1a2d0`、DTBO `0x920`、DTB `0x23400`。active P4 BL33 slot、TOC package buffer 与 second-stage window 的物理 owner/lifetime/readers/executors 与属性仍 incomplete；SPL stack-top anchors extent unknown，relocated stack 向下增长仍可能触及低地址 BL33/TOC，不能据此批准 owner；post-boot Linux memblock snapshot 未见这三个区间与 reserved/CMA 重叠，但不证明 pre-BL33 或 secure-world owner；P4 shim production-LTO 已枚举最大 stack path 3,140 B / reserve 8,960 B（余 5,820 B），但全局最大路径和硅片 high-water 未证明，代码尺寸冻结；monitor/DTBO/DTB 已标记 vendor-handoff-only，direct-SPL patch 在 memcpy 前跳过；early-led diagnostic layout 超出 32 KiB，不作为 BL33 候选；T3 的 2 MiB/4 MiB 矛盾仍 blocked。T9 已闭合 host/ELF FNV manifest gate：`forwprop3` 的 `0x6cc4b53f` 比较是 `0x78a9522d` 的模逆 preimage，object 与 final SPL ELF 双侧验证通过。T8 stage map 已拆分 second-stage loader-write 与 payload-execution 顺序阶段；两者排他物理 owner 仍 unknown。active P4 shim layout 已加入 hash-pinned ELF/map：32 KiB slot 只余 120 B；旧 minimal-LK footprint 仅作 reference。T10 generation drift 已解释为 raw-capsule/non-raw build-mode mismatch，marker 与 approvals 不变；DMA disabled。
- **安全状态：** 所有硬件资格和全局执行门仍关闭；新设备操作必须另行授权。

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
| **A** | 最小 LK 入口、恢复与重复启动 | **进行中**；T8 已闭合 Boot0/SPL2 地址口径与最小 BL33 候选 host footprint；memory owner/属性与 2 MiB/4 MiB window 仍未闭合；真实 recovery/重复启动未验证 |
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
```

当前没有有效的一次性实机授权。已消费授权的详细清单与硬件应用计数只以 [CURRENT-STATE.md](CURRENT-STATE.md) §5 为准。

任何硬件写入或 payload 执行都需要针对精确镜像、介质、观测方案和恢复步骤单独审核，并获得用户明确授权。当前没有有效授权；精确历史记录以 [CURRENT-STATE.md](CURRENT-STATE.md) §5 为准。Linux-time ADB 采集不能证明 BL33 handoff 时的内存所有权；此前所有一次性授权均不延续到第二次冷启动或其他镜像。

## 分支地图与清理状态

2026-12-03 核对：远端实际存在 6 条分支。

| 分支 | 处理 |
|---|---|
| `porting/linkslot-1.0.45-feasibility` | **当前工作分支，保留** |
| `upstream/linkslot` | 最新三分支只读源码归档（main/test 1.1.15、DEV 1.1.18）；H700 已验证 overlay pin 独立固定为 1.0.49，保留 |
| `reports` | 专项审计报告与证据归档，被 16 篇文档引用，保留 |
| `main` | 独立的 geometry-only SPL 历史/验证线，含当前分支没有的提交，保留 |
| `audit/rg34xx-ion-drm-followup-20261122` | 23 个当前分支未包含的提交，PR #14 仍开，保留。独有内容：`docs/rg34xx-drm-smc-binary-audit.md`（当前分支没有）；直接并入会绕过 PR #14 的审查，因此待 PR 结论后再处理 |
| `porting/rg34xx-stock-bootimg-path-20261122` | 84 个当前分支未包含的提交，PR #15 仍开，保留 |

先前列为删除候选的 `audit/inspect-rg34xx-report-20261122` 与 `porting/linkslot-1.0.36-feasibility` **已在远端不存在**（后者对应 PR #16，已关闭），本节不再提供删除命令。不要删除 `reports` 或 `upstream/linkslot`，也不要在未审查 PR #14/#15 的独有提交前删除对应分支。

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
- [P4 shim stack usage：production LTO ELF](h700-p4-shim-stack-usage-20261208.md)
- [Direct-SPL CPU startup：副核启动静态审计](h700-direct-spl-cpu-startup-audit-20261208.md)
- [Direct-SPL entry MMU/cache：handoff 与 P4 首笔 MMIO 状态](h700-direct-spl-entry-cache-state-audit-20261208.md)
- [Direct-SPL state-transfer timeline：checkpoint31 到 ERET / first UART](h700-p1-direct-spl-state-transfer-20261209.md)
- [pre-BL33 entry snapshot：EL3→A32 只读寄存器传输 ABI](h700-pre-bl33-entry-snapshot-design-20261208.md)
- [SPL runtime stack / malloc memory map](h700-spl-runtime-memory-20261208.md)
- [BL33 镜像格式](h700-bl33-image-format.md)
- [H700 最新直启审计与实施方案](h700-latest-audit-implementation-plan-20261207.md)
- [RG34XX 启动交接审计](rg34xx-boot-handoff-audit.md)
- [测试 TF 镜像预检](test-tf-card-preflight.md)
- [候选镜像组装方案](h700-control-image-plan.md)
- [UART / BL31 handoff](rg34xx-uart-bl31-handoff-audit.md)
- [P3 SD 识别候选：构建参数与 preflight](h700-p3-sd-preflight-20261204.md)
- [P3 SD 识别候选：实机执行单](h700-p3-sd-execution-sheet-20261204.md)

**平台专项**
- [LK 项目与运行时](h700-lk-project.md)
- [newlib 运行时](h700-newlib-runtime.md)
- [CPU Performance Service](h700-cpu-performance-service.md)
- [CPU 时钟源审计](h700-cpux-clock-source-audit.md)
- [显示刷新策略](h700-display-refresh-policy.md)
- [RG34XX 硬件基线](rg34xx-hardware-profile.md)
- [载荷加载预算与读卡上限](h700-payload-load-budget-20261204.md)
- [P4 验收现状](p4-acceptance-status-20261206.md)
- [P5 开发循环与镜像形态](p5-dev-loop-20261206.md)
- [P1 owner 清单（已排除/仍未知）](p1-owner-inventory-20261206.md)
- [P1a MMC 回调追踪](h700-p1a-mmc-callback-trace-20261207.md)
- [P2 绑定状态](h700-p2-binding-status-20261207.md)
- [P3a capsule→recovery 映射](h700-p3a-recovery-mapping-20261207.md)
- [P3b stage 属性与 owner](h700-p3b-stage-attributes-20261207.md)
- [P4 generation provenance](h700-p4-generation-provenance-20261207.md)
- [P5 source match 与性能路线](h700-p5-source-match-20261207.md)
- [P6 定向 CI 汇总](h700-p6-ci-matrix-20261207.md)
- [T1 MMC 读取路径审计](h700-t1-mmc-readpath-20261207.md)
- [T2 构建 manifest 可复现输入链](h700-t2-build-manifest-20261207.md)
- [T3 窗口与 memory owner 契约](h700-t3-window-contract-20261207.md)
- [T4 recovery 故障注入](h700-t4-recovery-faults-20261207.md)
- [T5 generation 漂移解释链](h700-t5-generation-drift-20261207.md)
- [T6 源码命中与性能决策](h700-t6-source-match-20261207.md)
- [T7 定向 CI 与文档纪律](h700-t7-ci-discipline-20261207.md)
- [T9 构建输入与 ELF 取证](h700-t9-build-inputs-20261207.md)
- [交接：T9 续查未闭合](handoff-2026-12-07-t9.md)
- [T8 内存所有权收敛](h700-t8-memory-ownership-20261207.md)
- [P1 memory-owner 五部分拆解：第 1 部分活动区间与阶段边界](h700-p1-memory-owner-breakdown-20261208.md)
- [H700 最终目标可行性与实机前任务审计（2026-12-07）](h700-final-goal-prehardware-audit-20261207.md)
- [实机前任务 2/3：二级构建分离与 4 MiB FAT32 fixture](h700-prehardware-tasks-2-3-20261207.md)
- [任务 4/6：分段计量与单一内存契约](h700-meter-memory-contract-20261207.md)
- [P1 观测路径决策](h700-p1-observation-decision-20261207.md)
- [替代 handoff 可行性分析](h700-alternative-handoff-feasibility-20261207.md)
- [SPL 直启审计：payload 入口契约](h700-spl-direct-boot-audit-20261207.md)
- [Payload binding：项目 BL33 与 TOC item 绑定](h700-payload-binding-20261207.md)
- [AArch32 直启入口状态 ledger](h700-a32-entry-state-ledger-20261207.md)
- [BaseOS 上游相关性与下一步 host-only 计划](baseos-upstream-relevance-20261207.md)
- [H700 最新启动链审计与实施方案（2026-12-07）](h700-latest-audit-implementation-plan-20261207.md)

**B 侧 host 模块（2026-12-03）**
- [GICv2 与中断分发](h700-gicv2-20261203.md)
- [Timer deadline 层](h700-arch-timer-deadline-20261203.md)
- [故障分类与 UART 落地](h700-fault-report-20261203.md)
- [P2 MMU / cache 判定](h700-p2-mmu-cache-20261203.md)
- [P4 shim 载荷与 b-demo 联调](h700-shim-payload-20261203.md)
- [MMC 板级 profile 与 CSD 期望契约](h700-mmc-board-profile.md)
- [H700 MMC identity（device-observed）](h700-mmc-identity-20261207.md)
- [IDMAC descriptor 契约与来源（H616 参考）](h700-idmac-descriptor-contract-20261207.md)

**上游与产品**
- [Linkslot 上游基线](upstream-baselines.md)
- [上游升级 playbook（固定清单）](linkslot-upgrade-playbook.md)
- [QuickRow 图标映射（1.1.15 研究，休眠）](h700-quick-menu-icon-map-20261204.md)
- [P5 设备端自升级方案](h700-p5-self-update-plan-20261204.md)
- [Linkslot 1.1.15 / DEV 1.1.18 对 H700 三平台移植影响审计](linkslot-1.1.15-target-impact-20261201.md)
- [Linkslot H700 runtime 架构](linkslot-h700-runtime-architecture.md)
- [模拟器存档兼容性](emulator-save-compatibility.md)

## CI 导航

按具体改动检查对应 workflow，不要无差别重跑全部 CI。paths 只列出 job 实际读取、编译或测试的输入；纯文档修改不触发固件、交叉编译或静态审计，文档链接与格式检查应由轻量文档检查单独承担：

- `h700-boot-audit-tools.yml`：只读采集工具、解析器与主机回归（Linux / Windows）；包含 firstboot P0 心跳序列、窗口跨度、跨串口读取块的字节偏移时间戳和 legacy capture fixture。
- `h700-bl31-memory-audit.yml`：匹配 BL31 / Boot0 的静态内存审计。
- `h700-a32-entry.yml`：EL3→AArch32 候选入口契约、stub 机器码与候选范围门。
- `h700-spl-direct-build.yml`：同 workflow 先构建默认生产 baseline SPL，再在独立 BaseOS checkout 中执行默认关闭的 `--entry-snapshot-diagnostic` host build；诊断 variant 只把 EL3 pre-ERET logger 加入 SPL，启用 `-fstack-usage`，核验 MRS / printf / logger call order、最终 48 KiB raw、ELF/map、baseline raw SHA 与命名 early-stack frames；归档两份独立 artifact。两者均 `installable=false`，不产可安装镜像，不执行 payload。
- `h700-entry-snapshot-abi.yml`：独立编译 EL3→A32 GPR 传输 ABI 和 SPL printf logger 候选；检查 MRS 顺序、`%016lx` 格式、helper text/rodata/own-stack 预算与无数据写入；不构建或链接生产启动镜像。
- `h700-payload-binding.yml`：项目 32 KiB BL33 raw 与 TOC `u-boot` item 的 entry/vector/offset/size/SHA 绑定检查，含变异测试。
- `h700-mmc-identity.yml`：设备观测的 kernel/sunxi-mmc 身份契约；源码未匹配时保持 `INCOMPLETE` 且 DMA 禁用。
- `h700-fat32-4mib-host.yml`：生产 shim loader 的 4 MiB FAT32 host fixture。
- `h700-second-stage-build-split.yml`：32 KiB loader 与第二级构建分离检查。
- `h700-minimal-link-regression.yml`：最小 BL33 链接布局与 Unicorn 控制流回归；P0 WDT 默认关闭/合法 opt-in/非法配置 Make dry-run、A32/A64 writer 编译、32 KiB opt-in link、host 单写和 Unicorn heartbeat/WDT 合成模型；另运行 second-stage payload UART service 的 MEM_READ 地址溢出、窗口边界、对齐/整字长度回归（host mock，无 MMIO）。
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

> **已作废（2026-12-02）：** 本节旧结论“Milestone A 已达成且可复现”“16.739 s 复位即完成验收”及基于设备侧 `dd` 的重复启动建议，已被后续实机观察推翻或收紧。当前只能确认 BL33 入口可出字、watchdog armed 和 P0 v1 的 1/8 失败；A 仍未闭合。实际状态、安全门和下一步以 [CURRENT-STATE.md](CURRENT-STATE.md) 为准；2026-12-01 原始过程留在当日日志。RTC/GP 写入与拔电池路线已作废，不得复用。

历史过程查 [journal](journal/)，技术结论查对应专项文档；不要从旧任务单继续派生工作。
