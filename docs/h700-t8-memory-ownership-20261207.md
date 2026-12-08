# T8：内存所有权收敛（2026-12-07；2026-12-08 地址口径更正）

**结论：** pinned SPL 源码已给出 TOC staging、BL33、monitor、DTBO、DTB 的写入目标。2026-12-08 又用既有 outer-selector 静态审计补齐 Boot0 外层映像、临时 trampoline、saved-state helper、inner Boot0 与 SPL2 的运行时地址/尺寸。原 stage map 把 VMA 当 file offset，并把 trampoline 地址误记为 SPL2 运行基址；现已更正为 v5。**地址映射子项已收敛，memory ownership gate 仍未闭合。**

## 1. pinned SPL 源码证据（`spl/vendor-handoff.c`）

```
41:  u8 *package = (void *)0x42e00000;
42:  if (blk_dread(card, 32800, 0xa00, package) != 0xa00 || fnv(package, 0x140000) != BASEOS_TOC_FNV)
53:  if (!strcmp(item, "u-boot"))  destination = (void *)0x4a000000;
54:  if (!strcmp(item, "monitor")) destination = (void *)0x48000000;
55:  if (!strcmp(item, "dtbo"))    destination = (void *)0x4a100000;
56:  if (!strcmp(item, "dtb"))     destination = (void *)0x4a200000;
58:  memcpy(destination, package + offset, size);
61:  u8 *uboot = (void *)0x4a000000, *monitor = (void *)0x48000000;
62-70: memcpy(uboot + 0x30, params, 128); *(u32*)(uboot+0x4f8) = ram>>20; ...
78: baseos_stamp_fdt((void *)0x4a200000, tag)
```

| 区间 | 基址 | 尺寸 | 写入者 | 读取者 | 执行者 |
|---|---:|---:|---|---|---|
| TOC package | `0x42e00000` | `0x140000` | SPL（`blk_dread`，`0xa00` 扇区） | SPL（item 遍历 + FNV） | 无 |
| BL33 item | `0x4a000000` | `0x8000` | SPL（`memcpy` + 参数块原地改写） | SPL | BL33 loader |
| monitor | `0x48000000` | 未知 | SPL | SPL | 未知 |
| DTBO | `0x4a100000` | 未知 | SPL | 未知 | 无 |
| DTB | `0x4a200000` | 未知 | SPL（含 `stamp_fdt`） | SPL | 未知 |

后三个地址已登记为 anchor，不推测长度。BL33 的 32 KiB 是本项目注入的 TOC item size，不等于天然、排他的 32 KiB RAM 分配。

## 2. 2026-12-08 更正：Boot0 file offset 与 runtime VMA 分离

证据来源：[RG34XX primary Boot0 outer-selector audit](rg34xx-primary-boot0-outer-selector-audit-20261129.md)。主 Boot0 capture 的组件布局与运行时关系如下：

| 组件 | 主 capture file offset | runtime range / VMA | 入口 |
|---|---:|---|---:|
| outer eGON Boot0 | `0x0` | `[0x20000,0x40000)`（128 KiB） | `0x20400` |
| inner Boot0 | `0x1000` | `[0x20000,0x30000)`（64 KiB，条件候选） | `0x21300` |
| SPL2 | `0x11000` | `[0x20000,0x2c000)`（48 KiB，条件候选） | `0x20060` |

outer selector 将 `0x44` 字节 trampoline 从 VMA `0x20840` 复制到 `0x50000`，将 `0x48` 字节 saved-state helper 从 `0x20498` 复制到 `0x52000`；trampoline 再把**二选一**的 inner Boot0（源 `0x21000`、长度 `0x10000`）或 SPL2（源 `0x31000`、长度 `0xc000`）复制到 `0x20000` 并跳转。

因此：
- `0x50000` 是临时 trampoline 地址，**不是 SPL2 的执行基址**；SPL2 运行基址是 `0x20000`。
- `0x21300` 是 inner Boot0 的 runtime VMA，不是 file offset。对主 capture，entry 对应 file offset 为 `0x2300`；SPL2 entry 对应 file offset 为 `0x11060`。
- outer Boot0、inner Boot0、SPL2 与项目 direct-SPL profile 会复用低地址 stage window，但不是同一时刻同时驻留。stage map v5 用 `reuse_group`、不同 `phase` 与 `reuse_evidence` 显式表达；没有这三项的重叠 load 仍然 fail。

## 3. stage map v5 与 checker

`config/h700-stage-map.json` 已更新到 v5：
- 分列 outer Boot0 / inner Boot0 / SPL2 的文件偏移条目，不把 VMA 填进 `file_offset`。
- 登记 outer Boot0 runtime、`0x50000/0x44` trampoline、`0x52000/0x48` helper，以及在 `0x20000` 复用的 inner Boot0、SPL2 和 project direct-SPL profile。
- checker 仅在相同 `reuse_group`、不同 `phase` 且两侧都有非空证据时允许重叠；同 phase 或缺证据仍报错。
- 新增 `boot0` owner/actor；second-stage 的 writer/reader 改为 BL33 loader，executor 为 payload。

这只是静态地址与阶段关系图，不批准任何 DRAM 地址，也不自动证明所有权排他。

## 4. 仍未闭合

| 项 | 当前结论 |
|---|---|
| inner Boot0 / SPL2 的实际选择 | selector 条件已静态解码；inventory 当时的 RTC/GP live values 未捕获，实际走哪条路径未知 |
| 项目 direct-SPL writer | build profile 与 VMA 有 host/ELF 证据；实际设备加载者/运行路径仍未知 |
| BL33 32 KiB extent | item size 与入口位置已知；排他 owner、完整 code/stack/BSS 生命周期及异步访问仍未闭合 |
| monitor / DTBO / DTB | 目标地址已知，extent 与完整读者/执行者仍未知 |
| cacheability / permissions | 未有覆盖这些范围的页表/MPU/硬件属性证据，保持 unknown |
| second-stage | 当前契约为 2 MiB；4 MiB payload 仍 blocked。owner、descriptor/staging 生命周期、缓存同步与失败回滚未闭合 |
| 其他 owner | CPU1–CPU3、secure-world、DMA/IOMMU 与其他 bus master 仍需按所选路线保留为 unknown |

下一步继续 T8：以最终 BL33 ELF/map 核对 32 KiB item 内的 code、stack、BSS 与参数写入；从实际 TOC item header 取 monitor/DTBO/DTB 的精确 extent；把 TOC buffer、second-stage staging 与 descriptor 的生命周期接入同一契约。只处理能由现有源码/归档/ELF证明的项目；不能证明的保留 unknown。

## 5. CI 与边界

- 初始 T8 host contract：H700 P3 boot contract #18 / run `47830920575` @ `bd7d41ef`，success。
- v5 checker：H700 boot audit tools #2694 / run `47965876449` @ `61024fad`，success（#2693 / run `47965673372` @ `a50e42e3` 亦 success）。
- T8 config + mutation tests：H700 P3 boot contract #22 / run `47965876387` @ `61024fad`，success（#21 / run `47965707433` @ `a98d7a96` 亦 success）。中间 #20 / run `47965679046` @ `40c96352` 因测试先于新配置提交而失败；随后配置提交后 #21/#22 通过。
- 纯 host / 静态来源审计；未上机、未写卡、未执行 payload。没有 canary，没有改变安全门。
- `H700_MEMORY_LAYOUT_APPROVED=false`；owner、cacheability、permissions 与硬件资格仍未闭合。
