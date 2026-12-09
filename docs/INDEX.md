# 仓库索引与 Agent 接手指南

**P1 SRAM-C / stock BL33 新结论（2026-12-09）：** 原厂 RG34XX BL33 U-Boot 静态审计确认不访问 SYS_CFG `0x03000000/0x03000004`，也未定位 DE/VE BGR 直接写；时钟描述符表有 DE/VE 间接路径但未证实。匹配 vendor BL31 存在 `0x03000000←1`、`0x03000004←0x01000000` 的 set 序列及 clear 序列；按 H616/Linux 参考映射分别为 VE SRAM 与 DE2 SRAM-C 选择，不是 CPU 独占映射，H700 语义及冷启动实际执行路径仍未确认。direct-SPL 不继承 BL31 配置；不得假设 CPU ownership。`NO_SAFE_PAINT_RANGE_PROVEN` 继续有效。详见 [stock BL33 / BL31 trace report](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-stock-uboot-sram-c-register-trace-20261209.md)。

**P1 第 6 部分已完成来源交叉取证（2026-12-08）：** Knulli monitor 与实机采集 monitor 一致，配套 DTS 的 secure 参数 / IOMMU provider 不能证明 stock TOC1 DTB 已生效。实机 secure-status ioctl=0 只表示驱动报告 not Secure Boot，不证明 SPC/DRAM attribution 或其他 master 权限。未找到匹配 H700 revision 的公开 TRM；不从相邻 SoC 推导 MMIO。该来源调查不再是当前主任务。详见 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md)。

**Snapshot-halt 实机结果与 direct-SPL 候选状态关联（2026-12-09）：** v2 独立 test-TF 镜像 SHA `97b8c37b...` 在实机执行到诊断 SPL 的 checkpoint31，输出五个 EL1 registers；随后诊断代码停在 Secure EL3，后续 stock BOOT0 / Linux kernel boot 输出属于 watchdog 后续恢复链，不是候选镜像继续执行。配对的 production/diagnostic artifacts 来自 direct SPL build audit #167 / run `48177444100`，固定同一 BaseOS commit、U-Boot archive、Boot0 与 TOC package。诊断样本为 `SCTLR_EL1=0x00c50838`（M/C/I=0）、`TCR_EL1=0`；production ELF 从 checkpoint31 到 ERET 未写 SCTLR_EL1/TCR_EL1/TTBR0/1_EL1/MAIR_EL1，stub 只写 VBAR_EL1/SCR_EL3/SPSR_EL3/ELR_EL3，因此首笔 P4 UART 时 EL1 M/C/I=0、TCR=0 属**高置信继承推断**，不是该指令边界直接采样。SCTLR_EL3、PoC/dirty-line visibility 与内存 owner 仍未知。UART0 Non-secure permission 仍未证明。匹配 stock BL31 的主入口静态可达安全设置包含 SPC 14-port SET、CCU/R_PRCM switches 与 DMA_SEC=`0xfff`（按 H616 reference：channel 0–11 NS、12–15 Secure；不是 H700 live readback，SPC fuse erratum/UART0 port mapping 未解）；当前 direct-SPL 绕过 BL31，且不具备 stock SPL2 的 cache-off/clean 序列。PSCI slot3/slot5 suspend-save/restore 分支已映射：SID bit0=1 使用 indexed SMC +0xa0/+0xa4；bit0=0 使用绝对窗口 `0x03007100–0x030071ff`（SMC +0x100），保存/恢复 256 B。+0xa8 序列（PC `0x480073d4`）已定位到 BL31 helper `0x480072e8`：读取 SMC descriptors，构建 `0x4803cc38` secure-memory range table 并打印 `NOTICE: sec mem`；下游 `0x480063dc` 扫描 15 个 `(base,size)` descriptors 执行 interval-overlap check，重叠时对 per-record buffer zero-fill。parser callback 注册链已追到 runtime SMC dispatcher：`0x80000095`/`0xC0000095` 两种 FID 编码均进入 `0x480024e0` 并注册回调表，回调 `0x480065d4` 再到 helper `0x480072e8`。因此这是 runtime SMC service/parser path，不是 BL31 primary cold-boot security setup；目标机是否实际收到该 SMC、parser event 是否执行、buffer 高层语义仍未知。这是 secure-memory descriptor enumeration/overlap filtering，不是已证明的 DRAM/master attribution 写入。P1 仍 blocked；无需为同一问题重复刷卡。stock SPL2 的 EL3 cache lifecycle 另有独立审计：`0x24834` 建表并启用 M/C/I，RMR 前 `0x24918` 执行 CLIDR 可见层级 `DC CISW` clean+invalidate（set/way clean 到 next cache level，PoC 未证明）、关闭 M/C/I、TLBI/IC IALLU；该链只适用于 stock SPL2/native 路径，不能转移到 Linkslot direct-SPL candidate。详见 [SPL2 EL3 cache lifecycle](h700-p1-spl2-el3-cache-lifecycle-20261209.md)、[EL3→AArch32 cache/MMU contract](h700-p1-el3-a32-cache-contract-20261208.md)、[NS security setup gap](h700-p1-ns-security-setup-gap-20261209.md)、[direct-SPL state-transfer timeline](h700-p1-direct-spl-state-transfer-20261209.md) 与 [v2 first-boot journal](journal/2026-12-08-snapshot-halt-v2-first-boot.md)。

