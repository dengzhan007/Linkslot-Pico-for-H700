> **阅读须知（2026-11-29 按日拆分）**
>
> 1. 本文件已改为**摘要 + 索引**，不再承载逐条变更流水。2026-11-25 至 2026-11-29 的全部
>    历史小节已原样迁入 [`docs/journal/`](journal/)，按日一个文件，正文逐字保留、未改写。
> 2. **当前阶段、安全门、未闭合阻断项、下一步任务**以 [CURRENT-STATE.md](CURRENT-STATE.md) 为准；
>    本文件只保留项目目标、基线、续接规则与索引。
> 3. 新增进展请写入**当天**的 `docs/journal/YYYY-MM-DD.md`，不要再往本文件尾部追加流水。
> 4. 旧条目里的已被更正的数值（UART `+0x04` 是 DLH 而非 IER、SPL2 entry `0x20060@0x20000`、
>    CPU2/3 helper `0x221e0`/`0x22224`、Thumb 入口 `0x23188`、PMIC 为 `x-powers,axp2202`、
>    `test` 分支 1.0.60/854 文件、编号改用 Milestone A/B/C）已随小节一起迁入 journal，
>    检索旧值时请以这里列出的现行值为准。

# 项目当前状态与续接记录

## 1. 项目目标与固定约束

- 目标设备是 **Anbernic RG34XX（非 SP）/ Allwinner H700 / Cortex-A53**，不是 RG353PS/RK3566，也不是 RG34XX SP。
- 主线：**GammaOS LK → H700 AArch32 BL33 → H700 C HAL → Linkslot main 1.0.49**。当前已验证的 H700 前端 overlay/CI 仍基于历史 1.0.45，必须完成新基线重跑后才可把代码和验收状态标记为 1.0.49。
- 长期语言分工：**C/ARM 汇编负责 LK、启动链和 H700 BSP/HAL；Rust `no_std` 负责 Linkslot 前端业务；C/C++ 静态模拟器核心通过窄 ABI 接入。**
- 首期可玩目标只做 GB/GBC/GBA；首期只运行一个活动核心，采用单核协作式事件循环。
- 不把 Linux Linkslot ELF、Linux `std`/线程/动态 `.so` loader、EGL/ALSA/evdev/sysfs 直接移进 LK。
- 不推测物理内存地址，不写 Boot/SD 启动区，不执行未经验证的 payload；硬件寄存器写入必须有精确板级证据和独立测试。
- `upstream/linkslot` 是不可变源快照；移植补丁在隔离工作树生成，不直接修改上游归档。


## 2. 分支与源码基线

| 分支 | 用途 | 规则 |
|---|---|---|
| `main` | 历史/参考分支（仓库默认分支已切换到当前 porting 分支） | 不把未验证的移植实验直接带入 |
| `porting/linkslot-1.0.36-feasibility` | 旧版本历史验证 | 保留作为历史记录，不作为当前开发基线 |
| `porting/linkslot-1.0.45-feasibility` | **当前唯一移植工作分支** | 新代码、测试、路线图和状态记录都提交到这里 |
| `upstream/linkslot` | 上游源码归档 | 保持只读，不向此分支提交移植改动 |

当前唯一稳定移植基线为 **GitCode main 1.0.49**；最新只读归档 HEAD 为 `6122c8f2357ecae43295fdb1a158ff5ef7488325`。`main` 的 851 个源码文件较上一快照逐 blob 不变；`test` 已推进到 1.0.60（85 个文件变化、3 个新增），`DEV` 为 1.1.0（57 个文件变化、3 个新增）。main/test 当前不再相同；test 的变化涉及 `slot-ui`（51 文件）和 `slot` App/Frontend/Web（18 文件），不应把它概括成单纯视觉清理。首期仍固定 main 1.0.49。三个 H700 patcher 和两条 Linkslot workflow 已统一读取 `integration/linkslot/upstream-snapshot.sha`。最新 runtime-slices #134 与 full feasibility #915 均通过；#915 已验证完整 overlay 导出与 clean-baseline patch apply。源码原始 commit、归档 commit 与差异见 [upstream-baselines.md](upstream-baselines.md)。


## 3. 当前总体进展

### 已完成并有 CI/主机证据

