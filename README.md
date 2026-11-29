# Linkslot Pico for H700

> **接手本仓库：先读这四份（全部必读，第 3 份是强制规则）**
>
> | # | 文档 | 作用 | 什么时候读 |
> |---|---|---|---|
> | 1 | [**仓库主索引** `docs/INDEX.md`](docs/INDEX.md) | 仓库情况、任务目标、实施方案、验收标准、当前进度、文档导航，一页看完 | 每次接手的第一份 |
> | 2 | [**当前状态** `docs/CURRENT-STATE.md`](docs/CURRENT-STATE.md) | 单一事实源：阶段、安全门、已决策事项、未闭合阻断项、下一步 | 读完索引立刻读 |
> | 3 | [**文档编写与更新规则** `docs/DOCUMENTATION-RULES.md`](docs/DOCUMENTATION-RULES.md) | **强制性**：一个事实只写一处、结论变更必须就地更正、状态词表、提交前检查 | **改任何文档（含 README、journal、reports 报告）之前必读** |
> | 4 | [执行准则 `docs/DEVELOPMENT-EXECUTION-PRINCIPLES.md`](docs/DEVELOPMENT-EXECUTION-PRINCIPLES.md) | 每个工作轮次的边界与停止条件 | 动手写代码/做审计前 |
>
> 过程证据与逐日流水在 [docs/journal/](docs/journal/)。**四份都是必读，第 3 份不要跳过**——本仓库历史上的主要问题就是文档被反复追加而无人就地更正。

面向 Anbernic H700 系列掌机的低功耗裸机游戏平台，首台目标设备为 **Anbernic RG34XX（非 SP）**。

