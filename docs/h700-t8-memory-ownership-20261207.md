# T8：内存所有权收敛（2026-12-07）

**结论：** 从 pinned SPL 源码取得四组硬证据，补上了此前**完全缺失**的三个写入目标地址，并把"谁写、谁读、谁执行"写进 stage map v4。整张图仍是 `incomplete`——不是因为没做，而是因为 `boot0` 运行时区间只能靠硬件观测。

## 1. 源码级证据（`spl/vendor-handoff.c`）

```
41:  u8 *package = (void *)0x42e00000;
42:  if (blk_dread(card, 32800, 0xa00, package) != 0xa00 || fnv(package, 0x140000) != BASEOS_TOC_FNV)
53:  if (!strcmp(item, "u-boot"))  destination = (void *)0x4a000000;
54:  if (!strcmp(item, "monitor")) destination = (void *)0x48000000;
55:  if (!strcmp(item, "dtbo"))    destination = (void *)0x4a100000;
56:  if (!strcmp(item, "dtb"))     destination = (void *)0x4a200000;
58:  memcpy(destination, package + offset, size);
61:  u8 *uboot = (void *)0x4a000000, *monitor = (void *)0x48000000;
62-70:  memcpy(uboot + 0x30, params, 128); *(u32*)(uboot+0x4f8) = ram>>20; ... uboot[0x4e8..0x4ea]
78:  baseos_stamp_fdt((void *)0x4a200000, tag)
```

由此得到可复核的写入链：

| 区间 | 基址 | 大小 | 写入者 | 读取者 | 执行者 |
|---|---|---|---|---|---|
| `toc-package` | `0x42e00000` | `0x140000` | SPL（`blk_dread` 0xa00 扇区） | SPL（item 遍历 + FNV） | 无 |
| `bl33-slot` | `0x4a000000` | `0x8000`（item size） | SPL（`memcpy` + 原地改写参数块） | SPL | BL33 loader |
| `monitor-slot` | `0x48000000` | **未记录** | SPL | SPL | unknown |
| `dtbo-slot` | `0x4a100000` | **未记录** | SPL | unknown | 无 |
| `dtb-slot` | `0x4a200000` | **未记录** | SPL（含 `stamp_fdt`） | SPL | unknown |

**后三个地址此前不在 stage map 里。** 这不是遗漏整理——map 的"无重叠"检查只覆盖已登记区间，缺登记等于检查盲区。现在它们以 `kind: "anchor"` 入库。

## 2. schema v4 的两条新规则

1. **每个 stage 必须声明 `writer` / `reader` / `executor`**，取值限定在 `{brom, bl31, spl, bl33-loader, payload, none, unknown}`；任一为 `unknown` 则整体 `incomplete`。
2. **`anchor` 类型**：只允许 `base`，**禁止** `bytes`。观察到目标地址但不知道长度时必须用它，而且 anchor 本身强制 `incomplete`——不允许用"看起来差不多的大小"把它升级成 `load`。

第二条是有意为之：`0x4a100000` 这类地址如果拍一个大小进去，重叠检查就会给出**虚假的通过**。

## 3. 仍未闭合（

| 项 | 为什么不能在这里闭合 |
|---|---|
| `boot0-code` 运行时区间 | 文件偏移 `0x21300` 与运行时地址无推导关系；需要 BL31/BROM 侧观测 |
| `spl2` / `spl` 的 writer | 加载者是 BROM 还是上一级尚未取证 |
| 全表 `cacheability` / `permissions` | MMU 全程关闭，无页表/MPU 证据 |
| 4 MiB 窗口策略 | 已记 `blocked`（T3），替代方案未设计 |

按照 T8 的停止条件：当地址/owner 只能靠推断、或需要设备写入/执行 payload 才能证明时，**停止并标注待独立硬件授权**——本节四项都属于这一类，不做静态编造。

## 4. 一个必须说清的边界

`bl33-slot` 的 32 KiB 大小来自**我们注入的 item size**，而 SPL 之后还会在 `0x30`–`0x4f8` 范围内原地改写参数块（含 `0x4f4`、`0x4f8`）。这些都落在 32 KiB 内，所以当前没有越界；但这只是"当前 item 尺寸下的成立"，不是"该 slot 天然就是 32 KiB"。槽宽是契约，不是观察。

## 5. CI 证据

```
run 47830920575 @ bd7d41ef  H700 P3 boot contract  success
```

过程中两次失败均为我自己引入：一次是 anchor 强制 `incomplete` 使"全观测"fixture 永远失败（已改为排除 anchor，并改名说明原因），一次是把 `\r\n` 当字面量写进 Python 源码导致语法错误（已修正）。

## 6. 边界

- 纯 host 源码审计 + 契约校验；未上机、未写卡、未执行 payload；
- `H700_MEMORY_LAYOUT_APPROVED` 保持 `false`，无 canary；
- 未给任何 anchor 编造大小。