**P1 memory-owner 五部分结论（2026-12-08）：** 静态拆解完成，但 P1 blocker 未关闭；新增 SPL BSS runtime range 后共 23 个 stage，cacheability/permissions 全 unknown，无 owner approval。现有 snapshot 只覆盖候选 direct-SPL diagnostic 路径的 CPU0 EL1 translation/cache state，不能代表部署链 `native-boot.c`，也不能证明副核、TrustZone、IOMMU 或其他 bus master。下一步只针对匹配 silicon revision 的可信 TRM/vendor source 做寄存器来源核对，不重复通用扫描、不猜 MMIO 地址。详见 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md)。

**P1 memory-owner 当前进度（2026-12-09）：** 第 1–6 部分静态审计与来源交叉取证已完成；候选 direct-SPL cache/MMU 状态已关联到 checkpoint31 实测基线，但 first UART permission、DRAM owner/cacheability、secure attribution、IOMMU/DMA 仍未闭合；CPU1–CPU3 按 H616 manual 默认与 candidate no-release path 预期 held-reset，但 H700 等价性未确认。H616 User Manual cross-check 已将 CPU1–CPU3 收敛为预期 held-reset（H700 等价性待确认），并确认 DMA channel 默认 Secure、SPC/SMC 为 Secure-only；候选 ELF 未发现相应初始化。当前 MMC DMA 未启用，PIO 是唯一允许路径。BL31 runtime SMC FID 0x95 的 parser callback、secure-memory descriptor helper 与 overlap consumer 已完成静态追踪；它不是 cold-boot attribution setup。当前继续审计 active direct-SPL 的 EL3 cache/PoC、TOC owner-transfer、BL33 与 second-stage owner 契约。`fel_stash` 已确认只由 `BOOT_DEVICE_BOARD` 的 FEL-return fallback 消费，当前 eGON `boot_media=0` 选择 MMC1，因此不再把它列为正常 MMC1 启动的独立 A-blocker；FEL-return 兼容性仍需单独验证。`0x030080e0=1` 的 H700 语义、SPC UART0 port/bit 与 fuse erratum 仍是独立未解项；不从 A133 命名线索推断 H700 功能。当前 direct-SPL 绕过 BL31，不能继承部署链 BL31 的 SPC/CCU/DMA 配置。部署链 `native-boot.c` 状态传递独立维护，不重复通用扫描或已完成的 snapshot 测试。详见 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md) 和 [state-transfer timeline](h700-p1-direct-spl-state-transfer-20261209.md)。

