# P1a：MMC 读取回调追踪（2026-12-07）

**范围：** 只读源码审计。目标是把 `mmc_bread()` 到 host 驱动的间接边收敛到一个可证目标。
**结论先行：** 该边仍有**两个候选目标**，由 SPL 构建的 DM 配置决定；而当前 direct SPL build 不归档 `.config`，因此 P1a 这一子项**保持 incomplete**。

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

## 3. 为什么现在不能收敛

- 手头的 pinned 树（`artifact-46447020942` 内）**没有 `.config`**；
- `scripts/build-h700-spl-direct.py` 生成的 audit artifact 只含 ELF/map/raw，不含 `.config`、工具链版本与输入 SHA；
- 因此无法证明本次 SPL 链接的是 legacy 还是 DM 表，`mmc_send_cmd` 的间接边就是 2 目标，不满足"唯一可证目标"。

## 4. 下一步（P1a 收尾条件）

1. 在 `h700-spl-direct-build.yml` / `build-h700-spl-direct.py` 中把以下内容并入同一 audit manifest：
   - 本次构建的 `.config`（或等效 defconfig + 覆盖项）；
   - 工具链版本（`cc --version`、`ld --version`）；
   - 输入 Boot0/TOC SHA-256 与 package FNV。
2. 从该 `.config` 读取 `CONFIG_DM_MMC` / `CONFIG_SPL_DM*`，据此把 `send_cmd` 收敛到唯一目标；
3. 把该结论写成 manifest 字段（例如 `mmc_send_cmd_target`），供 checker 断言；
4. 任一项缺失或配置互相矛盾时，P1a 保持 **incomplete**，不做推断。

## 5. 边界

- 本文件只做源码追踪，未运行构建、未上机；
- 不涉及 DMA、不改变 `H700_MEMORY_LAYOUT_APPROVED=false`；
- `sunxi_mmc_send_cmd_common()` 内部的寄存器操作仍属 P1 CFG 未覆盖部分，需另行按配置逐项核对。
