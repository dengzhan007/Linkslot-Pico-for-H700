# 当前状态（唯一事实源）

**更新：** 2026-12-06  
**工作分支：** `porting/linkslot-1.0.45-feasibility`（历史名称）  
**本轮代码审查基线（文档修订前 HEAD）：** `88dc5d10a70d99edb457aebee1e0f0128a48fdda`（2026-12-06 09:54 UTC）  
**已验证移植基线：** Linkslot main 1.0.49，快照 pin `6122c8f2357ecae43295fdb1a158ff5ef7488325`  
**最新审查候选：** `upstream/linkslot` @ `608cb37e2cb0582296a06df35f706d39aba37233`（main/test 1.1.15、DEV 1.1.18；尚未导入）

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
| **A** | 最小、可诊断的 LK BL33 proof-of-life | **进行中**：P0 喂狗窗口与 P2 MMU/cache 判据已闭合；P1 的 32 KiB BL33 extent 排他所有权仍未闭合，重复启动也受测试载体 attempt-ACK 闩锁影响；P3 识卡及 P4 第二级载荷已有实机证据，但不替代 A 的硬门 |
| **B** | H700 平台运行时：timer/GIC、heap/newlib、console、SD/VFS、输入/显示/音频/RTC | **未开始**；等待 A 的重复启动证据 |
| **C** | Linkslot 产品、GB/GBC/GBA 核心、存档/同步、MOD、LAN 管理与发行 | **未开始** |

旧编号 M0/M1/M2/M3、M1-T*、M1-S* 均为历史口径；新任务只用 A/B/C。历史路线的说明保留在 journal 与相关专项文档，不再作为当前里程碑。

## 3. Milestone A：当前候选与证据

**目标：** stock SPL / BL31 之后进入 32 KiB BL33 loader extent `[0x4a000000,0x4a008000)`，执行真实 LK CRT0、异常向量和最小 `kmain`，通过 UART0 输出 `H700_MINIMAL_LK_ENTRY\n`，然后 halt。A 不需要 scheduler、GIC/timer、heap、SD、Rust、显示或模拟器核心。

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

### A 硬阻断：BL33 槽硅片侧内存所有权与生命周期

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

**当前状态（2026-12-06 晚）：** 项目仍处于 Milestone A → B 的过渡阶段。P0（有界喂狗）与 P2（入口 MMU/cache 状态及 scratch 相干性）已闭合；P1 的 scratch 补充判据已满足，但 **32 KiB BL33 extent 的排他所有权仍未证明**，因此 A 未闭合、B 不得开始。P3 已取得 RG34XX SD 卡 CID/CSD 并完成身份资料比对；P4 已实测 FAT32 读取、双 CRC、二级 payload 跳转、看门狗服务与 UART 控制通道，并在 2026-12-06 完成一轮性能归因（见下）。**P4 的性能门判定为未达成，本轮工作转回 P1。**

### P4 性能归因结果（2026-12-06，硅片实测）

七张镜像的计时与结论已记入 [p4-acceptance-status](p4-acceptance-status-20261206.md) 的「硅片实测」小节。关键结论：

1. **时钟链无问题**：`CCU_MMC0_CFG=0x80000000`（OSC24M ÷1）、`CLKCR_AFTER=0x00010000`（÷1、时钟使能）。
2. **卡与控制器仍在 1 线**：`sunxi_sd_card_init` 的命令序列不含 CMD6/ACMD6；`h700_mmc_board_profile` 的 `bus_width=4` 只是元数据。但 1 线理论值仍是实测的 6 倍，线宽不是主因。
3. **CPU 不低频**：`PLL1_CFG=0xba002900`（EN/LOCK 置位、N=41、P=0 即 ÷1）、`CPU_AXI_CFG=0x03000301`（MUX=PLL_CPUX），约 984 MHz。此前「CPU 约 24 MHz」的推断**已被该读数否定**。
4. **caches 全关**：`SCTLR=0x30c00820`；仅开 I-cache 后 CPU 标定 2.22 → 3.05 M 次/秒（1.38×），1 MB 装载 2.998 → 2.264 s（1.32×）。
5. **残余成本在 MMIO**：开 I-cache 后每字节仍 2.14 µs、每 512 B 扇区 1.10 ms，与缓存无关；PIO 每次读 FIFO 寄存器的 uncached 访问延迟无法用 D-cache 消除。

由此判定：**PIO 架构下 4 MiB ≤ 1.5 s 不可达**，实测上限约 0.47 MB/s。IDMAC 是唯一可能的达标路径，但其前置（描述符来源、ownership 守卫、第二级载荷构建目标）尚未齐备，因此**不启用 DMA**，仅保留已完成的描述符契约与 host 测试（`h700_mmc_dma_desc.h`，CI run 47652336192 通过）。

### 转回 P1 的下一步

按 roadmap 的 P1 停止条件，不做重复扫描、不写 canary、不 speculative MMIO。**已排除项、仍未知项与各自的证据边界统一整理在 [P1 owner 清单](p1-owner-inventory-20261206.md)。** 下一轮只做两类工作：

