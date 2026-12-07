# P4：generation provenance lock（2026-12-07）

**结论：** 设备 marker 与 rebuild generation 的身份差异已变成可复核、不可静默消除的记录；没有重生成任何 generation。

## 1. 记录内容

`config/h700-generation-provenance.json`

| 记录 | 值 | 来源 |
|---|---|---|
| `deployed_marker` | `022f0d88…c0fee` | 设备归档 marker（RG34XX stock） |
| `rebuild_generation` | `4056a2de…d1310` | pinned BaseOS rebuild，run 47751287753 |

```json
"drift_status": "unexplained",
"approvals": { "deployment_approved": false, "regeneration_approved": false }
```

## 2. 检查器

`tools/check-h700-generation-provenance.py`

| 退出码 | 含义 |
|---|---|
| 0 | 两个值相等（当前**不会**发生） |
| 2 | 记录本身不合法：缺记录、非 64 位十六进制、缺 source、approvals 被置真 |
| 3 | 值不同 → 打印具体 drift 列表，声明"解释前不得发布新 generation" |

只读记录文件，不生成、不改写、不写磁盘（除非显式 `--json-out`）。

## 3. 为什么 CI 断言"漂移仍然存在"

workflow 里那一步不是"要求相等"，而是：

```
期望 exit 3（未解释的漂移）
若结果变成 0 —— 说明有人把记录改成了相同值 —— 步骤失败
```

这样处理的原因是：把 mismatch 静默抹平（改记录或重生成）才是真正的风险；让 CI 断言"漂移仍在且未被解释"，既保持绿灯，又阻止悄悄消除证据。

## 4. 变异测试

`scripts/test-h700-generation-provenance.py` 覆盖 6 例：漂移 → 3、相等 → 0、缺记录 → 2、短哈希 → 2、空 source → 2、approvals 为真 → 2。

## 5. CI 证据

```
run 47816074327 @ 2d142ca8  H700 generation lock  success
```

## 6. 边界

- 本步只锁定**已记录的**两个身份，没有重新计算 generation；差异的具体来源（source pin、build 环境、时间戳参与方式）仍未解释；
- `deployment_approved` / `regeneration_approved` 保持 false；
- 未写卡、未上机、未改任何 BaseOS 产物。
