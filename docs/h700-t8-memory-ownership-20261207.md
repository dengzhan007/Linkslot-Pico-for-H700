# T8：内存所有权收敛（2026-12-07；2026-12-08 地址口径更正）

**结论：** pinned SPL 源码已给出 TOC staging、BL33、monitor、DTBO、DTB 的写入目标。2026-12-08 已校正 Boot0/SPL2 的 file offset 与 runtime VMA；hash-pinned active P4 shim ELF/map 闭合当前 BL33 内部布局（仅余 120 B）；旧 minimal-LK ELF/map 仅保留为 reference profile；checksum-valid TOC1 包及 stage-map binder 闭合 monitor/DTBO/DTB 的包内 offset 与 load size。stage map v7 已记录这些证据，并纳入 SPL early/relocated runtime allocations 与 stack-top anchors。**静态地址/extent 子项已收敛；各区间排他 owner、lifetime、cacheability/permissions 与硬件内存所有权仍未闭合。**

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

| 区间 | profile | 基址 | 尺寸 | 写入者 | 读取者 | 执行者 |
|---|---|---:|---:|---|---|---|
| TOC package | shared / direct-SPL active | `0x42e00000` | `0x140000` | SPL（`mmc_bread`） | SPL（全包 FNV、TOC item 元数据遍历、仅 `u-boot` item copy；最后一次软件读取在 direct handoff 前） | 无 |
| BL33 item | shared / direct-SPL active | `0x4a000000` | `0x8000` | SPL（TOC item `memcpy`） | BL33 loader | BL33 loader |
| monitor | vendor-handoff only | `0x48000000` | `0x1a2d0`（TOC offset `0x100800`） | SPL | SPL（参数写入） | BL31 |
| DTBO | vendor-handoff only | `0x4a100000` | `0x920`（TOC offset `0x11ac00`） | SPL | 未知 | 无 |
| DTB | vendor-handoff only | `0x4a200000` | `0x23400`（TOC offset `0x11b800`） | SPL（含 `stamp_fdt`） | BL31（指针传递） | 无 |

monitor/DTBO/DTB 的 item offsets 与长度来自 checksum-valid TOC1 包，且已由 binder 与 stage map v7 交叉校验；它们是 vendor-handoff profile 的目的区间，不是当前 direct-SPL profile 的活动 load。direct patch 保留 item 识别，在复制前对非 u-boot 项 `continue`，并在 `(found & 1)` 后直接 handoff，早于 vendor `found == 15`、header 参数写入与 `stamp_fdt` 路径。因此 direct-SPL BL33 writer 只有 TOC item copy；vendor header writes 不属于当前 direct profile。BL33 的 32 KiB 是 TOC item extent，不等于天然、排他的 32 KiB RAM 分配。

**TOC package 的 SPL-side software last-use（2026-12-08，final ELF）：** direct-SPL ELF 中 `baseos_vendor_handoff` 将完整 `[0x42e00000,0x42f40000)` 交给 FNV 例程扫描，随后读取 TOC 头与 item 元数据；direct-path copy guard 只允许将 `u-boot` item 从 package 复制到 `0x4a000000`，其他 item 在 `memcpy` 前跳过。`(found & 1)` 成功后，控制流执行 checkpoint / barrier / handoff 前的 MMIO store，调用 `baseos_direct_handoff(entry=0x4a000000, vbar=0x4a001000)`；该 stub 设置 VBAR/SCR/SPSR/ELR、执行 DSB/ISB 并 `ERET`，不会返回到 SPL，也不接收 package 指针。故**当前 direct-SPL SPL actor 对 TOC package 的最后一次软件读取发生在 ERET 之前**。ELF 中循环体位于 handoff 分支后的较高地址，但只有 item-loop header 的前向分支可达；成功 handoff 路径进入自旋保护，不会顺序落入该循环体。

