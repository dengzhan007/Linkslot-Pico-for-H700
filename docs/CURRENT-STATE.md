# 当前状态（唯一事实源）

**更新：** 2026-12-07  
**工作分支：** `porting/linkslot-1.0.45-feasibility`（历史名称）  
**当前快照 HEAD：** `373d48d3`（与 origin 一致；本文件更新会再产生一个 docs-only 提交）  
**direct pipeline：** P0/P1/P2 build `da44e7ea`（run `47777852684`）；P3 契约 `71046451`；P5 identity `0f5335d8`  
**已验证移植基线：** Linkslot main 1.0.49，快照 pin `6122c8f2357ecae43295fdb1a158ff5ef7488325`  
**最新审查候选：** `upstream/linkslot` @ `608cb37e2cb0582296a06df35f706d39aba37233`（main/test 1.1.15、DEV 1.1.18；尚未导入）

## 0. 当前快照（2026-12-07）

**已完成的 host/CI 部分**

- **P0**：单一共享 ERET stub 已链接进真实 SPL；机器码 `VBAR/SCR=0x31/SPSR=0x1d3/ELR/dsb/isb/eret` 逐条校验；direct 顺序为 TOC 校验/装载 → `checkpoint 34` → `writel(0x14af,0x030090b0)` → stub → ERET。
- **P1**：从 entry 建可达 CFG；`baseos_vendor_handoff` 可达、direct call 唯一、vendor 内无未解析间接边；direct 读路径改为直接 `mmc_bread()`。
- **P2**：项目 32 KiB BL33 shim 与 TOC `u-boot` item 的 entry/vector/offset/SHA 绑定；stock TOC1 item 替换通过；direct 路径跳过 vendor FDT stamp。
- **P3（host 部分）**：watchdog reload 成为 commit 前置；direct 只复制 `u-boot` item；reset-before/after-commit 回 IDLE；attempt 预算/generation mismatch/stock fallback/vendor_resume 拒绝策略；静态 stage map（boot0-code 仍 `unknown`）。
- **P5**：设备 MMC 身份已记录（`4.9.170 #19`、build ID `a1d211f8…`、`sunxi-mmc v3.35 2019-12-11 14:29`、controller `0x04020000`）；精确源码未匹配，checker 保持 `INCOMPLETE`，DMA 禁用。

**仍未闭合**

- Milestone A 的启动权与 BL33 槽 owner；P1 仍 `incomplete`。
- P3 的真实 stock fallback 触发、watchdog 实际复位窗口（`measured=false`）、Boot0 运行时地址与 memory owner。
- P5 的 exact MMC source commit；匹配前 DMA 保持禁用。
- 部署 generation 与重建 generation 不一致（`022f0d88…` vs `4056a2de…`）。
- Milestone B/C 未开始。

