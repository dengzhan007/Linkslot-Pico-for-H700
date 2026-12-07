# P1a：MMC 读取回调追踪（2026-12-07）

**范围：** 只读源码审计。目标是把 `mmc_bread()` 到 host 驱动的间接边收敛到一个可证目标。
**结论先行：** 该间接边已收敛为**唯一目标** `sunxi_mmc_send_cmd_legacy`，依据是本次构建实际归档的 `spl.config` 与链接 map，不再靠配置推断。

## 1. 调用链（pinned U-Boot v2026.10）

```
mmc_bread()                    drivers/mmc/mmc.c
  → mmc_read_blocks()
    → mmc_send_cmd()           mmc.c:238
      → mmc->cfg->ops->send_cmd(...)      mmc.c:243
```

`send_cmd` 是函数指针，落在哪张表取决于构建配置。

## 2. 两个候选目标（同一符号名，不同表）

| ops 表 | 定义位置 | `send_cmd` 目标 | 启用条件 |
|---|---|---|---|
| `struct mmc_ops sunxi_mmc_ops`（legacy） | `drivers/mmc/sunxi_mmc.c:557` | `sunxi_mmc_send_cmd_legacy`（:548） | 非 DM MMC 路径 |
| `struct dm_mmc_ops sunxi_mmc_ops`（DM） | `sunxi_mmc.c:658` | `sunxi_mmc_send_cmd`（:628） | `CONFIG_DM_MMC` |

两者最终都进入 `sunxi_mmc_send_cmd_common()`（:346），数据搬运是 CPU/FIFO（AHB），与此前 SPL2 反汇编审计结论一致。

**注意：** 两张表同名（`sunxi_mmc_ops`），静态搜索会产生歧义，必须靠配置而非符号名区分。

## 3. 收敛结果（依据本次构建产物）

产物 `h700-spl-direct-audit`（run `47812951422` @ `9e4a275d`，artifact `16056703414`）已包含 `spl.config`、链接 map 与 `toolchain.txt`，据此判定：

```
# CONFIG_SPL_DM is not set      ← SPL 不走 DM
CONFIG_SPL_MMC=y
# CONFIG_SPL_DMA is not set     ← SPL 无任何 DMA
CONFIG_DM_MMC=y                 ← 仅影响 U-Boot proper，不影响 SPL
```

链接 map 中实际出现的符号：

```
.text.mmc_send_cmd
  mmc_send_cmd
.text.mmc_bread
  mmc_bread
.text.sunxi_mmc_send_cmd_legacy
```

DM 版的 `sunxi_mmc_send_cmd` **未出现在 map 中**。因此：

```
mmc_bread → mmc_read_blocks → mmc_send_cmd → ops->send_cmd
           ⇒ 唯一目标 sunxi_mmc_send_cmd_legacy → sunxi_mmc_send_cmd_common
```

工具链记录（同产物）：`cc 13.3.0`、`GNU ld 2.42`、Ubuntu 24.04 runner。

**注意：** 两张 ops 表同名（`sunxi_mmc_ops`），静态搜索会产生歧义；本结论来自**配置 + 链接符号**，而非符号名推断。任何 `CONFIG_SPL_*` 变更都必须重新做这一步。

## 4. 旁路核对（同一构建产物）

`mmc_bread()` 旁的两处疑似间接边已逐一收敛：

| 旁路 | 实际行为 | 是否新增间接目标 |
|---|---|---|
| `mmc_get_b_max()`（mmc.c:501） | 仅当 `ops->get_b_max` 非 NULL 才调用；legacy 表（sunxi_mmc.c:557-561）只设了 `send_cmd/set_ios/init`，没有 `get_b_max` | **否**：退化为 `cfg->b_max`（`CONFIG_SYS_MMC_MAX_BLK_COUNT` 常量） |
| `mmc_switch_part()`（mmc.c:533） | 仅在 `CONFIG_MMC_TINY` 下走这里；否则走 `blk_dselect_hwpart()`。`mmc_switch_part → mmc_switch → mmc_send_cmd` | **否**：最终仍回到同一个 `ops->send_cmd` 目标 |

因此 TOC 读取路径上所有可达的 MMC 间接调用共用同一个目标：

```
ops->send_cmd  ⇒ sunxi_mmc_send_cmd_legacy ⇒ sunxi_mmc_send_cmd_common
```

## 5. 剩余边界

已关闭：`send_cmd` 间接边与两处旁路的唯一目标。仍未覆盖：

- `sunxi_mmc_send_cmd_common()` 内部的寄存器序列仍需逐项对照 P1 CFG；
- 输入 Boot0/TOC SHA-256 与 package FNV 尚未写入同一 manifest（本步只补了 `.config` 与工具链）。

## 5. 边界

- 本文件只做源码追踪，未运行构建、未上机；
- 不涉及 DMA、不改变 `H700_MEMORY_LAYOUT_APPROVED=false`；
- `sunxi_mmc_send_cmd_common()` 内部的寄存器操作仍属 P1 CFG 未覆盖部分，需另行按配置逐项核对。