这只限定 SPL actor 的软件访问边界：SPL 不清零、不释放、不重新分配 `0x42e00000` 缓冲区；不能据此证明 CPU1–CPU3、Boot0/secure-world、DMA/IOMMU、其他 bus master 或 cache alias 不再访问，也不能批准该范围复用。物理 owner、跨阶段 lifetime、cacheability/permissions 继续 unknown。证据来自 direct SPL build audit #125 / run `47990149265` @ `65252e93` 的最终 ELF（SHA-256 `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`），不是源代码假设。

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
- outer Boot0、inner Boot0、SPL2 与项目 direct-SPL profile 会复用低地址 stage window，但不是同一时刻同时驻留。stage map v7 用 `reuse_group`、不同 `phase` 与 `reuse_evidence` 显式表达；没有这三项的重叠 load 仍然 fail。

## 3. stage map v7 与 checker

`config/h700-stage-map.json` 已更新到 v6：
- 分列 outer Boot0 / inner Boot0 / SPL2 的文件偏移条目，不把 VMA 填进 `file_offset`。
- 登记 outer Boot0 runtime、`0x50000/0x44` trampoline、`0x52000/0x48` helper，以及在 `0x20000` 复用的 inner Boot0、SPL2 和 project direct-SPL profile。
- checker 仅在相同 `reuse_group`、不同 `phase` 且两侧都有非空证据时允许重叠；同 phase 或缺证据仍报错。
- 新增 `boot0` owner/actor；second-stage 的 writer/reader 改为 BL33 loader，executor 为 payload。
- BL33 slot owner 保持 `unknown`；`runtime_layout` 明确标记为 minimal-LK reference-only，另加 `p4_shim_layout` 记录当前 direct-SPL 实际 TOC image 的 raw/ELF/map SHA、BSS clear range、stack 与 `_end`，checker 分别校验两个 profile。
- monitor/DTBO/DTB 从无长度 anchor 改为有确切 `bytes` 与 `package_offset` 的 load range；`h700-payload-binding.py --stage-map` 对四个 TOC item 的 offset、size、runtime destination 做逐项比对。

第二级窗口现进一步拆成两个**顺序阶段**，而不是一个含糊的“payload owner”：
- `second-stage` / phase `loader-write`：BL33 loader 从 FAT source 分块读取并写入 `window.destination=0x50000000`，长度上限 `0x200000`；在 CRC 验证与跳转前，writer/reader 为 BL33 loader，executor 为 none。
- `second-stage-runtime` / phase `payload-execution`：只有 payload CRC 通过后才调用 `target->jump(entry)`；executor 为 payload。payload 执行期间的 writer/reader 和物理排他 owner 未知。
- 两个条目同属 `second-stage-window` reuse group，靠 `h700_shim_payload.c` 的 copy→CRC→jump 顺序与 `h700_shim_main.c` 的跳转回调证明非并发阶段；两侧 owner/cacheability/permissions 仍保持 unknown、approved=false。

`config/h700-memory-ranges.json` 的 `staging` / `descriptor` 是 memory-contract 测试 fixture；`config/h700-boot-memory.json` 是未来 4 MiB 目标契约。当前 shim 实际只使用 `[0x50000000,0x50200000)` 的 2 MiB window；`0x50200000` staging 与 `0x50300000` descriptor 不属于当前源代码已证明的活动区间，不再作为当前 T8 活动 owner 项，未来窗口方案引用它们时必须重新建证据。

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

stage map v7 的 `runtime_layout` 固定旧 minimal-LK reference provenance，`p4_shim_layout` 固定当前 active shim provenance；checker 验证几何关系、SHA 元数据格式/存在性，并强制 `owner_approved=false`、`silicon_qualified=false`、cacheability/permissions 默认 unknown。artifact 的实际 SHA256SUMS 已在本轮下载后独立校验通过；CI checker 本身不下载 artifact。

### 4.1 当前 direct-SPL 实际 BL33：P4 shim（与 minimal-LK reference 分开）

当前 TOC item 实际装入的是 P4 shim，而不是上面的 minimal-LK kmain candidate。H700 direct SPL audit #115 / run [47983262190](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47983262190) artifact ID `16133333817`，commit `c548257e`；workflow 对 `shim.bin`、unpadded raw、ELF、map 生成 SHA256SUMS 并在同一 run 执行 `sha256sum -c`。