**更新：** 2026-12-09 (+08)
**活动分支：** `porting/linkslot-1.0.45-feasibility`（历史分支名）  
**最新代码/配置基线：** `48d45789eb1b11812455deccda2e96138d19d6eb`（MEM_READ 溢出边界修复、host 回归与 stage-map demo-reader 范围纠偏）
**P1 stack / payload footprint 补充（2026-12-09）：** direct SPL audit #167 / run `48177444100` 同一构建步骤复核当前 P4 BL33 与 second-stage：
**SPL early stack bound（2026-12-09）：** direct SPL audit #170/#171 的 exact production raw/ELF/map 与 111 个 SPL `.su` 文件已配对。1,024 B 是当前 SD profile 最大无条件已量化路径；若 MMC cyclic callback 超过 5 ms，checkpoint timeout `printf` 嵌套 scheduler warning 可达 1,216 B warning-printf 入口 / 1,248 B 输出期间高水位（条件路径）。reports 分支 local-Agent 独立复核 `h700-spl-p1-stack-recheck-20261209.md` 将 warning-printf 入口 1,216 B 修正为输出高水位 1,248 B；早先独立审计 `h700-spl-production-stack-path-audit-20261209.md` 确认 1,024 B，并提出 1,040 B `mmc_set_mod_clk` 路径；随后按精确 CFG 纠正为 864 B，因为该错误分支绕过唯一 `cyclic_register`，空 list 时 `schedule` 在 prologue 前返回。pre-registration MMC error-print path 为 768 B。初始 SP top `0x508c0`，但 `CONFIG_SPL_SYS_REPORT_STACK_F_USAGE` 未启用、无非零 stack paint limit，`CONFIG_STACKPROTECTOR` disabled；没有固定 early-stack lower bound/guard 或实机 high-water。1,248 B 高水位最低 SP `0x503e0`，距 consumed trampoline end 924 B，这不是 guard。H616 DTSI SRAM-C `[0x28000,0x58000)` 仅是同系列参考；H700 RG34XX boot-package DTS 只定义 `sram_ctrl@0x03000000`/SRAM A1/A2，不定义 SRAM-C mux；v2 diagnostic UART 已直接证明 CPU 能访问本次实际使用的 BSS `[0x30000,0x306c0)` 与 early-stack 子区间，但不能证明独占 owner；SPL2 candidate 另有 SP top=`0x52a00`/BSS `[0x30000,0x304f0)`；Boot0/BL31 另有 SP=`0x57000/0x58000/0x57ff0` 和 SRAM-C image/BSS 用户；相邻 924 B 未获 canary/paint 批准。报告仍非 global maximum 或 stack capacity；P1 保持 BLOCKED。详见 [SPL early stack bound audit](h700-p1-spl-early-stack-bound-20261209.md) 和 reports branch independent report.

**最近定向 CI：** direct SPL build audit #170 / run `48211193150` success；production raw SHA 保持 pinned `808c15da…`，ELF SHA `bf36cf9e…`，111 个 SPL `.su` 文件已归档。stack path review 已记录在 [SPL early stack bound audit](h700-p1-spl-early-stack-bound-20261209.md)。此前新增 `spl-bss` runtime range 与 checker/test 后，H700 P3 boot contract [#52 / run 48207701253](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48207701253)、P3 #51 / run `48207667292`、boot audit tools [#2745 / run 48207667236](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48207667236) 均 success；#52 日志确认 BSS range 匹配、early stack anchor、缺失/错配 BSS mutation tests 全部 PASS。direct SPL build audit [#168 / run 48207589943](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48207589943) 与 payload binding [#44 / run 48207589874](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48207589874) success。此前 minimal LK link regression #232 与 paired direct-SPL audit #167 / run 48177444100 仍为有效 build evidence；当前 23-stage map 的 owner/cacheability/permissions 未知项仍令 verdict incomplete。

> **接手先读：[CURRENT-STATE.md](CURRENT-STATE.md)**（当前状态、安全门与阻断项的唯一事实源），再按需读 [DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md)、[DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md) 和 [roadmap.md](roadmap.md)。[handoff-2026-12-01-diag-lk.md](handoff-2026-12-01-diag-lk.md) 是 2026-12-01 夜间的历史诊断快照，已由 2026-12-02 的 CURRENT-STATE 取代，只保留证据与操作背景；若冲突，以 CURRENT-STATE 为准。