**安全门（不变）**

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                          = disabled
```

**最近证据**：direct build/audit `47777852684` @ `da44e7ea`；P3 contract `47781442874` @ `71046451`；P5 identity `47782230412` @ `0f5335d8`。当前没有可安装镜像。

## 1. 项目目标与架构

目标设备为 Anbernic RG34XX（非 SP）/ Allwinner H700 / 1 GiB DRAM。产品目标是独立裸机启动并直接进入 Linkslot，首期 GB / GBC / GBA；不依赖 Linux suspend，不设计 eMMC 回退。

长期架构固定为：
- C + ARM 汇编：LK/BL33、启动链、异常、H700 BSP/HAL 和硬件资源所有权。
- Rust `no_std`：Linkslot 前端与业务逻辑。
- C/C++：静态模拟器核心，通过窄版本化 Core ABI 接入。
- Python / Shell 仅用于 host 工具与 CI。

GammaOS Pico 是裸机架构参考，不是完整 UI 移植目标。产品行为约束见 [decisions.md](decisions.md)，详细分层见 [architecture.md](architecture.md)。

**平台范围硬约束：** H700 产品只呈现并运行 GBA、GB、GBC。FC/SFC/MD 即使保留为兼容性元数据也不得进入扫描、搜索、货架或核心选择 UI；Arcade/NeoGeo/FBNeo 与动态平台包不在产品范围。H700 no_std slot-model 现在提供 `Platform::H700_VISIBLE`、`h700_machines()`、`h700_machine_by_dir()` 与 `h700_linkslot_cores_for()` 作为设备侧准入接口；最后一个仅过滤 Linkslot 上游 CoreSpec 元数据，不代表最终 H700 核心清单。最终核心选择需遵循 [模拟器选择与存档兼容性](emulator-save-compatibility.md)：GB/GBC 默认 Gambatte、mGBA 可选；GBA 默认 mGBA、gpSP 备选，armGBA 为候选。隔离的 Linkslot 1.0.49 H700 App overlay 现已把货架初始化、网络跟随平台查找、ROM scanner、合集导入/导出、Web ROM 元数据解析、浏览器运行 ROM、Web 存档列表与存档路径校验统一限制为 GBA/GB/GBC；Quick Menu 仅显示 GB/GBC 遮罩。最新 host/App/Web 回归通过 run [#46586447713](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46586447713)：完整 Frontend 编译成功，App/Web 过滤测试 9/9、scanner 测试 1/1，C input ABI AArch32/AArch64 均通过。普通 Web 文件管理器仍是整卡通用文件浏览器，不等于游戏库入口。完整 Linkslot App 运行图尚未接入可启动 LK，也没有设备端 UI 验证；这不代表 1.1.15 已移植。

## 2. 里程碑

| 里程碑 | 内容 | 状态 |
|---|---|---|
| **A** | 最小、可诊断的 LK 入口与可重复交接 | **进行中**：原 BL31 B2 为 incomplete；SCR=0x31、entry ledger/prologue host 部分已有；P0 共享 ERET stub、P1 可达 CFG 与 P2 host payload binding 已通过；stock TOC1 替换、memory owner 与 recovery 未闭合 |
| **B** | H700 平台运行时：timer/GIC、heap/newlib、console、SD/VFS、输入/显示/音频/RTC | **未开始**；等待 A 的重复启动证据 |
| **C** | Linkslot 产品、GB/GBC/GBA 核心、存档/同步、MOD、LAN 管理与发行 | **未开始** |

旧编号 M0/M1/M2/M3、M1-T*、M1-S* 均为历史口径；新任务只用 A/B/C。历史路线的说明保留在 journal 与相关专项文档，不再作为当前里程碑。

## 3. Milestone A：当前候选与证据

**当前候选目标：** 评估 pinned H700 SPL 的 TOC vendor-handoff direct ERET 路径，跳过 vendor BL31。真实 SPL ELF/map/raw 已由 GitHub Actions 构建归档；共享 `h700_a32_entry.S` stub 已链接并逐条验证。P0 的单一 stub/执行顺序与 P1 的可达 CFG 已闭合（run `47772387779` @ `757e2e6f`：`verdict=checked`、`vendor_indirect=[]`、direct call 唯一 `0x23dd0`）；direct 分支的 TOC 读取改为直接 `mmc_bread()`，非 direct 分支仍保留 `blk_dread()`。P2 host binding 已通过：项目 32 KiB BL33 shim 作为 TOC `u-boot` item，entry/vector/offset/SHA 契约与变异测试见 run `47773650414` @ `f4d19c21`；stock TOC1 包中的 `u-boot` item 已被项目 payload 替换并再次通过检查（run `47774957716` @ `d38ae483`）。direct 路径决定跳过 vendor `baseos_stamp_fdt()`，payload 身份由 binding manifest 承担；B 阶段若需设备树再单独引入。项目 LK payload 与 entry/vector 绑定、watchdog/reset recovery 和 DRAM owner 尚未闭合。当前没有可安装镜像。A 阶段仍以最小 LK 可诊断入口、可靠回退与重复启动为验收，不扩展成完整 runtime。



**历史证据范围：** 以下 host 与实机记录均来自旧的 stock SPL → vendor BL31 → BL33 handoff 链。它们证明旧链曾执行到 BL33，但不证明当前评估的 SPL bypass-BL31 候选；旧链的 P1 owner 结论仍为 `incomplete`。

已闭合的 host 证据：
- 最小 LK 链接回归：ELF32/ARM，entry `0x4a000000`；当前 UART-enabled raw 为 6,420 B；`_end=0x4a00393c`；8 KiB 初始栈为 `[0x4a001918,0x4a003918)`。
- H700 minimal LK link regression run [#46561793567](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561793567) @ `321d290219f8020610ade2e098eafb19342b20ea` 通过。Unicorn 合成 UART0 模型执行 `_start → lk_bl33_entry → kmain → h700_minimal_boot → _dputs → platform_halt`，捕获 `H700_MINIMAL_LK_ENTRY\n`；这只证明软件路径。
- native / SPL / capsule / 整卡候选配对：`h700-uart-native-reproduction` run [#46561380945](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561380945) @ `d7c8d874a32e4e7601221c3560ad06b4e20991b9` success，artifact #15446063411。候选镜像 1,498,415,104 B，SHA-256 `88d6ec7501379c6caa769a20dcc60047065154481a70f38ff842e228536b8918`；压缩镜像 SHA-256 `6cbcc52dd830ba12c127eb13b4e39fc19911caa721888fc32fbaae8dcd5d4cd2`。readback 五项全 true，源镜像未变化。
- 候选只变更 LBA16 capsule 与 p4 + 40 MiB firmware 对应区域；这不是可启动性或安全资格证明。
- **板级观测路径：** RG34XX MB V0.2 的 P3 = PH0 / UART0 TX，已由多次冷启动、receive-only 适配器被动采集确认。
- **实机首次执行（2026-12-01 19:30，已完成）：** 候选卡冷启动后，P3 在 `+5.844 s` 读到 `H700_MINIMAL_LK_ENTRY`，与 BL31 末行 `Next image spsr = 0x1d3` 同块到达；marker 以 LF 结尾而 BL31 每行以 CRLF 结尾，字节级证明是 LK 自己的 writer，不是 stock 输出重放。**BL33 入口 UART0 至少可写首字节，已由硅片证实。** 但同一采集在 `+22.625 s`（marker 后静默 16.781 s）出现 stock `BOOT0` 重新启动，并完整走到 `rg34xx login:`；即候选未保有启动权，SoC 在 marker 之后发生了复位/重入。该次判定为 `PASS_WITH_FALLBACK_BOOT`，**不是干净 PASS**。
- **实机第二次冷启动（2026-12-01 19:51，同一张卡未重写）：** 前 450 字节与第一次逐字节一致，第 450 字节处直接接内核 banner，**无 marker、无 BOOT0**，判定 `STOCK_DISPATCH_ATTEMPT_CONSUMED`。说明 SPL/BL31 路径确定，但该卡已按 stock 分派。（更正于 2026-12-02：当时归因为「capsule 一次性 / attempt pair 已提交」，该归因已作废；实测机制是 stock 启动时 `/usr/sbin/baseos-update` 把 pinned loader 写回，见 §4。证据与字节边界见 [journal/2026-12-01.md](journal/2026-12-01.md)。）
- **诊断块实机捕获（2026-12-02 08:47，镜像 `91e08006…`，COM6）：** marker 之后完整输出 `H700_DIAG_BEGIN … H700_DIAG_END`，无截断；`DIAG_WDT_MODE=0x000000b1`（bit0=1，看门狗在 BL33 入口仍 armed）、`DIAG_SELF0=0xea000407`（镜像自身首字，装载位置正确）、`DIAG_SYSCFG=0x00003b02`（最危险的 SYS_CFG 读未卡死）、`DIAG_DRAM0=0xffd6dfef`（DRAM 可读，值本身无语义）。marker 后静默 16.756 s 后 stock BOOT0 重启，`+32.701 s` 到达 `rg34xx login:`，判定 `PASS_WITH_FALLBACK_BOOT`（采集 112,933 B / 260 chunk）。结论：16.7 s 复位**就是** capsule 布防的看门狗，已从 BL33 侧正向确认；启动权仍未取得。

因此可以表述为：**候选 LK 已在实机执行并成功出字（A 的入口观测点达成）**；但不得表述为「候选已接管启动」或「A 已闭合」，因为同一采集后半段是 stock 链重新启动到 login。

**看门狗寄存器解释（2026-12-02 源码/手册交叉核对）：** `WDT_CTRL`（本项目物理地址 `0x030090b0`）是重启触发寄存器：`[12:1]` 写入密钥 `0xA57`，bit 0 为 W1S restart；单次喂狗写值为 `0x000014af`。因此实测 `DIAG_WDT_CTRL=0` **不能**解读为 watchdog 未启用。`WDT_CFG=1` 表示 watchdog 超时动作是复位整个系统；`WDT_MODE=0xb1` 中 bit 0 表示已启用，`[7:4]=0xb` 对应 16 s 档。P0 不得改写 CFG/MODE，也不得对 CTRL 做读改写。依据：[Allwinner T5 Series User Manual v1.3, §3.6.6.11–13](https://dl.linux-sunxi.org/T507/Allwinner_T5_Series_User_Manual-v1.3.pdf) 与 [Linux sunxi watchdog driver](https://github.com/torvalds/linux/blob/master/drivers/watchdog/sunxi_wdt.c)；具体重启值还须在新 P0 硅片试验中验证，host test 只验证本项目发出的地址和值。

## 4. 未闭合阻断项

### 原 BL31 handoff 路线的硬阻断：BL33 槽硅片侧内存所有权与生命周期

> **路线边界（2026-12-07）：** 以下 owner 审计仍然阻断“继续让 vendor BL31 参与并使用该 32 KiB extent”的旧路线。当前优先评估 SPL 直启以跳过 BL31；这只消除 BL31 这一特定 owner，不能自动批准其它 CPU、DMA/IOMMU、secure-world 或第二级窗口。

- 候选使用 `[0x4a000000,0x4a008000)` 的 32 KiB loader extent；该范围不是通用 RAM 分配区。
- 匹配 BL31 的静态 / 合成 trace 在 first ERET 前记录 47,799 次 CPU DRAM data accesses，均位于 `[0x48000000,0x49000000)`，候选槽为 0 read / 0 write。
- 该结果不覆盖 DMA、其他 bus master、secure-world、cache alias、secondary CPU、动态地址或 silicon 差异；**不能批准槽位使用**。
- **BL31 / DMA 边界补充（2026-12-02）：** 匹配 monitor（107,216 B；SHA-256 `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`）的主入口路径存在一条可达写入：PC `0x48002cc0` → DMA_SEC `0x03002020`，值 `0x00000fff`。这只表示 DMA 通道安全归属配置，不表示通道已启用、取得 descriptor 或发生 DRAM transfer。全镜像启发式扫描在 DMA channel register 区间 `[0x03002100,0x03002500)` 未解码到候选，但其寄存器跟踪不是完整 CFG，不能排除间接访问、其他 master 或 secure-world 活动。详细证据见 [reports/minimal-bl33-bl31-memory-audit-20261130/README.md](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/minimal-bl33-bl31-memory-audit-20261130/README.md) 与 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。


- **DMA / IOMMU map 纠偏（2026-12-02）：** H700-family `sun50iw9p1.dtsi` 声明 `allwinner,sun50i-dma` 的 aperture 为 `0x03002000..0x03002fff`，但没有声明 DMA channel 数量；同一设备树还有 IOMMU `0x030f0000`，且 VE 节点引用它。新 inventory 已确认 Linux 阶段启用并绑定 DMA/IOMMU 驱动，但 family driver 仍未与内核 Build ID 精确匹配。既有 `[0x03002100,0x03002500)` 静态扫描只是有界候选范围，不能等价为“全部 DMA channel / IOMMU master 已排除”。剩余静态审计应集中在匹配 BL31/SPL 对 enable、descriptor、IOMMU context 和提交路径的可证写入；详见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。
- **P0 v3 的 P1 相关新增证据（2026-12-02）：** 实机运行时捕获 `DIAG_SP=0x4a003edc`，位于活动槽内；CPU0 BL33 连续输出 47 条心跳，覆盖 **159.674 s**，无 stock 回退标记。这证明该次运行中活动 CPU0 代码/栈路径持续可用，但不是总线访问跟踪，不证明槽位排他所有权或最大栈深。具体证据见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md) 与 reports 分支 `reports/p0-wdt-heartbeat-v3-20261202/`。
- **P1 owner 状态仍未闭合：** CPU1–CPU3 的交接/运行状态未知；DMA_SEC 的配置写入不等于 DMA 已启动，也不排除其他 DMA；secure-world 与异步访问仍未观察。P0 的 159.674 s 运行样本不改变这些 UNKNOWN。
- **CPUCFG / PSCI whole-image cross-check（2026-12-02，CI #591/#614）：** matched BL31 首次入口 CPUCFG 路径是 CPU0 mode selection（依据 VER_REG 选择 `0x09010010` 或 `0x08100020`）；副核启动存在 request-driven `affinst_on` / CPU_ON callback `0x4800254c → 0x48002d78`。另一个非入口可达路径已对到标准 `PSCI_AFFINITY_INFO` SMC64 FID `0xC4000004`：有效请求可进入 `0x48002eb8` helper，轮询 `C0_CPU_STATUS` 并对 `DBG_REG0`、`AON_CLAMP`、`C0_RST_CTRL` 及三个 per-core word 执行读改写/条件写入。因此该 AFFINITY_INFO 实现不是被动寄存器查询，禁止把它当作安全探针调用。#614 固定了 FID dispatch、参数 remap、Aff0 及完整 helper（`0x48002eb8–0x48002f98`）；这仍是 callable SMC 路径，不证明初始 BL33 handoff 时已执行。CPU1–CPU3 在 BL33 entry 继续为 UNKNOWN；详见 [single-core startup audit](h700-a53-single-core-startup-audit.md)。

- **DMA/IOMMU matched-BL31 候选扫描更新（2026-12-02）：** 主机 workflow [#586](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46827522608) 成功；扩展扫描覆盖 IOMMU aperture `0x030f0000–0x03100000`。对固定 monitor SHA `676bc020…`，DMA channel 16-channel family window 候选 0、IOMMU aperture/control 候选 0；该扫描直接识别的外设地址候选中有 primary-entry-reachable `DMA_SEC` 写 PC `0x48002cc0`。**范围限制：**该扫描没有跨函数传播 helper 参数中的动态寄存器基址，因此不能把其结果解释为“BL31 完全没有其他 DMA 控制器寄存器写入”；后续 CI #624 对 PSCI callback 动态基址路径另行审计，发现 DMA_IRQ_EN(0/1) 写入。静态候选反汇编不是物理总线活动或引擎禁用证明。
\n- **DMA IRQ_EN 动态基址 PSCI 回调审计（2026-12-02，CI #624/#626 通过）：** matched BL31 的 `pwr_domain_off` / `pwr_domain_suspend` 回调把 `0x03002000` 传给 `0x48002a04`，对偏移 `+0` 做读改写；`pwr_domain_on_finish` 经 `0x480029e8` 写 `+4=0xff`、`+0=0x1e9`；`pwr_domain_suspend_finish` 经 `0x48002b24` 先临时清 `+0`，之后写 `+4=0xf0`、`+0=0x0b`。H700-family 驱动将 `base+0/+4` 定义为 `DMA_IRQ_EN(0/1)`；这些路径在审计窗口内没有 `DMA_ENABLE` 或 `DMA_LLI_ADDR` 写入，因此证明的是 PSCI 电源状态路径的 IRQ_EN 配置，不是通道启动或 DMA transfer。它们不是 BL31 初始入口路径，未证明在初始 BL33 handoff 执行。该审计纠正了 #591 全镜像直接地址扫描对跨函数动态基址的覆盖盲点；详见 [报告](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/p1-psci-dma-irq-config-audit-20261202/README.md) 与 [machine-readable JSON](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/p1-psci-dma-irq-config-audit-20261202/dma-irq-paths.json)。
- **PSCI GIC/CCU reinitialization cross-check（2026-12-02，host-only，CI #640/#642/#646 通过）：** matched BL31 的 `pwr_domain_suspend_finish`（仅 state=2 且 Aff0=0）经 `0x48002bd0 → 0x48002a1c` 对 H700-family GIC distributor `0x03021000` 做 reinitialization：先 disable GICD、读 TYPER，再配置 Group/Config/Priority/Target，清 IRQ 32–159 的 enable/active 状态，最后写 `GICD_CTLR=3`。另一路 `pwr_domain_on_finish` 调用 `0x48002b9c`：向 CPUX/CCU aperture `0x03001000` 内 `+0x80` 写 `0xffffffff`（family layout reserved gap）；随后向 `+0x400..+0x41c` 连续写 8 个 `0xa0a0a0a0`，其中第一笔 `+0x400` 在公开 sun50iw9 U-Boot/SPL layout 中命名为 `PLL1_TUN`（PLL1/CPUX tuning），后七笔 `+0x404..+0x41c` 属于 family layout reserved 区。`+0x80` 也位于 family layout reserved gap。来源：[U-Boot clock_sun50iw9.h](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/u-boot-2018/arch/arm/include/asm/arch-sunxi/clock_sun50iw9.h) / [SPL arch/clock.h](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/spl/include/arch/clock.h)。这是 family layout 交叉证据，不是 RG34XX 精确 monitor/silicon 匹配；对应 family `clock_sun50iw9.c` 未发现 `pll1_tun` 编程引用；公开 U-Boot/SPL 结构只给出寄存器名和 reserved 布局，没有可用 bit mask。故 `0xa0a0a0a0` 对 PLL1 的实际影响、reserved word 硬件行为仍 UNKNOWN。不能把这些写入误标为 DMA channel 操作。两条均为 request-driven PSCI callback，没有初始 BL33 handoff 执行证据。报告：[GIC/CCU audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/p1-psci-gic-ccu-reinit-audit-20261202/README.md)，JSON 同目录 `gic-ccu-reinit.json`，CI [#640](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46868736199) / [#642](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46870030511) / [#646](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46871415330)，来源语义缺口核验 artifact [#15597238301](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46871415330/artifacts/15597238301)。`H700_MEMORY_LAYOUT_APPROVED=false`、CPU1–CPU3 UNKNOWN 和禁止 canary 的闸门不变。
- **BL31 全镜像 BL33 槽引用审计（2026-12-02）：** workflow [#591](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46840179359) 对匹配 monitor（107,216 B，SHA-256 `676bc020…`）执行所有 4-byte 对齐重叠 AArch64 解码窗口扫描，将活动 `[0x4a000000,0x4a008000)` 与其余名义槽 `[0x4a008000,0x4a100000)` 分开统计。两段分别均为 **0 个 decoded memory-operation candidates**；活动 32 KiB extent 为 0 个 raw-word-value candidates，其余槽位有 2 个 raw-word-value candidates，逐条解码均为 `EOR`（`0x48003fdc` / `0x480162b8`），不是内存引用，后一条位于入口可达指令流。扫描器已用合成读写及 EOR 向量回归，CI 全部通过。该扫描是重叠解码 + 窗口局部常量跟踪，不是完整 CFG；它只降低匹配 BL31 中显式直接内存引用的候选，不排除间接地址、动态调用、其他 stage、DMA/IOMMU 总线流量或 secure-world。不得据此批准槽位或 canary。报告产物：[#15583387827](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46840179359)。
- **DMA family driver 来源交叉核对：** H700-family `CONFIG_ARCH_SUN50IW9` vendor driver 将 `NR_MAX_CHAN` 定为 16，stride 为 `0x40`，channel offsets 为 `0x100..0x11c`；因此扫描范围覆盖该家族驱动模型的 16 个 channel block。RG34XX 已采集的 Linux 是 `4.9.170 #19`、FDT compatible 为 `arm,sun50iw9p1`；2026-12-02 inventory 已确认 `CONFIG_DMA_SUNXI=y` / `CONFIG_SUNXI_IOMMU=y` 且 sysfs 实际绑定 `sunxi_dmac` / `sunxi-iommu`。因此 Linux 阶段配置与绑定已确认；仍未恢复精确 kernel source commit，也未证明公开 family driver 与该 Build ID 的实现逐字节一致。
- **IOMMU owner 仍然未知：** 同一 family DTS/driver 显示 IOMMU 控制器与 DE/DI/VE_R/VE/CSI/G2D 等 master ID，但不是当前启动时的 enable/bypass/TTB 值，也不证明存在对 BL33 槽的访问。继续保留 UNKNOWN。

