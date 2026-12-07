# H700 MMC identity（device-observed，2026-12-07）

**目的：** 记录 RG34XX 非 SP 上实际运行的 `sunxi-mmc` 身份，并明确“源码未精确匹配前 DMA 保持禁用”。

范围：只读 inventory 证据；没有访问 `/dev/mem`、没有 MMIO、没有 DMA 启用。

## 1. 设备证据

来自 reports 分支 `reports/rg34xx-inventory-20261202/`：

| 项 | 值 | 来源 |
|---|---|---|
| kernel release | `4.9.170 #19 SMP PREEMPT Tue May 26 13:58:08 CST 2026` | `/proc/version` |
| linked-kernel build ID | `a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68` | `/sys/kernel/notes` NT_GNU_BUILD_ID |
| notes SHA-256 | `6065c1a7ae894047f0e902551811b39d0c5a11b5afd894083eae46497d56e12d` | `kernel-build-id.json` |
| driver | `sunxi-mmc` | dmesg |
| driver version | `v3.35 2019-12-11 14:29` | dmesg `SD/MMC/SDIO Host Controller Driver` |
| controller base | `0x04020000` | sdc0 register block |
| compatible | `allwinner,sun50i-mmc` | live FDT/driver binding |

## 2. 契约

`config/h700-mmc-identity.json` 固定上述值，`tools/check-h700-mmc-identity.py` 机械校验：

- build ID 必须 40-hex；
- release 必须 `4.9.170`；
- driver name 必须 `sunxi-mmc`，version 必须逐字等于 `v3.35 2019-12-11 14:29`；
- controller base 必须 `0x04020000`；
- `source.status` 只能 `matched`/`unmatched`；`matched` 必须带 40-hex commit 与 evidence；
- `dma_allowed` 与 `memory_layout_approved` 必须为 false。

`unmatched` → exit 5 / `INCOMPLETE`；`matched` 且字段完整 → exit 0。

## 3. 当前状态

- `source.status = unmatched`：公开检索未找到与该版本字符串精确对应的源码提交。
- 因此 checker 返回 `INCOMPLETE`，DMA 继续禁用。
- 这是“身份已记录”，不是“源码已匹配”，也不是 DMA 许可。

## 4. 变异测试

`scripts/test-h700-mmc-identity.py` 覆盖：

- unmatched → incomplete；
- matched（commit+evidence）→ pass；
- `dma_allowed=true` 拒绝；
- build ID / version / controller base 错误拒绝；
- matched 缺 commit 拒绝；
- 未知 source status 拒绝。

## 5. CI

run `47782230412` @ `0f5335d8`，workflow `h700-mmc-identity`：`identity` job success（变异测试 + checker 预期 exit 5）。

## 6. 边界

- 精确源码匹配仍缺：需要可核对的 commit/tree 与构建证据，不能把 family driver 或相似版本字符串当作匹配。
- 在匹配前，IDMAC/DMA 保持禁用；PIO 路径是唯一允许的传输方式。
- 没有写卡、上电、MMIO 或 DMA 操作。
