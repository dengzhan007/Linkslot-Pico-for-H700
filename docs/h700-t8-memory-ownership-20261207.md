# T8：内存所有权收敛（2026-12-07；2026-12-08 地址口径更正）

**结论：** pinned SPL 源码已给出 TOC staging、BL33、monitor、DTBO、DTB 的写入目标。2026-12-08 已校正 Boot0/SPL2 的 file offset 与 runtime VMA，并用 hash-pinned 最小 LK ELF/map 闭合当前 32 KiB BL33 候选的 code/BSS/stack footprint。stage map 已升级 v6。**静态 footprint 子项已收敛；BL33 排他 owner、cacheability/permissions 与硬件内存所有权仍未闭合。**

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

## 3. stage map v6 与 checker

`config/h700-stage-map.json` 已更新到 v6：
- 分列 outer Boot0 / inner Boot0 / SPL2 的文件偏移条目，不把 VMA 填进 `file_offset`。
- 登记 outer Boot0 runtime、`0x50000/0x44` trampoline、`0x52000/0x48` helper，以及在 `0x20000` 复用的 inner Boot0、SPL2 和 project direct-SPL profile。
- checker 仅在相同 `reuse_group`、不同 `phase` 且两侧都有非空证据时允许重叠；同 phase 或缺证据仍报错。
- 新增 `boot0` owner/actor；second-stage 的 writer/reader 改为 BL33 loader，executor 为 payload。
- BL33 slot owner 改为 `unknown`；将最小 LK 候选的 raw/ELF/map SHA、runtime `_end`、BSS 与 stack 边界作为 `runtime_layout` 记录，并由 checker 校验。

这只是静态地址与阶段关系图，不批准任何 DRAM 地址，也不自动证明所有权排他。

## 4. BL33 32 KiB runtime footprint：hash-pinned host artifact

最新可用的 [H700 minimal LK link regression #223 / run 47827534429](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47827534429) artifact：`h700-minimal-lk-bl33-packaging-47827534429`，artifact ID `16061918526`。provenance 标记 Linkslot source commit `00436b7ff6b29ab4bc54472a99440e7846bc844b`、pinned LK commit `9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`。workflow、overlay script、entry assembly/header、packaging script 在当前代码基线 `61024fad` 未变化。完整 `SHA256SUMS.txt` 校验成功。

| 项 | 值 |
|---|---:|
| raw file | 7,896 B（`0x1ed8`），SHA-256 `2082b343…a4cdc5296` |
| ELF | 77,324 B，SHA-256 `2fab1603…34d73b71` |
| linker map | 10,141 B，SHA-256 `5f3897ec…a2a554ece` |
| BL33 slot | `[0x4a000000,0x4a008000)`（32 KiB item extent） |
| raw end / `__bss_start` | `0x4a001ed8` |
| BSS | `[0x4a001ed8,0x4a003efc)`（`0x2024`） |
| exception/SVC stack | `[0x4a001ed8,0x4a003ed8)`（8 KiB） |
| `_end` | `0x4a003efc` |
| slot headroom | `0x4104`（16,644 B） |
| vectors / scratch / wrapper | `0x4a001000/0x20`；`0x4a001020`；`0x4a001024` |

因此，这个**最小 kmain host candidate** 的 raw、BSS 与 8 KiB stack 的链接 footprint 均落在 32 KiB slot 内。它不是 full LK，也不是 bootable image；这不证明 32 KiB RAM 的排他 owner、cacheability、permissions 或 silicon 可用性。

同一 artifact 中的 `h700-early-led-layout` 是另一个 host-only early-MMU/PIO diagnostic profile，不是上述候选：`_end=0x4a00c024`；stack 为 `[0x4a004000,0x4a006000)`；16 KiB translation table 为 `[0x4a008000,0x4a00c000)`，从 32 KiB slot 末端开始并超出 slot。它必须保持 `deployable=false`，不能当作 32 KiB BL33 image。

stage map v6 的 `runtime_layout` 固定 artifact provenance 与这些边界；checker 验证几何关系、SHA 元数据格式/存在性，并强制 `owner_approved=false`、`silicon_qualified=false`、cacheability/permissions 默认 unknown。artifact 的实际 SHA256SUMS 已在本轮下载后独立校验通过；CI checker 本身不下载 artifact。

## 5. 仍未闭合

| 项 | 当前结论 |
|---|---|
| inner Boot0 / SPL2 的实际选择 | selector 条件已静态解码；inventory 当时的 RTC/GP live values 未捕获，实际走哪条路径未知 |
| 项目 direct-SPL writer | build profile 与 VMA 有 host/ELF 证据；实际设备加载者/运行路径仍未知 |
| BL33 32 KiB extent | item size 与入口位置已知；排他 owner、完整 code/stack/BSS 生命周期及异步访问仍未闭合 |
| monitor / DTBO / DTB | 目标地址已知，extent 与完整读者/执行者仍未知 |
| cacheability / permissions | 未有覆盖这些范围的页表/MPU/硬件属性证据，保持 unknown |
| second-stage | 当前契约为 2 MiB；4 MiB payload 仍 blocked。owner、descriptor/staging 生命周期、缓存同步与失败回滚未闭合 |
| 其他 owner | CPU1–CPU3、secure-world、DMA/IOMMU 与其他 bus master 仍需按所选路线保留为 unknown |

下一步继续 T8：BL33 最小候选的 code/BSS/stack footprint 已有 hash-pinned host 证据；现在闭合 32 KiB 区间的排他 owner、其他 bus master/secure/CPU 访问、cacheability 与 permissions；从实际 TOC item header 取 monitor/DTBO/DTB 精确 extent；把 TOC buffer、second-stage staging 与 descriptor 生命周期接入同一契约。不能由现有源码/归档/ELF证明的项目保留 unknown。

## 6. CI 与边界

- 初始 T8 host contract：H700 P3 boot contract #18 / run `47830920575` @ `bd7d41ef`，success。
- stage-map v5 checker：H700 boot audit tools #2694 / run `47965876449` @ `61024fad`，success。
- stage-map v6 runtime layout + mutation tests：H700 P3 boot contract #26 / run `47966623021` @ `74ffea65`，success；boot audit tools #2695 / run `47966554163` @ `6bd00492`、#2696 / run `47966596670` @ `967332f8` 均 success。
- rollout 中间 #24 / run `47966596771` 因 checker 已要求 runtime_layout 而配置尚未提交而失败；#25 / run `47966603841` 因测试 fixture 尚未填入 nested cacheability/permissions 而失败；修正后 #26 通过。早前 v5 rollout 的 #20 亦因测试先于配置提交而失败，后续 #21/#22 通过。
- 纯 host / 静态来源审计；未上机、未写卡、未执行 payload。没有 canary，没有改变安全门。
- `H700_MEMORY_LAYOUT_APPROVED=false`；owner、cacheability、permissions 与硬件资格仍未闭合。