- **RG34XX exact kernel build identity（2026-12-02）：运行内核为 Linux `4.9.170 #19`（构建时间 `2026-05-26`），live FDT compatible 为 `arm,sun50iw9p1`；从 `/sys/kernel/notes` 的 GNU `NT_GNU_BUILD_ID` 解出 linked-kernel build ID `a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68`（notes SHA-256 `6065c1a7…`）。这锁定了内核二进制身份，但不反推出 source commit。
- **2026-12-02 第二轮 root-ADB 只读 inventory 已完成：** [报告](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-inventory-20261202/README.md)，报告提交 `22f03a444f3b7f120f3e315ba34476a33060ab9c`，采集基于活动分支 `865fca47`。Boot0 primary/secondary、TOC1 与四个 TOC1 组件、GNU build ID、磁盘容量和 MemTotal 均与 2026-11-22 样本一致；证明 stock 启动链指纹稳定、采集链可重复。
- **Boot0 secondary hash 范围澄清：** 两次对照中的 secondary raw capture 均为 128 KiB，完整读回 SHA-256 为 `5f143679e0d2c5293d22fee47a47ea6c17120c7a19e6007247c8b13710aa5ef9`；Boot0 头部声明的有效 eGON 镜像长度为 64 KiB，其有效镜像 SHA-256 为 `4701a85e4db7e8339b91b92f691a83cc954ec63a09369087c2e41d80eafa9f5d`。两种长度/哈希均在 2026-11-22 与 2026-12-02 对应采集中一致。reports README 中的 `4701…` 应理解为 64 KiB 有效 eGON 镜像哈希，不是 128 KiB raw capture 哈希；不影响启动链未漂移结论。
- 本机采集到的过滤配置明确包含 `CONFIG_DMA_SUNXI=y`、`CONFIG_IOMMU_API=y`、`CONFIG_IOMMU_DMA=y`、`CONFIG_SUNXI_IOMMU=y`、`CONFIG_TEE=y`、`CONFIG_OPTEE=y`、`CONFIG_ARM_PSCI_FW=y`。sysfs 显示 DMA platform device `3002000.dma-controller` 已绑定 `sunxi_dmac`，IOMMU `30f0000.iommu` 已绑定 `sunxi-iommu`；显示引擎状态为 `iommu[1]`，IOMMU aperture `0x030f0000–0x030f0fff` 在 Linux 时被 `/iommu@030f0000` 占用。**结论只限 Linux 驱动接管后的时间点**，不回推 BL33 入口的 channel/descriptor/context 状态，也不证明这些 master 曾访问 BL33 extent。
- CPU0–CPU3 在 Linux 样本中全部 online，CPUFreq policy 覆盖四核、驱动为 `cpufreq-dt`，频率表为 480 MHz–1.512 GHz；这不证明 BL33 handoff 时副核状态，也不构成 LK DVFS/电压 OPP 许可。SID speed cell 原始值 `0x6c00` 不匹配 pinned vendor literal set，故 OPP 仍 `not_approved`；不可将 Linux 暴露的频率列表直接用于裸机调频。
- PFN `0x40000` 对应页在本轮仅分类为 `NO_MAPPING_OBSERVED_AT_SAMPLE`，但 gate 仍是 `BLOCKED_OWNERSHIP_NOT_PROVEN`；CMA debugfs 未导出物理基址，CMA 地址本轮 UNKNOWN。未进行 MMIO、`/dev/mem`、SMC/PSCI、寄存器写入、介质写入或 payload execution；所有硬件 gate 保持 false。
- Exact stock kernel source revision 仍未匹配。KNULLI 的 RG34XX 开发说明指出 Anbernic 未公开该设备的 kernel/U-Boot 源码，公开 `qiaoweibiao/T507_Kernel` 只能作为 H700-family reference，不能冒充本机精确源码。旧报告中的 build ID 解析记录：[2026-11-28 kernel-build-id.json](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-inventory-20261128-2356-bootfmt/kernel-build-id.json)。
- **Family driver 的具体提交路径（源码仍属 family reference）：** 该 family DMA driver 将 `CONFIG_ARCH_SUN50IW9` 配置为 16 个 channel，stride `0x40`；提交描述符时先写 LLI 地址再写 channel ENABLE/START。`CONFIG_SUNXI_SMC` 路径还可能经 SMC 写 DMA security attribution。family IOMMU driver 通过 OF setup 注册 bus IOMMU ops，并在 probe 时映射寄存器、启用 clock。2026-12-02 新 inventory 已确认目标 Linux 过滤 config 含 `CONFIG_DMA_SUNXI=y` / `CONFIG_SUNXI_IOMMU=y`，且 sysfs 实际绑定 `sunxi_dmac` / `sunxi-iommu`；因此 Linux 阶段的驱动注册/绑定不再是假设。**但 family driver 源码仍未与目标 build ID 精确匹配**，也没有目标 BL33/BL31 阶段的 channel ENABLE/LLI/context 或提交状态，不能推断是否访问过 loader extent。尤其不能把 family DMA_SEC `0xff` 与 matched BL31 的 `0x00000fff` 视作相同位域/语义。
- **Native SPL 的 MMC DMA 线索已缩小（2026-12-02，source-only）：** BaseOS pinned `native-boot.c` 的 `read_polled()` 以 `blk_dread()` 读取 firmware package 与 Android image。BaseOS source pin `cbe253a43f46cf551cc9a6c79a84015bde3686cf` 同时固定 U-Boot v2026.10 archive SHA `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`。该 tag 的 `MMC_SUNXI` 在 `ARCH_SUNXI` 下默认 y，`drivers/mmc/Makefile` 将它编译为 `sunxi_mmc.o`；`sunxi_mmc_send_cmd_common()` 的数据通路调用 `mmc_trans_data_by_cpu()`，设置 `SUNXI_MMC_GCTRL_ACCESS_BY_AHB`，再由 CPU 在 buffer 与 FIFO 间搬运数据，不提交 system-DMA LLI。故在该 pinned sunxi-MMC 路径下，native SPL 的 SD 数据搬运不是外部 DMA channel submit。边界：这只排除这条 MMC transfer 实现，不覆盖 `sunxi_board_init()` 其他 helper、显示/VE/DE、其他外设或 secure-world；也不是物理总线 trace。详见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。
  另对只读采集的 stock clean-cold Boot0/SPL2 二进制进行独立 AArch64 反汇编（它不是项目构建的 BaseOS native SPL payload）：SPL2 组件 SHA-256 `cdfc6d48…`，MMC 控制器基址 `0x04020000`；`0x29f20/0x29f2c` 与 `0x29f54/0x29f58` 分别显示 caller buffer ↔ MMC FIFO 的 CPU `ldr/str`，该传输例程未提交 system-DMA LLI。报告：[captured SPL2 MMC PIO audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-spl2-mmc-pio-20261202/README.md)。这只交叉验证该 MMC 例程，不排除其他 SPL helper / master / BL31 / secure-world；P1 保持 UNKNOWN。
- **新的 Linux-time 只读采集器已加入：** `scripts/collect-rg34xx-readonly-inventory.sh` 的 `kernel-driver-provenance.txt` 区段现在收集 DMA/IOMMU/CPUCFG/CPUSCFG/PSCI config、platform device/driver symlink、模块名和已有 dmesg 线索；只读 `/proc`、`/sys`、`dmesg`，不访问 `/dev/mem`，不映射 MMIO，不调用 SMC/PSCI，也不写寄存器。此采集可补足本机 Linux build/binding 证据，但时间点在 Linux 已启动之后，**不能回推 BL33 入口状态**。`H700_MEMORY_LAYOUT_APPROVED` 仍为 false。

- **P1 停止条件：** 当前 matched-BL31 CPU trace + 静态 DMA 候选扫描已达到其声明的 host 证据边界；重复相同扫描不会闭合硅片 DMA/secure owner。不得向活动 32 KiB loader 槽写 canary。只在出现新的、可直接回答具体 owner/consumer 生命周期问题的证据，或另行批准一个与代码/栈/BSS 完全隔离的 scratch window 后，再推进 P1。
- 另外，`[0x40000000,0x40000140)` 的 PFN 0x40000 在 2026-11-27 曾采样为 active anonymous mapped page，2026-12-01 同一 PFN 采样为 `REFERENCED|UPTODATE|LRU`、mapcount 0（anon 映射已不在）；`0x60000000` 的 PFN 0x60000 首次取得元数据，flags 为 `BUDDY` 但 mapcount 读回 `0xffffffffffffff81`，decoder 判为 `INCONSISTENT_OR_RACY_KPAGE_METADATA`；两个窗口都落在 `40000000-7fffffff : System RAM` 内（`Kernel code` 自 0x40080000 起）。`[0x7ec00000,0x7fc00000)` 的 16 MiB reservation owner 仍未知。三次采样状态互不一致本身即说明该页状态逐次变化，任何一次快照都不能当作所有权结论；均不得释放或复用。
- 详细证据和范围见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。

### A 已闭合（首字节范围）：BL33 入口 UART0 可写

