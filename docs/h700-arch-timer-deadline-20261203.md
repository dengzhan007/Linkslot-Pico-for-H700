# Generic Timer 截止时间支持（host-only，2026-12-03）

**状态：** 进行中（host 预集成）。只读的单调时钟服务已存在（`h700_arch_timer.c`），本文件记录补齐的"截止时间/comparator"部分。
**位置：** `platform/h700/runtime/h700_arch_timer_deadline.{h,c}`、`platform/h700/runtime/tests/arch_timer_deadline_host_test.c`、`scripts/test-h700-arch-timer-deadline.sh`。

## 1. 为什么单独一层

`h700_arch_timer.c` 只做 `CNTVCT/CNTFRQ` 读取并暴露 `monotonic_ms`。调度需要的是另三件事：微秒↔tick 换算、跨一次 64 位回绕仍成立的到期判定、以及编程 `CNTV_CVAL`。

把 CP15 写留在 board 代码、本层只接受 `read_counter`/`write_compare` 回调，换来的是：算术与顺序可以在 host 上完整回归，不必猜 BL33 的 trap 状态。

## 2. 语义

- 换算**饱和**而不回绕：`us_to_ticks(UINT64_MAX, 24 MHz)` 返回 `UINT64_MAX`；频率为 0 返回 0。
- 到期判定用有符号差 `(int64_t)(now - deadline) >= 0`，因此单次 64 位回绕会被解释为"已到期"，而不是永远不到期。
- `program_after_us()` 读计数器、加 tick、写比较寄存器；`now + ticks` 溢出时返回 `ERANGE` 且**不写**。
- `disarm_compare()` 写入 `UINT64_MAX`（"never"）。
- 频率为 0、回调缺失一律 `EINVAL`。

计时频率取 24 MHz：`docs/h700-generic-timer-gic-evidence-20261129.md` 记录的目标 DTB `clock-frequency = 0x16e3600` 与 Linux 启动日志一致。CNTVCT 在 BL33 可读已由既有 AArch32 只读路径与匹配 BL31 的 `CNTHCTL_EL2=3` 交接证据支持。

## 3. host 证据

`sh scripts/test-h700-arch-timer-deadline.sh`（CI 带 ASan/UBSan）4 个用例：换算（含 1 µs@24 MHz、饱和、零频率）、到期判定（前/等于/后/回绕）、编程与溢出拒绝（`ERANGE` 时不写）、非法参数与 disarm（写入 `UINT64_MAX`）。

本地 TCC 通过；CI 由同一脚本在 sanitizer 下再跑一遍。

## 4. 边界与下一步

- 没有写 `CNTV_CTL`（IMASK/ENABLE）、没有使能定时器中断、没有改 `CNTFRQ`：这些属于 board bring-up，需要单独证据与授权。
- 没有接 PPI 10/11/13/14 的 GIC 配置；与 GIC 的联合验证要在向量与中断通路具备后进行。
- 无实机证据；B 阶段仍未开始。

## 5. 与 GIC 的联合时序（host）

`platform/h700/runtime/tests/h700_timer_irq_integration_test.c` 把三块拼起来跑一个"调度 tick"：假计数器 + 假 GIC 寄存器文件，1 ms 周期。

断言序列：截止前不触发 → 到期时 `GICC_IAR` 返回该 PPI → `dispatch_once` 调用 handler → handler 内**重编程**下一个截止 → handler 返回后才写 `EOI` → 两轮后比较寄存器推进到 3 ms → spurious 不产生假 tick → 全程无越界访问。

中断号取 DT 里列出的 arch-timer PPI 之一（13/14/11/10）并仅作不透明 ID 使用：**哪个 PPI 对应哪个 timer 是板级映射决定**，不在本测试里断言。

这验证的是 C 层契约（顺序、重编程、EOI 时机），不涉及向量表、VBAR、GIC 分组策略或任何硅片行为。