- 历史 1.0.45 上游审查、三核心 GBA picker 状态机升级、Renderer overlay 基线更新；1.0.49 的新源代码审查见 [更新报告](linkslot-1.0.49-1.1.0-refresh.md)，适配重跑待完成。
- 多个纯业务 Rust crate 已拆为 `no_std + alloc` 形式；输入手势、核心选择、状态转换等有独立回归测试。
- Linkslot Renderer 抽象和 H700 软件 framebuffer compositor 已可在隔离上游工作树编译；尚未接入已授权的真实 scanout buffer。
- Linkslot `slot-retro` 静态核心接口、Libretro VFS v3 ABI、mGBA AArch32 静态 archive/newlib 构建和 host link probes 已完成；另已把真实 Linkslot Rust `Api` 表与真实 mGBA archive/newlib adapter 链接为无未解析符号的 AArch32 ELF（仅链接探针，不执行核心）。
- H700 SD→CMD17→GPT→FAT→VFS 的合成设备/主机端到端只读路径通过；尚未在 RG34XX 上完成真实 sdc0 MMIO 和实体卡读扇区。
- GammaOS LK H700 BL33 overlay 的真实最小 CRT0/异常向量/kmain/board-hook 路径已在 32 KiB 内链接并通过 Unicorn host execution；exact 6,252 B raw 也已完成 pinned native/SPL/capsule host-only 同代配对（外部 fixture run #46342928259：36/36 capsule cases + 2/2 entry cases）。**仍不是完整 LK target、bootable/installable 镜像或实机启动证明**；debug backend 静默，外部观测、内存/异常环境及物理 handoff 未资格化。
- Milestone A 外部观测状态（2026-11-30 最终纠偏）：RG34XX MB V0.2 非 SP 实板 P3 已由 CH340 receive-only 两次独立冷启动捕获并重复解码 BaseOS SPL→BL31→Linux 文本，确认 P3=PH0/UART0 TX；P2 未解码到 TX，不能据此判定为 RX。故物理 TX 路径与适配器重复性 PASS；仍未证明 BL33-entry UART MMIO/SPC/fuse 权限及 APB2 时钟/divisor 连续性。PI12 work LED 与 USB/DC gadget 仍为当前 A 路径 NO-GO；不得外推 RG35XXSP 测试点。此项是用户已完成的实机观测，不是本轮设备 I/O。详见 [观测通道决策](m1-observation-channel-decision-20261129.md) 与 [2026-11-30 journal](journal/2026-11-30.md)。
- 当前 106 MiB 压缩测试候选的外部输出状态已核实：配对 6,252 B raw 默认未链接 UART0 writer，`_dputs()` backend 静默；即使 LK 入口执行也不会有 UART 字符。因此它不是可观测的 M1-S1 首测镜像。UART writer 保持 opt-in/default-off；最终 P3=PH0/TX 实机确认已覆盖早期照片缺少 net 标注的状态，不能再将物理路径描述为未确认。H700 boot audit #2521 / run [#46369617580](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46369617580) 与 BL31 audit run [#46369617623](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46369617623) 均成功；后者未发现新的候选内存正向引用，仍不构成硅片 ownership 许可。
- UART0 诊断路径新增 link-only 集成验证：最小 LK regression #43 / run [#46371354858](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46371354858) 成功，默认静默 ELF 与 `H700_UART0_DEBUG_ENABLE=1` opt-in ELF 分开链接；opt-in `_end=0x4a00393c`，小于 32 KiB loader extent。artifact #15354801277 的 opt-in ELF/map 仅用于 host 侧符号/布局审查，**未执行、未打包、不可刷写**。本次仅证明 C backend→UART writer ABI 与链接闭合，不证明 BL33-entry UART 时钟/SPC/fuse/板级焊盘，不能据此启用硬件输出。
- CPU OPP 纯 C 选择器已实现，覆盖 Power Saver、Balanced、Performance、Auto、受门控的 Boost、Speed Bin mask、电压/温度上限和 fail-closed 证据门。
- CPU Performance Service C ABI v1 已实现，细节见第 4 节。

### 仍未完成的主要系统门槛