P3/PH0/TX 板级路径、最小 LK synthetic UART writer、以及 **2026-12-01 实机首次执行** 均已验证：LK 在 BL33 入口立即输出了 `H700_MINIMAL_LK_ENTRY`。**范围边界：**只证明入口处 UART0 可写且能出完整一行；不证明 APB2/UART clock 在更长运行时内的连续性、SPC/fuse 权限、或 writer 之外任何重置/改 pinmux/改 clock 的合法性。writer 仍不得自行重置 UART、改 pinmux 或改 clock/security 配置。详见 [first-boot plan](h700-minimal-lk-first-boot-plan.md)。

### A 未闭合：候选不保有启动权；复位源已确认，卡被 stock 侧回写

（更正于 2026-12-02：本节原结论为「capsule 是持久一次性状态机，`attempt_commit()` 写 RTC GP14/GP15，需靠断电/断电池/写寄存器清除」，该结论**已作废**，不要再用它推理。）

**现象（未变）：** 第二次冷启动（2026-12-01 19:51，同一张卡、未重写）与第一次相比前 450 字节逐字节一致（SPL banner → `DRAM: 1024 MiB` → BL3-1 全部 9 行），分岔正好落在原 marker 位置——那里直接是内核 banner，**无 marker、无 BOOT0**，最终到 `rg34xx login:`。

**真实机制（有源码 + 设备证据）：**

- 每次 **stock** 启动都会跑 `/usr/sbin/baseos-update`（rcS 的 `baseos-update boot-check`）。当卡上的 fast loader 与已安装代际不匹配时，它把当前 blob 备份到 `/data/boot-native-v1/{primary,firmware}-before.bin`，然后把 **pinned capsule body + header 与 pinned firmware 写回卡上**，日志记 `installed` / `attempts` 计数。
- `GP14/GP15` 不是 attempt 状态，而是该回写过程持有的**瞬态互锁**：实测为 `stock latch held (f7bed1c8 42535031)`，其中 `42535031` 就是 ASCII `BSP1`，写卡结束后清除。
- 因此候选只活**一次**启动，且重写同一张卡即可恢复 marker；RTC retention、备用电池与此无关。
- **复位源已在 BL33 侧正向确认（2026-12-02）：** 诊断块读到 `DIAG_WDT_MODE=0x000000b1`（bit0=1，看门狗在入口仍 armed），marker 后静默 16.756 s 后 stock BOOT0 重启——`h700_minimal_boot()` 结束于 `platform_halt()`，无人喂狗，capsule 布防的看门狗复位 SoC。这不是 fault，也不是数据 abort。
- 佐证见 [handoff-2026-12-01-diag-lk.md](handoff-2026-12-01-diag-lk.md) §1/§5 与 [journal/2026-12-01.md](journal/2026-12-01.md) 21:25、21:42 两条。

**明确禁止：** 不要为「复位尝试状态」拔主电池、不要写任何 RTC/GP 寄存器。这两件事在本项目里没有正当用途。

### B 风险：secondary CPU 状态

CPU1–CPU3 在初始 BL31→BL33 handoff 时被保持 reset/park 目前只是静态证据支持的 PROBABLE，不是硅片验证。Linux-time CPU reset/status/RVBAR 读取器和 host tests 已存在，**2026-12-01 已在设备上试过并失败**：该 BaseOS 镜像无 python3，且 `dd` 对 `0x03000024`、`0x09010000`、`0x09010040`、`0x05000000` 全部返回 `Bad address`（EFAULT），即该 4.9.170 内核对非 System RAM 物理页的 `/dev/mem` 访问一律被拒——**补装 python3 也不会改变结果**。这类采样即使成功也不能回推 pre-BL33 状态。它不阻挡单核最小 A，但必须在开放 B 运行时前解决，路径只剩可信早期启动捕获或已审查的只读内核驱动。详见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。

## 5. 安全门

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false   (全局门；见下方一次性授权记录)
hardware_applied            = 11        (截至 2026-12-03 已核对；2026-12-04 之后的 P3/P4 设备尝试见对应 journal，尚未并入累计计数，因此 11 不是截至 2026-12-06 的总数)
```

**一次性执行授权（已消费，`2026-12-01 19:30`）：** 用户授权对 SHA-256 `88d6ec7501379c6caa769a20dcc60047065154481a70f38ff842e228536b8918` 的候选镜像执行**一次**冷启动，范围仅限该镜像、该次上电、`GND→P1 + RXD→P3 + TXD 悬空` 的 receive-only 观测。该授权已随这次运行消费完毕，**不延续到第二次冷启动、不延续到任何其他镜像**。全局 `payload_execution_authorized` 仍为 false。

**一次性执行授权（已消费，`2026-12-02 08:47`）：** 用户对 SHA-256 `91e08006d9f1bd84667041b338339b7522c22ba588ad5bacf396daf5e9595e4b`（诊断 LK 版）的候选镜像授权写卡并冷启动一次，观测方式同为 receive-only（COM6 / 115200 8N1 / TXD 悬空）。同样**不延续**：再次上机需要新的授权，且该卡已被 `baseos-update` 还原为 pinned。

Host Artifact Gate 已闭合；memory ownership gate 未闭合；BL33 入口 UART0 可写已由 2026-12-01 执行证实（首字节范围）；marker 之后的复位机制已于 2026-12-02 由诊断块确认为 capsule watchdog。仍未闭合的是**启动权**：LK 在 BL33 入口能出字，但 32 KiB 槽位所有权未经批准，且候选在一次 watchdog 复位后被 stock 链接管。

**一次性执行授权（已消费，`2026-12-02 10:03 +08` 授予、`10:37` 执行，未通过）：** 用户授权对 SHA-256 `4935c4e512af62cbebc29669beef44385f61eb594eb3406bafe37b5e077121c6`（P0 watchdog 8-feed / 750,000,000-iteration delay）的测试镜像，使用专用可牺牲 TF 卡在 RG34XX 非 SP 上执行**一次**冷启动；范围仅限此镜像/此卡/这次上电及 receive-only UART 观测（GND→P1、RXD→P3、TXD 悬空、115200 8N1、最长 120 秒）。这次授权已随运行消费：只出现 1 条心跳，判读 `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8），证据在 reports 分支 `reports/p0-wdt-heartbeat-20261202/`。**不延续**到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 寄存器写入或任何额外硬件探测。全局 `payload_execution_authorized` 仍为 false。

**一次性实机验证授权（已消费且通过，`2026-12-02 14:17 +08` 执行 —— P0 完成）：** 用户授权对 P0 v3 整卡候选 SHA-256 `9733a8611e9e9a657ccb95583ce1ea542e8d250cc404cc51aa4c8d29334a0698`（1,498,415,104 B，48 feeds × 4,000,000）执行一次 RG34XX **非 SP** 冷启动。写卡按「`mountvol /N` → `diskpart clean` → 整盘写入 → 写完立刻 `Set-Disk -IsReadOnly $true`」执行，耗时 95.4 s、零重试；整盘读回两次（第二次在安全软件挂载 FAT32 boot 分区之后）均为同一 SHA，逐字节匹配后才上电。观测仅限 receive-only UART：GND→P1、RXD→P3、TXD 悬空、115200 8N1、180 秒；确认采集启动后由操作者手动上电一次。结果：心跳 `0x00000001`–`0x0000002f` **连续 47 条**，从 `+16.962 s` 到 `+176.636 s`，间隔 3.429–3.522 s，**LK marker 之后无任何 stock 标记**；判读 `PASS_P0_FEED_EXTENDS_WINDOW`（exit 9，截断档），boot verdict `PASS_MINIMAL_LK_ENTRY`。**该授权已随运行消费，不延续**到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 写入或任何额外探测；此授权不批准 BL33 槽位所有权，也不改变 `bootable/installable/hardware_qualified/H700_MEMORY_LAYOUT_APPROVED` 与全局 `payload_execution_authorized`。

**一次性实机验证授权（已消费，`2026-12-02 13:25` 执行，未通过）：** 用户授权对 P0 v2 整卡候选 SHA-256 `0279d25daabcc19edfae0de511bf0c3955999d29141e466035a1c792faa22003`（1,498,415,104 B）执行一次 RG34XX **非 SP** 冷启动。写卡后整盘前 1,498,415,104 B 读回 SHA-256 精确匹配（写入耗时 95.2 s、零重试）后才上电。观测仅限 receive-only UART：GND→P1、RXD→P3、TXD 悬空、115200 8N1、120 秒；采集确认启动后由操作者手动上电一次。结果：`H700_WDT_HEARTBEAT=0x00000001` 在 `+26.724 s`，静默 16.774 s，stock BOOT0 `+43.498 s`，`rg34xx login:` `+50.995 s`，判读 `PASS_WITH_FALLBACK_BOOT` + `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8），**仍是 1/8 心跳**。该授权已随运行消费，**不延续**到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 寄存器写入或任何额外硬件探测。此授权不批准 BL33 槽位所有权、不打开全局 `payload_execution_authorized`，也不改变 `bootable/installable/hardware_qualified/H700_MEMORY_LAYOUT_APPROVED`。 用户授权对 P0 v2 整卡候选 SHA-256 `0279d25daabcc19edfae0de511bf0c3955999d29141e466035a1c792faa22003`（1,498,415,104 B）执行一次 RG34XX **非 SP** 冷启动。写卡后整盘前 1,498,415,104 B 读回 SHA-256 精确匹配（写入耗时 95.2 s、零重试）后才上电。观测仅限 receive-only UART：GND→P1、RXD→P3、TXD 悬空、115200 8N1、120 秒；采集确认启动后由操作者手动上电一次。结果：`H700_WDT_HEARTBEAT=0x00000001` 在 `+26.724 s`，静默 16.774 s，stock BOOT0 `+43.498 s`，`rg34xx login:` `+50.995 s`，判读 `PASS_WITH_FALLBACK_BOOT` + `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8），**仍是 1/8 心跳**。该授权已随运行消费，**不延续**到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 寄存器写入或任何额外硬件探测。此授权不批准 BL33 槽位所有权、不打开全局 `payload_execution_authorized`，也不改变 `bootable/installable/hardware_qualified/H700_MEMORY_LAYOUT_APPROVED`。


**禁止推断：** host build / link / Unicorn / synthetic MMIO / Linux-time PFN 快照均不能证明硅片内存 ownership。任何后续候选启动测试都必须针对精确 artifact、介质、观测线路、恢复方案重新 preflight，并另行取得对应的明确授权。

## 6. 当前工作边界与下一步