| P4 shim 项 | 值 |
|---|---:|
| padded `shim.bin` | 32,768 B；SHA-256 `09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1` |
| unpadded ELF load image | 21,756 B；SHA-256 `f9720621f3f37f6334ecd886c50cee8ac60e0046308db21476a4ca9ce4f19ca0` |
| ELF | 93,092 B；SHA-256 `9f14b38642637cd05e3076fd0279c63f37ae7be6a4fbfb56026a84ea130b1b97` |
| linker map | 17,386 B；SHA-256 `3221185ac6e6f194151d2618562f92ce6f2e8124e7b2ba4c6c2146d3a0b688b0` |
| entry branch | `0x4a000000/4 B` |
| vendor header window | `[0x4a000004,0x4a001000)`，文件内容全零 |
| vectors | `0x4a001000/0x20` |
| unpadded raw end / `__bss_start` | `0x4a0054fc` |
| BSS clear range | `[0x4a0054fc,0x4a005c88)`，`0x78c`（实际 `.bss` section 从 `0x4a005500` 开始，`0x788`） |
| stack | `[0x4a005c88,0x4a007f88)`，`0x2300`（8.75 KiB） |
| `_end` | `0x4a007f88` |
| 32 KiB slot headroom | **`0x78`（120 B）** |

构建校验确认 padded raw 前 21,756 B 与 ELF objcopy raw 完全一致、尾部 padding 全零、vendor header window 全零。当前实际 shim 的 `_end` 仅比 slot end 提前 120 B；上面的 minimal-LK reference headroom `0x4104` 不能拿来代表当前 shim。**冻结 BL33 代码尺寸**：任何新增功能、栈调整或链接选项变更都必须重跑此布局检查。8.75 KiB stack reserve 有 `stack_low_water` instrumentation，但没有本版本 P4 shim 的实机高水位捕获，不能据此缩小 stack。

`config/h700-stage-map.json` 新增 `p4_shim_layout` 并保留旧 `runtime_layout` 作为 `minimal-lk-reference-only`。checker 对两个 profile 分别校验；P4 layout 的 `owner_approved=false`、`silicon_qualified=false`、cacheability/permissions unknown 不变。H700 P3 boot contract #40 / run [47983757039](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47983757039) success；direct SPL build audit #116 / run [47983714643](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47983714643) 与 payload binding #31 / run [47983714790](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47983714790) success。前序 #38/#39 在新 checker 已要求 p4 layout、配置/fixture 尚未同步时失败；#40 修正后通过。


## 5. TOC1 checksum 与 item extent 交叉验证

真实 stock TOC1 的替换流程已修复：替换工具先验证输入 TOC1，再替换 `u-boot` item、清零旧分配中未使用的尾部、更新 item size、重算 Allwinner additive checksum，最后再次解析验证输出。payload binder 对真实 TOC1 增加 checksum 验证，并可用 `--stage-map` 将四个 item 的 package offset、size 与运行时目的地址逐项对照 stage map v7。