本项目以 GammaOS Pico / LK 的裸机运行架构为底层技术参考，以 [linkSlot](https://github.com/luguiyi/linkslot) 作为唯一前端和用户功能来源；不完整移植 GammaOS Pico 的前端，也不把现有 Linux Linkslot 二进制直接搬进 LK。

## 目标语言与运行时架构

**长期目标：以 C 为底层、Rust 为前端业务层、C/C++ 为模拟器核心的裸机系统。** 这是后续设计、代码归属和验收的统一方向：

- **C + ARM 汇编：** GammaOS LK/BL33、启动交接、H700 BSP/HAL、时钟/中断/内存/显示/输入/音频/SD/电源等硬件服务，以及必要的 newlib/Core ABI 适配。硬件寄存器访问、启动入口和板级资源所有权由这一层控制。
- **Rust：** Linkslot 前端业务层及 LK 运行时集成，优先复用上游数据模型、输入状态机、UI 状态转换、游戏库/菜单业务、配置和渲染命令；设备目标采用 no_std，只通过明确的 C ABI/HAL 服务访问底层，不携带 Linux std、线程、进程或动态库假设。
- **C/C++：** GB/GBC/GBA 模拟器核心，以静态链接方式接入统一 Core ABI；核心与 Rust 前端隔离，ROM、输入、视频、音频、即时状态和电池存档通过窄接口传递。
- **Python/Shell：** 仅用于开发机上的源码审计、补丁生成、构建编排、固件/报告检查和 CI；不得进入设备启动链、常驻进程或游戏运行路径。

目标不是把 Linkslot 全量翻译成 C，也不是让 Rust 重新实现硬件驱动。Rust/C 之间的边界必须显式、可测试；模拟器核心保持独立，避免前端或 HAL 依赖某一个核心的内部实现。当前 renderer、VFS 和 mGBA 结果仍属于 host/CI 验证，不代表裸机系统已完成或可启动。

## 项目目标

- 开机直接进入 Linkslot 游戏库，首期只支持 GB / GBC / GBA。
- 本项目只有一个前端，不建设多前端框架或动态前端插件系统。
- 采用不依赖 Linux 待机的运行方式；长按电源键时只保存即时恢复状态并完全关机。
- 电池存档由用户显式保存；云存档同步由用户显式触发。关机不自动写入电池存档，也不触发云同步。
- 保留 Linkslot 的云同步协议、Lua MOD 格式/API、家庭 LAN Web 管理的数据与交互设计。
- 保留 GammaOS Pico 已有的校色、LCD 滤镜、遮罩/显示效果、金手指等能力，并继续扩展 Linkslot 的游戏设置。
- 保留开发调试入口：优先评估 USB ADB；Wi-Fi SSH 作为网络服务完善后的可选通道。不得为了调试常驻高功耗待机。

## 当前开发基线

- **首台目标设备：** Anbernic RG34XX（非 RG34XX SP）。
- **硬件平台：** Allwinner H700，四核 Cortex-A53，Mali-G31 MP2，1 GB LPDDR4，720×480 屏幕，无 eMMC。
- **启动介质：** 只考虑 SD 卡启动；不设计 eMMC 安装或回退到原 Linux/BaseOS 的启动流程。
- **硬件证据：** [RG34XX 硬件基线](docs/rg34xx-hardware-profile.md)，其中区分了 BaseOS 已验证行为、固件分析结果和仍待裸机验证的项目。
- UI / 用户功能最新来源：[upstream/linkslot 归档快照](https://github.com/dengzhan007/Linkslot-Pico-for-H700/tree/upstream/linkslot)（main 1.0.49、DEV 1.1.0、test 1.0.60）；公开参考仓库：[luguiyi/linkslot](https://github.com/luguiyi/linkslot)
- 裸机 / LK 参考：[TheGammaSqueeze/lk-mt6785](https://github.com/TheGammaSqueeze/lk-mt6785)
- 首期平台：GB、GBC、GBA。
- 核心建议：GB/GBC 优先 Gambatte；mGBA 保留为 GB/GBC 可选核心。GBA 优先 mGBA，gpSP 作为备选；armGBA-pico 暂列实验候选，待 mGBA 存档兼容验证后再决定是否进入正式候选。
- Web 管理仅面向家庭 LAN，默认不强制密码；预留简单易用的可选密码/访问令牌设置。服务不得监听 WAN 或公网接口。

## 当前工程进展

**状态入口：** [项目当前状态与续接记录](docs/PROJECT-STATUS.md)。此文件记录当前工作分支、HEAD、最近 CI、已完成工作、硬件门槛和下一步任务；每轮移植后同步更新。

- 当前移植工作分支：`porting/linkslot-1.0.45-feasibility`（分支名保留历史）；当前目标源码基线为 Linkslot main 1.0.49。现有 1.0.45 代码/CI 需迁移复验。旧 1.0.36 分支仅保留历史验证。
- 已完成多个 Linkslot 纯业务 `no_std + alloc` crate 的抽取、三核心 picker 状态机、H700 software renderer、C Input ABI/queue、Libretro VFS v3、真实 mGBA AArch32 静态 archive 构建和 host/cross-build 集成验证。
- H700 只读存储 host 路径已覆盖 sdc0/CMD17 → GPT → FAT → Libretro VFS；尚未完成目标机真实 sdc0 MMIO、实体卡读扇区和文件写入/断电一致性验证。
- GammaOS LK AArch32 BL33 的部分 overlay、CRT0/vector、Cortex-A53 编译参数和 VBAR host/cross-build 检查通过；Milestone A 的极简 `kmain` 已在 32 KiB 槽内与真实 CRT0/异常向量/`arch_disable_ints` 完成 host 链接（raw 6,252 B，`_end=0x4a003890`）；**尚未完成完整 LK target link、可刷写镜像或 RG34XX 实机启动**。详见 [当前状态](docs/CURRENT-STATE.md)。
- 已实现 H700 CPU OPP 纯 C 策略选择器及版本化 CPU Performance Service ABI v1；当前 facade 只做策略规划和遥测字段分离，明确返回 `POLICY_ONLY`，没有 PLL/PMIC 写入。详见 [CPU Performance / DVFS 设计](docs/h700-cpu-performance-service.md)。
- 已增加 RG34XX 显示刷新策略后端：UI 默认请求 120Hz、游戏请求 60Hz、UI 偏好可选 60/120Hz；目前仅是纯 C policy/profile，未接入 Frontend 或持久化，也未实现真实 TCON/CCU/PLL 时序切换。参考时序和面板差异见 [Display Refresh Policy](docs/h700-display-refresh-policy.md)。
- 已加入 Rust `no_std` CPU Service 客户端，并通过 [runtime slices #45387192778](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45387192778) 验证；目前仍未接入 Linkslot 设置界面、实际 service 初始化或硬件 DVFS actuator。
- 最近 CPU Service v1 验证：[runtime slices #45387192778](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45387192778) 通过 Rust workspace tests、AArch32/AArch64 `no_std` 检查和 Linkslot overlay 编译；[H700 compile check #45387293421](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45387293421) 通过 C ABI layout assertions、host regressions 和 AArch64/AArch32 ARM/Thumb-2 编译。
- 启动交接、保留内存、secondary CPU、显示/输入/音频/RTC、温控和真实 CPU OPP 等硬件证据仍未全部闭合；不得把 host compile 说成设备运行通过。

本地运行 H700 C/汇编编译矩阵：

```sh
sudo apt install clang llvm
bash scripts/build-h700-objects.sh
H700_ARCH=aarch32 H700_A32_STATE=arm bash scripts/build-h700-objects.sh
H700_ARCH=aarch32 H700_A32_STATE=thumb bash scripts/build-h700-objects.sh
```

详细说明见 [H700 构建基础](docs/h700-build-scaffold.md) 和 [开发路线与阶段验收](docs/roadmap.md)。

## Linkslot 上游同步

项目不要求直接使用原版 Linkslot Linux 发布包。目标是尽量保持上游业务逻辑和数据语义，将 H700/LK 适配放在独立目录，减少每次更新时需要重新移植的范围。

**当前源码基线：** Linkslot main 1.0.49，归档于 `upstream/linkslot` 根目录（851 个源码文件）。`test/` 已前移至 1.0.60（854 个文件，相对 main 85 个文件变更、3 个新增），**不再与 main 相同**；`DEV/` 为 1.1.0（875 个文件），作为第二阶段差异审查对象。原始来源 commit、归档 commit、851/875/854 文件清单和差异说明见 [三分支上游基线](docs/upstream-baselines.md) 与 [1.0.49/1.1.0 更新审查](docs/linkslot-1.0.49-1.1.0-refresh.md)。此前 1.0.45 的适配和 CI 仅是历史验证，不能视为 1.0.49 已通过。归档目录不是原始上游 Git 历史的完整 mirror。

特别注意：Linkslot 当前 `device` feature 仍是 AArch64 Linux/`std` 后端，不是 LK/bare-metal。后续以窄 `no_std` Rust 业务运行时承载前端逻辑，通过 H700 C HAL 和静态 Libretro C ABI 接入设备服务；不得把 Linux `device_app` 当作裸机入口。GammaOS LK 参考分支和当前 BL33 候选为 AArch32，Rust 与模拟器静态核心必须按该 ABI 构建。

具体规则见 [Linkslot 上游同步与移植边界](docs/linkslot-upstream-sync.md)、[三分支源码基线](docs/upstream-baselines.md)、[1.0.49/1.1.0 更新审查](docs/linkslot-1.0.49-1.1.0-refresh.md) 和 [总体路线图](docs/roadmap.md)。

## 重要设计文档

- [仓库主索引（目标/方案/验收/进度/导航）](docs/INDEX.md)
- [当前状态（阶段、安全门、阻断项、下一步）](docs/CURRENT-STATE.md)
- [**文档编写与更新规则（强制）**](docs/DOCUMENTATION-RULES.md) — 改任何文档前必读
- [执行准则（每轮工作的边界与停止条件）](docs/DEVELOPMENT-EXECUTION-PRINCIPLES.md)
- [RG34XX 硬件基线](docs/rg34xx-hardware-profile.md)
- [RG34XX 启动交接审计](docs/rg34xx-boot-handoff-audit.md)
- [RG34XX 首轮实机只读 Inventory](docs/rg34xx-live-inventory-2026-11-22.md)
- [总体架构与硬件边界](docs/architecture.md)
- [已确认的设计决策](docs/decisions.md)
- [模拟器与存档兼容性](docs/emulator-save-compatibility.md)
- [开发路线与阶段验收](docs/roadmap.md)
- [H700 AArch64 构建基础](docs/h700-build-scaffold.md)
- [H700 newlib/LK 运行时适配与堆安全边界](docs/h700-newlib-runtime.md)
- [上游源码基线](docs/upstream-baselines.md)

## 项目状态

目前为设计与硬件可行性验证阶段，尚无可刷写固件。任何构建产物在完成 RG34XX 实机验证之前都不得标记为可用发行版。

## 原则

1. 先验证 RG34XX SD 启动、显示、输入、SD 读写和完全关机路径，再接入完整 Linkslot UI。
2. 数据格式优先兼容 Linkslot；不得无必要改变 Games / Saves / States / Cheats / linkSlot 目录语义。
3. 任何自动存档、同步和关机行为必须遵守 `docs/decisions.md`。
4. 首期目标是 RG34XX / Allwinner H700 / Cortex-A53；不能将 MT6785/MTK 特有驱动或其他 SoC 的寄存器、DMA 参数直接用于 H700。
5. 上游代码和第三方核心必须保留许可证、NOTICE、对应源码及构建来源。