**当前状态（2026-12-07）：** Milestone A 进行中，B/C 未开始。BL31 B2 仍 `incomplete`。P0（单一 ERET stub、执行顺序）、P1（`_start` 到 direct call 的可达 CFG、唯一性、无 handoff 相关间接边）与 P2（host payload binding、stock TOC1 item 替换）已闭合；P3 的 watchdog reload 前置条件已加入状态机并通过 CI（`measured` 仍 false），direct map 已补 `toc-package` 并在 direct 分支显式跳过 dtbo/dtb 复制；memory checker 仍因其他 unknown/image-relative 区域保持 `INCOMPLETE`，memory owner 与 recovery 仍未闭合；`h700_boot_seq_reset()` 已覆盖提交前/后复位均回到 IDLE、不自动恢复，但 attempt pair、vendor_resume 与 stock fallback 仍未在 direct 路径上验证；静态 stage map 已汇总 Boot0/SPL/SPL2/BL33/TOC/second-stage，boot0-code confidence 仍为 unknown，checker 保持 `INCOMPLETE`；`h700_recovery_policy` 已覆盖 attempt 预算、提交后复位、generation mismatch、stock fallback 与 vendor_resume 拒绝，真实 stock fallback 触发仍未验证。P5 已记录设备 MMC 身份（kernel `4.9.170 #19`、build ID `a1d211f8…`、`sunxi-mmc v3.35 2019-12-11 14:29`、controller `0x04020000`）；精确源码未匹配，checker 保持 `INCOMPLETE`、DMA 禁用。SCR=0x31、A32 entry ledger/prologue 已完成 host/source 部分，尚未集成到项目 LK payload。4 MiB FAT32 loader host 集成通过；PIO 性能目标未达成。详见 [最新审计与实施方案](h700-latest-audit-implementation-plan-20261207.md)。

### P1 当前边界

- 原 BL31 B1/B2 已完成到当前静态分析边界：1,849 reachable、0 已识别 extent findings、1 getter、5 间接边 unknown、0 decode gaps；整体 incomplete。停止重复同类扫描。
- SPL direct 是替代 handoff 路线，只排除该次启动中的 vendor BL31；不会自动排除其他 CPU、DMA/IOMMU 或 bus masters。
- 真实 TOC vendor-handoff SPL build 成功：#27 / run 47763807147 @ 924a8134ac687a20f0d81322647c9da69d068b54，产出 49,152 B SPL raw、ELF、map、audit evidence。ELF entry 0x20060、allocated span 45,608 B、BSS 0x30000..0x306c0。
- 当前 audit 已从 entry 建可达 CFG：`baseos_vendor_handoff` 可达、direct call 唯一（`0x23dd0`）、vendor 内无未解析间接边；direct 分支 TOC 读取为直接 `mmc_bread()`，非 direct 分支仍用 `blk_dread()`。run `47772387779` @ `757e2e6f` 为 `verdict=checked`；`mmc_bread` 内部实现不在 CFG 范围。
- 当前 patch 只覆盖 TOC vendor-handoff.c，在 found==13 后立即 ERET，早于原 vendor header/FDT/watchdog 末段操作；native-boot.c default path 未纳入此构建。
- SCR_EL3=0x31 已按 MIDR 0x410fd034 / Cortex-A53 r0p4 修正；SPSR_EL3=0x1d3。entry state ledger 与 stackless prologue 已有 host 检查；最终 SPL 已链接共享 `h700_a32_entry.S`，checker 逐条验证 9 条 stub 机器码并通过，但 prologue 尚未集成到项目 LK raw，direct call 也尚未从 `_start` 证明唯一可达。
- TOC u-boot item 尚未和项目 LK/second-stage payload SHA、entry/vector linker symbols 绑定；固定 0x4a000000/0x4a001000 仍是候选地址。
- memory window 0x50000000 + 4 MiB、staging 0x50200000、descriptor 0x50300000 owner/cacheability 仍 unknown；watchdog measured=false，direct reset/recovery 尚未闭合。
- 不重复 FEL/MMIO/PSCI 同类探测；不做 canary，不启用 DMA。下一步见 [最新审计与实施方案](h700-latest-audit-implementation-plan-20261207.md)。



### P4 当前边界

- MMC 24 MHz 时钟路径及 CCU/CLKCR 读回已有实机证据；CMD18 为显式 build-time opt-in，默认保留已在板上验证的 CMD17 路径。
- 1 MiB 读取最快实测 2.264 s，PIO 约 0.47 MB/s；4 MiB 目标 ≤1.5 s 在当前 PIO 路径下不可达。PIO 保留为安全基准，不再以小幅轮询调优作为达标预期。
- **IDMAC descriptor 契约（2026-12-07 修正）：** 已按固定来源 Linux `sunxi-mmc.c` 提交 `007722b8` 重写：H616 `idma_des_shift=2`、链式 `buf_addr_ptr2`、64 KiB 长度编码为 0、末项 `LD|ER` 并清 `DIC`、DLBA 同 shift、启动前显式屏障；host test 改为手算 golden vectors。**现场 4.9.170 #19 的驱动/配置仍未取到，H700 的 shift 属 H616-family 参考而非设备匹配**，所以 DMA 保持禁用，`H700_MEMORY_LAYOUT_APPROVED=false` 不变。详见 [IDMAC descriptor 契约与来源](h700-idmac-descriptor-contract-20261207.md)。
- **4 MiB GPT/FAT32 fixture 已接入真实生产 loader 并通过 host CI：** H700 4 MiB FAT32 host fixture #3 / run [47738314003](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47738314003) @ `824152b69c38723a4bc3d057bfd672689b586f54`；加载 4,194,304 B、CRC `0x2dfd6387`，2 MiB 窗口返回 `-10` 且不跳转，4 MiB host window 成功跳转到 `0x50000000`，截断链/坏簇 fail-closed。**无需重复基础集成测试**；该结果不批准实际 DRAM 窗口或 DMA。

### 最近提交与 CI

- 最近已审计代码/构建基线：SPL build 924a8134ac687a20f0d81322647c9da69d068b54；patch/audit cf78863ad3a66c630c37cd729313c6d1c26b7a54。
- **H700 direct SPL build audit #27 / run [47763807147](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47763807147) @ 924a8134ac687a20f0d81322647c9da69d068b54：** success；artifact 包含 SPL raw 49,152 B、ELF、map、audit JSON 与 hashes。证明真实构建和结构/尺寸扫描，不证明 CFG。
- **H700 direct SPL build audit #26 / run [47763121409](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47763121409) @ cf78863ad3a66c630c37cd729313c6d1c26b7a54：** build/audit success。
- **H700 SPL ELF audit #6 / run [47763121279](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47763121279) @ 同一 SHA：** success。
- **H700 direct handoff fixture #5 / run [47763121323](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47763121323) @ 同一 SHA：** success。
- **H700 minimal LK link regression #208 / run [47742481547](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47742481547) @ b9f2b504f87e1299b6dff8ddae62022dd3464415：** success；P3 超限变体按预期被 32 KiB linker assert 拒绝。
- **Linkslot LK Rust feasibility #1518 / run [47742481552](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47742481552) @ 同一 SHA：** success；cross-compile job 完成。
- **H700 4 MiB FAT32 host fixture #3 / run [47738314003](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47738314003) @ 824152b69c38723a4bc3d057bfd672689b586f54：** success；真实生产 shim loader host fixture。
- **RG34XX BL31 static memory audit #652 / run [47733869018](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47733869018) @ a461e6b5a1ca9f2c660700a837cc4cfaa05ea3a8：** workflow success；B2 仍 5/5 unknown、incomplete，不是 P1 通过。

最新 HEAD 是 doc-only，没有全量 CI run；不得称“最新 HEAD 全绿”。



### 接下来实施顺序（host-only）

1. **P0：修正 patcher 与单一 ERET stub。** 确保 patcher 改的是实际 U-Boot worktree；统一 inline ERET 与 h700_a32_entry.S，最终 SPL ELF checker 验证唯一 stub；定义 package validation、payload load、cache/barrier、watchdog transfer 与 entry ABI 的执行顺序。
2. **P1：handoff 路径 CFG/dataflow。** 从 _start 构建可达图，证明 board_init_f → vendor handoff → package verify/load → 唯一 direct call；对 handoff 相关间接边 fail-closed。
3. **P2：项目 payload binding。** 将本项目 32 KiB LK raw、second-stage payload、entry/vector symbols、TOC item offset/size 与 SHA/generation manifest 绑定；不得默认 stock u-boot item 就是项目 payload。
4. **P3：memory/watchdog/recovery。** 汇总 Boot0/SPL/SPL2/U-Boot/payload maps，闭合 owner/lifetime/cacheability；host 测试 watchdog reset、attempt pair、ack/vendor_resume 与 stock fallback。
5. **P4：定向 CI。** 32 KiB expected-rejection #208/#1518 已通过，hard cap 不变。后续按变更 paths 运行 direct SPL/A32/minimal link/Rust/P3/second-stage/FAT32。
6. **P5：低优先级。** 设备 MMC 身份已记录（kernel 4.9.170 #19 / build ID / sunxi-mmc v3.35 / 0x04020000）；精确源码 commit 仍未匹配，DMA 保持禁用。4 MiB 基础 loader fixture 不重复，仅补具体新缺口。

所有以上工作均为 source/host/CI；任何设备操作仍需精确 artifact SHA、介质、观测与恢复方案及单次授权。



### 历史 P0 / P1 证据

以下保留此前 P0 构建、实机捕获和 P1 静态审计记录；当前结论以本节开头和 §5 安全门为准。
 P0 的 host 前置判据早已通过：minimal-link #61 / run 46789636564 @ `e7819f071d896746be94e2a6318bac220f3bec5c` / artifact #15561656287，opt-in A32 raw 7,920 B（SHA-256 `c655ba5df5cda7cdc6c2c42d839d49fce8e872b3ec813dd99372ee2fc23b32d8`），runtime `_end=0x4a003f14`，槽尾 `0x4a008000`，无未解析符号；Make dry-run #58 / run 46789013031 验证默认关闭、合法 opt-in 与非法配置 fail-closed；Unicorn 合成模型精确观测 heartbeat 1、2 和两次 `WDT_CTRL=0x14af` 写入，没有其他 SoC 写；firstboot 判读器增加 `-ExpectedHeartbeatCount`，Windows fixture #2634 / run 46791343801 @ `b6f633ba1a5073371c50e4b6a15c5ea7e9ce5cd4` 通过有效序列、跳号失败与 legacy capture 兼容测试。AArch32/AArch64 compile check #815 / run 46789636399 同一 commit 成功。扩展的 8/750M 硬件候选 raw 与整卡镜像也已通过 host/CI：minimal-link #63 / run 46793246290 @ `d15107d9a45f3cde4717e1386acb66898e500127` / artifact #15562548337，raw 7,924 B、SHA-256 `26cd79d354789efdff4cf48392ce27c31ed05c4719e72f3e66ff243ee13cce7f`，`_end=0x4a003f1c`，feed count 8、delay iterations 750,000,000；full candidate #36 / run 46793571144 / artifact #15562654261 / commit `2984d8b5b52f47d2515aba274c13bd9658034302`，整卡 SHA-256 `4935c4e512af62cbebc29669beef44385f61eb594eb3406bafe37b5e077121c6`，压缩 SHA-256 `8e0afb86907d7067171b25a70cbef4844d5c9444a441172429cd3d364cc88101`；五项读回全 true、源镜像未变、范围外字节零差异。用户已于 2026-12-02 10:03 +08 授权该精确 SHA 进行一次 receive-only 实机冷启动，运行已于 10:37 消费：**只出现 1 条心跳**（`+16.927 s`），静默 16.806 s 后 stock BOOT0 在 `+33.733 s` 出现，判读 `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8）。原因已定位到循环时序而非喂狗原语：v1 先打心跳再喂狗，随后的 750,000,000 次延迟实测 ≥16.79 s，本身就是一个窗口，第 2 条心跳来不及打印，捕获无法区分"喂狗延展窗口"与"喂狗无效"。