1. **补可达证据**：对匹配 BL31/SPL 的 DMA 与 IOMMU 提交路径、CPU1–CPU3 交接状态，继续收集能回答具体 owner 问题的证据；取得新来源时先确认其与目标 build ID 的匹配度，不把 family 资料当作 exact target。
2. **为 P4 的遗留项保持待办**：第二级窗口 `0x50000000` 的 owner/属性/执行一致性、第二级载荷构建目标（CI 分层）、IDMA 描述符在真实镜像中的落位，均等待 P1 或架构决策，不在本轮推进。

### P1 暂停点（2026-12-06）

现有观测手段已到边界，P1 暂停在“已排除 11 项 + 修正 1 项误判”的状态，不再用同一类手段做低价值扫描。依据：

- **FEL 可用**：无卡上电枚举出 `VID_1F3A&PID_EFE8`，xfel 读到芯片 ID `0x00182300`（H616 家族）；可只读 MMIO，但不执行载荷。
- **MEM_READ 可用**：`[0x03000000,0x50200000)`、4 字节对齐、单次上限 32 字节；已用 `0x4a000000 = 0xEA0003FE` 验证读通路返回真实内存。
- **但两个可观测时刻都答不了核心问题**：FEL 早于 SPL/BL31，BL33 入口晚于 handoff；BL31 运行那一段两者都够不到。
- **寄存器读数已遇天花板**：`dma_gate_reset(0x0300170C)=0`、`iommu_gate_reset(0x030017BC)=0`，而对照 `sd_gate_reset(0x0300184C)=0x00010001`——被门控的块读回 0，不能当作“未启用”；CPUCFG 核块字段又缺位定义。

**结论：** 继续读寄存器只会产出不可解释的 0 或无语义的原值。要推进 P1，必须先取得一种能覆盖 BL31 运行期的观测能力（插桩 BL31 或外部 trace），在此之前不再安排上机探测。已排除/仍未知的完整清单见 [P1 owner 清单](p1-owner-inventory-20261206.md)。

**最近提交审查：** 当前 HEAD 为 `21cdf811`（P4 收尾：CMD18 opt-in、8 扇区测试、4 MiB 流式用例、CCU/CPUX/SCTLR 读回、I-cache 实验、IDMAC 描述符契约）。相对 P4 服务循环基线 `73dfc7977342820452a6b1eea7f3c6b3186efc7d` 的净结果：24 MHz 数据时钟与 CCU 读回在硅片上确认；CMD18 改为显式 opt-in，默认回到已在板上验证的 CMD17；I-cache 带来 1.33× 但不足以改变结论；DMA 保持关闭。方向与“32 KiB BL33 只保留 shim、完整运行时放入独立第二级载荷”的架构一致。

**当前 HEAD 的 CI 判读：**
- H700 AArch32/AArch64 compile check #1011 / run [47635586907](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47635586907) @ `88dc5d10`：success；storage host regression、PIO CMD17/CMD18 测试、FAT32-only P4 shim 32 KiB size gate、shim 构建及 Unicorn 合成入口检查通过。
- H700 MMC FAT read host test #22 / run [47635586928](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47635586928) @ `88dc5d10`：success；仅覆盖 host adapter/read-cap，不是 SD 卡实测。
- H700 P0 watchdog native SPL capsule reproduction #198 / run [47635587856](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47635587856) @ `88dc5d10`：success；产出候选与诊断 artifacts，不等于已刷卡或硬件通过。
- H700 minimal LK link regression #187 / run [47635586931](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47635586931) @ `88dc5d10`：failure；P0 8-feed variant 在 32 KiB 内通过，但 P3 SD hardware-opt-in variant 因 runtime/BSS 超过活动 32 KiB slot 被链接器拒绝。这是有效的尺寸保护，不得扩大槽位掩盖。
- Linkslot LK Rust feasibility #1497 / run [47635586940](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47635586940) @ `88dc5d10`：failure；step 36 把完整 GammaOS LK H700 BL33 overlay 链接进 32 KiB 活动槽时超限，之后的 BaseOS override、no_std frontend 和静态核心步骤被跳过。此处测试形态与 P4 二级载荷架构不匹配：完整 LK/runtime 应在独立第二级窗口构建，不能要求塞进 32 KiB shim 槽。

