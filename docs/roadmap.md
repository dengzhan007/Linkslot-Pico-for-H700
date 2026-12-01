# 开发路线与阶段验收

本文只定义**未来阶段、依赖顺序和验收标准**。当前进度与具体阻断统一见 [CURRENT-STATE.md](CURRENT-STATE.md)；按日证据见 [journal/](journal/)。本文件不追加逐日流水。

## 总体原则

1. 先证明最小 LK BL33 proof-of-life，再建设完整运行时，最后集成 Linkslot 产品。
2. 首台设备只针对 RG34XX 非 SP / H700；不把 MTK、H616 或 RG34XX SP 的寄存器、时钟和电源参数直接套用。
3. 上游 Linkslot 固定使用 main 1.0.49；上游升级通过独立快照、差异审计和可重复 overlay 完成。
4. host tests / cross-build / Unicorn 只证明其明确覆盖的范围，不替代实机资格化。
5. 任何设备写入、外设寄存器施加或 payload 执行都必须单独通过安全审查和授权。

## Milestone A — 最小可诊断 LK 启动

**目标：** 沿现有 stock Boot0 / SPL / vendor BL31 路径进入 32 KiB AArch32 BL33 loader extent，执行 pinned LK CRT0、异常向量和最小 `kmain`，通过 UART0 发出唯一成功标记，然后 halt。

**A 范围内：**
- 真实 LK 入口和最小链接，不启动完整 scheduler。
- 有界、只写的 UART0 proof-of-life writer；仅依赖经证明的继承状态。
- 固定 native / SPL / capsule / loader 的输入身份、完整 hash、readback 和可重复 artifact。
- 证明 loader slot 的 silicon ownership / lifetime；证明首测观测链在 BL33 阶段可用。
- 精确 preflight、恢复步骤、单次授权和少量重复冷启动。

**A 不包括：** GIC/timer、scheduler、heap/newlib、SD/VFS、Rust 前端、显示、输入、音频、RTC 或模拟器核心。这些不应倒灌为首测前置条件。

**验收：**
1. host 侧构建与包裹/链接边界可重复，raw 不越过 32 KiB extent。
2. memory ownership/lifetime 有足够硅片侧证据，候选范围不与 BL31/secure/DMA/其他 master 冲突。
3. UART marker 从实际 BL33 入口可观测；静默时有明确的失败归因路径。
4. 用户对精确镜像和单次测试明确授权；冷启动结果可重复。
5. 所有安全标志只有在对应证据闭合后才更新，不以构建成功替代硬件验收。

## Milestone B — H700 平台运行时

只有 A 的最小入口完成重复启动后才开始。优先顺序：

1. 异常与故障日志、单核初始化、generic timer 和 GIC 基本路径。
2. 明确内存布局后建立 heap / newlib；先单核运行，不默认启用 SMP。
3. UART/console、SDC0 只读 block path、GPT、FAT mount 与只读 VFS；写入能力需另行建立 flush、atomic replace 和掉电一致性契约。
4. 输入、显示、音频、RTC、关机和电源服务，逐项按板级 profile 验证。
5. 证明 CPU1–CPU3 初始状态与锁语义，之后才决定是否支持多核。

B 阶段的验收对象是独立平台服务与生命周期，不是完整游戏产品。

## Milestone C — Linkslot 产品层

在所需 B 服务具备可用实现后逐项接入：

- Rust `no_std` Linkslot 游戏库、菜单、配置、语言、输入映射和用户工作流。
- GB / GBC / GBA 三类核心；核心以静态 C/C++ 库接入版本化 Core ABI。GBA 首选 mGBA；只有存档格式或性能验证不满足要求时再评估 gpSP / armGBA。
- 电池存档与即时状态分开管理；手动电池存档/云同步，长按电源仅写即时恢复状态，不自动联网同步。
- 家庭 LAN Web 管理、MOD、调试入口和安全的更新/恢复流程。
- 完整真实 ROM 回归：输入、视频、音频、即时状态、电池存档、掉电行为和长时间稳定性。

具体用户可见行为以 [decisions.md](decisions.md) 为准。

## 后续性能与显示策略

CPU 频率模式、Boost、120/60 Hz 场景切换和 LED 生命周期属于后续硬件功能，不是 A/B 的替代目标。任何此类功能必须先建立 RG34XX 精确板级 profile、时钟/电压/热约束、写入顺序、readback、超时和 rollback；不得照搬其他 SoC 或其他面板数值。在所需证据齐备前保持 display-only / unavailable，不启用硬件 writer。

## 验证与交付

每个任务必须声明：
- 目标里程碑及它解除的具体依赖；
- 输入源码、设备/板型和不可变版本；
- 可复现命令或 workflow；
- pass/fail 判据和失败后的停止条件；
- host 结果、静态证据和实机证据的边界；
- 是否涉及设备 I/O、寄存器施加、存储写入或 payload execution。

历史编号和过程记录不再写入本路线图；查过去某天做过什么，请读 [journal](journal/) 与对应专题报告。