## 30 秒项目概览

- **目标设备：** Anbernic RG34XX 非 SP，Allwinner H700，1 GiB DRAM。
- **产品目标：** 裸机启动后进入 Linkslot；仅显示和运行 GB / GBC / GBA，其他平台不进入 UI。
- **架构：** C/ARM 汇编平台层 + Rust `no_std` 前端 + C/C++ 静态模拟器核心。
- **当前里程碑：** Milestone A 进行中；B/C 未开始。4 MiB FAT32 loader 集成目前有 host fixture 证据，不代表当前 direct-BL31-bypass 候选已通过实机验证。
- **首要硬阻断：** T8 已纠正 Boot0/SPL2 的 file offset 与 runtime VMA；hash-pinned active P4 shim ELF/map 证明 `_end=0x4a007f88` 在 32 KiB slot 内、仅余 120 B；minimal-LK `_end=0x4a003efc` 是 reference-only；checksum-valid TOC1 + binder 已确认 monitor/DTBO/DTB 的 offset/size/destination。direct-SPL 活动路径中的 BL33 slot 与 2 MiB second-stage window 地址不重叠，但 shim 在 loader-write 阶段仍执行并使用自身 BSS/stack；二者物理排他 owner/lifetime 仍未证明；第 3 部分审计确认 EL3→A32 stub 不主动建立 EL1 translation/cache 状态；配对 production/diagnostic artifacts（run `48177444100`）显示 checkpoint31 实测 SCTLR_EL1/TCR_EL1（M/C/I=0、TCR=0），production ELF 从该点到 ERET 无相关写入，因此首笔 UART 的 EL1 translation/cache 高置信度推断为关闭（非 ERET 边界直接采样）；但 SCTLR_EL3、PoC/dirty-line visibility 与 loader→payload cache maintenance 仍未知，TTBR/MAIR 不证明活动映射，Device/Normal memory 属性与权限仍 unknown；第 2 部分 source audit 确认 UART `H700_CMD_MEM_READ` 只在 second-stage `--payload` diagnostic/demo variant 中；当前 32 KiB P4 `--bl33` shim 不链接该 service。若选用该 demo payload，它可条件式读取 `[0x03000000,0x50200000)`，覆盖 TOC package、BL33 slot、second-stage 与 SPL relocated GD/malloc；不是 DRAM writer 或后台扫描，但 aperture 包含 MMIO，部分读取可能有硬件副作用。TOC package `[0x42e00000,0x42f40000)` 的 SPL-side 最后软件读取已由 #167 production ELF 精确定位在 checkpoint34/ERET 前；整包 FNV、4 descriptors 解析，仅 u-boot item 复制到 BL33。P4 shim 不读取该 buffer；ERET 后无 SPL reader，但没有 owner-transfer/free 证据，物理 owner/cache/PoC/其他 master 仍 unknown，不可复用；direct-SPL CPU startup ELF audit 未发现 SPL 主动拉起副核的配置或弱启动钩子；H616 manual 默认 CPU[3:1] reset asserted，candidate 只设置 CPU0 RVBAR、`smp_kick_all_cpus` 为 `ret`，因此 CPU1–CPU3 预期 held-reset，但 H700 等价性与 live reset/power/parking 尚未确认，详见 [CPU startup audit](h700-direct-spl-cpu-startup-audit-20261208.md) 与 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md)；second-stage 已按源码拆为 loader-write / payload-execution 两个顺序阶段。memory-contract 的 staging/descriptor 是 fixture/未来 4 MiB 目标，不是当前活动范围；monitor/DTBO/DTB 是 vendor-handoff-only，direct-SPL 会跳过。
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
- [P1 SPL early stack bound：production `.su` + call-path audit](h700-p1-spl-early-stack-bound-20261209.md)
- [H700 SRAM-C ownership / alias / mux / stack-paint audit（reports branch）](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-sram-c-owner-stack-paint-audit-20261209.md)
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
- `h700-spl-direct-build.yml`：同 workflow 构建默认生产 SPL 时启用 `--stack-usage` 并归档 111 个 production SPL `.su` 文件；另在独立 BaseOS checkout 构建默认关闭的 `--entry-snapshot-diagnostic` variant，诊断 variant 只把 EL3 pre-ERET logger 加入 SPL，并审计 MRS / printf / logger call order、最终 48 KiB raw、ELF/map、baseline raw SHA 与诊断 early-stack frames。两份 artifact 分开归档；均 `installable=false`，不产可安装镜像，不执行 payload。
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


