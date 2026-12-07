# P5：MMC 精确 source match 与性能路线（2026-12-07）

**结论：** 未找到精确匹配的驱动源码；`source.status` 保持 `unmatched`，DMA 保持 disabled。本次把"未匹配"从一句断言变成有取证日期的记录。

## 1. 取证

| 项 | 内容 |
|---|---|
| 查询 | `"sunxi-mmc" "v3.35" "2019-12-11" allwinner driver source` |
| 返回 | 8 条 |
| 结果 | 全部是 sunxi 命名由来、i2c 驱动分析、sunxi-tools 打包页；**没有**任何源码文件带 `v3.35 2019-12-11 14:29` 这个版本串 |

已写入 `config/h700-mmc-identity.json` 的 `source.search_attempts`。

## 2. 为什么不按"看起来像"就认领

`sunxi-mmc` 在全志 BSP 里长期复用同一份 `sunxi_mmc.c`，版本串只随打包日期变。用 4.9.170 + 日期近似去认领某个公开 commit，会得到**假精确**：后面所有 DMA 描述符语义、`idma_des_size_bits`、时钟分频都建立在这个未经验证的等价假设上。

校验器也按这个原则写：`status=matched` 必须同时给 40 位 commit 和 evidence，否则报错；`unmatched` 则强制 `dma_allowed=false` 且整体 `incomplete`。

## 3. 性能路线（不变）

| 路线 | 现状 | 判定依据 |
|---|---|---|
| PIO | 产品路径，实测 ~0.47 MB/s 上限 | 硅片计量：2.14 µs/byte，1.10 ms/512B |
| IDMAC | **disabled**，只有描述符契约 + host 测试 | 需要精确 source + memory layout 批准 |

4 MiB ≤ 1.5 s 的门在 PIO 下不可达，这是 P4 验收的既成结论，不因本轮取证改变。开启 DMA 的两个前置条件（精确 source、`H700_MEMORY_LAYOUT_APPROVED`）都还是 false。

## 4. 什么能让它变成 matched

1. 拿到带 build id `a1d211f8…` 的内核构建产物或对应 SDK 树；
2. 或找到一个 commit，其 `sunxi_mmc.c` 的 `SUNXI_MMC_VERSION` 字面量与该版本串逐字相同；
3. 认领时同步补 `evidence`（文件路径 + 该行的 sha256）。

## 5. CI 证据

```
run 47816947406 @ 9518f8ee  H700 MMC identity  success
```

workflow 接受 `INCOMPLETE`（退出码 5）作为预期结果——这与 P4 的做法一致：绿灯表示"缺口仍被如实记录"，而不是"缺口已解决"。

## 6. 边界

- 未改任何驱动代码、未启用 DMA、未上机；
- 未把近似匹配写入契约；
- `dma_allowed=false`、`memory_layout_approved=false` 保持不变。
