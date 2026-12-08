# P5：MMC source attribution（2026-12-08）

**结论：** 找到 exact-version-string source candidate，但仍不能认领为设备内核源码。状态保持 `candidate`，`commit=null`，DMA disabled。

## 1. 设备侧身份

| 项 | 观测值 |
|---|---|
| Kernel | Linux `4.9.170 #19` |
| Build ID | `a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68` |
| MMC driver | `sunxi-mmc v3.35 2019-12-11 14:29` |
| Controller base | `0x04020000` |
| Compatible | `allwinner,sun50i-mmc` |

设备证据来自 `reports/rg34xx-inventory-20261202/kernel-build-id.json` 和 `kernel-driver-provenance.txt`。Reports branch 当前只有这两份 kernel 身份记录，没有 `Image`、`vmlinux`、`System.map` 或 SDK source archive 可用于 Build ID 对照。

## 2. 精确字符串候选

GitHub code search 已确认下列源码行逐字匹配：

- Repository: [lineage-on-allwinner/android_kernel_allwinner_4.9](https://github.com/lineage-on-allwinner/android_kernel_allwinner_4.9)
- Commit: `c326b8698bdb2a2620de539f57ffecc5488b5925`
- Blob: `022810ef7f0974c5cf39fe60bbb5f27fa5d8ba5a`
- File: [drivers/mmc/host/sunxi-mmc.h](https://github.com/lineage-on-allwinner/android_kernel_allwinner_4.9/blob/c326b8698bdb2a2620de539f57ffecc5488b5925/drivers/mmc/host/sunxi-mmc.h#L45)
- Line 45: `#define DRIVER_RIVISION "v3.35 2019-12-11 14:29"`

这证明该公开 tree 是合理候选，不证明它构建了设备 kernel。

## 3. 为什么仍然不是 matched

- GitHub code search 对设备 Build ID `a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68` 返回 0 个命中。
- 同一 driver revision string 也出现在其他 Allwinner 设备资料中，例如 [T527 AvaotaA1 boot log](https://dshanpi.100ask.org/en/docs/T527-AvaotaA1/part1/part1-1/03-1_FlashSystemMianLine/) 和 [RG34XX boot log](https://gist.github.com/macromorgan/3e12146a63b53c5b61e4e3c7d4547a0e)。因此这个字符串不是唯一的源码/设备指纹。
- 设备 Build ID 尚未与候选 repo commit、精确 kernel config、toolchain 和最终链接产物建立对应关系。
- 不能把 Linux 4.9.170、日期字符串或相同宏定义单独当作 source match。

## 4. 能关闭缺口的证据

至少需要一项可验证的 build provenance 链：

1. 设备原始 kernel ELF / `vmlinux`，其 ELF Build ID 与设备记录完全相同；
2. 或供应商 SDK / source archive 与 build manifest，能够映射到该 Build ID；
3. 同时核对 `.config`、toolchain、MMC source 文件及相关编译选项，并将证据路径与 hash 写入 `config/h700-mmc-identity.json`。

不需要再重复搜索相同 revision literal；下一步应针对 Build ID 或 SDK provenance。

## 5. DMA / 性能门

| 路线 | 状态 | 判定 |
|---|---|---|
| PIO | 产品路径 | 现有上限约 0.47 MB/s；4 MiB ≤1.5 s 不可达 |
| IDMAC | **disabled** | source status 仍是 candidate，且 memory layout gate 未批准 |

`source.status=candidate`、`source.commit=null`、`dma_allowed=false`、`memory_layout_approved=false` 均保持。没有驱动代码改动、DMA 启用或设备操作。

## 6. CI

本次更新只改变 MMC identity evidence/config；后续定向 workflow 仍应接受 `INCOMPLETE`（退出码 5）作为预期结果。绿灯表示身份缺口被如实记录，不表示 source matched。
