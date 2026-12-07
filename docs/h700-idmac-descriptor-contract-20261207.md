# H700 IDMAC descriptor 契约与来源（2026-12-07）

**范围：** `platform/h700/storage/mmc/h700_mmc_dma_desc.h` 的字段契约、来源身份与仍缺的证据。  
**不授权任何硬件操作。** DMA 继续禁用。

## 1. 结论

描述符构造已按**可核对的固定来源**重写，修正了旧草案的三处错误：

| 项 | 旧草案 | 现行契约 |
|---|---|---|
| 地址编码 | 假设 H616 沿用 A64，`idma_des_shift=0` | H616 为 `shift=2`，缓冲区地址与描述符地址均右移 2 位 |
| 链指针 | 每项 `buf_addr_ptr2=0` | 非末项写入下一描述符地址（同样右移） |
| 64 KiB 长度 | 写 65536 | 写 0（0 即 max_len） |
| 末项标志 | 无 `ER`，`DIC` 保持置位 | 末项 `|= LD|ER`、`&= ~DIC`、`buf_addr_ptr2=0` |

**但这仍不是设备匹配证据。** H700（sun50iw9）被当作 H616-family 处理；现场 stock Linux 4.9.170 #19 的 `sunxi-mmc.c` 与 `sunxi_mmc_cfg` 没有取到。因此：

- builder **没有默认 shift**，调用方必须显式声明编码；
- `h700_mmc_dma_guard` 与所有 ownership gate 不变；
- `H700_MEMORY_LAYOUT_APPROVED=false`、`payload_execution_authorized=false`。

## 2. 来源身份

| 项 | 值 |
|---|---|
| 文件 | Linux `drivers/mmc/host/sunxi-mmc.c` |
| 提交 | `007722b8211f7b34fdf21b1e6a9c32497633ea29` |
| SHA-256 | `8ee3aa865e3e5d67d885015ff09cca5db21f26bf6f81065d80d07f21dab930f1` |
| 取回日期 | 2026-12-07 |
| 关键行 | `sunxi_mmc_init_idma_des()` 358–395；`sun50i_a64_cfg` 1180–1186；`sun50i_h616_cfg` 1195–1201；DLBA 写入 347 |

来源事实（逐条）：

```
config        = CH | OWN | DIC
buf_size      = length，或 0 表示 1 << idma_des_size_bits
buf_addr_ptr1 = buffer_dma >> idma_des_shift
buf_addr_ptr2 = next_descriptor_dma >> idma_des_shift
first        |= FD
last         |= LD | ER；last &= ~DIC；last.buf_addr_ptr2 = 0
wmb()         写在链之后、启动 IDMAC 之前
DLBA (0x84)  = descriptor_base >> idma_des_shift
```

配置差异：

| 配置 | `idma_des_size_bits` | `idma_des_shift` |
|---|---|---|
| `sun50i_a64_cfg` | 16 | 未设置（0） |
| `sun50i_h616_cfg` | 16 | **2** |

## 3. 独立 golden vectors

测试 `platform/h700/storage/mmc/tests/h700_mmc_dma_desc_test.c` 的期望值全部是**手算字面量**，不从 builder 反推。核心样例：

**H616，512 B @ `0x7e000000`，链 @ `0x7f000000`**

| 字段 | 期望 |
|---|---|
| `config` | `0x8000003c`（OWN\|CH\|FD\|LD\|ER） |
| `buf_size` | `0x00000200` |
| `buf_addr_ptr1` | `0x1f800000` |
| `buf_addr_ptr2` | `0` |

**H616，128 KiB，两项**

| 字段 | d0 | d1 |
|---|---|---|
| `config` | `0x8000001a`（OWN\|CH\|DIC\|FD） | `0x80000034`（OWN\|CH\|LD\|ER） |
| `buf_size` | `0`（=64 KiB） | `0` |
| `buf_addr_ptr1` | `0x1f800000` | `0x1f804000` |
| `buf_addr_ptr2` | `0x1fc00004` | `0` |

**A64，128 KiB + 512 B，三项**：中间项 `config=0x80000012`（OWN\|CH\|DIC），末项 `buf_size=512`，首项 `buf_addr_ptr2=0x7f000010`。

DLBA：`0x7f000000 >> 2 = 0x1fc00000`；shift 0 时保持 `0x7f000000`。

拒绝路径：空指针、长度 0 或非 512 整块、shift>12、shift 下地址/链基址未对齐、链容量不足（**不写半条链**）。

> 本轮手算曾把 A64 中间项误写为 `0x8000001a`，测试立即失败并定位到期望值错误；builder 本身与来源一致。这正是独立向量要防的情况。

## 4. 仍未闭合的证据

| 缺口 | 现状 |
|---|---|
| 现场 4.9.170 #19 `sunxi-mmc.c` 精确来源 | **UNKNOWN**：没有匹配的 kernel build tree、headers 或 `Module.symvers`（见 2026-11-26 的 reports 预检记录） |
| H700 是否真用 H616 配置 | **UNKNOWN**：family 假设，未由设备驱动/DT 证明 |
| 描述符内存的 ownership 与 cache 属性 | 未批准；`H700_MEMORY_LAYOUT_APPROVED=false` |
| IOMMU / master 归属 | 未取证 |
| 硅片 DMA 实测收益 | 未测；要求 ≥ PIO + 30% 才考虑启用 |

## 5. 启用 DMA 前必须补齐

1. 取到设备匹配的驱动来源，或由可验证资料证明 H700 的 `idma_des_shift`；
2. 描述符与缓冲区的物理内存 ownership、Normal/Device 属性、cache 维护分别取证；
3. `h700_mmc_dma_guard` 窗口检查通过（先查 slot 重叠，再查窗口）；
4. 同一 workload 下 DMA ≥ PIO + 30%；
5. 独立镜像、单次授权、preflight 与读回方案齐备。

在此之前，PIO 是唯一允许的数据路径。