**接下来按以下顺序推进（先全部 host-only）：**
1. **修正 CI 构建分层。** 保留 32 KiB BL33 尺寸硬门；让该目标只构建最小 shim。把完整 LK/H700 runtime + Linkslot overlay 改为第二级载荷目标，使用独立 linker script、load window 和 artifact manifest。不要通过放宽 32 KiB、关闭尺寸断言或缩减安全检查来“修绿”。
2. **闭合 P4 的 host 性能前置。** 对当前 shim 选择的 8 扇区上限补齐 CMD18/CMD12、R1、FIFO timeout、controller recovery 与边界测试；当前 PIO 单元测试覆盖 CMD18 四扇区，而设备配置为八扇区。对真实分区绝对 LBA 的 FAT32 文件构建 4 MiB host 端到端用例，覆盖连续与碎片簇链、64 B 头 + body 读法、CRC 与窗口边界。保留 CMD17 作为已在设备上验证的基准路径；CMD18 在硅片资格化前应作为明确标记的试验配置。
3. **闭合 P4 时钟与计量契约。** 在 host 侧验证 24 MHz clock tree 配置、读回 CCU 的 MMC0 clock config（当前 shim 只读回 CLKCR）并补齐降档/失败行为；在载荷读取开始、完成和 CRC 完成处记录 CNTPCT、字节数、读取次数与 CRC 值。x86 4 MiB CRC benchmark 不代表 Cortex-A53 性能。
4. **继续 P1 所有权审查。** 精确匹配 RG34XX kernel source/build、BL31、stock SPL 及 handoff；把 CPU1–CPU3、secure-world、DMA channel/descriptor、IOMMU context 与所有其他 bus master 的 owner 逐项闭合。未知项继续标记 UNKNOWN；不做 speculative MMIO，不写 canary，不把 Linux-time driver binding 当成 BL33 证据。
5. **单独解决测试载体启动闩锁。** 目前已定位到 BaseOS native-attempt attempt-pair / vendor_resume / Linux attempt_ack 机制；裸 shim/payload 没有 Linux ACK，因此会回到 STOCK_RECOVERY。下一步使用受版本锁保护的 capsule generation/rebuild 路径取得只读状态证据，并单独设计可重复测试介质流程。不得直接写 RTC/GP、不得伪造 generation 或篡改 attempt 状态绕过检查。
6. **只有在 P1 的 32 KiB BL33 extent 核心门闭合、P4 第二级窗口 owner/属性/执行一致性门闭合、P4 host 门通过且取得针对精确 SHA 的新授权后，才进行下一次合并硅片测试。** 同一镜像一次采集 4 MiB 读取时间、CRC32 速率、实际 MMC clock readback、CMD18 稳定性、双 CRC、payload 版本/心跳、UART 命令压力与供电域行为；读卡整盘 SHA 不符即停止。当前没有有效的一次性实机授权。

B 侧已有的 GIC、timer、input、newlib 和 renderer host 预集成可以继续作为隔离组件维护，但不计作 B 已开始，也不得接入未经批准的硬件路径。C 侧 Linkslot 1.0.49 overlay、GB/GBC/GBA 可见性和核心 ABI 研究继续保持 host-only；上游升级仍按既定策略等待稳定启动链，不提前把 1.1.15/1.1.18 导入产品基线。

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
## 待做（下一次接手，按顺序）