- 没有完整的 GammaOS LK H700 target link/BL33 镜像，也没有实机 LK 启动。
- BL31→BL33 时 CPU1–CPU3 是否停驻尚未实机证明。最新 matched Boot0/BL31 静态审计认为 **hold-off probable**：clean-cold SPL2 handoff 只写 primary RVBAR；inner stock Boot0 的 CPU2/CPU3 reset helper 受未知 `0x03006248 bit29` gate 控制，H616 参考 reset-default 将 CPU1–CPU3 置于 asserted，但 H700 alias/reset 语义未读回。执行任何诊断 payload 前，需通过已有可信环境只读采集 `C0_RST_CTRL (0x09010000)`、`C0_CPU_STATUS (0x09010080)`、RVBARADDR0–3 和 DBG_REG0/1；不得为此向未知寄存器写值。证明前保持单核，不改共享 CPUX PLL。证据：run [#46372381883](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46372381883)，artifact [#15354757753](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46372381883/artifacts/15354757753)。
- DRAM/reserved-memory/heap/stack/framebuffer 所有权仍未全部闭合；未知区域继续排除。
- 实际 H700 显示扫描输出、GPIO/ADC 输入 producer、硬件 timer、PCM DMA audio、RTC、关机和真实存储写入服务尚未形成完整运行时。
- 无经 RG34XX 实机验证的 CPU OPP 表、PMIC 调压流程、CPU PLL 切换流程或温控闭环。

### 历史 Linkslot 1.0.45 综合验收（2026-11-24 15:48 UTC；不代表 1.0.49 已通过）

- [H700 Linkslot runtime-slices #45428654903](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45428654903)：**成功，20/20 steps**。no_std business + Linkslot integration job 13/13，C input service ABI + queue job 7/7。
- [Linkslot LK Rust feasibility #45428664653](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45428664653)：**成功，71/71 steps**，代码 HEAD `0e33da4a50b28583aac8c7e815dac7857b6ef43a`。artifact [14937338188](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45428664653/artifacts/14937338188) 已上传，约 387 MB，包含 maps、ELFs、日志和报告。
- 覆盖 GammaOS LK H700 BL33 overlay/CRT0/exception vector、native BL33 header contract、memory/project fail-closed guard、H700 software renderer/SoftwareCompositor、完整 Linkslot 1.0.45 frontend + no_std business crates、Input ABI/queue、slot-retro VFS v3/static API、mGBA static Rust binding/前端选择、SD→GPT→FAT16/32/exFAT→VFS host path，以及 mGBA AArch32/newlib 构建和链接。
- **CPU QuickRow App tests 现已真实执行：** `cargo test --manifest-path .ci/upstream-linkslot/Cargo.toml -p slot --lib --no-default-features --features device,h700-software h700_cpu_performance_quick_row_tests -- --nocapture`；两项测试 `cpu_performance_row_is_visible_but_explicitly_unavailable` 和 `unavailable_cpu_performance_request_does_not_write_to_storage` 均通过（2 passed / 0 failed，486 filtered out）。runtime-slices 与 full feasibility 两条 workflow 都包含此步骤。
- 第一次新增测试的 run [#45428037808](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45428037808) 曾失败，因为默认 `cargo test -p slot` 额外编译了上游 `tests/core_picker.rs`，该旧 integration test 与 1.0.45 `CorePicker<C>` 泛型 API 不匹配（E0107/E0308），不是本次 CPU App 测试失败。命令改为 `--lib` 后，[runtime-slices #45428654903](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45428654903) 和 [full feasibility #45428664653](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45428664653) 均成功。
- 真实 Rust `slot-retro::Api` `no_std` AArch32 staticlib、21 个 mGBA namespaced exports、真实 mGBA VFS v3 archive、H700 newlib adapter 和 `newlib/libm/libgcc` 最终 ELF32/ARM `--no-undefined` 链接通过；BL33 header/vector layout probe 通过。mGBA ELF 仍未执行，BL33 image 仍只是 tiny `kmain`/exception stub 布局探针。
- 这些结果仍是 host/cross-build 验收，不是完整 LK target link、可刷写固件或 RG34XX 实机启动。
### 现阶段仍然未完成

- 没有完整 GammaOS LK H700 target link、可刷写 BL33 image 或实机启动。
- newlib adapter 虽已参与 ABI 级最终链接，但其 LK heap/console/RTC 回调仍未在目标启动路径安装；文件 I/O VFS 与核心启动生命周期尚未接入完整 LK App。
- 没有执行 Rust+mGBA ELF、没有 ROM gameplay、无视频/音频/输入/存档实机验证；当前工作只证明 AArch32 静态符号闭合。
- CPU runtime/真实 DVFS 仍受第 4–6 节的硬件证据门控约束，不因 mGBA/Linkslot CI 成功而改变。

## 4. 当前 CPU 调频切片（本轮重点）

### 已有代码

- `platform/h700/power/h700_cpu_performance_policy.h/.c`：纯策略选择器，不访问 MMIO/PLL/PMIC。
- `platform/h700/power/h700_cpu_performance_service.h/.c`：版本化 C Service ABI v1。
- `docs/h700-cpux-clock-source-audit.md`：固定 `sun50iw9` vendor 时钟驱动审查，记录 PLL/mux 偏移、parent-switch 与 lock 参考序列、bit31/bit27 安全约束和 factor table 不可信限制；只作源码证据，不提供 MMIO 实现。
- `scripts/collect-rg34xx-readonly-inventory.sh` 现额外输出 CPUX clock-summary 摘录；静态安全测试接入 H700 workflow，结果待确认。
- `platform/h700/rules.mk`：已把 policy selector、C service ABI 和 static runtime owner 三个对象加入 LK `OBJS`；`scripts/test-h700-lk-project-guard.py` 检查对象项和对应 C 源文件。该项只建立 build graph，不代表完整 LK target 已链接。
- `target/rg34xx_h700/init.c` / `platform/h700/rules.mk`：提供 LK `kernel/main.c` 必须调用的 `target_early_init()` 与 `target_init()`；`target_init()` 在正常 heap/timer 生命周期后标记 H700 heap service ready，PI12 访问仍受独立 compile-time gate 约束。`h700_minimal_boot()` 通过静默 `_dputs()` 输出 marker 后 fail-stop。真实 CRT0/vector/kmain/board-hook 最小路径已在 32 KiB 链接并经 Unicorn host execution；最新 run [#46346077675](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46346077675) 还验证 8 KiB early stack `[0x4a001870,0x4a003870)` 与四个 C 函数入口 SP 的 AAPCS 对齐/边界，0 次外部内存/MMIO 访问。最新 6,252 B raw 已完成 pinned native/SPL/capsule host-only 配对及 59-byte/9-range semantic audit（external fixture #46346224098/#46346670420）；仍不是完整 LK target，也不代表外部可观测或实机启动；`scripts/build-h700-objects.sh` 将 target hooks 纳入 AArch64/AArch32 ARM/Thumb 编译矩阵。H700 overlay 排除 MTK generic `target/init.c`，project guard 验证 MTK boot app 不进入 H700 project。
- `platform/h700/power/tests/h700_cpu_performance_service_test.c`：服务 ABI、策略门控、遥测分离、温度 clamp、Boost gating 和错误 OPP 测试。
- `scripts/test-h700-cpu-performance-service.sh`：主机测试入口。
- `scripts/build-h700-objects.sh`：已将 Service C 源纳入 AArch64、AArch32 ARM-state、AArch32 Thumb-2 编译矩阵。
- `.github/workflows/h700-arch-check.yml`：Push / Pull Request 均纳入服务 host regression 和架构编译。
- `integration/linkslot/h700-frontend-core/slot-cpu-performance`：新建 Rust `no_std` typed client；C service 作为不透明指针传入，模式通过固定枚举映射，C ABI v1 的 64-byte state 结构按 `repr(C)` 解码。
- Rust 客户端新增 `CpuPerformanceRuntime` token：通过 C runtime status/getter ABI 获取静态 owner；在 runtime 尚未 ready 时返回独立的 `RuntimeUnavailable(status)`，并通过 `&mut self` 发放临时 client，减少 Rust 侧重复可变访问。获取 token 是 unsafe 操作，要求 C 启动已成功、生命周期内不得重新初始化 owner，且不得存在其他 C/Rust 写入者。
- `platform/h700/power/h700_cpu_performance_runtime.h/.c`：新增静态 H700 runtime owner，提供单实例生命周期、RG34XX board profile ABI、四种用户策略预检和 fail-closed accessor；无有效 profile 时返回 unavailable/NULL。
- `platform/h700/power/tests/h700_cpu_performance_runtime_test.c`：覆盖默认 unavailable、NULL/未批准/错误 board/缺少 gate/缺少 OPP 拒绝、静态 owner 稳定性、policy-only 状态和服务撤销。
- `tools/inspect_h700_fdt.py`：扩展静态 FDT 解析，输出 CPU `cpu-supply` / `operating-points-v2`、regulator phandle、NVMEM cell offset/size 和 thermal-sensor provider arguments；明确标注这些只是 DT 声明，不是动态读回或安全 OPP 认证。
- `tools/inspect_h700_fdt.py` 另已扩展 OPP parser：每个 OPP 输出 `voltage_microvolt_variants`（`opp-microvolt-<suffix>`）并输出表级 `nvmem_cells` / `nvmem_cell_names`；对应 synthetic test `tools/test_inspect_h700_fdt.py` 与 H700 workflow 已更新。待 Actions 验证和设备重新采集。
- `tools/inspect_h700_sid_cells.py` / `tools/test_inspect_h700_sid_cells.py`：从 `cpu-power-runtime.txt` 验证且解析固定长度 speed 2-byte cell 与 thermal calibration 8-byte cell；speed 仅解码 little-endian raw `u16` 与 vendor literal 匹配标记，输出 `opp_authorization=not_approved`；thermal 拆成四个 `u16` 和诊断字段，输出 `calibration_status=not_certified`。未知值/缺失值不放行 OPP。Windows runner 自动生成 `sid-cell-report.json`。
- SID parser 的 `mainline_reference_decode` 使用 pinned mainline H616/H700 decoder；`0x6c00→candidate bin 5` 仅是主线诊断参考，不是 vendor mask 或 OPP authorization。另已发现两个 4.9.170 vendor candidates 对 `0x6c00` 分别映射 0x4/0x1，进一步证明版本号不足以唯一识别 SID decoder。所有报告仍固定 `opp_authorization=not_approved`。
- `sid-cell-report.json` 同时保留 generic SoC bus 的 machine/family/soc_id/revision 原始值，缺失时 unavailable；这些字符串不作为 vendor SID revision 语义的替代，也不改变 `opp_authorization=not_approved`。
- `scripts/collect-rg34xx-readonly-inventory.sh`：新增 `cpu-power-runtime.txt`，只读采集 Linux CPUFreq、thermal zone/trips、regulator class/debugfs、`clk_summary` 和 NVMEM 元数据；仅在 `of_node` 精确匹配 `sunxi-sid-ng@03006000` 时，读取 DTS 声明的 speed cell（provider offset 0、2 bytes）与 thermal calibration cell（offset `0x14`、8 bytes），不 dump 完整 NVMEM 区域，也不修改 governor、频率、电压或时钟。旧的 2026-11-22 报告未包含该新输出，必须在设备上重新采集。
- 另探测通用 SoC bus 的 `/sys/devices/soc0` 与 `/sys/bus/soc/devices/soc0`，仅读 machine/family/soc_id/revision，不读 serial/chipid。固定 vendor sun50iw9 `sunxi_get_soc_ver()` 可能通过 CE 临时开关 clock/reset，因此明确不调用 `sunxi_info/sys_info` 或 `/dev/sunxi_soc_info` ioctl。
- 该 collector 另探测通用 SoC bus 的 `/sys/devices/soc0` 与 `/sys/bus/soc/devices/soc0`，仅收集 machine/family/soc_id/revision，不收集 serial/chipid。固定 vendor `sunxi_get_soc_ver()` 在 sun50iw9 可能走 CE clock/reset 暂时开关路径，因此 `sunxi_info/sys_info` 与 `/dev/sunxi_soc_info` ioctl 均明确不调用。
- 另只读探测通用 SoC bus 的 `/sys/devices/soc0` 与 `/sys/bus/soc/devices/soc0`，仅收集 machine/family/soc_id/revision，不读取 serial/chipid。固定 vendor `sunxi-sid.c` 的 sun50iw9 分支未定义 `SUNXI_SOC_ID_IN_SID`，`sunxi_get_soc_ver()` 可能调用 `sid_rd_soc_ver_from_ce()` 临时写入/恢复 CCU CE clock/reset；`sunxi-sysinfo` 的 `sys_info` 也会输出 serial/chipid，因此 collector 明确不调用 sys_info 或 `/dev/sunxi_soc_info` ioctl。
- 针对旧 Linux 4.9 sysfs 兼容性，CPUFreq、thermal、regulator、NVMEM 各分组现会明确写 `NOT_PRESENT`（节点类不存在）或 `NO_READABLE_*`（节点存在但没有可读属性）；不会把空列表解释成零频率/零电压。 `tools/test_inventory_script_safety.py` 同步覆盖这些分支。
- 修复 C service 的失败重初始化语义：对完整 service storage，在校验新配置前先撤销旧实例；ready 检查同时验证 ABI struct size，避免无效重初始化仍保留旧服务。
- 已核对 Linkslot 1.0.45 `slot-ui/src/quick_menu.rs` / `slot/src/app.rs` 的 CPU 模式 UI 扩展点；当前 System Settings 为 6 行，`QuickRow`/`QuickValue` 使用固定数组和 enum index。UI 扩展要求在末尾追加新 row/value、同步中英文 key 和 parity tests，不能重排既有设置索引。设计约束见 CPU DVFS 文档 7.2。

### ABI v1 语义

- C 服务持有调用方提供的固定大小 OPP 表；不使用 heap、线程或动态分配。
- 模式请求经纯 C selector 选择目标 OPP。
- 成功返回 `H700_CPU_PERF_SERVICE_POLICY_ONLY`：**仅表示策略目标已选出，不表示真实 CPU 频率/电压已改变。**
- 状态结构把 `planned_frequency_hz/planned_voltage_uv` 与 `actual_frequency_hz/actual_voltage_uv/temperature_mc` 分开。
- `hardware_applied` 在 ABI v1 中固定为 0。没有实际硬件读回时，不得把计划频率显示为实测 MHz。
- 更新温度/电压/频率限制后，当前有效请求会重新经过 policy selector。
- Rust 客户端把 C service pointer 作为 opaque pointer；把 planned OPP、actual clock/voltage/temperature 遥测、policy flags 和错误码转换为 Rust 类型。
- Rust 客户端校验 ABI version、struct size、reserved bits、telemetry valid flags 和 `hardware_applied == 0`；C 侧 `_Static_assert` 固定 state size=64、`hardware_applied` offset=48、reserved offset=52。
- 当前测试使用合成 OPP 值，不是 RG34XX 已批准的运行频点表。静态 runtime owner 已实现，H700 `target_init()` hook 也已存在，但 hook 保持空实现、没有 board-approved RG34XX profile，也未调用 owner；因此目标机 service 仍 unavailable。Rust 客户端尚未接入 Linkslot `App` 设置界面。
- 不同 vendor `sun50i-cpufreq-nvmem.c` 对 SID raw `0x6c00` 的 literal mapping 不一致；两份 4.9.170 候选均有对 2-byte SID cell 的 `u32 *` 长度风险，4.9.191 另有 length-checked byte-wise 实现。不得把任何一个公开分支当成目标运行内核的精确映射。

### 本轮本地验证与 CI 状态（2026-11-24 13:38 UTC）

- [Linkslot LK Rust feasibility #45403377689](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45403377689)：**成功，69/69 steps**；H700 BL33 overlay、memory fail-closed guard、renderer/framebuffer、Linkslot、mGBA、newlib 和只读 MMC/GPT/FAT/exFAT 综合 host/cross-build 通过。
- [Linkslot LK Rust feasibility #45405198205](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45405198205)：**cancelled**，被后续提交触发的并发运行取代；取消时 69 steps 中 34 步完成且没有测试失败，不作为成功或失败证据。
- [Linkslot LK Rust feasibility #45405599463](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45405599463)：截至 13:41 UTC **in progress**，head `b7ac4a5ddae666b475654f36e13c7071c1723d33`；cross-compile job 68 steps 中 11 步完成、未见失败；GammaOS LK H700 BL33 overlay、native BL33 header、H700 project/memory fail-closed guard 已通过，后续 renderer/Linkslot/storage/mGBA 步骤仍在执行。
- [H700 boot audit tools #45405024561](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45405024561)：**成功**；SID parser mainline reference classifier / Windows runner / 7 项 synthetic tests，Linux 6/6、Windows 8/8。
- [H700 boot audit tools #45405197973](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45405197973)：**成功**；roadmap/inventory docs batch，Linux 6/6、Windows 8/8。
- [H700 boot audit tools #45405590516](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45405590516)：**成功**；inventory schema docs batch，Linux 6/6、Windows 8/8。
- [H700 boot audit tools #45405607986](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45405607986)：**成功**；latest PROJECT-STATUS handoff check，Linux 6/6、Windows 8/8。
- [H700 boot audit tools #45405197973](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45405197973)：截至 13:38 UTC 两个平台 audit jobs 仍在运行；Linux host-tools 3/5、Windows 3/7 steps 已完成，未见失败。此 run 触发于 roadmap/inventory 文档更新。
- [H700 boot audit tools #45404785874](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45404785874)：**成功**；mainline speed-bin direct/ambiguous/unsupported reference 分类的 7 项 parser tests 和两平台 wrapper tests 全通过。
- [H700 boot audit tools #45404714998](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45404714998)：**成功**；SID mainline reference decoder implementation 的 initial host/Windows audit 通过。
- [Linkslot LK Rust feasibility #45393436818](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45393436818)：**成功，69/69 steps**；上一轮 H700 LK/Linkslot/mGBA/storage 综合基线。
- [Linkslot LK Rust feasibility #45399902083](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45399902083)：**成功，68/68 steps**；SID collector/parser 集成阶段综合回归。
- [H700 AArch32/AArch64 compile check #45392910394](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45392910394)：**成功**；RG34XX H700 target lifecycle hooks 在 AArch64、AArch32 ARM-state、AArch32 Thumb-2 编译通过。
- 最新 raw decoder 仅作为 Linux mainline reference 诊断。它不修复或信任旧 vendor `u32*` / 2-byte NVMEM cell consumer，不给设备 OPP mask，不生成真实频率/电压表，也不打开 DVFS。
- 当前仍没有 RG34XX 新版实机 `live-fdt.json` / `cpu-power-runtime.txt` / `sid-cell-report.json`；旧 2026-11-22 inventory 未包含新证据项。没有实机 CPU rail readback、完整板级 OPP/voltage policy、可信 SMCCC revision 或 thermal calibration pass，CPU runtime owner 仍 unavailable。
### 本轮 CI 验证

- [H700 boot audit tools #45397765612](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45397765612)：**成功**；collector missing-node `NOT_PRESENT` 状态覆盖测试通过，Linux/Windows jobs 均成功。
- [H700 boot audit tools #45397788581](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45397788581)：**成功**；明确 missing/unreadable CPU power sysfs status 的安全回归通过。
- [H700 boot audit tools #45397828044](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45397828044)：**成功**；inventory documentation and read-only semantics checks passed.

- [H700 boot audit tools #45396816432](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45396816432)：**成功**；Ubuntu host-tools 与 Windows PowerShell jobs 均通过，包含新增 CPU FDT phandle 测试、read-only CPU power inventory 测试。
- [H700 boot audit tools #45396493076](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45396493076)：**成功**；验证 CPU power collector / FDT provider metadata 的主机测试与 Windows wrapper 检查。
- [H700 AArch32/AArch64 compile check #45392910394](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45392910394)：**成功**；包括 H700 target lifecycle hooks 三种 ISA 编译矩阵。
- [Linkslot LK Rust feasibility #45393436818](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45393436818)：**成功，69/69 steps**；本轮 target hook 前一版综合 BL33 overlay/Linkslot/mGBA/storage host-cross-build baseline。

- [H700 AArch32/AArch64 compile check #45386479380](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45386479380)：**成功**。两个 jobs 均成功：
  - `storage-host-regression`：包含 CPU Service v1 host runner 和现有只读存储回归。
  - `compile-freestanding-objects`：包含新 CPU Service C 源的 AArch64、AArch32 ARM-state 和 AArch32 Thumb-2 编译。
- [H700 Linkslot 1.0.45 runtime slices #45387192778](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45387192778)：**成功**。两个 jobs 均成功；新增 Rust CPU performance crate 的 workspace host tests、AArch32/AArch64 `no_std` check 和 Linkslot renderer/business overlay compile 均通过。
- [H700 AArch32/AArch64 compile check #45387293421](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45387293421)：**成功**。包含 C Service ABI v1 状态布局 `_Static_assert`、host regressions 和 AArch64/AArch32 ARM/Thumb-2 compile。
- [H700 boot audit tools #45387673284](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45387673284)：**成功**，覆盖当轮项目状态文档和报告工具检查。
- [Linkslot LK Rust feasibility #45387540498](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45387540498)：**cancelled**，由后续提交触发的并发运行取代；没有报告测试失败，不能当作通过或失败证据。
- [H700 boot audit tools #45388212345](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45388212345)：**成功**，覆盖最新路线图中的 CPU 设置 UI 扩展约束。
- [Linkslot LK Rust feasibility #45388212358](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45388212358)：**成功**，是本轮之前的一次完整 overlay/cross-build 综合基线。
- 初次 runtime-slices 运行 #45387187588 在仅提交 workspace manifest、Rust crate 源文件尚未提交的中间 commit 上失败（找不到 `slot-cpu-performance/src/lib.rs`）；完整 crate 提交后的 #45387192778 已通过，该中间态失败不代表最终 crate 测试失败。
- [此前完整 Linkslot 1.0.45 feasibility #45381590503](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45381590503)：成功；这是旧的 69-step 综合基线，证明 host/cross-build 范围，不证明实机运行。
- [CPU OPP policy 专项 #45381349400](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45381349400)：成功。


## 5. H700 CPU DVFS 硬件证据和安全门槛

已确认/交叉验证：

- RG34XX 现场 Linux 日志识别 PMIC 为 **AXP2202**，I²C-5、地址 `0x34`。
- 2026-11-25 live FDT 已直接确认 CPU0 `cpu-supply` phandle `0x4f` 指向 AXP2202 DCDC1（500000–1540000 µV，always_on/boot_on）；同次 Linux regulator debugfs 显示 `cpu0 @1160mV`。这是本次 live FDT + Linux regulator-framework 证据，不是 BL33-entry PMIC 原始寄存器读回。
- 通用 SoC `soc0` sysfs revision 即使存在，也仅作为 OS 导出的识别线索；vendor `sunxi_get_soc_ver()` 路径当前不调用，因为它在该 H700 配置可能临时切换 CE clock/reset。SID JSON 对 generic revision 值保持原样，不把它映射成 H700 speed-bin 档位。
- 2026-11-25 新版 inventory 已按 DTS 声明限长读取 SID speed cell（2 bytes，raw `0x6c00`）与 thermal calibration cell（8 bytes，raw `181113ab191b16bb`）。主线诊断 decoder 给 candidate bin 5，但公开 vendor source candidates 对 `0x6c00` 的 mask 解释不一致（4.9.170 分别为 0x4/0x1）；generic SoC identity unavailable，所有结果仍 `opp_authorization=not_approved`。
- 现场内核报告 H700 thermal sensor 存在且有 4 个 SID raw calibration fields，但明确提示 **AVCC is not calibrated**；CPU/GPU 当前温度只作诊断，不可用于自动温控升频、Auto 或 Boost。
- 固定 `sun50iw9` vendor-source audit 给出 `PLL_CPU=0x0000`、`CPU_CFG=0x0500` 和 alternate-parent/lock 流程；2026-11-25 Linux `clk_summary` 观察到 `pll_cpu → cpu → cpuapb`、`pll_periph0=600MHz`。同版本 cpufreq-dt 候选源表明 `cpuinfo_cur_freq` 是 clock-framework `clk_get_rate()` 读数，而 `scaling_cur_freq` 是缓存策略值；首轮数据未同步采样，不能认定 clock provider 有永久冲突。六轮 uptime-bracketed read-only sampler 已加入采集器，待重新采集。
- Linux runtime snapshot 显示 CPU0–CPU3 全部 online 且属于一个共享 cpufreq policy，确认 CPU 频率不是按每个模拟器核心独立设置；但 CPU1–CPU3 在更早 BL31→BL33 handoff 时的状态仍未知。

**禁止事项：** 不复制 MT6785 的 PLL 地址/PCW 算法，不把 GammaOS Pico 600–2000 MHz 档位直接套到 H700，不使用 AXP717 参数替代 AXP2202，不把 H616 OPP 表当作 RG34XX 已批准 OPP，不在缺少次级 CPU 状态证明时写 CPUX PLL，不在缺少电压/热证据时升频。


## 6. 下一步任务（按顺序执行）

1. **在真实启动路径调用 owner，但不提供虚构板级配置**：H700 `target_init()` hook 已实现，下一步是在硬件证据齐备后接入 board-profile 加载；当前必须保持 hook 空实现、runtime unavailable。SoC revision 只能来自已验证的只读来源；不要调用会临时改变 CE clock/reset 的 vendor `sunxi_get_soc_ver()` 路径。
2. CPU Performance QuickRow 已完成 display-only/unavailable 接入和 App 回归测试。后续只有在 board-approved RG34XX profile、C owner 初始化和真实只读 telemetry 路径齐备后，才把 `CpuPerformanceRuntime` typed client 接入 App；在此之前继续保持不可选、不可 persist、无计划 MHz 展示。

Linkslot 1.0.45 UI 当前已追加 display-only CPU row：`SYSTEM_SETTINGS` 为 7 行，`QuickRow::ALL` 为 88 项，Language index=86、CPU Performance index=87；`QuickValue::ALL` 为 38 项，新 unavailable value index=37。两项 App unit tests 已在 runtime-slices/full feasibility CI 实际通过；Rust typed client 仍未接入 App。
3. **已完成 RG34XX inventory v4 与 stock CPUFreq binary audit**：[inventory v4](https://github.com/dengzhan007/Linkslot-Pico-for-H700/tree/reports/reports/rg34xx-inventory-20261125-cpux-v4)、[驱动关键函数反汇编](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-cpufreq-driver-disasm.txt)、[完整 CFG](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-cpufreq-full-cfg.json) 已确认 live/stock kernel GNU Build ID 精确匹配、probe 287 instructions / 69 blocks / 106 edges、十个 speed 比较值；`0x6c00` 走 mask=0 的 b0/b1 命名属性路径并跳过 `set_supported_hw`。b1 与九档 runtime OPP grid 对账，但 live `sunxi_get_soc_ver()&7` 和 2-byte cell 的 32-bit over-read 高半字尚未取证；不得调用可能写 CE clock/reset 的 getter。无需重复提取 p4、恢复 ELF 或重跑 CPUFreq CFG。
4. **显示路径主干与主要面板生命周期已恢复（kernel #19，离线）**：[首轮报告](https://github.com/dengzhan007/Linkslot-Pico-for-H700/tree/reports/reports/kernel19-display-reverse-audit) + [第二轮 ADDENDUM](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/kernel19-display-reverse-audit/ADDENDUM.md)，基于 Build-ID `a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68` 匹配的 stock ELF。第二轮通过内存中的 `.rela.dyn` overlay 恢复 91,760 个未应用的相对重定位，证明 `disp_panel_para = disp_lcd_private + 0xf0`，`panel_info+0x80 = lcd_dclk_freq`；按 `lcd_if` 选择 divider 表，RG34XX 基线 `lcd_if=0`、`lcd_dclk_freq=26` 触发特例 divider 11。TCON `base+0x44` 低 7 位来自 `tcon0_set_dclk_div`，高 nibble `0xf` 由 `tcon0_open` 设置，故读回 `0xf000000b` 的两个来源都已定位。PLL 请求为 26×11=286 MHz；报告称 PLL 表步进 12 MHz、取到 288 MHz，与同启动 `clk_summary` 一致；第三轮已逐行导出全部 187 行并裁决该矛盾：187 行、288–2520 MHz、步进 12 MHz 成立，`0x6400` 是索引 178 的中间项（2424 MHz），末项为 `0x6800`（2520 MHz）。选频为“夹取 + 最近邻 + 等距取低”：286 MHz 请求落在 288 MHz（`0x1702`），572→576 MHz / divider 11 是外部强制保持 divider=11 的反事实，并非 stock `lcd_dclk_freq=52` 路径（stock divider=6、PLL 312 MHz、DCLK 52 MHz、约 118.31 Hz）。另一个 divider=10 / PLL=528 MHz 的外部候选算得约 120.13 Hz，但未验证面板。详见 [PLL-TABLE.md](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/kernel19-display-reverse-audit/PLL-TABLE.md)。

面板表已恢复为 17 项，RG34XX 命中 `fog_fj035fhd05_v1_panel`（注册名 `rg34xx_v1`）；`disp_lcd_enable` 主顺序、开/关 panel callbacks 及 TCON config 路径已追出。**仍未完全闭合**：`LCD_OPEN_FUNC` 步骤表的运行时 executor、四个 `struct clk *` handle 的取得点、bootarg `lcd_type=old` 与显示 profile/interface 的实际联系。时钟方面，驱动在 init 时用 `clk_get_parent` 保存现有 parent，再在 enable 时 `clk_set_parent` 回写同一 parent；它并非选择一个新的 mux parent，但会按 `lcd_dclk_freq × divider` 调用 `clk_set_rate`。实测当前 `tcon_lcd` parent/rate 为 `pll_video0x4 / 288 MHz`，这是 runtime `clk_summary` 证据。

120 Hz 仍为**未验证/不支持启用**：未找到绑定 `rg34xx_v1` 的第二套 timing 或 runtime refresh switch；面板规格容差、VBlank/TE 切换边界、accepted divider、回滚路径仍缺。**不连接设备、不写 TCON/PLL/CCU/PMIC、不接入硬件 writer**。第二轮自检 82/82、第三轮自检 47/47 均通过；第三轮的检查包含 187 行逐行重算、表末项与 `0x6400` 位置、以及两个请求的选行结果。

**Linkslot 1.0.49 综合 feasibility CI：** [#45631521531](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45631521531) 已在修复 mGBA static selector 的 `Option<LinkSetup>` 类型后 **71/71 步骤成功**；该成功 run 的 head 为 `d333eb30dc8a21b4e9b9509bc08a3760223c091a`。通过内容是 host/cross-build、软件 renderer、VFS/storage regressions、真实 mGBA AArch32 static archive 与 Linkslot API link probes、BL33 layout probe；**不是可刷写完整固件、实机启动或游戏运行验证**。
5. 证明 BL31→BL33 CPU1–CPU3 状态、单核 invariant、备用父时钟切换和 timer continuity；同时解决 AVCC thermal calibration 或确认独立可信温度来源。前述门槛闭合后才设计 C HAL transition（升频先升压、降频先降频后降压、readback/timeout/rollback/hysteresis）。
6. 最后才开放实际 Performance/Boost。不得把 ABI v1 的 `POLICY_ONLY` 当作 DVFS 已完成。
7. **显示 120/60 Hz：** live FDT timing/interface reparse、TCON/PLL 只读读回与 kernel #19 离线逆向均已完成（[审计报告](https://github.com/dengzhan007/Linkslot-Pico-for-H700/tree/reports/reports/kernel19-display-reverse-audit)）。60-Hz 状态：TCON word divider 11（`0xf000000b`）、PLL raw `0x88001703` 经 `calc_rate_video0` 解为 288 MHz，288/11 → 26.1818 MHz → 820×536 下 59.569 Hz，与 IRQ proxy 约 59.6 Hz 吻合。已确认 divider 11 是常量表按 **`lcd_if`** 索引（`0 → 6`）叠加 **`lcd_dclk_freq == 26` 的特例覆盖**（→ 11）得到的编译期结果，`lcd_type` 与 SoC 版本都不参与该分支；`lcd_dclk_freq` 虽不参与底层分频写入，但参与后续 `clk_set_rate` 目标速率计算（286 → 288 MHz）。镜像内没有 120 Hz 模式表、没有运行时刷新切换路径，因此 120 Hz 仍为**未验证/不支持启用**。下一步：用 Slot present 计数和 armGBA committed-frame 计数建立独立 UI/GAME FPS；在精确 panel/revision、120-Hz clock/timing、VBlank/TE boundary 与 scanout/cache ownership 闭合前，不接入硬件 writer、不把 120-Hz candidate 标成 supported。


## 7. 续接规则

新的工作轮次按以下顺序恢复上下文：

1. 先读取本文和 GitHub 当前分支 HEAD / 最新 Actions 状态；本文的 HEAD 是核对时快照，不应假设之后没有新提交。
2. 当前代码只在 `porting/linkslot-1.0.45-feasibility` 上推进；先检查分支差异与最新 CI，不重复建立已有分支/文件。
3. 依任务读取专项文档：
   - CPU 调频：本文 + [H700 CPU Performance Service / DVFS](h700-cpu-performance-service.md) + [H700 CPUX clock-source audit](h700-cpux-clock-source-audit.md) + [RG34XX CPUX live audit](rg34xx-cpux-live-audit-2026-11-25.md)
- FDT OPP parser: [`tools/inspect_h700_fdt.py`](../tools/inspect_h700_fdt.py) + [`tools/test_inspect_h700_fdt.py`](../tools/test_inspect_h700_fdt.py); parser-v2 needs a new live inventory capture.
- OPP/cpufreq source check details: [RG34XX CPUX live audit §1.5](rg34xx-cpux-live-audit-2026-11-25.md).
   - 总体路线： [roadmap](roadmap.md)
   - 最新 Linkslot 源码差异： [1.0.49 / 1.1.0 refresh](linkslot-1.0.49-1.1.0-refresh.md)；历史 1.0.45 适配记录：[1.0.45 portability update](linkslot-1.0.45-portability-update.md)
   - LK/H700 runtime 架构： [Linkslot H700 runtime architecture](linkslot-h700-runtime-architecture.md)
   - BL33/内存交接： [RG34XX boot handoff audit](rg34xx-boot-handoff-audit.md)
4. 只把 CI 明确通过的提交标为已验证；host compile 不等于实机启动，合成 OPP 不等于真实可用频点。
5. 每轮完成后先更新本文，再更新 roadmap 和对应专项文档；把新 commit SHA、Actions run URL、失败及尚存风险写入本文。


**第三方 H700 120 Hz 实现审查（2026-11-25）：** 已审查 [`pvaibhav/slot` `5206e3fa39aa4a9b702cd9048a07dab3b5ab95da`](https://github.com/pvaibhav/slot/tree/5206e3fa39aa4a9b702cd9048a07dab3b5ab95da)。该 fork 的 Linux 侧实现确实比我们当前 policy-only 完整：`PanelRefresh::probe()` 对 model/panel/DT timing 严格 allowlist，使用 `sunxi_dump` 写 `DIVIDER 0x06511044` / `PLL 0x03001040`，120 Hz 先 divider 后 PLL，60 Hz 先 PLL 后 divider，读回两寄存器并在失败时 best-effort 回滚 60 Hz；启动时应用，唤醒时在开背光前重应用。其测量工具读取 LCD IRQ，而非依赖 stale `ref_fps`。但 **不能直接移植到本机**：fork 对 target `rg34xx` 的 gate 要求 `fog_fj035fhd05_v1 + 720×480 + lcd_dclk_freq=26 + HT/VT=820×536`，而本机最新 live FDT 是 `rg34xx_v1`；fork 自己也注明非 SP RG34XX 没有连接实机做 live test。BaseOS fleet panel survey 同样将 RG34XX 标为 `rg34xx_v1`。此外该 fork 设定为全局默认 120 Hz，启动/唤醒恢复，不提供独立 UI 偏好与 GAME 120 Hz 开关；与我们的 per-scene policy 不同。详细分析见 [`slot-pvaibhav-120hz-review.md`](slot-pvaibhav-120hz-review.md)。结论：借鉴 strict gate、C HAL owner、write ordering、readback、rollback 和 IRQ 验证；不复制其地址/数值或修改 panel allowlist。live FDT timing/interface 与 TCON/PLL 只读读回均已完成；下一项改为匹配 kernel #19 的 `rg34xx_v1 + lcd_type=old` 初始化、PLL 位域与时钟父链，并完成 UI present / armGBA committed-frame 独立计数。硬件 writer 继续关闭，`hardware_applied=0`。



## 日志索引（2026-11-25 → 2026-11-30）

每个文件是一天的工作流水，含当日全部审计结论、命令、CI run 号与证据边界。
`PROJECT-STATUS.md` 原文为倒序追加，`roadmap.md` 原文为正序，两处同日内容已合并去重。

| 日期 | 文件 | 小节数 | 当日主线 |
|---|---|---:|---|
| 2026-11-25 | [journal/2026-11-25.md](journal/2026-11-25.md) | 2 | armGBA 逆向、Slot 实机采集、显示/ION 取证基线 |
| 2026-11-26 | [journal/2026-11-26.md](journal/2026-11-26.md) | 52 | 120 Hz 判定、输入路由抽取、LK event-step 接入、FPS 采样 |
| 2026-11-27 | [journal/2026-11-27.md](journal/2026-11-27.md) | 22 | 无拆机/独立 TF1/PI12 路线确立；BL31 suspend 与 RTC 静态审计 |
| 2026-11-28 | [journal/2026-11-28.md](journal/2026-11-28.md) | 93 | M1 SPL 链接、只读 GPT/固件适配器、PMIC AXP2202 运行时确认 |
| 2026-11-29 | [journal/2026-11-29.md](journal/2026-11-29.md) | 128 | Boot0/SPL2 手递手解码、M1 geometry-only 契约、文档校订 |
| 2026-11-30 | [journal/2026-11-30.md](journal/2026-11-30.md) | 38 | BL31→BL33 内存边界、Data Abort host 执行、UART0 一次性板级探测方案、BootROM LBA 证据收敛、secondary-core hold-off 静态资格化、32 KiB slot 链接期约束、Linkslot 1.0.49 H700 feasibility 105/105 通过 |

> 拆分前：`PROJECT-STATUS.md` 4,687 行 / 834 KB，`roadmap.md` 1,389 行 / 204 KB。
> 拆分后：共 297 个历史小节迁入 5 个按日文件，正文逐字保留；两个主文件只留结构化章节与本索引。