**P0 v2 已执行：仍是 1/8 心跳，失败点在延迟量级而非喂狗原语。** `target/rg34xx_h700/init.c` 的循环顺序为 **喂狗 → 打印本轮心跳 → 有界延迟**，"心跳 N"表示第 N 次喂狗已返回；v2 硬件变体为 8 feeds × 150,000,000 次迭代，当时按"≈44.7 M 次/秒"估算单步约 3.4 s。实测推翻了这个估算：150,000,000 次迭代仍然 ≥16.774 s（心跳 1 在 `+26.724 s`，stock BOOT0 在 `+43.498 s`），**真实速率上界为 ≤8.94 M 次/秒**。原先的 44.7 M/s 是从"750M 跑满 16.79 s 被打断"反推的**下界**，把它当速率用是这轮判断错误。判读器 `-P0MinimumSequenceSpanSeconds` 默认 16.7 s，并按 raw `.bin` 字节偏移映射跨 UART read chunk 的心跳时间；Windows/Linux host 回归已通过。

**P0 v3 参数（历史记录，已执行并通过）：** 按速率上界重新预算为 **48 feeds × 4,000,000 次迭代**。已同步修改：`target/rg34xx_h700/init.c`（feed count 上限 8 → 64，并把两轮失败写进循环注释）、`target/rg34xx_h700/rules.mk`（白名单 1..8 → 数值 1..64）、`scripts/test-h700-lk-overlay.py`（`P0_HW_FEED_COUNT = 48`、`P0_HW_DELAY_ITERATIONS = 4000000`，manifest 增 `rate_bound_note`）、`.github/workflows/h700-uart-native-reproduction.yml`（`P0_FEED_COUNT=48`、`P0_DELAY_ITERATIONS=4000000`）、`tools/h700-firstboot-verdict.ps1`（`-ExpectedHeartbeatCount` 范围 0..64）。判据：48 条全齐**且**首末跨度 ≥16.7 s。

**v3 的第一次 reproduction 构建失败，原因是 pin 陈旧而不是代码问题。** reproduction run 46817898007 @ `42a13697` 在 step 7「Restore and validate P0 watchdog opt-in LK raw」失败：该步用 `P0_ARTIFACT_ID` 取回一个已存在的 link-only artifact，然后断言 manifest 的 `feed_count`/`delay_iterations` 等于当前环境（48 / 4,000,000），而 pin 仍指向 8 / 150,000,000 的 v2 artifact，于是 fail-closed，后续 SPL、capsule、整卡组装全部 skipped，只上传了 193 MB 的诊断包。**这是预期的守门行为**，不是构建损坏。

**pin 已回填（2026-12-02 13:47 +08，commit `3600fc8b`）：** v3 link-only artifact 为 minimal LK link regression / run 46817897984 @ `42a136974148eef7889330779fad1a644575b25b` 的 artifact **#15574297077**；独立下载后核对 `wdt-p0-hardware-optin-link-only-manifest.json`：`feed_count=48`、`delay_iterations=4000000`、raw 7,924 B、SHA-256 `76ad32262558a3860d15586e1f2739c6ae20c4c25af06ca87626a4ded151bd76`、`limits` 六项全 false。raw 字节数与 v2 相同，因为只有循环立即数变化、代码形状未变。工作流中 `P0_ARTIFACT_ID` / `P0_RAW_SHA256` / `P0_RAW_BYTES` 已改为上述值，新一轮 reproduction run 46819655137 已触发。整卡镜像与其 SHA 尚不存在，写卡与新授权都必须等它产出并通过读回。

**v3 整卡镜像已产出并通过独立校验（2026-12-02 14:02 +08）：** H700 P0 watchdog native SPL capsule reproduction / run **46819655137** @ `3600fc8b` **success**（13m48s），candidate artifact **#15575043481**（`h700-p0-wdt-minimal-lk-candidate-46819655137`，93,737,099 B）。独立下载、解压并用 zstd 1.5.7 复核：artifact ZIP SHA-256 `9502ffe558f8cee1b19162319a6d874ab29bb79c25a8215cc0dd89fb3334919f`；内层 `rg34xx-h700-test-candidate.img.zst` 93,877,574 B、SHA-256 `f45d3f0e5d6cd6ceccbcd61ae5e04179e543773f62eb5c6244e6ace923ec1e11`，`zstd -t` 报告 1,498,415,104 B 无错误；解压后整卡 1,498,415,104 B、SHA-256 **`9733a8611e9e9a657ccb95583ce1ea542e8d250cc404cc51aa4c8d29334a0698`**，与 `candidate-artifact.json` 记录的 `candidate_image.sha256` 一致。候选元数据确认 `p0.feed_count=48`、`p0.delay_iterations=4000000`、`raw_lk_sha256=76ad3226…`（与 pin 相同）、五项 `readback_checks` 全 true、`source_unchanged=true`、六个安全门全 false。本地解压文件：`F:\h700-images\rg34xx-p0-v3-9733a861.img`。

**P0 v3 已在硅片上执行并通过（2026-12-02 14:17 +08）—— P0 闭合：** 该 SHA 的整卡写入 Disk 5（`mountvol /N` → `diskpart clean` → 数据区先、GPT 后、写完立刻 `Set-Disk -IsReadOnly $true`），95.4 s 零重试；整盘读回两次均为 `9733a861…`（第二次在安全软件把 FAT32 boot 分区挂成 `I:` 之后，证明只读钳制有效）。单次冷启动、COM6 115200 8N1 receive-only、180 s 窗口、`-ExpectedHeartbeatCount 48`。结果：心跳 `0x00000001`–`0x0000002f` **连续 47 条**，`+16.962 s` → `+176.636 s`，间隔 3.429–3.522 s（均值 3.471 s），**LK marker 之后无 `BOOT0 is starting`、无 Linux banner、无 login**。判读 `PASS_P0_FEED_EXTENDS_WINDOW`（exit 9，截断档）、boot verdict `PASS_MINIMAL_LK_ENTRY`。证据归档于 reports 分支 `reports/p0-wdt-heartbeat-v3-20261202/`（commit `7cdd85df`）。

**为什么这算通过而不是"48 缺 1"：** armed watchdog 若收不到 reload，第 1 次喂狗后 16.7 s（`+33.7 s`）必复位，`+33.7 s` 之后一条心跳也不该有；实际 `+33.7 s` 之后又跑了 40 余条，跨近 10 个窗口 → `CTRL=0x000014af` 确实 reload 定时器。缺的第 48 条是采集窗口比序列短 3.5 s（序列需 `16.962 + 47×3.471 ≈ 180.1 s`，窗口 180 s），属窗口预算错误；判读器因此新增截断档：连续序列 + 跨度 ≥3 个窗口 + marker 后无 stock 标记 → `PASS_P0_FEED_EXTENDS_WINDOW`，且必须同时打印观测数与期望数，缺失尾条只记缺失、不推断。跨度不足或出现 fallback 仍判 FAIL。同一实测给出速率标定 **≈1.15 M 次迭代/秒**，据此 v1/v2 的 1 条心跳得到定量解释（150M 需 ≈130 s、750M 需 ≈650 s），"喂狗是否生效"的歧义闭合。

**P0 通过不等于 P1 可跳。** P1 仍是逐项只读审查 32 KiB extent 的 BL31 / secure world / CPU1–3 / DMA 生命周期；喂狗延展窗口对槽位所有权零贡献，canary 仍不得作为所有权探针。

P0 v2 link-only raw（已被 v3 取代，仅作追溯）：minimal-link #64 / run 46798747027 @ `695a12b68fd6b0e1e76523acaf55f602511a1b35`，artifact #15566075429，7,924 B，SHA-256 `933c1057bee83753682df63a6c355fa387334ceac68218eac42f6c60f7cc7f5b`。v2 整卡构建：**H700 P0 watchdog native SPL capsule reproduction #38 / run 46800952488 @ `e93c447fa40197c860fbb2b7a43bd4135671f897` success**；preflight tools #31 / run 46800952418 @ 同一 commit success；候选 artifact #15567615837。内层 `.img.zst` 为 93,875,893 B，SHA-256 `3c26436c8a70cca544cf44eb3155a1f90fe6f1f2577b7f2face7924f04e1c0a0`；独立 `zstd -t` 通过，解压后整卡为 1,498,415,104 B，SHA-256 `0279d25daabcc19edfae0de511bf0c3955999d29141e466035a1c792faa22003`。Artifact ZIP SHA-256 为 `9756367c7f92975a26ba99ae0935269faa6a2d8a5c7181e219318e7d9494aa36`（不要与内层 zstd 或整卡 hash 混淆）。

preflight：源镜像 SHA-256 `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`、`source_unchanged=true`；capsule SHA-256 `344cbfc11cd9baa5aba0aa0fbed4548dbb1dcbe239829838c50e8cf5c81cff0e`，firmware SHA-256 `fe3603d69272a1d7a956cf8a688c9ad024835f952cf165780e05c673684daa36`；五项 `readback_checks` 全为 true。仅更改 offset 8,192 B 起 131,072 B primary capsule，以及 offset 197,132,288 B 起 287,232 B paired firmware；secondary Boot0、BOL4 与声明范围外内容均保持不变。候选 manifest 仍为 `bootable=false`、`installable=false`、`hardware_qualified=false`、`device_io_performed=false`、`payload_execution_authorized=false`、`H700_MEMORY_LAYOUT_APPROVED=false`。

（更正于 2026-12-06：原段“P0 硅片喂狗节奏仍未被定性”已作废，P0 v3 已于 2026-12-02 闭合。）v2 整卡 SHA `0279d25d…` 的一次性授权已于 2026-12-02 13:25 +08 消费；P0 v3 的一次性授权也已消费。当前没有有效的实机写入或 payload 执行授权。P1 的 32 KiB BL33 extent 排他所有权仍未闭合，禁止 canary；P4 新增的 24 MHz / CMD18 性能路径仍未取得硅片资格化。任何下一次设备操作均须先绑定新产物的完整 SHA、介质、观测方案和恢复步骤，并单独获得授权.

**不要**为复位状态断电池或写 RTC/GP 寄存器——那条路已被证伪。

并行继续不依赖该实机测试的 host-only B/C 预集成：纯业务模型、配置格式、状态机、ABI 和 mock 回归可继续实现并做 AArch32/AArch64 检查，但不得计作 B/C 已开始或验收，不得接入假定未经验证 H700 行为的硬件路径。root ADB 的 PFN / CPU 状态采集不属于当前自动工作；不得反复要求用户执行。

当没有新的所有权证据时，不重复宽范围 DRAM/DMA 扫描、UART 焊盘搜索、已闭合的 capsule delta、最小 LK 链接或相同静态审计。只接受能闭合具体门槛、带明确 pass/fail 的有界任务。