1. **P3 第一步（下一步，需单独授权）**：为 SDC0 `0x04020000` 增加一个 **Device/XN** 的 1 MiB section 映射（与 `0x09010000` 同等级别的评审），把已有的 `sunxi_sd_card_init` 只读初始化与 CID/CSD 解码接进硬件变体，**只发识别/只读命令**（CMD0/CMD2/CMD3/CMD9/CMD7），打印 CID 四字、CSD 四字与解码容量。判据：CID 的 CRC7 通过、容量与卡标称一致；任一命令超时则最后一行指出阶段。改动面：`h700_p2_mmu` 建表 + host 断言、`init.c` 新段落、overlay 对象清单、CI 路径。**2026-12-03：host 侧四项均已完成**——SDC0 1 MiB Device/XN 映射与断言、`h700_p3_sd_probe` 阶段化胶水（PIO 时钟 → 总线 → 引脚 → 400 kHz → 识别 → CID/CSD）、`init.c` 的 `H700_P3_SD_IDENTIFY_ENABLE` opt-in 段、host/ASan 回归与 AArch32 编译检查；**实机仍无授权**，未写卡、未上电。**2026-12-04：** reproduction 已支持 `lk_variant=p3` 并产出首张 P3 整卡候选 `3f9d2872…`（1,498,415,104 B，run 47250255595；raw 23,572 B / `77366785…`），见 [preflight](h700-p3-sd-preflight-20261204.md)。
2. **P3 第二步（依赖第一步的实机读数）**：把读出的 MID/OID/产品名/PSN/容量填进 [MMC board profile](h700-mmc-board-profile.md) 的期望值，再开 `sunxi_sd_identity_check()` 的字段比对；在此之前"CID 与板级 profile 一致"不可判定。
2b. **P2 已完成的复现判据（仅作交接事实）**：入口状态与相干性均在**同镜像两次冷启动**中逐值复现（`d46e893c…`：`SCRATCH_COHERENT_BAD=0`、`MMU_TABLE_DEV=0`、`DIAG_SCTLR_MMU=0x30c01827`、`DIAG_P2_BRANCH=cached`、`MMU_CANARY=0x5a5a1234`、心跳 48/48）。不需要再重复这两轮。
3. **P3 前置（纯 host，进行中）**：SDC0 `0x04020000` 寄存器契约、只读初始化顺序与 CSD 容量解码已有实现和 host 回归；2026-12-03 新增 CID 解码（含 CRC7 校验）与 `sunxi_sd_identity_check()` 板级身份比对契约，见 [MMC board profile](h700-mmc-board-profile.md)。**仍未闭合：**设备侧从未采集过 CID/CSD 原始字，期望值只能由后续实机读取填充，"CID 与板级 profile 一致"因此尚不可判定；P3 还需要 MMU 映射 `0x04000000` section，届时单独评审。
4. **仍未闭合、不得声称闭合**：32 KiB BL33 extent 的排他所有权（`H700_MEMORY_LAYOUT_APPROVED=false`）、启动权（每次仍是 16.8 s 看门狗复位后 stock 接管）、canary 许可（仍禁止）、CPU1–CPU3 的寄存器位语义（数值已取得，语义 UNKNOWN）。
4b. **开机验证就绪（2026-12-04 复核）**：1.0.49 基线冻结、全绿；host 侧已备妥 P0 v3 整卡 `9733a861…`、P2 相干性镜像 `d46e893c…`（已两次冷启动）、P3 SD 识别候选 `3f9d2872…`（1,498,415,104 B）。缺的只有新的"仅此 SHA"一次性授权与写卡/上电；P3 的执行单与判读工具已就绪。
5. **硬件现场状态**：TF 卡内容为相干性镜像 `d46e893c…`（已只读钳制，写前需先解除；该卡已启动过两次，`baseos-update` 已将其写回 stock，任何新实验都要重刷）；USB-TTL 在 COM3（CH340，需以管理员会话写卡）；reproduction 侧按 run id + 产物名解析，不需要人工提供 artifact id；本机保留 `F:\h700-images\img-<run>\` 下的整卡镜像与 `F:\uart\` 下的全部采集。
8. **Linkslot 1.1.15 导入：冻结，不做（2026-12-04 决定）**。产品基线固定为 1.0.49（pin `6122c8f`）；1.1.15 的升级研究**等稳定开机（A 闭合 / `hardware_qualified`）之后再启动**。理由：本轮实测表明迁移不是改 pin，而是真正的版本移植——当日仅编译门就暴露七类差异（`Session::feed` 尾部、`Arcade/Neogeo` 词汇、`[QuickValue;40]` 计数、`QuickRow` 13 个成员、`menu_icon` 方法归属、缺 `Gauge` 图标、缺 `CorePicker::tray_reveal`），且共享 no_std crate 与 1.0.49 的穷尽匹配互相牵制。`linkslot-1.1.15-check.yml` 改为**仅手动触发**；`extend_quick_row_vocabulary()` 等 1.1.15-only 分支保留但休眠，恢复研究时必须重新验证；固定清单与差异分类见 [上游升级 playbook](linkslot-upgrade-playbook.md)。
7. **B 侧 host 预集成（非 B 开始，2026-12-03）**：新增 GICv2 distributor/CPU 模型（`platform/h700/arch/h700_gicv2.{h,c}`，7 用例）、中断服务一轮 `h700_gicv2_dispatch_once()`（4 用例）、AArch32 IRQ/故障向量入口（`h700_irq_entry.S`，CI 反汇编断言）、Timer deadline 层（`h700_arch_timer_deadline.{h,c}`，4 用例）、tick→IRQ→dispatch→EOI 联合时序、数据中止分类（`h700_fault_report.{h,c}`，3 用例）、故障行 UART 落地、VBAR 安装契约（`h700_vector_base.{h,c}`），P2 判定树与 scratch-only cache 原语（`h700_p2_mmu_cache.{h,c}`）、RG34XX PPI 板级 profile（`h700_ppi_profile.{h,c}`，Timer/IRQ 已改为角色化取号）、以及把这些组件放进同一个 ARM 镜像的 b-demo 联调（Unicorn 合成外设，8,680 B，三模式 PASS）。全部为 host/CI 证据：**没有 VBAR 安装、没有向量页映射、没有实机执行**，B 阶段仍未开始；CPU interface 基址已由 hash-pinned DTB 确认为 `0x03022000`，但 DT 描述不等于授权初始化。
6. **P4 host 契约（进行中，非 P4 验收）**：`h700_shim_payload` 已实现 64 B 头 + 双重 CRC32 的加载/校验/跳转状态机，窗口由调用方提供并强制不覆盖 32 KiB loader extent，11 项 host 回归在本机通过；FAT 端到端已由合成 FAT16 卷打通（损坏载荷拒绝跳转），payload 打包工具 `tools/make-h700-shim-payload.ps1` 已与 C 加载器交叉验证；链接审计已量化：FAT32-only 变体 28,317 B（余 4,451 B，含入口胶水 `h700_shim_boot`），完整含 exFAT 为 34,785 B（超 2,017 B），shim 采用 FAT32-only 并已切成 CI gate（见专题文档 §7）；shim 镜像已可构建，装载路径经弱符号平台钩子接入并在 Unicorn 中以合成源跑通（CI：plain 6,880 B / raw 2,784 B 报 `NO_SOURCE`；demo 7,456 B / raw 3,288 B 完成校验并跳到 0x50000000），但数据源仍是合成的，实机与 P3 后端未做。详见 [P4 shim 载荷契约](h700-shim-payload-20261203.md)。
- **P2 第一步硅片读数（2026-12-03 19:33，镜像 `c506ec2b…`）：** `DIAG_SCTLR=0x30c00822` → **M=0 / C=0 / I=0**；`DIAG_CTR=0x84448004` → I/D/CWG 均 64 B；`DIAG_CNTFRQ=0x016e3600` → 24 MHz。**原因已定位**：`kmain()` 的最小启动分支直接调 `h700_minimal_boot()`，不经过 `arch_early_init()`，而 `platform_init_mmu_mappings()` 唯一调用点在那里 → 最小路径 MMU 从未安装/使能，所有访问都是物理地址（`init.c` 原注释已更正）。同轮 scratch 仍 `0/0`、心跳 48/48、跨度 163.111 s，判定 `PASS_WITH_FALLBACK_BOOT`。**结论：**P2 的 cache 半段被"不在本步安装自己的 MMU"规则挡住，需在"把使能 MMU/cache 作为独立授权步骤"与"以 M/C=0 收束 P2 只读部分"之间做显式选择。
- **P2 第二步硅片结果（2026-12-03 20:20，镜像 `2dbcf139…`）：** `MMU_TABLE_DEV=0`、`DIAG_SCTLR` 由 `0x30c00822`（M/C/I=0）变为 `0x30c01827`（M/C/I=1，差 `0x1005`）、`DIAG_P2_BRANCH=cached`、`MMU_CANARY=0x5a5a1234` 原值回读；scratch `0/0`（此时写入走 cache）。心跳 48/48、跨度 122.331 s、末条后 16.796 s stock 回退，判定 `PASS_WITH_FALLBACK_BOOT`。**仍缺一次同镜像冷启动**才能满足"两次一致"；cache clean/invalidate 对照未做；所有权与启动权未变。
- **P2 前半段闭合（2026-12-03 21:00，镜像 `2dbcf139…` 第 3 次启动）：** 完整采集（首条 `+32.5 s`、`last_rx=+180.1 s`）显示 `DIAG_SCTLR=0x30c00822` → `DIAG_SCTLR_MMU=0x30c01827`、`MMU_TABLE_DEV=0`、`DIAG_P2_BRANCH=cached`、`MMU_CANARY=0x5a5a1234`、`SCRATCH_*_BAD=0`，与 20:20 首轮**逐值相同**，心跳 48/48。判据"两次冷启动一致"**满足**。下一步是 scratch 内的 clean/invalidate 对照（需接 `h700_p2_mmu_cache` 调用 + 新授权）；启动权与所有权不变。
- **P2 后半段硅片结果（2026-12-03 21:48，镜像 `d46e893c…`）：** `SCRATCH_COHERENT_BAD=0`（写→clean→invalidate→回读，1024 字全等），同时 `MMU_TABLE_DEV=0`、`DIAG_SCTLR_MMU=0x30c01827`、`DIAG_P2_BRANCH=cached`、`MMU_CANARY=0x5a5a1234`、心跳 48/48（跨度 106.761 s），判定 `PASS_WITH_FALLBACK_BOOT`。即"回读一致"已排除缓存假象。**边界：**该镜像仅一次冷启动；跨度与上一版的差异只作粗观测，不作性能结论；所有权与启动权不变。
- **P2 相干性可复现（2026-12-03 22:01，同镜像 `d46e893c…` 第二次冷启动）：** `SCRATCH_COHERENT_BAD=0`、`MMU_TABLE_DEV=0`、`DIAG_SCTLR_MMU=0x30c01827`、`DIAG_P2_BRANCH=cached`、`MMU_CANARY=0x5a5a1234`、心跳 48/48（跨度 106.752 s）与 21:48 首轮逐值相同。P2 的 cache 相干性结论已可复现。下一步：P3（SDC0 只读 + CID/CSD 身份比对），需为 `0x04000000` 增加 Device 映射并单独评审。

- **P3 首个可用台阶结果（2026-12-04，镜像 `e3952f74…`）：** 对齐修复后 `H700_P3_SD_BEGIN` 与 PIO_CLOCK/BUS/PINS 三步全部通过，失败在 `identify`（`DIAG_P3_SD_STAGE=0x5`），无 CID/CSD；心跳 48/48 不受影响。host 侧已核对 400 kHz 时钟计算（OSC24M 分支，24 MHz/4/15 = 400 kHz），排除"PLL6=0 致分频错"。**下一步：**给识别链加命令级标记（CMD0/CMD8/CMD55+ACMD41/CMD2/CMD3/CMD9/CMD7 各自结果），把失败收敛到具体命令。
- **P3 批量快照结果（2026-12-04，镜像 `cacc7a74…`）：** `SD_CMD_FAILED=0`（CMD0）、`SD_INIT_CODE=-4`；但 `SD_CCU_CLK=0x8000020e`（OSC24M / N=2 / M=15 → 400 kHz，与 host 计算一致）、`SD_CLKCR` 的 `CARD_CLOCK` 已置位、`SD_CMD` 只剩 `SEND_INIT_SEQ`（START 已自清）、`SD_RINT=COMMAND_DONE`（无任何错误位），`SD_STATUS` 的 `DATA_FSM_BUSY=1`。**结论：**命令确实发出并完成，驱动是"没在 100 ms 内等到完成位"，且控制器数据状态机带着 SPL 遗留状态；不是卡未上电或时钟错误。**下一步（一个镜像内同时验证）：**CMD0 前额外复位 FIFO/数据状态机并回读 GCTRL、放宽首命令超时并在失败时立刻打印 RINT/STATUS、必要时重试一次 CMD0。
- **P3 第一步成功（2026-12-04 23:04，镜像 `12cb3034…`）：** BL33 内只读识别出 SD 卡，`SD_STAGE=0x00000000`，`CID0..3=0x03534453/0x43333247/0x803a8c4b/0x8e011a8f`，`CSD0..3=0x400e0032/0x5b590000/0xedc87f80/0x0a4040c3`，`SD_RCA=0xaaaa`，`SD_OCR=0xc0ff8000`，容量 **62,333,952 扇区 = 29.7 GiB**（与读卡器标称一致），`SD_CID_MID=0x03`、`SD_CID_OID=0x5344`、产品名 `SC32G`，心跳 48/48，全程无块读写命令。**决定性因素**是 `ocr_timeout_ms` 1000→3000（此前 `RESP0=0x40ff8000` 已显示 READY=1 但出现在超时之后）。**下一步：** 用这组实测值填 [MMC board profile](h700-mmc-board-profile.md) 期望值并开 `sunxi_sd_identity_check()` 比对。
- **P3 槽位硬约束（2026-12-04 深夜）：** 在 p3 诊断变体里加入镜像内 profile 比对后链接失败——`minimal LK runtime/BSS exceeds the active 32 KiB BL33 slot`（上一版 `runtime_end` 已到 `0x4a007c78`，余 904 B）。已撤销该比对（`fc89a0b2`），身份比对改在 host 侧用采集到的 CID/CSD 完成：当前卡 62,333,952 扇区（29.7 GiB，SC32G）与新增 `h700_sd_card_expectation_rg34xx_sc32g()` 匹配，与历史 14.5 GiB profile 不匹配（那是更早的另一张卡）。**结论：32 KiB 诊断变体已用满，后续镜像内功能（块读/FAT/载荷）必须走 P4 shim 形态。**
## 下一步规划（2026-12-04 深夜，基于实测约束）

**已确认的事实（不是推测）：**

1. BL33 内只读识别可用：`12cb3034…` 镜像稳定输出 `SD_STAGE=0` + 完整 CID/CSD，心跳 48/48，无块读写。
2. 32 KiB 诊断变体**已满**（链接器实测拒绝），因此"在诊断镜像里继续加功能"这条路关闭。
3. 身份比对的正确位置是 host：采集里已有全部字段，第二次卡（29.7 GiB）与历史 profile（14.5 GiB）不是同一张卡。

**下一步按优先级：**

1. **P4 shim 镜像（首选）**：用「SD 初始化 + PIO 单块/多块读 + FAT32 只读 + 载荷校验跳转」替换诊断段，host 侧模块与量测都已就绪（FAT32-only 28,317 B，余 4,451 B）。它同时完成 P3 剩下的"读卡上已知字节"——因为 shim 本来就要读文件。
2. **P3 的 LBA16 capsule 比对（若想先闭合 P3）**：需要裁剪诊断变体（去掉 `SETUP1/PRE_SAY/RUN_IN/ARGS_OK` 与寄存器快照，回收约 300–400 B）再加最小单块读；能否装下要在 CI 里实测，不预设结论。
3. **P5 开发循环**：产品镜像不含 `baseos-update` 的结论不变；但只要 A 的启动权未取得，P5 仍属设计阶段。

**不做的：** 再往诊断镜像加任何功能；用 Linux 时间点数据代替 BL33 观测；写 canary。
- **P4 首次实机执行结果（2026-12-05，镜像 `2534aa79…`，未通过）：** 卡内 BL33 槽确为 shim（loader 首指令 `fe 03 00 ea` = `b +0xFF8`），设备也确实从本卡启动（BOOT0 读到 30436 MB、boot-pkg index=0），但 BL31 交接后执行的是**原厂 LK**并引导到 Linux，全程无 `SHIM_*`。同日 P3 对照镜像在同一接线下正常打印诊断与 SD 识别，故排除"设备未从卡启动/串口不通"。责任点在 BL31 的 BL33 加载源或 boot-pkg 的 `monitor` 项契约，尚未定位。详见 `docs/journal/2026-12-05.md`。
- **P4 shim 尺寸门通过（2026-12-05 凌晨，CI run 47466663361）：** `--sd` 变体（shim + SDC0 识别栈）槽占用 **13,704 / 32,768 B**（raw 9,600 B），余 19,064 B，与 FAT32-only 整栈 28,317 B 的旧审计自洽。该镜像只识别、不挂载不跳转。**下一步：** 在同一变体加 GPT 分区 → FAT 挂载 → `h700_shim_fat_source_open("lk-payload.bin")` → 窗口 `0x50000000` → 校验跳转。
- **P4 装载器形态定案（2026-12-05）：** 测试期与首个产品形态用 **A（固定 boot 分区 LBA）**——实测依据：shim+SD 识别 13,704 B，加 GPT+FAT+载荷 35,056 B（`-Oz -flto --icf=all`），超 32 KiB 共 2,288 B，A 是唯一"删代码换空间"的选项。**契约不变**：64 B 头 + 双 CRC32、窗口不与 `[0x4a000000,0x4a008000)` 重叠、失败一律 fail-closed。**切 C 的判据：**二级载荷需承载 B 阶段服务 / 需 exFAT·长名·更新 UI / P1 取得窗口排他所有权证据。A 的三道护栏与切换判据见 [roadmap.md](roadmap.md) 的 P4 定案小节。
- **P4-A 落地（2026-12-05 凌晨，CI run 47471328214 success，常量已更正）：** 载荷分区改为实测的 **FAT32 分区：LBA 2,793,472 / 133,117 扇区**（entry 7 `primary`，OEM `mkfs.fat`、type `FAT32`）。**更正记录：**最初按 GPT 名字选了 entry 4 `boot`（LBA 303,104），实读发现其首扇区是 `ANDROID!`（Android boot 镜像），entry 2 `boot-resource` 也无 FAT 类型，两次 `mcopy` 均报 `non DOS media`；名字不可信，只能读 BPB。几何抽到 `h700_shim_layout.h` 供 shim 与打包工具共用；后端改为固定分区挂载，删除 GPT 解析。shim sd 变体降到 **18,464 / 32,768 B**（raw 13,716 B），余 14,304 B。顺带纠正：旧 GPT 逻辑按类型 GUID 取首个 basic-data 项会选中 `special`(LBA 73,728)，非 FAT 卷。**仍未上机**：SDC0/FAT/`lk-payload.bin` 在真实启动链下均未验证。- **P4 首次完整产品运行通过（2026-12-05，镜像 `375bb2d5…`）：** 单次冷启动下 shim 走完 SD 识别 → 固定 LBA（2,793,472）挂载 → 目录遍历 → 打开 `lk-payload.bin`（1,104 B）→ 4 个扇区读全 OK（`W0="BASE"`）→ 头部 `PAY1`/load·entry `0x50000000`/len `0x410` → 跳转，载荷随后打印 `H700_PAYLOAD_V1`，tick `0..0xb` 连续递增；栈水位 `0x4a006c74`（余约 4.7 KiB）。**责任点：** `*d = cur` 被降级为 `bl __aeabi_memcpy`、64 位移位降级为 `__aeabi_llsl`，而 shim 以 `-nostdlib` 构建、这两个符号无人提供，`--noinhibit-exec` 掩盖了链接错误；修复为新增 `h700_shim_runtime.c`（不参与 LTO、纯字节/32 位实现）并加 `nm -u` 空断言。**未确认：** 两个 CRC32 的单独判定（本轮未打印观测点，仅由跳转间接推断）、长时间稳定性、写路径与形态 A 以外路径。安全门（`bootable`/`installable`/`hardware_qualified`/`H700_MEMORY_LAYOUT_APPROVED`/`payload_execution_authorized`）保持 false。详见 `docs/journal/2026-12-05.md`。- **P4 CRC 观测闭环 + 复位观测（2026-12-05，镜像 `d1d77eaf…`）：** 硅片直读 `SHIM_CRC_HDR_CALC == SHIM_CRC_HDR_WANT == 0xf6538ad3`、`SHIM_CRC_PAY_CALC == SHIM_CRC_PAY_WANT == 0x465b86cc`，两个 CRC 各自通过；载荷仍打印 `H700_PAYLOAD_V1` 且 tick 递增。**新观测：** tick `0x0..0xb` 之后整机复位并回到 stock `BOOT0 is starting!`，载荷是 `for(;;)` 所以不是自行退出；镜像内无喂狗/关狗代码，与 P0 已知的引导阶段看门狗行为一致，但**复位源未单独证明**（未读 WDT 状态），tick 与真实时间也未标定。下一步应把"读 WDT 状态 + 喂狗/关狗"作为一组观测编入同一镜像（H0 先查寄存器契约）。- **P4 大载荷读取仍未打通（2026-12-05，镜像 `2c8b86d9…`）：** 硅片 `SHIM_FAT_MAX_BLOCKS=0x1`、挂载与头 CRC 通过，但 `H700_SHIM_LOAD read-failed`。host 侧已证明：真实分区字节下 FAT 层可读满 4412 B；上一版"上限只改大小不改路由"是错的，现已改为 chunk==1 走 `sunxi_mmc_read_sector`，并以真实分区+打桩 PIO 验证"仅单扇区命令即可读满 4476 B"。**未确认：** 失败的具体偏移/LBA。**唯一未在 host 覆盖的差异**是挂载基址（host 用 0、硅片用绝对 LBA 2,793,472），下一步先用整盘镜像在 host 复跑；若仍需上机，镜像必须同时带载荷读分片/长度/LBA 与跨簇 FAT 扇区 LBA 观测点。- **P4 载荷读取打通、看门狗窗口量化（2026-12-06，镜像 `88986f1f…`，USB 供电）：** 两个 CRC 各自相等（`0x4f64d519`、`0x9651d86f`），载荷连续跑满 120 tick（`CT` 0x402→0x551d9109，按 24 MHz 约 59.47 s），`H700_PAYLOAD_SURVIVED=0x78`；`H700_WDT_CTRL` 由 0 变 1 后窗口显著延长，停止喂狗（`wfi`）即复位回 stock BOOT0。**责任点：**（1）`h700_shim_platform_open` 的块设备为局部变量而 `fat_vol.ctx` 指向它，loader 在返回后使用导致尾读失败——改为长期 static，并把栈调为 8.75 KiB 守住 32 KiB；（2）上限为 1 时改走 CMD17。**未确认：** WDT 各比特语义、>60 s 稳定性、关狗路径、复位状态位的直接读数。- **看门狗策略 5 分钟窗口通过（2026-12-06，镜像 `45e9c214…`）：** 600 tick 全部完成、`SURVIVED=0x258`、窗口内无复位；首间隔 12,182,463 counts ≈ 0.507 s（24 MHz），600 × 0.507 ≈ 304 s；`CT` 期间回绕一次不影响相对计时；停止喂狗后才出现一次 stock BOOT0。**注意：** `WDT_CTRL_AFTER` 本版读到 0、v2 读到 1，两版写序列相同，差异未解释——`CTRL` 回读不能作为“重装成功”的证据，有效证据是“喂狗则窗口延续、停喂则复位”。**未验证：** 关狗路径、>5 分钟、`CFG/MODE` 位语义。- **Host 侧推进（2026-12-06，无上机）：** 新增合成 FAT16 碎片链测试（簇链 2→5→9、每簇 'A'/'B'/'C'），在"上限=1 + 多块命令一律失败"的适配器下完整读回 1,536 B 且顺序正确（`PASS: fragmented chain 2->5->9 read in order`，CI 47600454722）。**关狗语义受资料阻塞：** pinned 原厂源码中 `0x03009000` 只是 `SUNXI_TIMER_BASE`，无本 SoC 的 WDT 驱动/寄存器定义，`0xb0/b4/b8` 无可引用布局，故不猜写序列；当前仅有两项经验事实——写 `0x030090b0=0x14af` 延续窗口、停写则复位。v3 载荷 1,976 B（v2 为 4,476 B），FAT/适配器行为不变。- **控制通道 + 服务循环（2026-12-06，host 已证）：** 新增 `h700_service.{h,c}`：定长帧 + CRC16、四个只读命令（`PING/INFO/WDT_STATUS/MEM_READ`）、四类错误码、坏帧重同步；外加看门狗调度（每周期一次 `0x030090b0=0x14af`，缺口补齐）。Host 测试全绿：正常应答、四类非法输入拒绝、坏 CRC 后重同步、**30 分钟 3600 次重装无漂移无杂写**（CI 47601225380）。**未接入镜像**：该模块目前只被 host 测试链接，真实 UART 时序无硅片证据；`INFO` 的 uptime 以 tick 计，未换算秒。- **命令通道在硅片打通（2026-12-06，镜像 `e64277d9…`）：** 增加"适配器 TXD → 板子 UART0 RX"后，`PING/INFO/WDT_STATUS/MEM_READ` 四条命令全部得到正确应答，CRC 逐一复核相等（`D305/0123/F4A3/1A6F`）。`INFO` 返回 `feeds=0x4A`（约 37 s），`WDT_STATUS` 为 `CTRL=0, CFG=1, MODE=0xB1`，`MEM_READ 0x03000000 = 0x7FFFFFFF`。**已知瑕疵：** `H700_PAYLOAD_TICK_MS` 打印 12000（应为 500），是显示换算错误，节拍本身仍由 `freq/2` 决定；下一版 host 修正。**未验证：** ≥30 分钟长时、连续命令压力与异常帧在真实链路上的表现。- **35 分钟长时 + 命令压力通过（2026-12-06，镜像 `e64277d9…`）：** 单进程会话 35 分钟内记录与注入并行；心跳 70 条、相邻恒为 60 feeds（30 s）、末值 4500、全程无 `BOOT0`（无复位）；69 次 `PING` 全部应答；异常帧中 `BAD_LEN`、`UNKNOWN_CMD` 按契约返回，坏 CRC 在突发中缺一条但单独复测正确返回 `BAD_CRC`（`A5 01 81 01 01 DD 0E`），判定为注入脚本时序问题而非固件缺陷。**未覆盖：** 小时级稳定性、高密度连续命令。- **启动闩锁已定位（2026-12-06，H1）：** native/stock 由 `native-attempt.h` 的 attempt pair（RTC GP14/GP15）+ `vendor_resume` 位决定；capsule 提交 pair 后需 Linux 侧 `attempt_ack` 清除，我们的裸 shim/payload 未实现该 ACK，导致一次 native 尝试后永久判 STOCK_RECOVERY。用户态 `/dev/mem` 对该区间 EFAULT（`CONFIG_STRICT_DEVMEM` 未启用仍失败），断电短时无效。**未确认：** pair 与 resume 位实际值。卡未重写。