**P1 BL31 DE/VE BGR follow-up (2026-12-09):** 对匹配 vendor `monitor.bin` 做了定向 AArch64 地址生成扫描，未找到 DE/VE BGR 直接地址构造、`0x60c/0x69c` 立即数 LDR/STR 或 ADD 形式；两个 `0x69c` 命中实际构成 `0x4800069c` 镜像内存指针。此为定向阴性结果，不能排除表驱动/寄存器偏移/间接访问，不能据此断言 BL31 不配置 gate。详见 [BL31 DE/VE BGR address scan](../reports/h700-p1-bl31-de-ve-bgr-address-scan-20261209.md)。P1 仍 BLOCKED。


**P1 BL31 SYS_CFG callgraph (2026-12-09):** 第二组 selector set 已从 BL33 post-relocation continuation 追到 initcall runner；其中一项调用 stock BL33 的 SMC FID `0x8000ff14` stub，进入 BL31 `arm_svc` handler → `0x48001b74`。这是 normal cold-boot 的条件候选路径：U-Boot global `0x4a0000e0` 必须为 0、前序 initcalls 需成功，且 BL31 status checks 必须通过，才可能写 selector。SMC arg1 来自 mutable global `0x4a09d05c`，initcall entry `0x4a00f22c` 会从 `[r9,#0x5c]` 更新它，运行时值未知。实际硬件调用/写入未观测。第一组 set / clear 的函数地址出现在无已知 consumer 的 data pointer block，生命周期仍未知。direct-SPL selector state remains unknown；P1 仍 BLOCKED。详见 [BL31 SYS_CFG selector callgraph](../reports/h700-p1-bl31-syscfg-selector-callgraph-20261209.md) 与 [BL33 SMC initcall trace](../reports/h700-p1-bl33-smc-ff14-initcall-trace-20261209.md)。


## 2026-12-09 BL33-side SMC FID 0x8000ff14 caller trace

The matched stock U-Boot BL33 contains a real SMC stub for FID `0x8000ff14`: Thumb stub `0x4a03a820` loads the FID and tail-branches through a veneer to A32 `SMC #0` at `0x4a000b5c`. Function `0x4a00f1bc` calls that stub through `0x4a006c48 -> 0x4a006c3c`; it is an entry in the 33-function pointer array at `0x4a09e5e4`. Wrapper `0x4a00f2fc` passes that array to generic initcall runner `0x4a064064`. The wrapper is reached from the normal post-relocation startup continuation: `0x4a000f40` sets LR to relocated `0x4a000f8c`, branches to copy/relocation helper `0x4a00136c`, then resumes at that continuation, which tail-calls `0x4a00f2fc`. Thus this is a normal U-Boot cold-boot initcall path. The individual SMC call is gated by global `0x4a0000e0`: the image-initialized value is zero, and the stub skips the SMC if the runtime value is nonzero. An identified setter writes `0x13`, but its caller reachability is not established. The SMC arg1 is loaded from mutable global `0x4a09d05c` (image-initialized zero); initcall entry `0x4a00f22c` copies `[r9,#0x5c]` into it, and additional setter/store sites exist, so the runtime argument is unknown. Earlier initcalls may also abort the sequence. Therefore the SMC is a statically reachable cold-boot candidate, but actual SMC issuance and the subsequent BL31 selector writes remain conditional and were not observed on hardware. Full report: [BL33 SMC FID 0x8000ff14 initcall trace](../reports/h700-p1-bl33-smc-ff14-initcall-trace-20261209.md).
