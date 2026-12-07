# P3a：capsule → recovery 映射（2026-12-07）

**结论：** capsule/attempt 语义已以 host 测试的形式钉在 recovery policy 上，CI 通过。不涉及任何持久存储或 MMIO 写入。

## 1. 映射表

| 持久观察 | 映射事件 | 期望动作 |
|---|---|---|
| attempt pair 全零（新鲜启动） | `PRE_COMMIT_FAIL`（预算 >1） | `retry-direct` |
| attempt pair 非零且无 ack | `BUDGET_EXHAUSTED` | `boot-stock` |
| 已 commit 后复位 | `POST_COMMIT_RESET` | `boot-stock` |
| 请求 vendor resume | `VENDOR_RESUME` | `refuse` |
| generation 与 pinned 不符 | `GENERATION_MISMATCH` | `boot-stock` |
| 预算已耗尽 | `PRE_COMMIT_FAIL` | `boot-stock` |

映射依据（均为已记录机制，不是硅片推断）：

- `boot_plan()` 只在 pair 全零时选 `NATIVE_ATTEMPT`，pair 非零走 `STOCK_RESUME`；
- pair 只由 Linux 健康监督者 `attempt_ack` 清除，裸 shim 永不 ACK ⇒ 一次性闩锁；
- direct 路径不加载 vendor monitor，因此 `vendor_resume` 只能是拒绝，不能当回退。

## 2. 测试覆盖

新增 `platform/h700/boot/tests/h700_recovery_capsule_mapping_test.c`，10 条场景断言：

1. 单次预算失败 → stock；
2. 有剩余预算失败 → retry；
3. 未 ack 的 pair → stock；
4. commit 后复位 → stock；
5. commit 后报 pre-commit 失败 → refuse（输入自相矛盾）；
6. 无 commit 的 post-commit 复位 → refuse；
7. generation 漂移 → stock；
8. vendor resume → refuse；
9. 未知事件 → refuse；
10. 终态事件不改变预算与 commit 标志。

已接入 `h700-p3-contract.yml`（编译 + 运行），并加入其 `paths`。

## 3. CI 证据

```
run 47814308060  @ 1164dfce  H700 P3 boot contract  success
```

## 4. 边界

- 只验证**决策映射**，不验证持久化：RTC/GP 写入、掉电一致性、真实 attempt pair 的复位后行为均未实施；
- `watchdog` 时间预算仍为 policy，`measured=false`；
- 安全门不变。

## 5. 下一步

P3b：为 Boot0 → SPL2 → SPL → TOC → BL33 与 second-stage 建立来源、运行时区间、owner、lifetime、cacheability/permissions；无法解析的字段保持 UNKNOWN，`H700_MEMORY_LAYOUT_APPROVED` 保持 false。
