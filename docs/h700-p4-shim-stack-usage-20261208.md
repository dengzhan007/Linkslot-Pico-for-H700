# P4 BL33 shim stack usage：production LTO ELF 分析（2026-12-08）

**范围说明：** 本文测量的是 BL33 P4 shim stack，不是 U-Boot SPL 自身的 stack；SPL early/relocated stack 与 malloc 布局见 [SPL runtime memory map](h700-spl-runtime-memory-20261208.md)。

**结论：** 当前 P4 shim 的生产 LTO ELF 中，已枚举的 FAT 根目录打开/目录读取路径与 PIO 错误恢复路径均为 **3,140 B**；payload header/partial-sector read 路径为 **2,116 B**。当前 SVC stack reserve 为 **8,960 B（0x2300）**，相对最大已枚举路径余 **5,820 B**。这不是全程序最大调用链证明，也不是硅片 stack-paint 高水位；stack reserve 不缩小，BL33 代码尺寸继续冻结。

## 1. 固定 artifact

- Workflow：H700 direct SPL build audit **#120 / run [47986510065](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47986510065)** @ `b46a750570031681fa337cd5a9b9578d0a797775` success。
- Artifact：`h700-spl-direct-audit`，ID `16135526398`。
- `shim.bin`：32,768 B，SHA-256 `09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1`。
- Unpadded raw：21,756 B，SHA-256 `f9720621f3f37f6334ecd886c50cee8ac60e0046308db21476a4ca9ce4f19ca0`。
- Production LTO ELF：93,092 B，SHA-256 `9f14b38642637cd05e3076fd0279c63f37ae7be6a4fbfb56026a84ea130b1b97`。
- Linker map：17,386 B，SHA-256 `3221185ac6e6f194151d2618562f92ce6f2e8124e7b2ba4c6c2146d3a0b688b0`。
- Artifact 内 `SHA256SUMS.txt` 校验通过；该 run 的 direct SPL ELF audit、manifest recompute、TOC replacement、binding 与 mutation tests 全部 success。产物仍标记 `produces_image=false`、`installable=false`。

## 1A. Direct-SPL audit #167 revalidation

- H700 direct SPL build audit #167 / run `48177444100` rebuilt the `--bl33` shim and ran the same `tools/audit-h700-shim-stack-elf.py` against `/work/p2/bl33/shim.elf`. Build log reconfirmed `_end=0x4a007f88`, slot use 32,648 / 32,768 B, padded raw 32,768 B; the exact raw SHA in the binding manifest remains `09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1`.
- The same run repeated the enumerated paths: root FAT open/directory read 3,140 B; PIO error recovery 3,140 B; payload header/partial-sector read 2,116 B; 8,960 B reserve; 5,820 B nominal remainder. The analyzer still explicitly reports global maximum and silicon high-water NOT PROVEN. This revalidation ties the stack numbers to the exact P4 shim embedded in the matched #167 TOC package; it does not close physical ownership or cache/permission gates.
## 2. 当前 BL33 stack geometry

| 项 | 地址 / 大小 |
|---|---:|
| BL33 slot | `[0x4a000000,0x4a008000)`（32,768 B） |
| raw image end / BSS clear start | `0x4a0054fc` |
| BSS clear end / stack base | `0x4a005c88` |
| SVC stack | `[0x4a005c88,0x4a007f88)`（`0x2300` = 8,960 B） |
| stack top / `_end` | `0x4a007f88` |
| slot headroom above `_end` | `0x78` = 120 B |

120 B 是代码/链接布局余量，不是 stack 余量；不能把两者混为一谈。

## 3. 编译器 per-function inventory（辅助证据）

`scripts/audit-h700-shim-stack-usage.sh` 对 P4 shim 的 C translation units 生成 Clang `.su` 文件：

- 119 条 per-function 记录。
- 最大单函数 frame：`fat_read` 1,104 B（no-LTO per-TU diagnostic build）。
- 其后较大的 frame：`fat_readdir` 704 B、`fat_opendir` 616 B、`try_gpt` 584 B、`h700_sunxi_mmc_fat_read` 576 B。
- 这组 `.su` 是 no-LTO 诊断编译（为让 Clang 产生 `.su`）；它不是生产 LTO ELF 的最终 frame 数，也不单独相加成调用链。

## 4. Production LTO ELF 中的已枚举调用路径

`tools/audit-h700-shim-stack-elf.py` 直接反汇编最终 LTO ELF，统计 AArch32 `push/stmdb` 与 `sub sp`，并对源代码中的间接回调显式建边。关键路径 frame 如下：

| 路径 | frame 顺序（字节） | 合计 |
|---|---|---:|
| 根目录打开 / 目录读取 | `main 48 + platform_open 792 + fat_open 416 + fat_readdir 1,144 + read_sec 16 + h700_sunxi_mmc_fat_read 576 + sunxi_mmc_read_sector 24 + read_blocks_common 56 + wait_interrupt 32 + sd_time_ms 8 + __aeabi_uldivmod 28` | **3,140 B** |
| PIO 错误恢复 | 与上一条相同，但 `recover_controller 32` 取代 `wait_interrupt 32` | **3,140 B** |
| payload header / partial-sector read | `main 48 + shim_boot 24 + load_and_jump 184 + counted_read_at 32 + fat_read 1,088 + read_sec 16 + h700_sunxi_mmc_fat_read 576 + sunxi_mmc_read_sector 24 + read_blocks_common 56 + wait_interrupt 32 + sd_time_ms 8 + __aeabi_uldivmod 28` | **2,116 B** |

最大已枚举路径占 stack reserve 的约 35.0%，账面剩余 `8,960 - 3,140 = 5,820 B`。LTO 将 `fat_mount_partition` / `try_vbr` 等 helper 内联进 `h700_shim_platform_open`；checker 不把已消失的符号误当成独立 frame，而统计其所在的父函数 frame。

## 5. 解释与限制

- 已枚举路径覆盖了 FAT 根目录文件打开/读取、PIO 单块读取、时间回调、除法 helper 与错误恢复回调；不是完整的全程序调用图。未证明所有未来输入、异常/异步中断上下文或所有潜在回调路径均被枚举。
- `global_max_proven=false`、`silicon_high_water_proven=false` 是报告的显式状态。不能把 3,140 B 写成“实机实测峰值”。
- shim 中的 stack-paint / `stack_low_water()` 仍可在未来精确版本的实机观测中提供 high-water 数据；当前没有本版本 P4 shim 的新硅片捕获。
- 保留 `0x2300` stack，不因静态估算缩小；BL33 仅余 120 B slot headroom，继续冻结代码尺寸。

## 6. 安全边界

本轮只构建、反汇编和分析 host artifact；没有写卡、上电、MMIO、FEL、DMA 或 payload execution。以下状态保持不变：

```text
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                          = disabled
```

T8 的物理 owner/lifetime/cacheability/permissions 仍未闭合；本报告只收敛 stack 需求，不解除 A-blocker。
