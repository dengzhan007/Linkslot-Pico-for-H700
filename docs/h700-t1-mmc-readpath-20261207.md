# T1：`sunxi_mmc_send_cmd_common()` 读取路径审计（2026-12-07）

**结论：** TOC 读取路径的每一条 MMIO 访问、每一个失败出口都已对照 pinned 源码逐项登记，路径内**没有任何 IDMAC 寄存器访问**，也没有未解析的间接调用。记录本身由 checker 与 9 条变异测试守住。

**级别：** H0（源码 + 产物）→ H1（CI 校验记录一致性）。本轮无设备 I/O。

## 1. 审计对象

| 项 | 值 |
|---|---|
| 源码树 | pinned `u-boot-2026.10`（BaseOS 构建树） |
| 文件 | `drivers/mmc/sunxi_mmc.c` |
| SHA-256 | `be6e2ddb…8b1e7a` |
| 头文件 | `drivers/mmc/sunxi_mmc.h` |
| SHA-256 | `0053e0d3…459572b` |
| 控制器基址 | `0x04020000` |

调用链：`sunxi_mmc_send_cmd_legacy` → `sunxi_mmc_send_cmd_common` → `mmc_trans_data_by_cpu`，`mmc_rint_wait` 在两处被调用。

## 2. 登记结果

22 个访问点、6 个分支出口，全部带函数名与源码行号：

| 组 | 寄存器 | 访问 |
|---|---|---|
| 命令装载 | `blksz(0x10)` `bytecnt(0x14)` `arg(0x1c)` `cmd(0x18)` | 写 |
| 数据搬运 | `gctrl(0x00)` 置 ACCESS_BY_AHB(31)、`status(0x3c)` 轮询 FIFO_EMPTY、`fifo(0x200)` 按 FIFO_LEVEL 批量读 | 读/读改写 |
| 完成等待 | `rint(0x38)` 等 COMMAND_DONE(2) / DATA_OVER(3) / AUTO_COMMAND_DONE(14) | 读 |
| 忙等待 | `status(0x3c)` 的 CARD_DATA_BUSY(9)，2000 ms | 读 |
| 响应 | `resp0..resp3(0x20..0x2c)` | 读 |
| 错误恢复 | `gctrl` 复位字、`cmd` 时钟更新 + 轮询 START(31)、`rint` 清零 | 写/读 |
| 每次退出 | `rint=0xffffffff`、`gctrl |= FIFO_RESET(1)` | 写/读改写 |

## 3. 三个值得记下的语义

1. **CMD12 在本驱动里是空操作**：`cmd->cmdidx == 12` 直接 `return 0`，一个寄存器都不碰；多块读的停止由 `AUTO_STOP` 位在硬件里完成。之前 8 扇区 CMD18+CMD12 实验看到 CMD12"成功"，正是这条路径的结果，不是控制器接受了独立 STOP 命令。
2. **未对齐缓冲区在写 `blksz/bytecnt` 之前就被拒绝**（`data->dest & 0x3` → `goto out`），所以这个失败出口不会留下半配置的数据窗口。
3. **错误出口写的复位字包含 `DMA_RESET(bit 2)`**，但这只是控制器全局复位的一个位，路径中没有任何 `dmac/dlba/idst/idie` 访问，也没有描述符编程。

## 4. DMA 判定

checker 强制以下三条，任一违反即 exit 2：

- `dma_enabled` 必须为 `false`；
- `dma_register_accesses_in_path` 必须为空；
- 任何访问点落在 `dmac/dlba/idst/idie` 上即报错。

`gctrl` bit 31（ACCESS_BY_AHB）只选择 CPU 搬运数据，不是 DMA 使能位——这一点在记录里单独写了 note，避免以后再被误读成"路径已经在用 AHB/DMA"。

## 5. 仍未覆盖（保持 unknown）

- 寄存器级别的硬件行为（FIFO 水位语义、超时计数单位）只按代码意图记录，未在 H700 上实测；
- `fifo` 读依赖 `status` 快照的 FIFO_LEVEL，在 cache 全关的 BL33 环境下没有缓存一致性问题，但这一点属于推理而非观测；
- 错误分支的实际触发与恢复（真错误注入）未做。

## 6. CI 证据

```
run 47821641452 @ 1c3e0de9  H700 MMC readpath audit  success
```

workflow 跑两件事：9 条变异测试、以及记录一致性检查（缺字段、IDMAC 访问、未解析间接调用、坏偏移、重复 id 都会失败）。

## 7. 产物

- `config/h700-mmc-readpath.json`（22 sites / 6 branches，含源码哈希）
- `tools/check-h700-mmc-readpath.py`
- `scripts/test-h700-mmc-readpath.py`
- `.github/workflows/h700-mmc-readpath.yml`