[H700 payload binding #22 / run 47968527257](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47968527257) 成功；artifact `h700-payload-binding` ID `16126658679`。输出包 `toc-project.bin` SHA-256 `019add5274704c3faff7197ccc6643ef05c4a2f41a0902a58b6e23c59be24a79`，stored checksum `0x05de9cfc`（原值 `0x5923eb81`），旧 1 MiB u-boot item 尾部清零 `0xF8000` B。binder manifest 标记 `toc1.validated=true`、`stage_map_checked=true`，并对四个 item 返回 offset/size/hash：

| TOC item | package offset | size | runtime destination |
|---|---:|---:|---:|
| u-boot | `0x800` | `0x8000` | `0x4a000000` |
| monitor | `0x100800` | `0x1a2d0` | `0x48000000` |
| dtbo | `0x11ac00` | `0x920` | `0x4a100000` |
| dtb | `0x11b800` | `0x23400` | `0x4a200000` |

`tools/test_h700_toc_replace_item.py` 覆盖有效/无效 checksum、item 尺寸、清零尾部、其他三个 item payload 保持不变，以及 TOC1 item 与 stage map 的四项绑定。stage map 本身仍不把 owner/reader/executor 未知项猜成已知。

注意：payload-binding run 的 u-boot raw 是 32 KiB shim；direct-SPL build 使用不同 BL33 raw，故整个 package SHA/FNV 会随 u-boot payload 改变。TOC item offsets 与 monitor/DTBO/DTB size 则由相同 stock package 与替换规则保持一致。`scripts/patch-h700-spl-direct.py` 保留 monitor/DTBO/DTB 的 item classification，但 direct-SPL profile 在 `memcpy` 前跳过它们；这三个目的区间仅属于 vendor-handoff profile。

## 6. 仍未闭合

| 项 | 当前结论 |
|---|---|
| inner Boot0 / SPL2 的实际选择 | selector 条件已静态解码；inventory 当时的 RTC/GP live values 未捕获，实际走哪条路径未知 |
| 项目 direct-SPL writer | build profile 与 VMA 有 host/ELF 证据；实际设备加载者/运行路径仍未知 |
| BL33 32 KiB extent | 当前 P4 shim 的 code/BSS/stack 已由 hash-pinned ELF/map 精确闭合，`_end=0x4a007f88`、仅余 120 B；minimal-LK host reference 不是当前活动 image。排他 owner、完整生命周期、异步访问与 P4 stack 硅片高水位仍未闭合；production-LTO ELF 已枚举 3,140 B 最大已知调用路径（8,960 B reserve，静态余 5,820 B），不等于全局最大路径或实机 high-water，详见 [P4 shim stack report](h700-p4-shim-stack-usage-20261208.md) |
| monitor / DTBO / DTB | TOC offsets、size 与 vendor-handoff 目标地址已确认；direct-SPL profile 不加载它们。若保留 vendor fallback，仍需补 owner/lifetime/部分 reader 证据 |
| cacheability / permissions | direct SPL ELF #125 不读写 SCTLR/TTBR/TCR/MAIR，也没有 DC/IC/TLBI；A64 handoff 只写 VBAR_EL1/SCR_EL3/SPSR_EL3/ELR_EL3 后 ERET。与其绑定的 active P4 shim ELF（#125 manifest：raw SHA-256 `09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1`）先在 `0x4a001020` 轮询/写 UART0，再于 `0x4a00103c–0x4a001044` 读取 SCTLR 并清除 M/C，随后 ISB、写 VBAR、清 BSS；没有 DC/IC/TLBI/cache clean-invalidate。故最早 UART access 仍依赖继承态，之后 M/C 被关闭，但 I-cache 与缓存一致性、权限/属性仍未证明；保持 unknown。完整 ELF 证据见 [direct-SPL entry cache audit](h700-direct-spl-entry-cache-state-audit-20261208.md) |
| SPL runtime stack / malloc | pre-DRAM early GD `[0x508c0,0x50a00)`、early malloc `[0x50a00,0x52a00)` 是当前 direct-SPL 活动区间；post-DRAM GD `[0x4fcffec0,0x4fd00000)`、1 MiB simple malloc `[0x4fd00000,0x4fe00000)` 与 relocated stack top 仅属于标准 `board_init_r` 备用 profile。production audit #170 证明 `board_init_f` 无条件调用无 `ret` 的 `baseos_early_mmc`，因此当前候选不会返回 crt0/执行 `spl_relocate_stack_gd`；stage map v7 将 relocated 三项标记 `active_in_direct_spl=false`。Boot0 saved-state 与 early malloc 重叠但已在 trampoline transfer 前消费；early stack extent/guard 仍 unknown |
| second-stage | 当前活动窗口为 `[0x50000000,0x50200000)`（2 MiB）；stage map 已分成 BL33 loader 写入与 payload 执行两个顺序阶段，owner 与 payload 后续 reader/writer 仍 unknown。4 MiB 目标 blocked；descriptor/staging 目前只是 fixture/未来布局，不是活动范围 |
| 其他 owner | direct-SPL final ELF 的有界启动 profile 未发现 SPL 主动启动 CPU1–CPU3 的路径；但 CPU1–CPU3 在 BL33 入口的 live reset/power/parking 状态仍 unknown，Boot0/secure-world/DMA/IOMMU/其他 bus master 访问也未排除 |

下一步继续 T8：TOC package 的 SPL-side software last-use 已定位到 direct ERET 前，但缓冲区未被释放/清零，物理 owner 与其他访问者仍 unknown；不再重复扫描 SPL 自身的 package 读取路径。剩余重点为 P4 BL33 shim slot 与 2 MiB second-stage window 的排他 owner/lifetime，以及 secure-world、DMA/IOMMU/其他 bus master 的访问关系。cacheability/permissions 不能仅凭 shim 后续清除 SCTLR.M/C 就视为已闭合：direct ERET 时的 EL1 状态、第一笔 UART access、I-cache/脏行与非 CPU master 行为仍需要可信证据。CPU1–CPU3 这条线已完成有界 SPL ELF 检查：当前 direct-SPL build 不启用 multi-entry、spin-table、PSCI server 或 SMP kick，RMR hook 仅写选定的 primary RVBAR；但 CPU live state 仍 unknown，不能把“没有主动启动代码”解释为“副核必然处于复位”。需要在可信 pre-BL33 观测点取得只读 CPUCFG/reset/RVBAR 状态；Linux 接管后的 CPU online 状态不能代替。详细结果见 [direct-SPL CPU startup audit](h700-direct-spl-cpu-startup-audit-20261208.md)。不要把 fixture/未来设计的 descriptor/staging 当成当前活动范围。monitor/DTBO/DTB 标记为 vendor-handoff-only，除非决定保留该 fallback，否则不把它们当作 direct-SPL 活动区间阻断项。不能由现有源码/归档/ELF证明的项目保留 unknown。

## 7. CI 与边界

- 初始 T8 host contract：H700 P3 boot contract #18 / run `47830920575` @ `bd7d41ef`，success。
- stage-map v5 checker：H700 boot audit tools #2694 / run `47965876449` @ `61024fad`，success。
- 历史 stage-map v6 runtime layout：H700 P3 boot contract #26 / run `47966623021` @ `74ffea65`，success。
- second-stage loader/runtime phase split：H700 P3 boot contract #34 / run `47981690244` @ `9c361391`、direct SPL build audit #112 / run `47981690176` @ `9c361391`、payload binding #29 / run `47981690144` @ `9c361391` 均 success；新增 mutation tests 拒绝相同 phase overlap 与缺少 reuse evidence。随后 H700 P3 boot contract #35 / run `47981723376` @ `50ba5a4a`、#36 / run `47981759250` @ `7f7c0f1b`、meter and memory contract #4 / run `47981766940` @ `5829c606` success，验证 fixture / future-4MiB contract 注释更新。
- TOC item extents + package-offset/profile fields：H700 P3 boot contract #31/#32/#33 / runs `47969905286`、`47969925950`、`47969945253`，均 success；#30 的 actor 字段取值错误已修正。
- TOC1 checksum/replacement + stage-map/profile binder：H700 payload binding #22 / run `47968527257`、#24 / run `47968616412`、#28 / run `47969965324`，均 success；boot audit tools #2705 / #2706 / #2709 success（latest #2709 / run `47969965333`）。
- Direct-SPL patch control flow：H700 SPL direct patch #20 / run `47969697379` success；验证 monitor item 分支保留、非 u-boot item 在 memcpy 前跳过、patcher 幂等。
- rollout 中间 #24 / run `47966596771` 因 checker 已要求 runtime_layout 而配置尚未提交而失败；#25 / run `47966603841` 因测试 fixture 尚未填入 nested cacheability/permissions 而失败；修正后 #26 通过。早前 v5 rollout 的 #20 亦因测试先于配置提交而失败，后续 #21/#22 通过。
- T8 P4 stack analysis：H700 direct SPL build audit #120 / run `47986510065` @ `b46a7505` success，artifact `16135526398`；119 条 no-LTO `.su` frame 记录，production LTO ELF 已枚举 root FAT open/directory read 与 PIO recovery 各 3,140 B、payload partial-sector read 2,116 B。保留 0x2300 stack reserve，不据此宣称全局最大或硅片 high-water。
- Direct-SPL CPU startup profile：H700 direct SPL build audit [#125 / run `47990149265`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47990149265) @ `65252e93` success，artifact `16136422188`；最终 ELF 内的 `cpu-startup-audit.json` 为 `verdict=checked`、`errors=[]`。该有界检查确认所审 U-Boot secondary-entry config gates 关闭、弱 `smp_kick_all_cpus` 是 `ret`、RMR hook 只写一个选定 primary RVBAR；CPU1–CPU3 live reset/power/parking 仍 unknown，不改变 owner/security gate。RVBAR low8/low3 classifier 的 host 测试由 boot audit tools #2721 / run `47989956368` @ `f8002bae` 在 Linux/Windows 双平台通过，覆盖 256 个低 8 位值；没有执行设备寄存器读取。
- T8 SPL runtime memory：H700 P3 boot contract #44 / run `47989330254` @ `68fa64b0` success（runtime range overlap + phase reuse mutation tests）；H700 direct SPL build audit #122 / run `47989330259` success，artifact `16136086717`；payload binding #33 / run `47989330272` success。详细布局见 [SPL runtime memory report](h700-spl-runtime-memory-20261208.md)。
- T9 direct SPL build audit #111 / run `47980006285` @ `f15b48e7` success：`0x6cc4b53f` 是 package FNV `0x78a9522d` 经 FNV prime `16777619` 的模 `2^32` 乘法逆元变换。`forwprop3` 将乘法后的比较等价改写为乘法前 preimage 比较；object 与最终 SPL ELF 均验证该值，roundtrip 还原 package FNV，manifest recompute 与 artifact hash 均通过。此前 #106–#110 的 preimage 初始化、checker 和 fixture 缺陷已修复。此项仅闭合 T9 host/ELF manifest gate，不改变本节 T8 内存 owner 未闭合结论。
- 纯 host / 静态来源审计；未上机、未写卡、未执行 payload。没有 canary，没有改变安全门。
- `H700_MEMORY_LAYOUT_APPROVED=false`；owner、cacheability、permissions 与硬件资格仍未闭合。

## 8. Post-boot Linux reserved-memory cross-check（2026-12-08）

依据 reports 分支的 [memory-map-report.json](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-inventory-20261202/memory-map-report.json)（FDT SHA-256 `43976bc8a9971b4ffe755c34b3fc04cb9777a5f93442dc2bffa6b275915872f8) 对三个 direct-SPL 活动区间与 captured `memblock.reserved` 做半开区间相交检查：

| 活动区间 | 地址范围 | captured memblock reserved overlap |
|---|---|---|
| TOC package | `[0x42e00000,0x42f40000)` | none |
| BL33 slot | `[0x4a000000,0x4a008000)` | none |
| second-stage | `[0x50000000,0x50200000)` | none |

三个区间都位于 post-boot Linux `memblock.memory=[0x40000000,0x80000000)`（1 GiB）内。captured reserved list 中存在 secure/TEE 候选 `[0x48000000,0x49000000)`，但与 BL33 slot / second-stage 不重叠；CMA 为 `[0x77c00000,0x7bc00000)`（64 MiB），同样不重叠。 [tee-ion-runtime.txt](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-inventory-20261202/tee-ion-runtime.txt) 记录 ION secure heap 当前 total 0、`/dev/tee0` / `/dev/teepriv0` 不存在，且 kernel log 有 OP-TEE API UID mismatch。

**解释边界：** 这只说明该次 Linux post-boot snapshot 的 memblock/CMA/ION view 没有把三个活动范围标成 reserved；它不是 pre-BL33 的 ownership map，也不能排除 BL31/secure-world 私有内存、CPU1–CPU3、DMA/IOMMU、其他 bus master、启动阶段临时使用或 kernel 未保留的 memblock 记录。尤其不能据此把三个区间 owner 改为 free/BL33 或批准复用。T8 owner、lifetime、cacheability 与 permissions 全部保持 unknown/incomplete。



## 9. SPL runtime stack / allocator source map（2026-12-08）

Run #122 + pinned U-Boot v2026.10 source 已闭合 early GD/malloc 与标准 `board_init_r` 备用 profile 的 relocated GD/malloc 精确区间；但 production audit #170 的 non-returning `baseos_early_mmc` 使当前 direct-SPL 不会进入 `board_init_r` 或 `spl_relocate_stack_gd`。stage map v7 保留 relocated GD/malloc/stack anchor 供备用 profile 几何审计，并标记 `active_in_direct_spl=false`。Boot0 saved-state 与 early malloc-f 的 0x48-byte overlap 是 transfer 前后顺序复用；备用 post-DRAM malloc pool 结束于 0x4fe00000，与 0x50000000 second-stage 之间有 2 MiB gap。当前唯一活动的 SPL stack-top anchor 是 early SP `0x508c0`，其 extent/guard 仍 unknown。见 [H700 SPL runtime memory map](h700-spl-runtime-memory-20261208.md)。


## 2026-12-08 P1 第 6 部分：将 BL31 secure-map 线索从 direct-SPL 活动阻断中剥离

### 当前候选实际走哪条路径

- config/h700-stage-map.json v7 明确标记：toc-package、bl33-slot 为 direct-SPL active；monitor-slot（0x48000000）、dtbo-slot、dtb-slot 均为 active_in_direct_spl=false / profile=vendor-handoff。
- scripts/patch-h700-spl-direct.py 对 TOC item 保留名称识别，但在 direct 分支只复制 u-boot item，非 u-boot item 在 memcpy 前跳过；找到该 item 后直接调用 EL3→AArch32 handoff，不进入 vendor monitor/RVBAR/RMR 分支。docs/h700-t8-memory-ownership-20261207.md 已记录最终 ELF 对应的 SPL-side last-use 与活动范围。
- 因此，Knulli boot-package DTB 的 secure.dram_region_mbytes=<0x50> 属性属于 vendor monitor/DTB handoff 配置；当前 direct-SPL 候选不复制 DTB，也不执行 BL31 parser。此前追踪 plat/sun50iw9p1/bl31_sunxi_setup.c 的 SEC mem addr/size 日志路径仍是 stock/vendor handoff 取证，不是当前 direct-SPL 必须等待的阻断项。
- 同理，stock Linux memblock 的 [0x48000000,0x49000000) 16 MiB 是 vendor BL31 reservation 证据，不自动成为 direct-SPL 活动范围；也不能因 direct 路径跳过 monitor 就把它认定为可分配内存。
- 之前检索到的通用 Allwinner boot0_main.c 的 monitor_base 分支属于不同 Boot0/package lineage，不能覆盖 RG34XX 精确 outer Boot0/SPL2 证据，后续不再拿它推断 RG34XX 实际启动路径。

### direct-SPL 真正需要闭合的安全问题

1. SPL2/Boot0 交接时的 DRAM/security-controller 状态；特别是直启路径没有执行 vendor BL31 peripheral security setup，不能假设 generic TF-A 的 SPC/CCU/R_PRCM/DMA NS 配置已经发生。
2. EL3→AArch32 EL1 的继承 SCTLR/translation/cache 状态。最终 SPL ERET stub 不设置 SCTLR/TTBR/TCR/MAIR；active P4 shim 先访问 UART，再清 M/C，故首次 MMIO 仍依赖继承态。
3. CPU1–CPU3 在 SPL2/direct handoff 与 payload 生命周期内的 reset/power/parking 状态；当前 SPL 未启用 secondary startup，但不能证明它们已停住。
4. 活动 DRAM actor 的生命周期与排他性：SPL2 low-memory window、TOC staging [0x42e00000,0x42f40000)、BL33 slot [0x4a000000,0x4a008000)、second-stage [0x50000000,0x50200000)；以及 Boot0/secure-world/DMA/IOMMU/DE/VE 等其他潜在访问者。
5. 2 MiB second-stage window 与 4 MiB 产品目标的分块/扩窗策略，必须在上述 owner 和 cache 属性闭合后设计。

### 任务优先级调整

- 停止把 H700 BL31 的 dram_region_mbytes parser 和 SEC mem 串口输出作为当前 direct-SPL 的首要 blocker；它们只在保留 vendor-handoff fallback 或研究 stock path 时重新打开。
- 当前下一步是继续 host-only 审计 Boot0→SPL2 的安全状态传递、direct-SPL 入口 cache/MMU 合同，以及活动四个 DRAM 区间的 writer/reader/lifetime；必要时准备 pre-ERET CPU0 快照，但不改活动镜像、不读写设备。
- 本轮未执行任何设备读取/写入、MMIO 探测、payload 执行或写卡。实机读取只在上述静态工作到达证据边界时通知用户。
