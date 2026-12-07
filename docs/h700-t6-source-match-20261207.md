# T6：MMC 精确 source match 与性能决策（2026-12-07）

**结论：** 找到了逐字携带设备驱动版本串的公开源码树（`DRIVER_RIVISION "v3.35 2019-12-11 14:29"`），登记为 **candidate**；但它**不是**设备内核的构建来源，且其 IDMAC 实现与我们既有的 mainline 描述符契约不同源——这一条比"找到源码"更重要。DMA 维持 disabled。

## 1. 检索方法与命中

| 手段 | 查询 | 结果 |
|---|---|---|
| 网页检索（P5 已做） | `"sunxi-mmc" "v3.35" "2019-12-11"` | 8 条，无源码 |
| **GitHub 代码检索**（本轮新增） | `"v3.35" "2019-12-11" sunxi` | 26 条命中 |
| 代码检索 | `sunxi_mmc.c "v3.35"` | 0 条（该树文件名为 `sunxi-mmc.c`） |

首个源码命中：

```
repo   lineage-on-allwinner/android_kernel_allwinner_4.9
path   drivers/mmc/host/sunxi-mmc.h
blob   022810ef7f0974c5cf39fe60bbb5f27fa5d8ba5a
line   #define DRIVER_RIVISION "v3.35 2019-12-11 14:29"
commit c326b8698bdb2a2620de539f57ffecc5488b5925（该文件最后改动，2023-10-10）
```

字面量逐字相同，连厂商拼写错误 `RIVISION` 都一致。

## 2. 为什么只登记为 candidate，不登记为 matched

- 设备内核是 `4.9.170 #19`（build ID `a1d211f8…`）；该仓库是 Android lineage-20 的 4.9 树，构建时间与用途都不同；
- 版本串在 BSP 里跨项目复用，字面相同 ≠ 同一 commit；
- 因此 `source.status = candidate`，checker 仍判 `incomplete`，`dma_allowed` 仍为 false。

checker 新增的规则：candidate 必须同时给出 40 位 commit、40 位 blob、repo/path，且 `literal` 必须**逐字等于**观测到的驱动版本串——写错一个字就失败。

## 3. 更重要的发现：描述符契约不同源

该厂商树的 `sunxi-mmc.c` 使用：

```
SDXC_IDMAC_SOFT_RESET / REG_DMAC / SUNXI_DES_SIZE_SDMMC*
```

而我们 `platform/h700/storage/mmc/h700_mmc_dma_desc.h` 记录的是 mainline 的：

```
sun50i_a64_cfg / IDMA_ON(7) / REFETCH_DES(31) / idma_des_size_bits=16
```

**两者不是同一套寄存器语义。** 设备上跑的是厂商驱动，所以那份以 mainline 为依据的契约**不能**直接当作 H700 控制器行为的描述。

已在头文件顶部加入 WARNING，明确"仅描述 mainline 变体，不是设备固件行为的已验证描述，DMA 保持 disabled"。

这是本轮最有价值的产出：不是"找到源码可以开 DMA 了"，而是"现有 DMA 契约的适用性被证伪"。

## 4. 性能决策（不变）

| 项 | 结论 |
|---|---|
| 产品路径 | PIO |
| 实测上限 | ~0.47 MB/s（PIO） |
| 4 MiB ≤ 1.5 s | 不可达 |
| 4 MiB payload | T3 已记 `blocked`（窗口 2 MiB） |
| DMA | disabled（源码未证实 + 契约不适用 + 内存所有权未批） |

T6 明确禁止"按 H616 family 参考猜 H700 配置"——本轮恰好证明了为什么：同一版本串下的厂商实现都与 mainline 有实质差异。

## 5. 能确认 / 不能确认

**能确认：**

- 存在逐字携带该版本串的公开源码树（blob/commit 可复核）；
- 该树的 IDMAC 命名与 mainline 契约不同；
- 因此我们的描述符契约对设备驱动不成立。

**不能确认：**

- 设备内核 `a1d211f8…` 的实际构建来源；
- H700 控制器在该厂商驱动下的真实 IDMAC 参数（`idma_des_size_bits` 等）；
- 任何 DMA 路径的可用性。

## 6. CI 证据

```
run 47827054740 @ 98a78e6f  H700 MMC identity  success
```

candidate 仍返回预期 `INCOMPLETE`（exit 5）；新增两条变异用例：literal 不匹配 → 失败；缺 blob → 失败。

## 7. 边界

- 只读检索与源码比对，未改驱动、未启用 DMA、未上机；
- 未把 candidate 当作 matched；
- `dma_allowed`、`memory_layout_approved` 保持 false。
