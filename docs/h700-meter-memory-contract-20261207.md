# 任务 4/6：分段计量与单一内存契约（2026-12-07）

**范围：** 审计任务 4（AArch32 分段计量与报告）与任务 6（第二级 memory contract）。  
**边界：** host/CI；无实机操作、无 DMA。所有速率仍是 host 逻辑验证，真实数字只能在 Cortex-A53 上取得。

## 1. 任务 4：把加载预算拆成三段

### 为什么不能靠时间差

loader 每 64 KiB 做一次「读一块 → 算一次 CRC」，读和 CRC 交替出现，读间隔之间夹着 CRC，用相邻读的时间差无法分离两段。因此在 CRC 调用两侧加括号：

- `h700_shim_payload.c`：`h700_shim_meter_crc_begin/end()` 包住头 CRC 与每个块的 CRC；默认是空实现，host 单测不受影响。
- `h700_shim_sd_backend.c`：强覆盖这两个钩子，用现有 24 MHz CNTPCT 记录 CRC 时长；读路径在 `fat_read` 外侧记录读时长并累计字节。
- 收尾时输出：

```
SHIM_LOAD_TOTAL_CNT   SHIM_LOAD_READ_CNT   SHIM_LOAD_CRC_CNT
SHIM_LOAD_OTHER_CNT   SHIM_LOAD_BYTES      SHIM_LOAD_SECTORS
```

三段满足 `read + crc + other == total`，否则输出 `SHIM_LOAD_METER_ERR=1`，不打印自相矛盾的数字。旧的 `SHIM_LOAD_COUNTS` / `SHIM_MARK_*` 保留，采集脚本不受影响。

### 计量算术

`h700_meter.h` 是纯算术，不读计数器：

| 规则 | 行为 |
|---|---|
| 总时长 | `now - start` 的无符号差，32 位回绕安全 |
| 字节数 | 必须是 512 的整数倍，否则拒绝 |
| 扇区 | `bytes / 512`，不接受调用方另报一个值 |
| 三段和 | 超过总时长即拒绝（说明 delta 落在窗口外） |

host 证据：`PASS: load meter accounting`，覆盖分段、累计、回绕、非整扇区、未启动、空指针。

### 报告解析器

`tools/parse-h700-meter-report.py`：

- 解析 `TAG=VALUE`（十进制或 `0x`）；
- 校验必需标签、三段和、字节/扇区一致；
- 输出 bytes、sectors、counts、ms、read/CRC/overall MB/s；
- 退出码：0 正常、2 缺标签/坏参数、3 不一致、4 某段为零（不产生无穷速率）。

`PASS: load meter report parser`，覆盖合法、缺标签、和不符、扇区不符、零段、十六进制、显式频率、零频率。

**尚未证明：** 这些计数在硅片上的真实比例；`other` 只代表「总时长减去读与 CRC」，包含 loader 循环与校验开销。

## 2. 任务 6：单一内存范围契约

### 输入

`tools/h700-memory-contract.py` 合并两个来源：

1. 第二级 manifest（任务 2）：`load`、`bss`、`.stack` 段、`window`；
2. 契约 JSON（示例 `config/h700-memory-ranges.json`）：`bl33`、`staging`、`descriptor` 等其余范围。

### 检查

| 检查 | 失败退出码 |
|---|---|
| 范围两两不重叠 | 3 |
| 第二级范围落在 2 MiB 窗口内 | 4 |
| `bl33` 必须恰好是 `0x4a000000` + 32 KiB | 5 |
| `--require-known` 时不得有 `owner: unknown` | 5 |
| 输入损坏/缺字段 | 2 |

输出同时列出 `unknown` 范围，并固定 `memory_layout_approved: false`。示例契约里的 staging 与 descriptor 都标为 `unknown`——它们只是待验证的测试布局，不是已批准 DRAM。

host 证据：`PASS: memory contract checks`，覆盖合法、重叠、窗口外、BL33 尺寸错、`--require-known`、坏 manifest。

## 3. 与审计顺序的关系

- 任务 4 的 host 部分完成，真实速率仍待硅片；任务 6 的机械检查完成，owner/属性证据仍缺。
- P1 硬门、DMA 禁用、`H700_MEMORY_LAYOUT_APPROVED=false` 全部不变。
- 剩余：任务 5（BL31 时段观测）与任务 7（载体 attempt 闩锁）。
