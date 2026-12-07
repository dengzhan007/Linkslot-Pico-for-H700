# T3：memory owner 与 2 MiB / 4 MiB 窗口契约（2026-12-07）

**结论：** 4 MiB payload 与当前单一 2 MiB 窗口的矛盾已写进契约并**被 checker 强制**：可以登记 4 MiB 目标，但只能标记为 `blocked` 且必须给出阻塞原因；把它改成 `supported` 会直接失败。`boot0-code` 仍无运行时地址，且现在**不允许**用文件偏移冒充运行时范围。

## 1. 窗口契约

```json
"payload_window": {"base": "0x50000000", "bytes": "0x200000", "stage": "second-stage"},
"payload_target_bytes": "0x400000",
"payload_target_status": "blocked",
"payload_target_blocker": "the current contract provides one 2 MiB window; a 4 MiB payload needs a new window strategy that is neither proven nor approved"
```

checker 检查三件事：

1. `payload_window.stage` 必须存在，且其 `base/bytes` 与窗口完全一致（防止窗口与 stage 各自漂移）；
2. 目标 > 窗口时，`payload_target_status` 必须是 `blocked`；
3. `blocked` 必须带非空 `payload_target_blocker`。

这样"4 MiB 能跑"不可能靠改一个字符串成立——要么扩大窗口（需要新证据），要么保持 blocked。

## 2. 文件偏移不再能冒充运行时地址

`kind: "file"` 的 stage 现在禁止出现 `base` / `bytes` / `entry`：

```
FAIL: boot0-code: a file stage cannot declare runtime base
```

`boot0-code` 维持 `file_offset: 0x21300`、`owner: unknown`、confidence `unknown`。文件里那个 `0x21300` 是包内偏移，与运行时地址没有推导关系——这条规则把"看起来像地址"的诱惑直接堵住。

## 3. 仍未闭合（保持 unknown）

| 项 | 现状 | 为什么还不行 |
|---|---|---|
| `boot0-code` 运行时区间 | unknown | 现有观测只能给出文件偏移；BL31 侧加载地址需要新的观测手段 |
| `bl33-slot` owner | unknown | 尚未证明由 BL31 还是 SPL 写入 |
| 全局 cacheability | unknown | MMU 全程关闭，无页表/MPU 证据 |
| second-stage 之外的 payload 区 | 不存在 | 当前只有一个 2 MiB 窗口 |

因此整体判定仍是 `incomplete`（退出码 5），workflow 按预期接受它；`memory_layout_approved` 保持 `false`。

## 4. 为什么 4 MiB 不能被"分块"悄悄绕过

分块读取解决的是**传输**（4 MiB 分多次读入），不是**驻留**。payload 要被完整执行，就需要连续可执行区间；两个不连续的 2 MiB 窗口会把"payload 是一段连续镜像"这个前提打破，属于新的加载器设计，不是当前契约的推论。所以这里记录的是 `blocked`，不是"用分块糊过去"。

## 5. CI 证据

```
run 47823346990 @ cb1a7244  H700 P3 boot contract  success
```

新增 4 条变异用例：4 MiB 标 supported → 失败；blocked 无原因 → 失败；file stage 声明 base → 失败；窗口与 stage 不一致 → 失败。

## 6. 边界

- 未改任何加载代码，未新增窗口；
- 未放宽 `memory_layout_approved`；
- `H700_MEMORY_LAYOUT_APPROVED` 仍为 false，无 canary、无上机。
