# T4：recovery 状态机故障注入（2026-12-07）

**结论：** 对仓库内**真实**的 `h700_recovery_policy` 做了有界穷举故障注入，全部通过；capsule decode / attempt pair / ack 序因本仓库无实现，按 T4 规则**不构造伪模型**，显式记为 unknown。

## 1. 真实实现的范围

```c
struct h700_recovery_state { uint32_t attempts_remaining; int committed; };
```

五个事件：`PRE_COMMIT_FAIL`、`POST_COMMIT_RESET`、`GENERATION_MISMATCH`、`BUDGET_EXHAUSTED`、`VENDOR_RESUME`；三个动作：`RETRY_DIRECT`、`BOOT_STOCK`、`REFUSE`。

## 2. 注入覆盖

| 用例 | 断言 |
|---|---|
| 预算遍历 `attempts=0..4` | 每次失败递减；减到 0 返回 `BOOT_STOCK`；耗尽后再失败仍 `BOOT_STOCK`，**不下溢** |
| commit 后失败 | `REFUSE`，且不消耗预算、不改变状态 |
| commit 后复位 | `BOOT_STOCK` |
| **未 commit 就复位** | `REFUSE`（见第 4 节） |
| 终止事件（generation mismatch / budget exhausted） | 恒 `BOOT_STOCK`，可重复，不改预算与 latch |
| `VENDOR_RESUME` | 恒 `REFUSE` |
| NULL state / 非法事件 | `REFUSE` |
| 穷举序列 | 2 个起点 × 长度 1..4 × 5 事件 = 1560 条序列：预算单调不增、latch 单调不降、终值不超过起点 |

## 3. 一个真实的行为差异

`POST_COMMIT_RESET` 在**未 commit** 时返回 `REFUSE`，不是 `BOOT_STOCK`。

理解：策略无法区分"复位发生在提交之前"和"提交记录本身没写成功"，于是选择拒绝而不是宣称回落到 stock。**fail-closed 是成立的**，但它的实际后果是设备停在拒绝状态，而不是走 stock 冷启动。这一点在 P3a 的映射表里没有被单独强调，本次用断言把它锁住并写进文档——上机前需要明确：拒绝之后由谁负责复位（watchdog 还是外部）。

## 4. 明确不覆盖的部分（unknown，非遗漏）

| 项 | 状态 | 原因 |
|---|---|---|
| capsule 字节级解码（magic/长度/FNV/截断） | 不能确认 | 本仓库只有策略状态机；BaseOS 的 capsule 实现不在本树，也不是 BL33 直启的实际路径 |
| attempt pair 两端值不一致 | 不能确认 | 没有 pair 读取实现 |
| ack 前后复位 | 不能确认 | 状态机没有 ack 概念 |

按 T4 的验收条款，这里**停止并记录 unknown**，不写一个"看起来像"的解码器来凑测试覆盖。

## 5. CI 证据

```
run 47824669578 @ 637997b3  H700 P3 boot contract  success
```

首次提交（`322707dc`）因 `int` 与 `uint32_t` 比较触发 `-Werror=sign-compare`，已修正 latch 字段类型后通过——这条失败本身说明 `-Wall -Wextra -Werror` 是有效的。

## 6. 边界

- 纯 host，未写 RTC/GP/WDT，无持久写入，未上机；
- 未改策略语义，只增加断言；
- `redeployable`/`bootable` 等门未变。