- **真实 App 输入 overlay 状态**：commit `ef07db5` 新增 `scripts/apply-linkslot-platform-remap.py`，将 `GameButton::of(platform)` 接到实际 `Session::feed()`；每批事件缓存 platform 一次，原 `Remap::feed_with()` 保留全部 legacy 行供通用 caller 使用。Runtime #193 已全绿，Session 层 overlay、Rust 编译、H700 平台映射回归均通过。H700 PIO sampler 仍未进入 Linkslot InputSource/Session。
- **Remap / Gesture 热路径**：真实 Linkslot Session overlay 的 Remap held-key tracking 已改为固定 14 槽数组，不再使用 `Vec::push/remove`；`Session::feed()` 改为复用 Session-owned 64-capacity action Vec，并调用 `Gestures::feed_into/tick_into`，避免每个 raw event 临时创建 Gesture Vec；pressed/custom-held 追踪 Vec 启动时各预留 20 槽。它们仍是可增长的 std Vec，若实际批次超出预留容量仍可能扩容，且 App 的其他 std/IO/worker 服务尚未抽离；不得声称 full App no_std 或所有输入场景零分配。
### Full Linkslot crate: current std / no_std boundary

- Pinned upstream `crates/slot/Cargo.toml` has only `host` and `device` features; it does not expose a `no_std` feature. The crate root has no `#![no_std]` attribute. The `device` feature only selects `slot-gfx/device`; it does not replace Rust `std`.
- `session.rs` directly uses `std::path::PathBuf`, `std::time::{Duration, Instant}`, `std::time::SystemTime`, `std::env`, and `std::sync::OnceLock`. `frontend.rs` uses `std::collections`, `std::sync::mpsc`, `std::thread`, `Path/PathBuf`, and `Instant`; `app.rs` uses `OnceLock/Mutex/Arc`, threads, filesystem operations and system time. Session boot also calls slot-store filesystem readers.
- Runtime #193/#194's full Frontend command is a host Ubuntu check with `--no-default-features --features device,h700-software` and no freestanding `--target`. `--no-default-features` disables the default host feature; it does not disable `std`. The AArch32/AArch64 `cargo check` matrix applies only to the extracted `integration/linkslot/h700-frontend-core` workspace, not the complete upstream `slot` crate.
- **Interpretation**: extracted no_std model/input/remap/router/runtime packages are genuine freestanding slices; the full Linkslot App/Session/Frontend is still a std-based host/device application. The current platform-scoped Session overlay proves its behavior compiles and tests on host, not that the App can link or run inside LK. The standalone `H700EventLoop` is not a replacement for the complete Session.
- **Next product-porting boundary**: inventory and replace the App's `std` ownership points with narrow platform services (time, storage/VFS, worker scheduling/cooperative jobs, input source, audio, network/link transport, asset access) while preserving the host adapter. Keep this as staged no_std extraction; do not introduce a POSIX/Linux compatibility layer or label the full App target-ready until the complete selected product slice compiles/links for the freestanding H700 target.
### Pinned Linkslot raw InputSource bridge

- The extracted no_std `slot-input::InputSource` now has a backwards-compatible `poll_into(now, &mut Vec<RawEvent>)` method; existing sources keep `poll()`, while bounded sources can override it.
- The isolated Linkslot 1.0.49 overlay adds a Frontend-owned 64-capacity raw-event Vec. `advance()` / `advance_at()` clear it, call `input.poll_into()`, then drain it directly into the existing `Session::feed()`; no standalone `H700GestureInput` is inserted, so Session remains the only Remap → Gestures → Action owner.
- `H700InputSource::poll_into()` drains at most 32 C ABI events into fixed stack storage and appends directly to the Frontend buffer; this avoids the compatibility `poll()` path's `.to_vec()` intermediate. The host `DeviceInput` override appends its pending events while retaining its producer Vec capacity.
- **Remaining gap**: no current LK `target_init()` / `apps_init()` / main code constructs this `H700InputSource` or schedules the RG34XX PIO sampler. The C queue can now publish a versioned Input Service descriptor and the caller-driven sampler can feed that queue, but no live target-side caller yet performs the periodic scan. This Runtime result is a host integration compile/test, not physical input validation or a bootable LK Frontend.
### H700 C Input Service binding and caller-driven PIO poller (host-only)

- `h700_input_queue_bind_service()` initializes a caller-owned `H700InputServiceV1` descriptor with ABI version, structure size, queue context and the bounded queue-drain callback. Queue and descriptor lifetimes remain owned by the caller; this helper does not install the descriptor into LK runtime services.
- `h700_rg34xx_input_poller_v1` joins the existing read-only PA_DAT/PE_DAT scanner, caller-timed debounce state and bounded event queue. The caller supplies the first deadline, nonzero interval, monotonic `now_ms` and explicit `debounce_ms`; no production cadence or debounce value is selected.
- Before its deadline, `step_v1()` returns `NOT_DUE` without reading PIO. A due call performs exactly one debounced scan (one PA_DAT and one PE_DAT read). Late calls coalesce missed periods and schedule the next deadline from the actual call time; no catch-up burst is generated.
- The poller creates no timer, IRQ, thread, wait or scheduler registration, performs no pin configuration or MMIO writes, and is not connected to LK `target_init()` / `apps_init()` / main. It is a caller-driven integration seam, not a live hardware input path.
- Runtime #202 host regressions cover service binding/drain, deadline behavior, explicit debounce, zero-debounce mode, exact read offsets, no-read-before-deadline, late-call coalescing and fail-closed invalid/time-overflow cases. H700 object compilation covers AArch64, AArch32 ARM-state and AArch32 Thumb-2. These checks do not validate electrical key bounce or physical controls.

### Pinned Linkslot App Session input path

- The isolated Linkslot 1.0.49 overlay now snapshots `App::platform()` once at `Session::feed()` entry and calls `Remap::feed_with_platform()`, whose candidate rows are exactly `GameButton::of(platform)`. This fixes the real App Session remapper path: GBA rows exclude legacy X/Y; GB/GBC rows exclude X/Y and L/R; SFC/MD generic sessions still retain their own rows. Generic `Remap::feed_with()` remains available with the complete 14-row map.
- This does not change the immutable upstream snapshot; the patch is applied only in CI's isolated checkout. The standalone no_std `H700EventLoop` remains a separate preintegration and is not yet a replacement for the full Linkslot `Session`. Future H700 input integration must feed raw physical edges into one selected pipeline only; do not chain two Remap/Gesture owners.
- DeviceInput in pinned Linkslot remains an evdev/threaded input adapter. The RG34XX PIO sampler is not yet bridged into `Session::feed()` / `InputSource::poll()`, has no LK polling cadence/debounce, and has no target-side verification.
### Host-only Linkslot controls → gesture preintegration

- slot-remap 不再通过丢失 modifier 身份的 ControlRule 中间层工作，而是直接消费解析后的 Linkslot Controls。匹配优先级与 Linkslot 1.1.15 一致：组合键、用户自定义普通映射、默认普通映射；按下时选择的逻辑键会保存在固定 14 槽表中，释放时复用原映射。
- slot-input::H700GestureInput::poll_actions_with() 提供无分配 remap hook；slot-lk-runtime::H700EventLoop::new_with_controls() 与 H700RuntimeSession::bootstrap_with_controls() 将映射置于 Gestures 之前。调用方应在进入游戏时先执行 Controls::effective_h700(platform) 并拒绝 None，运行映射只包含该平台实际支持的按钮行；这会保留原配置中的隐藏 FC/SFC/MD 元数据，但不会让这些行影响 GBA/GB/GBC 输入；set_controls() 更换配置时，已按下键的 Up 仍沿用旧映射。runtime 同时缓存 Controls::is_default()，只有加载 / 更换配置时重新计算，不在每个输入边沿构造默认映射表。 `slot-remap` 另提供分离的 `ControlsConfigReader` / `ControlsConfigWriter` 能力，精确路径 `linkSlot/Config/controls.txt`，有界读取和诊断型默认回退；`ControlsConfigIo` 仅是同时具备两者的复合标记。当前 H700 FAT/Libretro VFS 明确为只读，不能实现 Writer；H700 Reader adapter 和 App Settings UI 尚未连接。
- Runtime #181 / [run #46592955416](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46592955416) @ 97c92f7a70f46df0e96f621e65eaad276d2e7e1a **success**：workspace 默认 / no-default 测试、AArch32 / AArch64 no_std 检查、上游 input/model 回归、完整 Linkslot Frontend overlay 编译、H700 平台可见性 / CPU QuickRow 与 C Input ABI jobs 全通过。
- **尚未完成的边界**：这只是 host 侧 runtime slice，不代表完整 Linkslot App 的 controls 文件加载或设置 UI 已接入，也没有设备端按键行为验证。仓库已有 RG34XX 17 键 GPIO 数据映射、snapshot→edge 转换器和只读 PA_DAT/PE_DAT 单次采样器，并有 mock/host 测试；但单次采样器未接入 `target_init()` / `apps_init()` / LK main，现已提供 caller-configured 的无分配时间去抖状态机和单次扫描入口，但没有选定生产 debounce 阈值，也没有实际 LK 轮询调度或设备端运行证据。当前活动设备树将 ADC keyboard 标为 disabled，PMIC Power key 与 17 键 GPIO 手柄是独立输入路径。详见 [RG34XX input controller audit](rg34xx-input-controller-audit.md)。显式 none 现在会吞掉其默认物理键；若其他配置行仍占用该物理键，则由其他映射优先接管。若该键仍被用作 Button/Select modifier，会在 held 表中静默跟踪，保持组合键可用而不向游戏发逻辑按键。当前 Modifier::Menu 仍保持上游 remapper 的未激活行为。字符串序列化仍需在 LK heap ready 后调用。

## 7. Linkslot / runtime host 预集成证据（2026-12-01 历史基线；非当前 CI 状态）

### CI 文档变更门控

- `h700-arch-check.yml`、`h700-linkslot-runtime.yml` 与 `linkslot-lk-rust-feasibility.yml` 加入轻量 `doc-change-gate` job。它以 push 的 `before` SHA 或 PR base SHA 比较本次变更路径。
- 仅有 `docs/**`、Markdown / reStructuredText / AsciiDoc 文档改动时，`run_checks=false`，昂贵的 host/cross-build jobs 不运行。若 `paths` 过滤在事件入队前已挡住提交，则不会创建 workflow run；若 workflow 仍被排队，job-level gate 会保留轻量 gate job 并跳过重型 jobs。
- 任意代码、脚本、配置或 workflow 改动均运行完整检查；`workflow_dispatch` 始终运行完整检查。缺少有效 base SHA 或 diff 失败时 fail-closed，仍运行完整检查。
- `scripts/test-ci-docs-only-gate.sh` 用临时 Git 仓库回归 docs-only、代码+文档、手动触发和缺失 base 四种情况。该 gate 的 job-level 条件是防止文档提交启动重型 job 的最终保护，不依赖仅靠 `paths` 过滤。
- **实测 docs-only push**：commit `1475e580b883c1f1e1bbbd3e4bfea4179441a6a7` 只修改本文件与当日日志；对该 SHA 查询 Actions runs 返回 `total_count=0`，因此本次由 `paths` 过滤直接阻止工作流入队，job-level gate 没有被调用。此前 docs-only commit `548f2a8` 曾实际启动 Runtime #201 与 Feasibility #1287；原因未能从现有事件结果确定，所以仍保留 job-level gate 作为第二道防线。
- **H700 Linkslot runtime slices #200 / run #46606530836 @ `def509616bc92c3077254793d85f37021e1d3958`：success。** 新增 InputSource `poll_into` / Frontend raw event buffer / H700InputSource direct append / host DeviceInput buffer reuse 的生成器与静态 guard 均通过；完整 Linkslot Frontend host compile、H700 visibility / CPU QuickRow、C Input ABI / queue 两个 jobs 全绿。数据进入原 Session::feed，不使用第二套 Gesture pipeline。

- **Linkslot LK Rust feasibility #1288 / run 46610920269 @ `d55226b395ace9fef979f7021ef6cd5e36d53599`：success，108/108 steps。** 第 54–57 步 C Input ABI、queue、caller-driven poller、17-key mapping/debounce/PIO scan 全部通过；其余 M1/SPL、LK、SD/GPT/FAT/exFAT、mGBA 与静态链接检查全绿。该 run 仍是 host/cross-build 证据，不是硅片启动验收。
- **H700 Linkslot runtime slices #202 / run 46610920255 @ 同一 commit：success，3/3 jobs（gate + 2 个业务 jobs）全绿。** C Input Service ABI/queue/poller host tests、no_std slices、完整 Linkslot Frontend host compile 与 H700 visibility/CPU QuickRow 回归通过。
- **H700 AArch32/AArch64 compile check #806 / run 46610920297 @ 同一 commit：success，3/3 jobs（gate + host regression + freestanding objects）全绿。** 新增 `h700_rg34xx_input_poller.o` 在 AArch64、AArch32 ARM-state、AArch32 Thumb-2 均通过 freestanding 编译。
- **H700 newlib adapter ABI #351 / run 46610920189 @ 同一 commit：success。** Host behavior 与 AArch32 adapter/LK binding compile 通过。

- **H700 Linkslot runtime slices #199 / run #46605018261 @ `d7d6879cb4af3fbd2e54ffb8d090d4b726552d58`：success。** 两个 jobs 全绿。完整 Linkslot 1.0.49 overlay 编译通过；H700 platform visibility / CPU QuickRow、固定 14 槽 Remap（全键按下/释放配对）和 Session action-buffer / `Gestures::feed_into/tick_into` overlay guard 均通过；C Input ABI / queue job success。
- **H700 Linkslot runtime slices #198 / run #46604945826 @ `e0443c11fa66fb5c99f840e2cc3f3c6a14b1f4e3`：success。** 覆盖 fixed 14-slot Remap 的结构及 Session 重用 action-buffer 生成器与静态 guard。
- **H700 Linkslot runtime slices #197 / run #46604925177 @ `03c421896f08195f45647f874bde0cadc27d894d`：success。** Session action-buffer / Gesture `feed_into/tick_into` 的生成器 patch、workspace tests 与完整 Frontend overlay 均通过。
- **H700 Linkslot runtime slices #196 / run #46604198501 @ `ad13b0c74b1077a6c7acdf3a0df21369b610e0df`：success。** 固定 14 槽 Remap 与全部 14 个 Device keys 的 pairing 测试通过。
- **Runtime #195 / run #46604095730 @ `c774b478977120f9ea6b639474516d14a3dd5f94`：failure（测试编译导入遗漏）。** 生成的 test module 只导入 `Remap`，漏了 `MAX_TRACKED_BUTTONS`；错误只发生在第 12 步 H700 测试编译。`ad13b0c` 已补 `use super::{Remap, MAX_TRACKED_BUTTONS};`，#196 随后全绿。C ABI job 在 #195 已成功。
- **Linkslot LK Rust feasibility #1283 / run #46602792435 @ `61847b5651fc07516b1bb5a269c8390b27607634`：success，106/106 步通过。** 第 56 步实际执行 RG34XX 17 键映射、caller-timed debounce 和只读 PIO scanner host tests 并通过；mGBA AArch32 static archive build/link、VFS/storage regressions 和综合交叉编译均通过。
- **Linkslot LK Rust feasibility #1286 / run #46606530870 @ `def509616bc92c3077254793d85f37021e1d3958`：cancelled。** 被新提交触发的 #1288 接替；不是测试失败。
- **Linkslot LK Rust feasibility #1285 / run #46605018271 @ `d7d6879cb4af3fbd2e54ffb8d090d4b726552d58`：success。** 该提交的历史综合流水线已完成。
- **Feasibility #1284 / run #46604095732：cancelled。** 被较新分支提交触发的 #1285 接替；不记为构建失败。
- **H700 AArch32/AArch64 compile check #805 / run #46602687898 @ `a61f91fc36ad6342b8a43b74aba96d46368d094e`：success。** `h700_rg34xx_input_map.o` 与 `h700_rg34xx_input_scan.o` 分别通过 AArch64、AArch32 ARM-state、AArch32 Thumb-2 freestanding object 编译；storage host regression 通过。
- **H700 Linkslot runtime slices #194 / run #46602792350 @ `61847b5651fc07516b1bb5a269c8390b27607634`：success。** 真实 Linkslot 1.0.49 Session 平台映射 overlay、完整 Frontend host compile、C Input ABI / queue 两个 jobs 全绿。
- **H700 Linkslot runtime slices #193 / run #46601789067 @ `48958aab61f84fe575c296c26d5310130b2c1f0e`：success。** 首次验证真实 `Session::feed()` 使用 `GameButton::of(platform)`，防止 legacy SFC/MD X/Y 行影响 GBA/GB/GBC。
- **Feasibility #1281 / run #46599723811 @ `ef07db520f17b7b196fd4aa009465a0a53ff8553`：success，106/106 步通过。**
- **Feasibility #1273 / run #46594428540 @ `a2b28874cf4c7ece51eb91456f6677eb9d6c47d1`：success，106/106 步通过。**
- Runtime #191/#192 是 platform-remap 静态 guard 对源码空白/正则转义的误报，#193 已修复并通过；#195 是生成 test module 漏导入 capacity 常量，#196 已修复并通过。历史失败保留，不以最新绿灯覆盖。
- 以上均为 host/mock/cross-compile 证据；不能证明 BL33 已在 RG34XX 硅片启动、完整 Linkslot App 已 no_std、或 B/C 里程碑已验收。
## 8. 快速导航

- 首测步骤：[h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)
- 内存所有权与待采集脚本：[h700-bl33-memory-ownership.md](h700-bl33-memory-ownership.md)
- 镜像格式与 loader extent：[h700-bl33-image-format.md](h700-bl33-image-format.md)、[h700-boot-image-packaging.md](h700-boot-image-packaging.md)
- 启动交接：[rg34xx-boot-handoff-audit.md](rg34xx-boot-handoff-audit.md)
- 只读 TF 预检：[test-tf-card-preflight.md](test-tf-card-preflight.md)
- 上游 Linkslot 来源：[upstream-baselines.md](upstream-baselines.md)
- 逐日历史：[journal/](journal/)

- **P1 跨函数实参传播（2026-12-02，host-only，CI [run 46876370848](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46876370848) @ `5860905c` 通过）：** 新增 `scripts/audit-rg34xx-bl31-caller-arg-propagation.py`，把 #624 手工发现的"PSCI 回调把 `0x03002000` 传入 helper"变成机械检查，并内置 DMA/IOMMU 两个正向对照，避免"检测器从不触发"与"确实为零"混淆。对同一 monitor 的独立本地只读解码：2,520 条 `MOVZ` 无一条构造 `[0x030f0000,0x03100000)` 内地址，镜像中无 `0x030f0000` 对齐字面量，`0x03000000` 仅 3 处构造且只写 SYS_CFG `+0/+4`。因此 #591 的 IOMMU 0 候选不是窗口局部跟踪造成的假阴性，而是该镜像根本不存在 IOMMU 基址常量。边界：单镜像静态分析，不覆盖总线活动、secure-world、SPL 或表驱动路径；闸门与禁用 canary 不变。
- **P1 硅片读数（2026-12-02 20:58，镜像 `9630d926…`，第六次实机冷启动）：** 48/48 心跳连续、跨度 163.145 s，末条心跳后 16.789 s 出现 stock `BOOT0`，判定 `PASS_WITH_FALLBACK_BOOT`。新增只读探针首次取得：`CPUCFG0=0x13000100`、`CPUCFG40=0x00000000`、`CPUCFG60=0x00000107`、`CPUCFG64/68/6C=0x00000106`、`GICD_CTLR=0x00000001`、`GICD_TYPER=0x0000fc65`，随后 `DIAG_SYSCFG=0x00003b02` 正常返回，证明 CPUCFG/GICD 两个窗口从 BL33 可读且不挂总线。per-core 字出现 CPU0 (`0x107`) 与 CPU1–3 (`0x106`) 的结构化差异，但**位语义仍 UNKNOWN**，不得据此宣称副核被 park。写卡 95.5 s、整盘读回 SHA 精确匹配后才上电。
- **P1 隔离 scratch 首轮结果（2026-12-02 21:30，镜像 `f27f0b2a…`，第七次实机冷启动）：** 在 `0x7f000000` 写入 4 KiB 地址派生模式，`SCRATCH_WRITE_BAD=0`；48/48 心跳跨 166.776 s 后，`SCRATCH_RECHECK_BAD=0`（写入后约 170.3 s），零不一致，序列未被干扰。狼判 `PASS_WITH_FALLBACK_BOOT`（循环结束后 halt → 看门狗复位 → stock，符合设计）。CPUCFG/GICD 读数与 20:58 那次逐值相同，构成跨镜像一致性数据。**边界：**仅一次该镜像冷启动，未证明排他所有权；P1 补充判据要求两次冷启动一致，故仍需重刷同镜像再跑一次。写卡 95.9 s、读回 SHA 精确匹配。
- **P1 scratch 重复性成立（2026-12-02 21:41，同镜像 `f27f0b2a…` 第二次冷启动）：** 48/48 心跳、跨度 166.839 s、`SCRATCH_WRITE_BAD=0`、`SCRATCH_RECHECK_BAD=0`，CPUCFG/GICD/SYSCFG 全部与首轮逐值相同。两次独立冷启动（各 96 s 整盘重写 + 读回校验）一致 → roadmap P1 的补充判据（独立 scratch ≥60 s 零不一致 + 两次冷启动一致）**已满足**。**仍不成立：**32 KiB extent 排他所有权、启动权、canary 许可；`H700_MEMORY_LAYOUT_APPROVED` 保持 false。证据：`F:\uart\uart-COM3-115200-20261202-214158.log/.bin`。
- **P2 第一步已就绪（2026-12-02，待硅片读数）：** 硬件变体新增三条只读 CP15 读取 `DIAG_SCTLR` / `DIAG_CTR` / `DIAG_CNTFRQ`（MRC，无写入、无 cache 维护、无内存访问），raw 9,212 B / `527cfcee…`，minimal-link CI run 46897210270 通过。整卡镜像已构建完成：[run 46898850578](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46898850578) @ `e53a446c`，产物 `h700-p0-wdt-minimal-lk-candidate-46898850578`（未经本地下载校验）；**本轮不刷写**，故 P2 尚无硅片证据。
## 历史任务单（已作废，2026-12-07）

> 本节之后旧版 P3/P4 TODO 与 2026-12-04 计划清单已整体移除，避免它们继续覆盖当前路线。最新状态、阻断项和唯一下一步见本文件 §6；完整审计与实施验收见 [H700 最新启动链审计与实施方案](h700-latest-audit-implementation-plan-20261207.md)。旧过程保留在 `docs/journal/`，不得从旧任务单派生工作。
