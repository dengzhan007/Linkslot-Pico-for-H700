# T8 P1 内存所有权问题拆解与分阶段审计报告（2026-12-08）

**状态：** 第 1 部分完成（host/source/ELF 静态证据）；后续部分未完成。本文不批准任何 DRAM 区间，不代表设备验证。

## 目标与拆分

将 P1 memory-owner blocker 拆成五个可独立审查的部分，每部分单独报告：

1. **活动区间与阶段边界（本报告完成）：** 固定当前 direct-SPL profile 的实际区间、范围端点、软件 actor、读写/执行阶段、已证明的顺序复用，以及不应混入的非活动/未来区间。
2. **排他 owner 与完整 lifetime（本报告第 2 部分完成 source-level actor inventory）：** 对 TOC package、BL33 slot、second-stage window 追踪 Boot0/SPL/BL33/payload/secure-world/CPU1–CPU3 的所有已知访问者；证明释放/交接点，不能证明的保留 unknown。物理排他 owner 仍未闭合。
3. **Cacheability、translation 与权限（第 3 部分静态缺口审计已完成，实际属性契约仍 blocked）：** 将 EL3→A32 入口状态、首笔 UART MMIO、BL33 后续状态、payload 入口约定分别建模；不继承旧 vendor-BL31 P2 结果。
4. **非 CPU 访问与一致性：** 有针对性地核对 DMA/IOMMU/其他 bus master、secure-world 与副核访问；DMA 保持 disabled。
5. **冲突审计与 gate 决议：** 将前四部分证据合并，运行 stage-map/checker/CI；明确哪些仍 blocked，以及是否具备提出独立只读实机观测的条件。静态检查不能替代实机 owner 证明。

## 第 1 部分结论：当前 direct-SPL 活动区间清单

以下地址均为运行时 DRAM 地址，不是文件偏移。区间采用半开区间 `[base, end)`。

| 区间 | 当前范围 | 软件访问证据 | 阶段边界 | 物理排他 owner |
|---|---|---|---|---|
| TOC package | `[0x42e00000, 0x42f40000)`，1,310,720 B (1.25 MiB) | #167 production ELF：`mmc_bread` 将 0xa00 sectors 读入整段；FNV 循环覆盖全 1,310,720 B；随后解析 header 与 4 个 TOC descriptors，仅 `u-boot` item 从 package offset 0x800 复制 32,768 B 到 `0x4a000000`。descriptor loop 对后续 monitor/DTBO/DTB 名称执行 `strcmp`，最后一次 package-backed access 是最后 descriptor 的名称比较；随后 checkpoint34、handoff MMIO 与 direct ERET | 最后软件读取在 ERET 前；ERET 后当前 SPL 控制流不再引用 package buffer。没有清零、free、重分配或显式 owner-transfer 操作 | **unknown** |
| BL33 slot | `[0x4a000000, 0x4a008000)`，32 KiB | SPL 写入完整 32,768 B shim；shim 在该 slot 执行，使用 vectors、text/rodata/data、BSS `[0x4a0054fc,0x4a005c88)` 与 stack `[0x4a005c88,0x4a007f88)`；loader 在 shim 仍运行时写 second-stage window | SPL load → shim execute/loader → payload jump；shim `bx` 跳转不等于 slot 释放，payload 返回语义需按具体 payload 判断 | **unknown** |
| Second-stage window | `[0x50000000, 0x50200000)`，2 MiB | BL33 loader 分块写入并校验 payload；CRC 成功后跳转 | loader-write → payload-execution，stage map 已证明是顺序阶段，不是并发 writer | **unknown** |

### TOC package 的精确访问终点（direct-SPL artifact #167）

- 构建身份：H700 direct SPL build audit #167 / run `48177444100`，commit `48d45789eb1b11812455deccda2e96138d19d6eb`；production SPL ELF SHA-256 `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`，raw SPL SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`。binding manifest 将 TOC package 固定为 1,310,720 B、SHA-256 `d1f720cff681f584a93f250e375089e64e98fbf43956af07aa87b861b5286e0f`。
- 最终 ELF 的 `baseos_vendor_handoff @ 0x23c60`：在 `0x23cf0` 调用 `mmc_bread`，目标地址 `0x42e00000`、sector `0x8020`、count `0xa00`；`0x23d14–0x23d40` 对 `[0x42e00000,0x42f40000)` 每 4 B 读取并执行 FNV-1a；之后 `0x23d60` 起解析 TOC header，descriptor loop `0x23dd8–0x23e98` 读取 descriptor 并通过 `strcmp` 匹配 item 名称。
- `u-boot` descriptor 匹配后，`0x23e24–0x23e3c` 将 package offset + `0x42e00000` 作为 source，复制 32,768 B 至 `0x4a000000`。四个 descriptor 均遍历；monitor、DTBO、DTB 仅解析/比较名称，不复制到其 vendor destination。
- descriptor loop 结束后，`0x23dac` 调用 checkpoint34；之后只有 DMB、handoff 控制寄存器写入、调用 `baseos_direct_handoff`（`0x23c38`，最终跳至 EL3→A32 ERET stub）及 park loop。**因此 final ELF 可证明 SPL 的最后 package-backed software access 发生在 checkpoint34 之前、direct ERET 之前；不能据此证明 package buffer 的物理 lifetime 已结束或归还给 allocator。**
- 当前 P4 shim 运行区为独立的 `[0x4a000000,0x4a008000)`；其 map 显示 `_end=0x4a007f88`。该 shim 的执行/BSS/stack 不与 TOC package 区间地址重叠，当前 shim source/ELF 没有 TOC buffer reader。second-stage demo 的条件式 MEM_READ aperture 仍可在被选择并收到命令时读取 TOC 区间；当前 `--bl33` shim 不链接该服务。
- TOC package 与标准 `board_init_r` 备用 profile 的 relocated GD `[0x4fcffec0,0x4fd00000)`、simple malloc `[0x4fd00000,0x4fe00000)`、second-stage `[0x50000000,0x50200000)`、BL33 slot `[0x4a000000,0x4a008000)` 在地址上不重叠。relocated GD/malloc 当前 `active_in_direct_spl=false`；该几何事实不证明 Boot0/BROM、secure-world、CPU1–CPU3、DMA/其他 bus master 或 cache alias 不访问 TOC 区间，也不授权重用。
- **判定：** TOC buffer 的 SPL 软件读取生命周期已闭合到 ERET 前；物理 owner-transfer、cache/PoC visibility、其他 master 与跨安全世界访问仍 unknown。不能把 TOC buffer 加入可分配池。
### P4 BL33 slot 的实际占用与 second-stage 并发写入

- 绑定的 P4 shim map 将 32 KiB slot `[0x4a000000,0x4a008000)` 分为：entry `[0x4a000000,0x4a000004)`；vector/text/rodata/data 从 `0x4a001000` 延伸至 `0x4a0054fc`；BSS clear range `[0x4a0054fc,0x4a005c88)`；stack `[0x4a005c88,0x4a007f88)`，大小 8,960 B；`_end=0x4a007f88`，slot 尾部仅余 120 B。该 map 对应 binding manifest 中 raw shim SHA-256 `09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1`。
- ELF 将 `h700_shim_main`、`h700_shim_load_and_jump`、SD/FAT 读取代码、CRC helper 与 `shim_jump` 全部链接在 BL33 slot 内。`h700_shim_load_and_jump` 使用自身 stack frame 和 shim BSS/SD state，读取 second-stage header、分块接收 payload、对写入目标做范围校验、对目标区间回读 CRC，成功后经 jump callback 转移控制。`shim_jump @ 0x4a00134c` 本身为 `bx r1`。
- 因此 BL33 slot 在 second-stage loader-write 阶段仍是**活跃执行区**：代码、BSS 与 stack 与 second-stage `[0x50000000,0x50200000)` 同时占用；两者地址不重叠。不能将 BL33 slot 作为 second-stage staging 的可复用内存，也不能因 jump 已发生就把 shim slot 认定为释放。当前 demo payload 是无限服务循环；未来 payload 是否返回、异常返回后 shim 如何处理，必须按对应 payload build 重新审计。
- 此 map 只证明 shim 的链接/运行时占用几何与软件控制流，不证明 BL33 slot 的物理排他 owner、cacheability、权限、其他 CPU/secure-world/DMA/总线 master 访问或跨阶段 cache visibility。P1 继续 blocked。
### SPL stack 边界与当前 second-stage 实际 footprint（direct-SPL audit #167）

- **Early SPL stack：** exact diagnostic companion artifact #167 / artifact `16224223616` 的 `spl.config` 与 `.su` 记录确认 `CONFIG_SPL_STACK=0x52a00`；`board_init_f_alloc_reserve @ 0x250d8` 从该顶部减 `0x2138` 并 16-byte 对齐，最终 SP/stack-top 为 `0x508c0`。`board_init_f_init_reserve` 在 `[0x508c0,0x50a00)` 建立 0x140 B GD，early malloc-f 为 `[0x50a00,0x52a00)`。Boot0 trampoline `[0x50000,0x50044)` 在 SPL stack 使用前已消费，SP 与其 end 的 2,172 B 距离不是 live-owner collision boundary，trampoline 可顺序复用。diagnostic artifact 的 snapshot CR-only logger path named nested frames 为 528 B，但这不是全 SPL 最大路径。后续 production direct SPL audit #170 / run `48211193150` 归档 111 个 SPL `.su` 文件，精确 ELF 分析已确认 SD-card early path 存在 1,024 B 可达嵌套路径（board_init_f 32 + baseos_early_mmc 64 + mmc_init 320 + sd_get_capabilities 448 + sunxi_mmc_send_cmd_legacy 96 + mmc_update_clk 32 + get_timer 32）；这是包含 MMC timeout/recovery 的已知下界，不是 global maximum。production audit #170 后续已将当前构建的 console/LF→schedule/cyclic、DRAM udelay、mctl_calc_size printf、panic-format 和 conditional vendor-handoff/checkpoint callback 路径逐项量化：分别有 464 B、544 B、640 B、672 B；vendor checkpoint write timeout/error path 为 960 B；若 cyclic callback 超过 5 ms，scheduler warning `printf` 在外层 timeout `printf` 尚未退出时增加嵌套，条件路径 1,216 B（warning printf 入口）/ 1,248 B（字符输出高水位）；PMIC/TWI read→wait→udelay→schedule→cyclic path 为 704 B。`mmc_init` 的唯一 `cyclic_register` 位于 `0x28a0c` 成功返回分支，该分支直接跳到 epilogue `0x28658`；后续 `mmc_set_ios` / `mmc_set_mod_clk` retry/error 分支不经过注册点。schedule 在空 cyclic list 时于 prologue 前返回。因此 pre-registration `mmc_init` error-print path 为 768 B，local-Agent 报告所列 `mmc_set_mod_clk` 1,040 B 路径因错误叠加 schedule 80 B 与 callback 64 B 而应修正为 864 B。该独立报告见 `reports/h700-spl-production-stack-path-audit-20261209.md` / reports commit `e00b47aa608986f9833abdea47499944a4d4a839`。`board_init_f` 的 BL/tail-B disassembly graph 覆盖 141 个函数符号和 26 个间接调用点；当前 active serial/MMC/I2C/block/cyclic callbacks 已解析，6 个 `.su` dynamic-stack 函数均不在该可达集合。最大非告警错误恢复路径仍是 SD/MMC init timeout/recovery 的 1,024 B；若 callback >5 ms，checkpoint timeout warning 的入口快照为 1,216 B，字符输出瞬态高水位为 1,248 B。条件式 direct ERET 时 board_init_f/baseos_early_mmc/baseos_vendor_handoff 三个活跃帧共 208 B，SP 为 `0x507f0`。详见 [SPL early stack bound audit](h700-p1-spl-early-stack-bound-20261209.md)。#167 final ELF/map/audit 将下一段已知 live SPL BSS 明确为 `[0x30000,0x306c0)`，距 SP `0x508c0` 为 `0x20200`（131,584 B）；stage map 新增 `spl-bss` runtime range，并由 checker 强制匹配 `spl.bss_base/bss_bytes`。这些仍是静态路径和地址几何，不是 global stack budget/guard；其他 SRAM reservations、未覆盖的间接边、全程序最大深度及硅片 high-water 仍未证明。`CONFIG_SPL_STACK=0x52a00` 只提供初始 stack top；`board_init_f_alloc_reserve` 扣除 GD+early malloc 后 SP 为 `0x508c0`，当前构建未启用 `SYS_REPORT_STACK_F_USAGE` / stack paint，也未启用 `CONFIG_STACKPROTECTOR`，故没有固定 early-stack lower bound/guard。`global_early_stack_maximum_proven=false`、`indirect_console_callback_paths_fully_accounted=false`（仅表示所有配置/alternate mux 及所有潜在间接路径未全局证明；当前生产 early serial 路径已逐条解析）、`silicon_early_stack_high_water_proven=false` 保持不变。
- **标准 SPL relocated stack（当前 direct-SPL 不活动）：** #167 production ELF/map 与 `spl.config` 可证明标准 `spl_relocate_stack_gd` 会返回 SP `0x4fcffec0`，并建立 relocated GD `[0x4fcffec0,0x4fd00000)` 与 simple malloc `[0x4fd00000,0x4fe00000)`；但 production audit #170 的 `board_init_f → baseos_early_mmc` 路径中，`baseos_early_mmc` 无 `ret`，所有路径进入 WFI 或 vendor handoff 后 WFI，因此不会返回到 crt0/`board_init_r`，也不会执行 `spl_relocate_stack_gd`。stage map 已将这三个范围标记为 `profile=standard-spl-board-init-r`、`active_in_direct_spl=false`。它们保留为备用标准 SPL profile 的地址几何，不是当前 direct-SPL 的活动 owner，也不因此批准重用。
- **与 SPL #167 同一构建步骤的 P4/second-stage 产品：** direct SPL audit #167 / run `48177444100` 的 step 8 使用该 workflow 的同一 clang/toolchain 构建 BL33 与 payload。BL33 输出 `_end=0x4a007f88`、32,768 B padded raw（unpadded load 21,756 B），对应 BSS `[0x4a0054fc,0x4a005c88)`、SVC stack `[0x4a005c88,0x4a007f88)`（8,960 B）；同 run 的 P4 production-LTO stack audit 枚举最大路径 3,140 B，保留 5,820 B 静态余量，但 global maximum/high-water 未证明。
- **同 run second-stage demo：** raw payload 3,912 B，load `[0x50000000,0x50000f48)`；linker `_end=0x50001f88`，BSS `[0x50000f48,0x50000f88)`（64 B），独立 stack `[0x50000f88,0x50001f88)`（4 KiB）。当前 image+BSS+stack footprint 为 8,072 B，远小于 loader 接受的 2 MiB window；loader 实际写入 raw payload 的 3,912 B，再由 payload CRT0 清 BSS、使用其 4 KiB stack。2 MiB 是 window contract，不是该 demo 的实际 image size，也不意味着剩余窗口可分配。
- **构建来源差异：** second-stage build-split run `48177045203` 的另一次 clang build 日志报告 payload raw 3,636 B / `_end=0x50001e78`。它不是 run #167 的同一 build provenance；当前 P1 记录以 run #167 同步构建 BL33/payload 的输出为准。run #167 artifact 未单独上传 `p2/stage` raw/hash，因此 3,912 B 是该次 CI log 的构建测量，不是已 hash-pinned 的可部署 payload artifact。
- **判定：** 当前 direct-SPL 只有 early SRAM stack 活动；top 为 `0x508c0`，extent/guard 仍 unknown。1,024 B unconditional 路径的静态最低 SP 为 `0x504c0`；1,248 B conditional scheduler-warning 高水位的最低 SP 为 `0x503e0`，距已消费 trampoline end 924 B、距下一段已知 live SPL BSS end 128,832 B，但这不是 formal stack limit。`0x4fcffec0` relocated SPL stack/GD/simple-malloc 属于不可达的标准 `board_init_r` 备用 profile，不应列为当前活动分配。P4 与 second-stage 的当前构建 footprint 已分别量化，但不证明物理 owner、cacheability、permissions、secure-world/其他 master 或 stack high-water。P1 继续 BLOCKED.
### 已证明的阶段复用（不等于物理 owner 批准）

- Boot0 outer image、inner Boot0、stock SPL2 与 project direct-SPL 共用低地址 stage window `0x20000`，但属于互斥 selector/stage profile；stage-map v7 通过 `reuse_group`、`phase` 与来源证据表示。
- Boot0 saved-state helper `[0x52000,0x52048)` 在 trampoline 跳转前被消费；随后 SPL early malloc arena `[0x50a00,0x52a00)` 才建立，二者是顺序复用。Boot0 trampoline `[0x50000,0x50044)` 也在 SPL stack 使用前消费，可被后续 stack 顺序复用。SPL early stack 从 `0x508c0` 向下增长；下一段已知 live range 为独立建模的 `spl-bss` `[0x30000,0x306c0)`，但 stack extent/guard 与 global high-water 仍 unknown。
- 标准 U-Boot post-DRAM relocated GD `[0x4fcffec0,0x4fd00000)` 与 simple malloc `[0x4fd00000,0x4fe00000)` 已由 config/final ELF/source 追踪，但 production `baseos_early_mmc` non-returning，当前 direct-SPL 不会进入 `board_init_r`；stage map 将其保留为 `active_in_direct_spl=false` 的备用 profile。其与 second-stage 起点 `0x50000000` 之间有 2 MiB 地址间隔；这只是备用 profile 的地址几何，不证明其他 agent 不访问.
- monitor `[0x48000000,0x4801a2d0)`、DTBO `[0x4a100000,0x4a100920)`、DTB `[0x4a200000,0x4a223400)` 属于 vendor-handoff-only；当前 direct-SPL patch 在 memcpy 前跳过非 u-boot item，不列入当前 direct-SPL 活动 load 集合。
- `config/h700-memory-ranges.json` 中 staging/descriptor 是测试 fixture；`config/h700-boot-memory.json` 是未来 4 MiB 目标契约。它们不是当前已证明的活动区间。当前 2 MiB window 不足以满足 4 MiB payload 目标，维持 blocked。

## 第 2 部分结论：软件访问者与生命周期边界（静态 source audit）

### 发现：payload 存在条件式广域只读访问接口

- `H700_CMD_MEM_READ` 只在 `scripts/build-h700-shim-image.sh --payload` 的 second-stage diagnostic/demo variant 中链接：`h700_payload_demo_main.c`、`h700_service.c`、`h700_payload_wdt.c`。`--bl33` 的 32 KiB P4 shim variant 使用 `h700_shim_main.c`、`h700_shim_payload.c`、`h700_shim_boot.c`、`h700_shim_ab.c` 与 SD backend，**不链接 `h700_service.c`**。因此 MEM_READ 只在选择该 demo 作为 second-stage payload 时构成条件式 reader；它不是 P4 BL33 shim 本身的 reader，也不在 shim loader 执行阶段。
- `platform/h700/boot/shim/h700_service.h` 将 MEM_READ 地址限制在 `[0x03000000, 0x50200000)`；地址 4 字节对齐，长度必须为 4–32 B 且为 4 的倍数。`h700_service.c::dispatch()` 对每个 word 调用 `io->read32()`；`h700_payload_demo_main.c::payload_read()` 执行 volatile 32-bit load。上界检查现使用 `address > MEM_MAX - length`，避免 32 位加法回绕。
- 这是**条件式读取**：只有 second-stage demo 收到有效 MEM_READ 命令才执行，不是后台扫描；接口无通用 DRAM 写命令。`payload_write()` 仅用于 watchdog reload 的 `H700_WDT_CTRL` 写入，不写候选 DRAM 区间。该 aperture 是 raw 32-bit read 且包含 MMIO；某些寄存器读取本身可能有硬件副作用，因此“只读”不等于“无副作用”，也不是安全的任意地址 dump API。
- 该读取 aperture 覆盖 TOC package、BL33 slot、second-stage window，以及标准 `board_init_r` 备用 profile 的 relocated GD / simple-malloc 地址；当前 direct-SPL 不初始化后两者。对这些地址的可读性不等于当前 profile 实际加载或初始化它们。

### 补充：A32 Boot0/FEL stash 不属于活动 DRAM 区间

- direct-SPL ELF 的 `fel_stash` 是 32-byte `.data` 对象，VMA `0x2b110`，位于 SPL 的低地址 SRAM/low-memory 映像区，低于 H700 DRAM base `0x40000000`，不与本报告的 TOC / BL33 / second-stage / 标准 `board_init_r` 备用 profile relocated GD/malloc DRAM 区间重叠。
- A32 Boot0/FEL hook 在 DRAM 初始化前将 SP/LR/CPSR/SP_irq/SCTLR/VBAR context 保存到该 stash，选择 RVBAR 并写 `RMR_EL3=3`；`return_to_fel` 可在后续通过 `RMR_EL3=2` 读取 stash 并恢复 A32 context。
- 因此该 hook 对 `fel_stash` 的访问是一个低 SRAM actor，不是 DRAM writer/reader；它不关闭其他 DRAM actor、cache visibility 或 CPU1–CPU3 闸门。hook 在 RMR 前未显式 clean cache，A32 Boot0/FEL 的缓存状态仍依赖 BootROM entry contract。

### 各活动区间的 source-level actor/lifetime

| 区间 | 当前可证明访问者 | 阶段交接 | 仍未知 / 不能推出 |
|---|---|---|---|
| TOC package `[0x42e00000,0x42f40000)` | SPL 写入并校验/解析/复制；若选择 second-stage `--payload` demo，可通过有效 MEM_READ 请求条件式读取（不是 P4 BL33 shim 自身） | SPL 最后软件读取在 direct ERET 前；SPL 不清零、不释放、不重分配 | ERET 后物理保留状态、Boot0/BROM、CPU1–CPU3、secure-world、DMA/其他 master、cache alias；不能称 buffer 已释放 |
| BL33 slot `[0x4a000000,0x4a008000)` | SPL 写入 32 KiB；P4 shim 在此执行并使用 BSS/stack；若随后运行 second-stage `--payload` demo，可条件式读取 | shim loader 在 CRC 通过后跳转至 second-stage；当前 payload main 为无限服务循环 | SPL/BL33 的排他物理 owner、payload 返回/异常后的状态、其他 CPU/secure-world/DMA/其他 master；120 B link headroom 不是 RAM 所有权余量 |
| Second-stage `[0x50000000,0x50200000)` | BL33 loader 分块写入并回读 CRC；若加载 second-stage `--payload` demo，该 demo 执行且可条件式读取自身/该窗口 | copy → CRC → jump 是源代码顺序；当前 payload main 不返回 | payload 后续写入集合（未来 payload）、其他 master、CPU1–CPU3、secure-world、缓存一致性与权限 |
| 标准 SPL relocated GD `[0x4fcffec0,0x4fd00000)` / malloc `[0x4fd00000,0x4fe00000)` | 当前 direct-SPL 不创建/使用；仅标准 `board_init_r` 备用 profile 会创建；若运行 second-stage `--payload` demo，可对该地址条件式 MEM_READ | 当前 direct-SPL 在 `board_init_f` 内走 non-returning early hook，不进入 relocation | 该地址在其他固件/启动 profile 中的 owner；不能因当前 profile 不分配就批准重用 |

### 交接链结论

- `baseos_direct_handoff()` 调用 EL3→A32 ERET stub；该路径不返回到 SPL，因此可闭合的是**SPL 控制流终止点**，不是内存释放点。
- P4 shim 的 `h700_shim_load_and_jump()` 对 2 MiB 窗口执行 header read、分块写入、payload CRC read-back；CRC 成功后调用 `target->jump()`。`shim_jump()` 将控制转移到 payload entry。当前 payload 的入口使用相同窗口内的 vectors/text/data/BSS/4 KiB stack。
- `target->jump()` 的 C 调用约定并未强制 payload 永不返回；当前 `h700_payload_demo_main.c` 是无限循环，所以当前构建不返回。若未来 payload 返回，控制流会回到 shim 的 loader caller 并最终 WFI；不得把当前 demo 的行为推广到未来 payload。
- 若选择 second-stage `--payload` demo，其 MEM_READ 接口会使 TOC package、BL33 slot 和标准 SPL relocated-runtime 地址在 payload 阶段仍有潜在软件 reader（后者在当前 direct-SPL profile 中未初始化）；该服务不在 32 KiB P4 BL33 shim 中。stage map 的 `additional_readers` / `second-stage-runtime.reader=payload` 应理解为这一可选 demo profile 的条件式可达 reader，不表示请求已在设备上发生，也不代表最终 Linkslot payload 必须保留此服务。

### 第 2 部分验收

- [x] SPL ERET 控制流终止与“不等于释放”区分。
- [x] BL33 loader 的写入、CRC 读取、跳转顺序与 payload 入口范围区分。
- [x] second-stage `--payload` demo 的条件式内存 reader 已从构建脚本追到 service dispatch 与 volatile load，并与不含该服务的 `--bl33` P4 shim variant 区分。
- [x] stage map 支持额外条件式 reader，保留原 reader 字段且不误标成写入者。
- [ ] 物理排他 owner、跨核/secure-world/DMA/其他 master 与 cache alias 仍 unknown；需第 4 部分与实机证据，不能由本部分关闭。



- `config/h700-stage-map.json` schema v7，blob SHA `fe1a1caa371d8ec4996d5466ed92b2888246e866`。
- [T8 memory ownership audit](h700-t8-memory-ownership-20261207.md)：TOC1 item offsets/length、Boot0/SPL2 阶段复用、P4 shim 内部 footprint、SPL early runtime 与标准 `board_init_r` 备用 relocated runtime ranges。
- [direct-SPL entry cache audit](h700-direct-spl-entry-cache-state-audit-20261208.md)：EL3 handoff 未建立 EL1 MMU/cache contract；P4 首笔 UART MMIO 先于 SCTLR M/C 清除。
- [direct-SPL CPU startup audit](h700-direct-spl-cpu-startup-audit-20261208.md)：候选 SPL 未发现副核启动路径；H616 manual 默认 CPU[3:1] held-reset，候选只设置 CPU0 RVBAR 且 `smp_kick_all_cpus=ret`，因此预期仍 held-reset。H700 与 H616 reset default 的等价性、live status 尚未确认。

本部分完成的是**区间归类、软件访问阶段和已知顺序复用**，不是排他 owner 证明。不得将 actor（例如 SPL writer）等同于 physical owner；不得由“软件最后一次读取”推导缓冲区已释放。

## 第 1 部分验收

- [x] 活动 direct-SPL DRAM 区间以半开区间列出。
- [x] SPL / BL33 / payload 软件 actor 与阶段转换明确区分。
- [x] Boot0 saved-state / early malloc 顺序复用保留证据。
- [x] vendor-only 与 fixture/future 区间排除在当前活动集之外。
- [x] 未知物理 owner、属性、权限继续标记 unknown。
- [x] 软件访问者与阶段交接清单（第 2 部分 source audit）；物理排他 owner 与完整硬件 lifetime 仍 blocked。
- [x] translation / cacheability / permissions 静态缺口审计（第 3 部分）；实际属性契约仍 blocked。
- [ ] 副核、secure-world、DMA/IOMMU 与其他 bus master（第 4 部分）。
- [ ] 总体冲突审计与 gate 决议（第 5 部分）。

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                         = disabled
```

没有读取设备寄存器、写卡、启动镜像或执行 payload。


## 第 3 部分结论：translation / cacheability / permissions（静态审计）

### 入口状态与首笔访问

- 当前 direct-SPL 的 EL3→A32 stub 仅设置 VBAR_EL1、SCR_EL3、SPSR_EL3、ELR_EL3，执行 DSB/ISB/ERET；没有建立 EL1 的 SCTLR、TTBR0/1、TCR、MAIR，也没有 cache/TLB maintenance。
- 当前 P4 BL33 shim 的第一笔 UART0 访问位于 `0x4a001024`（`ldr r2,[r1,#0x7c]`），写 E 标记也发生在 `0x4a00103c` 读取 SCTLR、`0x4a001040` 清除 M/C、`0x4a001044` 写回之前。v2 候选诊断镜像在 DRAM 后 checkpoint31 实测 `SCTLR_EL1=0x00c50838`（M/C/I=0）、`TCR_EL1=0`；候选 A64 path 与 ERET stub 在首笔 UART 前没有写入这些寄存器，因此首笔 UART 时 EL1 translation/cache 预期仍关闭（不是 ERET 边界直接采样）。UART0 Non-secure bus permission / SPC/CCU attribution 仍未知；v2 诊断串口输出发生在 Secure EL3，不是 P4 shim 的 Non-secure AArch32 EL1 首笔 UART 实测。
- shim 清除 SCTLR.M/C 后执行 ISB，但不清除 SCTLR.I；源码/ELF 没有建立 I-cache、branch predictor、TLB 或 D-cache clean/invalidate 的明确策略。当前仅能证明控制位写入顺序，不能证明缓存内容状态。
- h700_uart0_putc_inherited() 对 UART 读写加 DMB；DMB 是 MMIO helper 的访问顺序屏障，不是 DRAM cache clean/invalidate，也不建立 Device memory translation。

### Payload 与 loader 入口

- h700_payload_image.ld 将 vectors/text/rodata/data/BSS/4 KiB stack 链接在 [0x50000000,0x50200000)，没有页表或内存属性描述。
- 当前 BL33 loader 对 second-stage 执行分块写入和 CRC read-back 后直接间接调用 entry；源码路径未见针对 payload D-cache clean、I-cache invalidate、TLB maintenance 或权限切换的调用。
- 当前 shim 与 payload 使用物理地址常量访问 UART、WDT、DRAM；代码中没有建立可审计的 MMU translation table，也没有对 UART/WDT 区域声明 Device memory 属性。
- 当前 ELF/linker 脚本只描述 VMA、section 与 extent，不描述页表、shareability、execute-never、read-only 或 secure/non-secure 属性。因此 linker layout 不能充当 memory attribute contract。

### 属性契约矩阵（当前状态）

| 区域/阶段 | Translation | Memory type/cacheability | Access permission | 结论 |
|---|---|---|---|---|
| ERET → 首笔 UART | checkpoint31 的 EL1 M/C/I=0、TCR=0，且无后续写入，故 translation/cache 预期关闭 | D-cache/I-cache disabled；实际 Device attribution 仍 unknown | Non-secure register access permission unknown | blocked |
| BL33 shim 执行区 | checkpoint31 后 EL1 MMU off，首笔取指无 stage-1 translation | I-cache disabled；实际互连 memory type unknown | XN/RO 等未建立 | blocked |
| TOC / BL33 / payload DRAM | candidate CPU0 stage-1 translation off（预期） | CPU D/I cache off；外部/互连属性及 Normal/Device policy unknown | read/write/execute policy unknown | blocked |
| UART0 / WDT MMIO | EL1 MMU off，按物理地址访问 | Device attribution 未由页表或 SoC bus 证据确认 | Non-secure register access permission unknown | blocked |
| payload entry | 同一物理窗口直接跳转 | loader→payload cache coherency 未证明 | payload code/data/BSS/stack 权限未建立 | blocked |

### 可确认与不可确认

**可确认：** v2 checkpoint31 snapshot 观测到候选 EL1 `SCTLR.M/C/I=0`、`TCR=0`；候选 A64 path、ERET stub 到首笔 UART 之间没有相应写入，因此首笔 UART 的 EL1 translation/cache 状态预期关闭。A32 Boot0/FEL hook 通过 RVBAR + `RMR_EL3=3` reset into AArch64；U-Boot reset-entry contract 预期 A64 M/C/I 关闭，但未 live-read `SCTLR_EL3`。首笔 UART 早于 shim 自身 M/C 清除；清除 M/C 不清 I；loader CRC 后直接跳转，没有可见的 cache maintenance；linker 不表达权限或 memory type。

**不可确认：** ERET 指令边界的直接寄存器采样、`SCTLR_EL3` live value、A32 Boot0/FEL context 在 RMR 前的 cache state 与 dirty-line/PoC 可见性、UART Device attribution / Non-secure access permission、branch predictor/TLB 的完整状态、payload 取指与 loader 写入的一致性、各 DRAM 区间访问权限。不能把旧 vendor-BL31 profile 的 SCTLR 读数或 cache 行为用于当前候选 direct-SPL。

### 第 3 部分验收

- [x] EL3→A32 实际设置的寄存器与未设置的 translation/cache 状态已列明。
- [x] 首笔 UART MMIO 与后续 SCTLR.M/C 清除的先后顺序已定位。
- [x] P4 shim 的 M/C/I 控制位行为与未执行的 cache/TLB maintenance 已区分。
- [x] payload linker layout、loader CRC/jump 与属性描述的边界已列明。
- [x] 对各阶段建立 translation / memory type / permission unknown 矩阵。
- [ ] 建立可执行、经审查的 EL1 translation/cache initialization 与交接契约。
- [x] 获取 checkpoint31 EL1 寄存器快照，并与 ERET stub / 首笔 UART 前无写入路径关联。
- [ ] 仅在存在具体未解问题时，考虑额外的 ERET 边界观测；当前不要求重复刷卡。
- [ ] 验证 UART0 Non-secure permission / Device attribution 与实际 DRAM memory attributes。
- [ ] 定义 loader→payload 的数据/指令 cache coherency 顺序并由目标架构实现验证。

本部分完成的是**静态属性缺口审计**，不是属性契约批准；不得仅为“清除 M/C”添加未经证明的 cache 指令，也不得在未知入口状态下新增 UART/MMIO 探测。

## 第 4 部分结论：副核、secure-world、DMA 与其他 bus master（静态证据审计）

### 1. CPU1–CPU3：H616 reset default + candidate no-release path

- 复用 [direct-SPL CPU startup audit](h700-direct-spl-cpu-startup-audit-20261208.md)：最终 SPL config/ELF 未启用 MULTIENTRY、SPIN_TABLE、PSCI、SET_SMPEN，lowlevel_init 为弱 no-op，smp_kick_all_cpus 为 ret stub，未发现 SPL 主动启动副核的路径。
- 旧 RG34XX Boot0/BL31 CPU reset helper 的 bit 29 / selector 分析属于 deployed outer Boot0/BL31 路径，不是当前 direct-SPL 候选的执行证据。当前候选的独立证据是 H616 manual reset default 与本候选 ELF no-release path；两条路径不得混用。
- 现有 Linux inventory 显示正常 Linux 会将 CPU0–CPU3 全部 online；这只证明设备支持四核运行，不代表 BL33 handoff 当刻的状态。
- **判定：** 对 H616-equivalent silicon，CPU1–CPU3 在 candidate SPL/BL33/payload 生命周期内**预期 held-reset**：manual 默认 CPU[3:1] reset asserted，candidate 无 C0_RST_CTRL/RVBAR1–3 写入，`smp_kick_all_cpus` 为 ret。由于目前只有 H616 manual、尚无 H700-specific reset spec/live C0_RST_CTRL readback，machine-readable stage map 仍保留 unknown，不把预期提升为硬件事实。未确认前不启用多核 allocator/scheduler 并发假设。

### 2. Secure world / TrustZone：入口状态可描述，DRAM 防护不可证明

- baseos_direct_handoff() 调用 EL3 stub，目标状态为 Non-secure AArch32 EL1/SVC；这是执行态转换证据，不是 DRAM owner 证明。
- 当前 direct-SPL handoff 源码没有配置/审计 TZASC、TZPC、SPC、DRAM security region 或各 master 的 secure attribution；也没有 live register snapshot。不能确认三个活动 DRAM 区间对 Secure/Non-secure master 的访问权限。
候选 SPL ELF #167 的实际调用链进一步确认这一点：`board_init_f`（`0x20460`）调用 `clock_init`（`0x20990`）；后者调用 `clock_init_uart`，但 `gtbus_init`（`0x2098c`）和 `clock_init_sec`（`0x20988`）在该 ELF 中都只有单条 `ret`。`sunxi_board_init`（`0x24140`）执行 GPIO/AXP/DRAM 初始化，没有 TZPC/SPC/TZASC 初始化调用；候选 ELF 中也没有 `tzpc_init` 符号。U-Boot [sunxi `tzpc.h`](https://github.com/u-boot/u-boot/blob/ddb50d58ee013903c11cb9a8f066cfe0b845b842/arch/arm/include/asm/arch-sunxi/tzpc.h) 对 `CONFIG_MACH_SUN50I_H616` 将 `tzpc_init()` 编译为空 inline；[sunxi `clock.c`](https://github.com/u-boot/u-boot/blob/ddb50d58ee013903c11cb9a8f066cfe0b845b842/arch/arm/mach-sunxi/clock.c) 中 `gtbus_init` / `clock_init_sec` 是 weak hook，候选 ELF 的实际实现为空。`clock_init_uart` 和 GPIO pinmux 可以解释 Secure EL3 诊断串口输出，但不等于设置了 Non-secure UART0 权限。没有找到候选路径中的 H700 SPC/TZASC/master attribution 初始化；最终寄存器默认值仍需可信 H700 TRM / vendor source 证明。

### 2026-12-09 H616 manual cross-check（H700 applicability remains conditional）

Closest public reference: [Allwinner H616 User Manual Rev.1.0](https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf), especially printed pages 20, 30–37, 168 and 185. The candidate build selects `CONFIG_MACH_SUN50I_H616=y`; RG34XX boot-package [DTS](https://github.com/knulli-cfw/knulli-linux/blob/knulli-main/package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts) declares `compatible = "allwinner,h616", "arm,sun50iw9p1"`. This supports using H616 as the closest public register reference, but is not a substitute for an H700-specific TRM.

- **SMC / SPC:** the manual says SMC is Secure-only and controls secure DRAM areas plus master access properties; SPC is Secure-only and controls peripheral security properties. Memory map gives SMC `0x03007000`, SPC `0x03008000`, UART0 `0x05000000`. The manual does not provide a UART0-specific SPC default/bit mapping in the available register chapter, so Non-secure UART0 permission remains unresolved.
- **DMA:** the manual identifies `DMA_SEC_REG=0x03002020`, default `0`; each channel bit `0=Secure`, `1=Non-secure`. It also states each DMA channel is Secure by default, and a Non-secure channel can access only Non-secure memory. Candidate ELF #167 allocated sections (`.text/.rodata/.data`) contain no literal reference to `0x03002020` or DMA security setup. Keep Non-secure DMA disabled until EL3 security and memory policy are explicitly established.
- **CPU1–CPU3:** H616 manual page 34 says CPU0 core reset is deasserted while CPU[3:1] core reset is asserted by default; `C0_RST_CTRL` default is `0x13ff0101`, with CORE_RESET bits `0=assert`, `1=deassert`. Candidate ELF #167 sets only CPU0 RVBAR (`0x08100040` / `0x09010040`); `smp_kick_all_cpus` is a weak four-byte `ret` at `0x20270`; no C0_RST_CTRL or RVBAR1–3 reference was found in allocated sections. Therefore CPU1–CPU3 are **expected to remain held in reset** on an H616-equivalent H700, but there is no live C0_CPU_STATUS/C0_RST_CTRL read and H700-specific equivalence remains to be confirmed.
- **Reset/cache defaults:** H616 `C0_CTRL_REG0` default is `0x80000000`: `L1_RST_DISABLE=0` and `L2_RST_DISABLE=0` mean hardware invalidates L1/L2 on reset; `SYSBAR_DISABLE=1`, `BROADCAST_INNER=0`, and `BROADCAST_CACHE_MAINT=0` mean barriers/cache-maintenance are not broadcast to the system bus/downstream caches. Candidate ELF #167 has no `C0_CTRL_REG0` reference. If these defaults carry over to H700/RMR, reset invalidation is expected, but do not assume external cache-maintenance/shareability broadcast. The Boot0/FEL hook still performs no explicit clean before RMR; its pre-reset cache state is inherited from BootROM.
- **Bounded binary check:** in candidate ELF #167 allocatable sections, the only CPUCFG security/reset-related address literals found were the two CPU0 RVBAR alternatives. No literals for `0x03007000` (SMC), `0x03008000` (SPC), `0x03002020` (DMA_SEC_REG), `0x09010000` (C0_RST_CTRL), `0x09010010` (C0_CTRL_REG0), or `0x09010080` (C0_CPU_STATUS) were found. This is a bounded static check, not proof against computed addresses or silicon defaults.

**Updated interpretation:** CPU1–CPU3 are no longer wholly unknown; they are source-level expected held-reset under the H616 default plus the candidate's no-release path. The remaining security gates are SPC/UART0 attribution, SMC DRAM/master attribution, DMA channel security, H700-vs-H616 register equivalence, and Boot0/FEL cache visibility.

- 仓库另有匹配 RG34XX vendor BL31 的 PSCI/PIO/CCU 静态审计，其中可见 pre-BL33 peripheral-security setup 候选（包括 DMA security mask 0x03002020 的写入路径）。该路径属于 vendor-BL31 handoff profile，不是当前 direct-SPL handoff 的执行路径；静态指令/回调存在也不证明 cold boot 必然执行、寄存器最终值或 DRAM 防火墙设置。
- **判定：** direct-SPL 的 Non-secure 目标态已知；secure-world 是否继续并行执行、DRAM security attribution、TZASC/TZPC/SPC 配置及其他 master 的访问权限均 UNKNOWN。不得将 vendor-BL31 的 peripheral setup 移植或套用到 direct-SPL 作为已生效配置。

### 3. DMA / IOMMU / display / VE / 其他 bus master

- 当前 Linkslot MMC 数据路径的允许实现是 PIO；T1 source audit 未发现 sunxi_mmc_send_cmd_common() 的 IDMAC 访问。h700_mmc_dma_guard 和 IDMAC descriptor builder 是未来 DMA 接入前的策略/契约与 host tests，不是 DMA driver，也没有启动控制器的调用路径；DMA 保持 disabled。
- DMA descriptor contract 明确记录 IOMMU / master 归属未取证，H700 silicon DMA 实测未做；在来源、目标窗口 owner、cache sequencing 与性能门槛闭合前，PIO 是唯一允许路径。
- 当前代码树中的 display refresh policy 是策略层，不等于 display engine / scanout 已启动或关闭。当前直接 handoff 源码未建立对 DE/VE/display/USB/crypto/其他 bus master 的完整复位、时钟门控、DMA channel 或 DRAM transaction inventory。
- **判定：** 项目当前 Linkslot MMC DMA 不会由已审计路径启动；但这不证明 Boot0/ROM/secure firmware 或 SoC 其他 master 没有 outstanding transaction，也不证明 display/VE 等硬件单元处于 reset/idle。IOMMU 存在性、配置、stream ID/master 映射及活动状态均 UNKNOWN。

### 4. 对 P1 三个活动 DRAM 区间的影响

| Actor 类别 | 当前证据 | 对 TOC、BL33、second-stage 三个活动区间的结论 |
|---|---|---|
| CPU0 / SPL / BL33 / payload | 已有 source/ELF actor inventory | 已知软件访问路径已记录；cache/permission/lifetime 仍 blocked |
| CPU1–CPU3 | H616 manual 默认 CPU[3:1] reset asserted；候选 ELF 仅设 CPU0 RVBAR，`smp_kick_all_cpus` 为 `ret`，无释放路径 | 预期保持 reset；H700 等价性与 live status 未确认 |
| Secure-world / EL3 firmware | direct handoff 目标 NS EL1；security register 未采样 | DRAM attribution / outstanding access UNKNOWN |
| MMC DMA / IDMAC | 当前允许路径 PIO；DMA driver 未启用 | 当前 Linkslot MMC DMA 不启动；其他 master 不由此排除 |
| Display / VE / 其他 AXI master | 没有完整运行态与 reset/clock 证据 | UNKNOWN |
| IOMMU / SMMU | 未确认实例、stream mapping 或启用状态 | UNKNOWN |

### 第 4 部分验收

- [x] 汇总 direct-SPL 副核启动 ELF 审计，并与 Boot0/BL31 条件性 reset 证据分开。
- [x] 区分 Non-secure EL1 handoff 与 DRAM TrustZone attribution。
- [x] 区分当前 PIO MMC 路径、DMA guard/descriptor 契约与真正启动 IDMAC 的路径。
- [x] 将 display/VE/其他 bus master 与 IOMMU 证据缺口明确列为 UNKNOWN。
- [x] 用 H616 User Manual Rev1.0 与候选 ELF 证明 CPU1–CPU3 的 source-level reset expectation（默认 reset asserted、候选无释放路径）。
- [ ] 确认 H700 silicon 与 H616 CPU reset defaults 等价；若匹配 H700 TRM 已足够，不要求为此重复实机读取。
- [ ] 获取与 direct-SPL profile 对应的 TZASC/TZPC/SPC/security attribution 和 master 状态证据。
- [ ] 证明 SoC DMA/display/VE/USB/其他 master 的 reset/idle、outstanding transaction 与 IOMMU/stream 配置。

本部分完成的是**已有证据的归并与边界审计**，不是副核/secure-world/DMA 硬件静止证明。没有读取设备寄存器、写卡、启动镜像或执行 payload。第 5 部分将对前四部分做冲突审计并给出 gate 决议；在此之前不批准任何 DRAM 区间。

## 第 5 部分结论：冲突审计与 P1 gate 决议（2026-12-08）

### 1. 前四部分交叉核对

| 维度 | 静态证据已闭合 | 尚未闭合 | 对 gate 的影响 |
|---|---|---|---|
| 活动区间 / 阶段 | TOC package、32 KiB BL33 slot、2 MiB second-stage；loader-write 与 payload-execution 顺序分相 | 物理排他 owner / 完整 lifetime | 不批准 |
| 软件 actor / 生命周期 | SPL 最后软件读取、shim 运行区、loader copy→CRC→jump、payload 条件式 MEM_READ | ERET 后残留引用、异常/返回路径与外部访问者 | 不批准 |
| MMU / cache / permission | direct-SPL ERET 指令、shim 首笔 UART 顺序、loader cache maintenance 缺口 | 实际 SCTLR/TTBR/TCR/MAIR、页表、memory type、dirty line、权限与 coherency | 不批准 |
| CPU / secure-world / bus master | H616 reference + candidate ELF no-release path 预期 CPU1–CPU3 held-reset；目标态 NS A32 EL1；当前 MMC DMA 未启用 | H700 reset-default equivalence、DRAM TrustZone attribution、IOMMU 与其他 master quiescence | 不批准 |

没有发现能把“控制流交接”提升为“物理内存释放”的证据，也没有发现能证明三个活动区间具备排他 owner 的完整来源链。各部分结论之间没有可用于批准内存的矛盾；主要缺口是运行期硬件状态没有被观察或资格化。

### 1A. Pairwise range-conflict matrix（2026-12-09，23-stage map）

按 stage map 中所有有确定 base/bytes 的 `load` / `runtime` / `staging` / `window` 范围执行两两半开区间相交计算，结果共 9 组 overlap，均有明确 phase/reuse declaration；没有未声明 overlap：

| 相交组 | 相交范围 / 大小 | 解释 |
|---|---:|---|
| outer Boot0 ↔ inner Boot0 | `[0x20000,0x30000)` / 64 KiB | selector 选择后的镜像覆盖，互斥阶段 |
| outer Boot0 ↔ stock SPL2 | `[0x20000,0x2c000)` / 48 KiB | stock SPL2 覆盖 outer image，互斥阶段 |
| outer Boot0 ↔ direct SPL text | `[0x20060,0x2b288)` / 45,608 B | project direct-SPL 替换 Boot0 low-memory image，互斥阶段 |
| outer Boot0 ↔ direct SPL BSS | `[0x30000,0x306c0)` / 1,728 B | 新增 `spl-bss` runtime range；SPL BSS 在 Boot0 transfer 后初始化，顺序复用 |
| inner Boot0 ↔ stock SPL2 | `[0x20000,0x2c000)` / 48 KiB | alternative selector result，互斥阶段 |
| inner Boot0 ↔ direct SPL text | `[0x20060,0x2b288)` / 45,608 B | alternative selector result，互斥阶段 |
| stock SPL2 ↔ direct SPL text | `[0x20060,0x2b288)` / 45,608 B | alternative boot profile，互斥阶段 |
| Boot0 saved-state ↔ SPL early malloc-f | `[0x52000,0x52048)` / 72 B | helper 先由 trampoline 消费，之后 early malloc arena 才建立 |
| second-stage loader ↔ payload runtime | `[0x50000000,0x50200000)` / 2 MiB | 同一窗口先由 BL33 loader 写入/校验，再跳转给 payload 执行；顺序阶段，不是并发写者 |

**没有地址相交但仍需审查的并发活动：** BL33 slot `[0x4a000000,0x4a008000)` 与 second-stage window 不重叠；但 BL33 loader 在写 second-stage 时仍从 BL33 slot 执行并使用其 BSS/stack。TOC package `[0x42e00000,0x42f40000)` 与 BL33/second-stage 也不重叠；不过 SPL ERET 后无 owner-transfer/free 证据，不能因此释放 TOC。

**未进入 pairwise range checker 的 stack anchors：** 当前 direct-SPL 活动 early SP `0x508c0` 只有 top、没有 extent；标准 `board_init_r` 备用 profile 的 relocated SP `0x4fcffec0` 也只有 top，但该 profile 在当前 direct-SPL 中不可达（`active_in_direct_spl=false`）。early stack 的 2,172 B 是到已消费 trampoline 的阶段边界；下一段已知 live SPL BSS 为 `[0x30000,0x306c0)`，距 SP 131,584 B。备用 relocated stack 向低地址可朝 BL33/TOC 范围延伸，但没有固定 bound。当前 active early stack 与备用 relocated stack 均不能由 pairwise checker 宣称具有安全 extent。

**结果：** P3 boot contract #52 / run `48207701253` 的基础 mutation suite 通过；在 relocated SPL profile 修正后，P3 boot contract #55 / run `48220544119` 再次通过，包含三项 relocated GD/malloc/stack-top 必须 `active_in_direct_spl=false` 的 profile expectation 与 mutation test。checker `errors=[]`、`verdict=incomplete`。这说明所有已建模范围相交均有阶段证据、BSS 不再漏建模；不表示 23 个 stage 的 owner/cacheability/permissions、secure-world、CPU1–CPU3 或其他 bus master 已闭合。
### 2. Stage map v7 / checker 的实际含义

- 当前 map 有 23 个 stage；owner 为 unknown 的 9 个、writer 为 unknown 的 5 个、reader 为 unknown 的 4 个；23 个 stage 的 cacheability 与 permissions 全部为 unknown；没有任何 stage 的 approved=true。H700 P3 boot contract #55 / run `48220544119` 的 checker/test report `errors=[]`、`verdict=incomplete`，并验证 relocated SPL alternate profile 不会被误标为 direct-SPL active，符合预期：静态结构/phase reuse 通过，但未知物理属性不被误判为通过。
- TOC package 与 BL33 slot 显式标记 active_in_direct_spl；标准 `board_init_r` relocated GD、simple malloc、stack-top 标记 `profile=standard-spl-board-init-r`、`active_in_direct_spl=false`；second-stage 由 payload_window 指向 second-stage，并通过 second-stage / second-stage-runtime 的不同 phase 与 reuse_group 表达 loader-write→payload-execution。不能把这两个 phase 当作并发写者，也不能把 phase 分离当作物理释放证明。
- checker 的 ACTORS 仅覆盖 BROM/Boot0/SPL/BL33-loader/payload/BL31 等已建模软件 actor；不建模 CPU1–CPU3、secure-world 并行访问、DMA/display/VE、IOMMU stream/master。故 checker 的“无错误”只验证 schema、范围几何与已声明 phase reuse；由于 unknown 字段，预期 verdict 仍为 incomplete，不能解释为硬件 owner 已闭合。
- payload target 仍是 4 MiB，而当前 window 只有 2 MiB，payload_target_status 仍 blocked。

### 3. 观测能力与是否可进入实机阶段

v2 独立 test-TF diagnostic image 已在 DRAM 后 checkpoint31 实测读取并输出 CPU0 的 `SCTLR_EL1`、`TTBR0/1_EL1`、`TCR_EL1`、`MAIR_EL1`；它不读取任意内存或 MMIO（UART 输出除外），也不采集 `SCTLR_EL3`、CPU1–CPU3、TZASC/TZPC/SPC、DMA/IOMMU 或 display/VE master 状态。该快照不是 ERET 指令边界采样，可结合 no-write 路径约束首笔 UART 的 EL1 translation/cache 状态；其 UART 输出本身发生在 Secure EL3，不能证明 Non-secure EL1 对 UART0 有访问权限，也**不能单独关闭 P1**。

现有 v2 checkpoint31 EL1 snapshot 不需要重复采集；它已足以结合 no-write path 收敛首笔 UART 的 EL1 translation/cache 状态。剩余副核/安全归属/其他 master 与 A32 Boot0/FEL cache 可见性问题，尚不足以安全设计新的完整快照；不得猜测寄存器地址或直接增加 MMIO 读取。下一步先从与 RG34XX silicon revision 匹配的可信 TRM / vendor source 中确定 UART0 permission、SPC/CCU、reset/cache 与其他 master 的只读寄存器及访问前提。只有某个具体 P1 决策确实需要额外硅片观测，且记录通道不依赖未知 UART/DRAM 假设、无副作用和恢复路径均经审查后，才另行申请实机只读观察授权。本轮不刷写、不启动、不调用 PSCI/SMC、不执行 payload。

### 4. 最终 gate 决议

**P1 memory-owner 未关闭。** 前四部分完成的是 host/source/ELF 证据整理；当前没有足够证据批准任何活动 DRAM 区间，也不具备启用单核 allocator、heap/newlib runtime、DMA 或多核调度的条件。

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
single_core_allocator       = disabled
DMA                         = disabled
```

### 第 5 部分验收

- [x] 汇总前四部分已证明事实与剩余 unknown，不把阶段切换当作内存释放。
- [x] 核对 stage-map v7 的 23 个 stage、unknown 字段与 2 MiB / 4 MiB mismatch。
- [x] 明确 checker 不覆盖 CPU1–CPU3、TrustZone attribution、IOMMU 与其他 bus master。
- [x] 评估现有 pre-BL33 snapshot 的观测边界。
- [x] 作出 gate 决议：P1 保持 blocked，不刷写、不启动、不执行 payload。
- [ ] 匹配硅片版本的可信 TRM/vendor source 中，确定 CPUCFG/TrustZone/DMA/DE/VE/IOMMU 只读状态寄存器与访问前提。
- [ ] 独立审查扩展只读快照的无副作用性、记录路径和恢复条件；之后再单独决定是否需要实机观察。

本报告五部分静态审计阶段结束，但 P1 blocker **没有**结束。任何新证据必须针对明确 unknown 提供来源，不再重复无新输入的通用静态扫描。

## 第 5 部分补充：H700 官方公开资料的证据等级

- Allwinner 官方 H700 brief 确认该 SoC 具备四核 Cortex-A53、DMA、IOMMU、TrustZone、安全系统、Display Engine 与 Video Engine 等模块；这证明这些硬件类别不能被当作“不存在”，但该 brief 没有给出足以审计寄存器地址、reset/clock 默认态、DRAM master port、stream ID 或 TrustZone attribution 的详细寄存器契约。
- 公开可检索到的 H616 User Manual 是相邻型号资料，只能作为架构/家族交叉参考，不能把其中 CPUCFG、SMC/SPC、DMA 或 IOMMU 寄存器偏移和 bit semantics 直接认定为 H700 silicon truth。
- 因此下一步的资料门槛是匹配 H700 revision 的正式 TRM / vendor SDK headers+driver / 可验证厂商初始化代码。未匹配前，不生成任何基于 H616/H616-family 的 MMIO probe。

## 第 6 部分：RG34XX boot-package / stock DTB 交叉取证（进行中）

### 1. 发现 byte-identical 的 monitor provenance

- reports 分支的设备采集文件：reports/rg34xx-inventory-20261128-2356-bootfmt/toc1-extracted/items/monitor.bin，Git blob SHA-1 = 8be814133cdca0b3e4db9b14da6dba97d29cd62f，size = 107216 bytes。
- Knulli H700 package 的 package/boot/uboot-h700/rg34xx/boot_package/monitor.bin，Git blob SHA-1 与上项完全相同，size 同为 107216 bytes。Git blob identity 表明两份文件逐字节相同。
- Knulli 配套 RG34XX DTS 当前 blob SHA-1 = 4c5b7c804ffc1ddf847071285ce4960dd12b9750；model = Anbernic RG34XX，compatible = allwinner,h616 / arm,sun50iw9p1。它是 community boot-package DTS，不等于 stock 设备当前加载的 DTB，但其 monitor binary 与实机采集 monitor 精确匹配，值得作为 monitor profile 的强关联配置继续审计。

### 2. Knulli RG34XX boot-package DTS 的新增候选

该 DTS 明确包含：
- secure 节点：dram_region_mbytes = 0x50（80 MiB），drm_region_mbytes = 0，drm_region_start_mbytes = 0；
- IOMMU provider 节点 iommu@030f0000；
- DMA controller dma-controller@03002000；
- VE、VP9、display、G2D 等节点；VE/display/G2D 等通过 phandle 0x28 声明 IOMMU consumer。
- firmware/optee 节点，method = smc。

**80 MiB 风险只作为待证假设：** 若该区域从 DRAM base 0x40000000 开始，则其上界为 0x45000000，TOC package [0x42e00000, 0x42f40000) 会落入其中。但当前没有找到 dram_region_mbytes 的匹配解析代码，无法证明字段语义、基址、保护属性或该配置在 direct-SPL 路径生效。禁止据此改地址或宣称 TOC 已位于 secure carveout。

### 3. 实机采集的 stock TOC1 DTB / DTBO 解析结果

对 reports 分支原始 dtb.bin 与 dtbo.bin 做只读 FDT 结构解析：
- stock TOC1 DTB 的 /memory@40000000 为 [0x40000000, 0x60000000)（512 MiB）；同一批采集的 live-fdt.json 为 [0x40000000, 0x80000000)（1 GiB）。两者存在 512 MiB / 1 GiB 的描述差异；可能涉及 U-Boot 运行期修正，但当前证据不足以确认修正者与时点。
- stock TOC1 DTB 有 DMA controller、VE、VP9、display、G2D 节点；VE、VP9、display、G2D 等 consumer 含 IOMMU phandle 0x28 引用。
- 该 stock TOC1 DTB 没有发现 IOMMU provider node（phandle 0x28）或名为 secure 的 DRAM 参数节点；同批 dtbo.bin 仅含两个 fragment，也未发现 provider node。当前表现为 IOMMU consumer 引用无法在这两份 FDT 中解析，需确认是否由其他 overlay/后续 bootloader patch 补齐，不能据此断言 IOMMU 已启用或不存在。
- stock TOC1 DTB 仍含 /firmware/optee（linaro,optee-tz, method=smc）和 /ion/heap_secure@0（size=0）；采集的 tee-ion-runtime.txt 显示 OP-TEE probe 报 api uid mismatch，且 /dev/tee0、/dev/teepriv0 不存在。这说明 Linux TEE client 未成功建立，不代表 secure monitor / TrustZone 已关闭。
- stock TOC1 DTB 没有 /reserved-memory 节点；这不排除 vendor-specific secure region、secure monitor 内部 carveout 或 Boot0 寄存器配置。

### 4. 对第 4/5 部分结论的精确修订

- DMA、IOMMU、TrustZone、DE/VE 硬件模块的存在性已有 Allwinner H700 brief 支持；RG34XX DTS 和 stock TOC1 DTB 又提供具体节点证据。之前“模块存在性 unknown”的表述应收窄为“模块存在已知，当前 direct-SPL profile 的启动/复位/安全归属/活动状态仍 unknown”。
- IOMMU 更精确状态：H700 brief 与 Knulli RG34XX DTS 有 provider 证据；实机采集的 stock TOC1 DTB 有 consumer phandle 引用但没有 provider；实际运行配置和 stream mapping 仍 unknown。
- Knulli DTS 的 80 MiB secure 参数不是 stock DTB 的已证配置，也没有解析代码；不能把它作为 direct-SPL 保护区证据。由于 monitor 二进制完全相同，该配置仍是高优先级的 vendor-monitor profile 线索。
- direct-SPL handoff 绕过 vendor monitor/BL31 的后续配置路径，不可默认继承 Knulli DTS 中的 secure/IOMMU/DMA 设置。

### 5. 本部分状态与下一步

- [x] 通过 Git blob identity 证明 Knulli RG34XX monitor 与实机采集 monitor 逐字节相同。
- [x] 从 exact-board DTS 提取 secure 80 MiB、IOMMU、DMA、VE/display 配置候选。
- [x] 解析 stock TOC1 DTB/DTBO，区分实际采集配置与 community DTS。
- [x] 将 IOMMU/TrustZone 模块存在性与 direct-SPL 活动状态分开。
- [ ] 查明 dram_region_mbytes 的解析代码与 secure region 的 base/limit/attribute 语义。
- [ ] 追踪 phandle 0x28 的 IOMMU provider 是否由 monitor、U-Boot 或运行期 DT patch 注入。
- [ ] 解释 TOC1 DTB 512 MiB 与 live FDT 1 GiB 的差异，确认是否及何时被扩展。
- [ ] 对比 Knulli boot-package DTS 与实机 stock TOC1 DTB 的完整节点/属性差异，限定 monitor profile 的适用范围。

本部分只做仓库/报告/公开源码静态取证，没有读取实机寄存器、写卡、启动镜像或执行 payload。P1 gate 继续 blocked。

### 6. 匹配 monitor 的字符串级证据与被动日志机会

对已确认 byte-identical 的 107,216-byte monitor.bin 做只读 ASCII string inventory：
- 存在 platform/source markers：allwinner,t507、plat/sun50iw9p1/bl31_sunxi_setup.c、bl31/bl31_main.c。
- 存在 secure-memory log format：NOTICE: sec mem [%d] addr:0x%llx 与 NOTICE: sec mem [%d] size:0x%llx；另有 NOTICE: secure os exist、BL3-1: Preparing for EL3 exit to %s world。
- 这只能证明匹配 monitor 二进制包含这些字符串，不能证明对应分支在本机 cold boot 必然执行，也不能从字符串本身推导 region base/size。
- 2026-11-28 uart-runtime.txt 只记录 Linux post-boot tty/pinmux runtime，没有 BL31 startup serial transcript。下一项低风险证据应是**被动捕获原厂卡正常启动的 UART0 输出**，不发送输入、不调用 SMC/PSCI、不写寄存器；重点检查是否实际打印 sec mem address/size、secure OS 状态与 BL31→BL33 entry。若用户当前串口链路无法接收，则保留为待采集，不为此新增硬件购买要求。


## 2026-12-08 P1 第 6 部分续审：secure 参数与 IOMMU provider 来源

### 已闭合的 DTS / 打包链事实

- Knulli 的 [RG34XX DTS](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts) 明确包含 `iommu@030f0000`：`reg=<0x030f0000 0x1000>`、`#iommu-cells=<2>`、`status="okay"`、phandle `0x28`；VE、display 及其他节点通过 `iommus=<0x28 ...>` 引用它。此前看到的 provider 缺失不是 Knulli DTS 内部未解析引用。
- [Knulli uboot-h700.mk](https://github.com/knulli-cfw/knulli-linux/blob/knulli-main/package/boot/uboot-h700/uboot-h700.mk) 显示该 DTS 由 DTC 编译为 DTB，再由 `dragonsecboot -pack` 打包；RG34XX 的 `boot_package.cfg` 将 u-boot、monitor、dtbo、dtb 四个 item 装包。因此 Knulli boot-package 中 provider 的直接来源已定位为 Knulli DTS 编译结果；stock TOC1 DTB 缺少 provider 是两个 DTB 内容差异，不能描述为运行时自动注入。
- Knulli RG34XX package 目录提供的是 `boot0.img`、`u-boot.bin`、`monitor.bin`、`dtbo.bin`、DTS 和打包配置；没有配套 U-Boot/BL31 源码可供追踪 parser。monitor.bin 与实机报告 blob 仍是 byte-identical。

### secure 80 MiB 字段的证据等级下调

- `dram_region_mbytes=0x50` 是 Knulli RG34XX DTS 中的配置字段，但相同字段也出现在 Allwinner H6/H616 及更早平台的公开 BSP/板级配置中，取值有 64/80 MiB 等变化（例如 [Allwinner H6 BSP 配置](https://github.com/Allwinner-Homlet/H6-BSP4.9-tools/blob/master/pack/chips/sun50iw6p1/configs/petrel-p1/sys_config.fex)、[sunxi-boards H616 配置](https://github.com/linux-sunxi/sunxi-boards/blob/master/sys_config/h616/t95_x_2g.fex)）。这证明它是跨平台沿用的 BSP 配置键，不证明 H700 的实际 secure DRAM base、limit、TZASC region 或运行时分配。
- Knulli DTS 的 secure 节点同时给出 `drm_region_mbytes=0`、`drm_region_start_mbytes=0`；同一 DTS 的 secure ION heap base/size 为 0。仅凭这些 DT 属性无法推导真实 secure carveout 的地址和大小，也不能把 80 MiB 直接从 1 GiB DRAM 中扣除。
- 当前可公开检索到的 Knulli H700 包装仓库没有 `dram_region_mbytes` 的 BL31/U-Boot 解析与寄存器编程实现。H6/H616 配置样例只可用于追踪命名来源，不得当作 H700 寄存器语义。

### 决议与下一步

- IOMMU provider 的 Knulli DTB 来源已由 DTS + DTC/dragonsecboot 构建链解释；仍未证明 Linux 之外的启动阶段是否启用 IOMMU、哪些 stream/master 实际绑定，或 direct-SPL 是否继承相关状态。
- secure-memory parser/base-limit 与 512 MiB stock DTB → 1 GiB live FDT 修正仍未闭合。下一步继续静态追踪 monitor.bin 中 secure-memory 字符串的交叉引用、参数来源及 FDT 修正路径；若无法从现有二进制与源码证据闭合，再安排被动 UART 读取。
- 不新增 MMIO 访问、不猜地址、不更改 DRAM 区间；所有 P1 / hardware gates 保持 blocked，allocator 与 DMA 维持 disabled。未进行实机读取、写卡、启动或 payload execution。


## 2026-12-08 P1 第 6 部分补充：同版 BL31 的公开串口日志交叉参考

- 找到 RG35XX H 的公开 UART 启动记录：[steward-fu/website handheld/rg35xxh_uart.htm](https://github.com/steward-fu/website/blob/3ae679354104316a4f1d6cfe91a69155e0cdf1d4/handheld/rg35xxh_uart.htm)。记录中的 BL31 标识为 `v1.0(debug):f30a720`、构建时间 `2024-06-26 16:02:57`、commit 8，与 RG34XX monitor.bin 中的构建标记吻合。
- 该日志显示 `tsp_ep_info->pc is NULL`、`Error initializing runtime service tspd_fast`，随后 BL31 仍打印 EL3 exit to normal world，Next image address `0x4a000000`。该现象支持“此启动配置未成功提供 TSP/Trusted OS entry”的判断，但不能推出 TrustZone/EL3 已关闭，也不能证明 DRAM secure attribution。
- 这份 RG35XX H 日志没有出现 `sec mem ... addr/size` 字符串对应的运行时输出。故 monitor 中存在日志字符串并不保证正常启动路径会打印；被动 UART 仍有价值，但不能预设一定能直接得到 secure-region 地址。它是同版本 sibling-device 参考，不替代 RG34XX 本机日志。
- 影响：先继续已有 monitor/Boot0/U-Boot 二进制与 DTB 的静态交叉分析；仅当这些证据无法进一步收敛时，再通知用户进行 RG34XX 被动 UART 读取。当前无需用户操作。


## 2026-12-08 P1 第 6 部分：DRAM scan → U-Boot FDT memory fixup 证据链

### RG34XX 实机固件中的指纹

- reports 分支 Boot0 primary/secondary 均包含 `Actual DRAM SIZE =%d M`、`DRAM SIZE =%d MBytes`、`dram size =%d`、`Jump to second Boot.` 字符串；这证明当前 Boot0 镜像包含实际 DRAM 容量报告路径（字符串本身不等于某次实机运行值）。
- 同一 RG34XX U-Boot `u-boot.bin` 包含 `update_fdt_dram_para`、`/dram`、`dram_clk/type/para*`、`update dtb dram start/end`、`fdt_fixup_memory_banks` 等连续指纹，与公开 Allwinner vendor U-Boot 的 `board_helper.c` / generic FDT fixup 源码结构吻合。

### 对应的公开 vendor source lineage

- [Boot0 boot0_main.c](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/spl/nboot/main/boot0_main.c)：先调用 `init_DRAM()` 得到 `dram_size`，再在 `update_uboot_info()` 写入 `header->boot_data.dram_scan_size = dram_size`，并复制 DRAM 参数。
- [private_uboot.h](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/u-boot-2018/include/private_uboot.h) 明确将 `dram_scan_size` 注释为 `dram real size`。
- [board_helper.c](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/u-boot-2018/board/sunxi/board_helper.c) 的 `update_fdt_dram_para()` 从 Boot0 handoff 读取 `dram_para`，并设置 `gd->bd->bi_dram[0].size = dram_scan_size * 1024 * 1024`；`sunxi_update_fdt_para_for_kernel()` 调用它。
- [bootm.c](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/u-boot-2018/common/bootm.c) 在 Linux boot path 调用 `sunxi_update_fdt_para_for_kernel()`；[bootm-fdt.c](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/u-boot-2018/arch/arm/lib/bootm-fdt.c) 再以 `bd->bi_dram[]` 调用 `fdt_fixup_memory_banks()` 更新 FDT 的 memory node。
- 这是与 RG34XX 二进制字符串指纹相符的 Allwinner vendor source lineage，不是当前 RG34XX U-Boot 的可复现源码构建；因此它强力解释、但尚未完全证明该二进制的实际调用路径。

### sibling-device runtime corroboration

- 同版 BL31 标记的 RG35XX H UART 记录还包含 Boot0 `Actual DRAM SIZE =1024 M`、`dram size =1024`，随后 U-Boot `DRAM: 1 GiB`；RG34XX 的现有 live FDT 同样报告 1 GiB。见 [公开 UART log](https://github.com/steward-fu/website/blob/3ae679354104316a4f1d6cfe91a69155e0cdf1d4/handheld/rg35xxh_uart.htm)。该记录是 sibling-device 旁证，不替代 RG34XX 本机 UART。

### 更新后的判断

- stock TOC1 DTB 的 512 MiB 与 live FDT 的 1 GiB，现有证据最支持 **Boot0 实测 DRAM 容量经 handoff 传给 U-Boot，再由 U-Boot FDT fixup 覆盖 /memory**；不应将差值解释为 512 MiB secure carveout，也不应把 80 MiB `dram_region_mbytes` 从 FDT 总内存直接扣除。
- 仍需从 RG34XX U-Boot binary 的实际调用路径或本机 UART 确认该机制；但它已从“未知内存布局差异”降为“高置信度解释待闭合”，不再是当前首要阻断。
- `dram_region_mbytes=0x50` 的 BL31 parser、secure region base/limit、TrustZone attribution 仍未知。公开 source 中的 `smc_tee_probe_drm_configure()` 只显示 secure-OS 存在时查询 DRM base/size 并添加 FDT reservation；这条 DRM 路径不能替代 BL31 secure-memory carveout 证明。
- 无设备读取、无写卡、无寄存器探测；所有 memory ownership / allocator / DMA gates 保持 blocked。


## 2026-12-08 P1 第 6 部分补充：secure_os_exist 与 BL31/TrustZone 的边界

- RG34XX TOC1 抽取清单包含 `monitor.bin`、`u-boot.bin`、`dtbo.bin`、`dtb.bin`，没有 OP-TEE/BL32 item。
- 同一 Allwinner Boot0 source lineage 的 `update_uboot_info()` 仅在 `optee_base` 非零时设置 `boot_data.secureos_exist=1`，仅在 `monitor_base` 非零时设置 `monitor_exist=1`。因此现有 live FDT bootargs `androidboot.secure_os_exist=0` 与 package 中无 OP-TEE item 一致，表示没有加载 Trusted OS/BL32；它**不表示 BL31 不运行，也不表示 TrustZone、EL3 或 secure DRAM attribution 已关闭**。
- sibling RG35XX H 日志的 `secure enable bit: 0` 目前没有匹配 H700 silicon register/field 语义，不能当作 TrustZone disable 证据。
- 这进一步把两条路径分开：Boot0/U-Boot DRAM scan + FDT memory fixup 已有较强证据；BL31 secure-memory carveout 的 parser/base/limit 仍没有可用公开实现。


## 2026-12-08 P1 第 6 部分续审：dram_region_mbytes 字段命名/单位不可靠

- 新找到的 Allwinner 板级配置样例 [T113 sys_config.fex](https://github.com/wenyi0421/turing-pi/blob/643df40c747d58c51a630efc5683d6e15762eb93/br2t113pro/board/100ask/dragon/sys_config.fex) 在该字段前的注释写作 `dram_region_mbytes : 设置 drm 大小以 bytes 为单位`，随后配置 `dram_region_mbytes=80`、`drm_region_mbytes=0`、`drm_region_start_mbytes=0`。
- H6 的公开板级配置也使用相同字段组合与数值（例如 [Tanix TX6 sys_config.fex](https://github.com/linux-sunxi/sunxi-boards/blob/d7e07d6dc68c01a7d33c58ceda8a497be004f10d/sys_config/h6/tanix_tx6.fex)）。
- 这说明字段名、注释和单位存在历史命名/注释歧义；不能仅凭 `mbytes` 后缀认定其值按 MiB 解释，也不能将 80 直接换算成 80 MiB secure carveout。该证据不提供 H700 parser 或寄存器语义。
- 目前最稳妥表述：Knulli DTS 包含一个值为 0x50 的 vendor secure 配置字段；字段的消费方、数值单位、base/limit、实际启用状态均未证实。此前任何以 DRAM base + 80 MiB 推算 carveout 的计算只能作为假设示例，不得进入地址规划。

## 2026-12-08 路线状态澄清

- 最小镜像/启动链路线没有被推翻。P0 bounded watchdog 验证和既有最小 LK 镜像构建/启动阶段工作保留为已完成证据；本轮没有撤销或重写这些结果。
- 当前 `bootable=false` / `hardware_qualified=false` 表示当前候选尚未完成完整硬件资格化，不等于此前测试失败。此前验证的范围仍限于当时的镜像、启动路径和观测项目。
- 当前阻断集中在 P1 内存所有权、cache/MMU 属性、CPU/secure-world/master 状态，以及 2 MiB staging window 对 4 MiB payload 的容量不匹配。继续沿原有“最小可诊断 LK → 完整运行时 → Linkslot 集成”路线推进，但在内存安全门关闭前不扩大 payload、allocator 或 DMA 使用范围。


## 2026-12-08 P1 第 6 部分补充：BL31 SEC mem 日志格式的跨平台参照

- 对实机采集的 RG34XX monitor.bin 做只读字符串提取，确认包含以下 BL31 格式串：`NOTICE:  sec mem [%d] addr:0x%llx`、`NOTICE:  sec mem [%d] size:0x%llx`，来源路径字符串为 `plat/sun50iw9p1/bl31_sunxi_setup.c`。这证明当前 monitor build 内编入了打印 secure-memory map 地址/大小的代码路径，但不证明该路径必然执行，也不证明 map 非空。
- 找到一份公开 Allwinner sun60iw2/A733 设备 UART 日志，实际打印 `SEC mem [0]`、`SEC mem [1]` 及 DRM mem 的 base/size；其 monitor/BL31 版本、SoC 与 RG34XX 不同。该记录只用于确认上述日志格式确实用于输出 secure-memory map，不能移植其地址、数量、大小或寄存器语义到 H700。
- 公开检索未找到 `plat/sun50iw9p1/bl31_sunxi_setup.c` 的可用源码，也未找到 RG34XX/RG35XX H 对应版本的完整 `SEC mem` 运行日志。现有同版 RG35XX H 日志片段没有出现这些行；需谨慎区分“未打印/未采集到”与“map 为空”。
- 对下一次 RG34XX 被动 UART 采集，重点保留完整 BL31 启动段，从 BL31 banner 前至少数行开始，直到 U-Boot banner 后；搜索 `SEC mem`、`DRM mem`、`secure os exist`、`tsp_ep_info`。这仍只是观测计划，不要求用户现在采集。
- 本轮仍未获得 H700 secure map 的 base/size；不推算、不探测、不改变内存布局。


## 2026-12-08 P1 第 6 部分续审：实机 Linux TEE 与 memblock 证据分层

### 现有实机报告已经足够回答的部分（不需重新读取）

- `reports/rg34xx-inventory-20261127-uart/tee-ion-runtime.txt` 是 2026-11-27 RG34XX stock Linux 4.9.170 的只读 post-boot capture。FDT 声明 `/firmware/optee`、`linaro,optee-tz`、SMC conduit；但内核日志出现 `optee: api uid mismatch`，`/dev/tee0` 与 `/dev/teepriv0` 均不存在。结论仅是本次 stock Linux 未成功绑定可用 OP-TEE TEE device；不能推出 EL3/BL31/TrustZone 未运行。
- 同一报告的 ION secure heap 为 base=0、size=0，debugfs secure heap 无分配记录；ION CMA heap也为 base=0/size=0，实际 CMA 由 cmdline `cma=64M` 建立，memblock 报告范围为 `[0x77c00000,0x7bc00000)`。这排除了“stock Linux 正在通过 secure ION heap 分配这 80 MiB”的说法，但不排除启动固件另有 secure attribution。
- stock TOC1 DTB 和 live FDT 的 inspector 均未发现 `/reserved-memory` 节点；live FDT 仅报告 `/memory@40000000` 的 1 GiB 范围。memblock 仍有多个 reservation，其中 `[0x48000000,0x49000000)` 16 MiB 与公开 sun50iw9p1 DTS 的 BL31 `reg=<0x0 0x48000000 0x0 0x01000000>` 一致。这更适合标记为 stock vendor boot chain 的 BL31 reservation，不是 secure DRAM firewall range 的证明。
- memblock 另有 `[0x7ec00000,0x7fc00000)` 16 MiB reservation，但 `/proc/iomem` 没有给出名称，现有 FDT inspector 也没有映射出对应 reserved-memory node。该区间 owner/purpose 继续 UNKNOWN；不得擅自归类为 secure carveout。
- `/proc/iomem` 的 post-boot view 只列 System RAM 及 kernel code/data，没有逐项暴露 memblock reservation 名称；因此不能通过该文件为上述高地址区间命名。

### 对 `dram_region_mbytes=0x50` 的重新定级

- Knulli / MustardOS 多个 H700 handheld DTS（包括 RG34XX-H）都重复使用 `dram_region_mbytes=<0x50>`、`drm_region_mbytes=<0>`、`drm_region_start_mbytes=<0>`；H6/H616、sun60iw2 的 sys_config 也出现 64/80/120 等数值。命名与配置惯例**强烈暗示**该字段意图以 MiB 描述一个 DRAM region，0x50 很可能代表 80 MiB 配置值；先前 T113 单份注释写“bytes”与字段命名冲突，更像文档注释错误，不能据此否定 MiB 意图。
- 但这仍只是配置语义的强线索，不是 H700 parser 证据：region 的 base、从 DRAM 头部还是尾部切分、是否启用、secure attribution 的硬件写入者、direct-SPL bypass-BL31 路径是否仍保留该配置，全部未闭合。
- 因此将字段状态从“单位完全未知”细化为“MiB 是高置信度配置意图；H700 运行时实际解释与映射仍 UNKNOWN”。禁止把 `0x50` 直接换算后从可用 DRAM 扣减，亦禁止据此选 allocator 地址。

### 路线相关性

- 上述 16 MiB BL31 reservation 与 OP-TEE runtime 状态来自 stock Linux 启动路径。当前项目候选是 SPL direct handoff / bypass vendor BL31；不能把 stock BL31 reservation 自动视为 direct-SPL 运行时仍占用，也不能因绕过 BL31 就认定 Boot0/EL3 的安全归属配置不存在。
- 这批报告将 stock-path 的 TEE/ION/CMA 和 reservation 状态收敛到可描述范围；direct-SPL 的 CPU1–CPU3、TZASC/DRAM attribution、cache/MMU、其它 bus-master 状态仍未证明。P1 gate 保持关闭。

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


## 2026-12-08 direct-SPL peripheral security finding

Latest direct-SPL ELF (`357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`) calls `clock_init_sec()` and `gtbus_init()`, but both are single `ret` stubs; it has no SPC/CCU/R_PRCM/DMA security setup. Its EL3 handoff sets `SCR_EL3=0x31` and ERETs to Non-secure AArch32 EL1. The exact vendor monitor, by contrast, attempts 14 SPC DEC_PORT_SET writes plus CCU, R_PRCM and DMA security writes before BL33. H700-family `sun50iw9p1` Linux source maps `sunxi_soc_secure` to SID offset `0xA0`, mask `0xF`; this word is absent from existing read-only reports. Therefore direct-SPL's Non-secure UART0 and SD/MMC access depends on the target secure-status/fuse condition and any earlier Boot0 configuration. Do not copy the vendor's broad writes yet. One bounded read-only 4-byte SID NVMEM read at offset `0xA0` is now the next hardware observation; details and command are pending user execution. See [direct-SPL peripheral security audit](h700-direct-spl-peripheral-security-audit-20261208.md).


## 2026-12-08 correction — SID NVMEM result does not identify secure-boot status

The prior instruction to read NVMEM file offset 0xA0 was incorrect. Exact H700-family `drivers/nvmem/sun50i_sid.c` config uses `value_offset=0x200`, so file offset 0xA0 maps to SID data window +0x2A0. User returned 00000000 for those four bytes; this is not the secure-status field. `drivers/soc/sunxi/sunxi-sid.c` defines secure status at SID base +0xA0, mask 0xF, but reads it via `sunxi_smc_readl()` through SMC. Secure-status remains UNKNOWN. Do not infer fuse state from the NVMEM result or read SID MMIO directly from NS EL1. Continue source-only search for a narrow safe interface; no further device read requested yet. See [direct-SPL peripheral security audit](h700-direct-spl-peripheral-security-audit-20261208.md).


## 2026-12-08 实机 secure-status 结果对 P1 的影响

用户通过当前设备的 `/dev/sunxi_soc_info` 成功执行只读 ioctl 0x00，结果为 `SUNXI_SECURE_ATTR=0`、`errno=0`、`exit=0`。按已审计的 H700 系 Allwinner 驱动实现，该字段返回 `sunxi_soc_is_secure()`：0 表示 normal / not Secure Boot，非零表示 secure。由此，P1 第 4 部分中“secure-boot fuse/status UNKNOWN”的表述仅对该状态字段更新为**实机报告 0（未启用 Secure Boot）**。

此结果不提供 SPC decode-port、CCU/R_PRCM、DMA/IOMMU、TZASC/DRAM attribution 或 CPU1–CPU3 状态；不能据此推导外设端口已对 Non-secure EL1 开放，也不能批准 TOC/BL33/second-stage 的排他 owner、cacheability、allocator 或 DMA。所有 P1 gate 维持 blocked。此前 NVMEM file offset 0xA0 的读数不是本结论的来源。


## 2026-12-09 第 6 部分补充：SPL2 FIT source buffer 指针生命周期

- 对 hash-pinned SPL2 的 FIT loader 做了 parser→generic loader→entry 的定向追踪。FIT source buffer 由 `0x25600` 从 stock SPL2 bump arena `[0x4fd00000,0x4fe00000)` 分配；parser `0x25670` 在本地 `x24` / stack slot 中持有 source pointer，解析配置和 image metadata，并通过独立的 FIT component loader 将 component 写到其 `load_addr`。
- source pointer 未发现写入 global 或 `spl_image_info`。image-info 的 `+0x10/+0x18/+0x20` 分别是 component load address、entry point、FDT address；`fdt_addr` 不等于 FIT source buffer。parser 返回后 generic loader 只调用三个 RET stub，再从 `+0x18` 取 entry 并执行 `blr`；未发现回读 `+0x20` 或继续引用 FIT source pointer。
- 因此 captured SPL2 的 FIT source buffer 软件 reader/pointer reachability 在 parser 返回前闭合；但 bump allocation 没有 free、清零、cursor reset 或 owner-transfer，仍消耗 SPL2 arena，**不能据此认定物理内存已释放或可复用**。
- 这是 stock SPL2 clean-cold profile 的证据，不是当前 direct-SPL 活动区间；不新增 stage-map range，也不改变 `H700_MEMORY_LAYOUT_APPROVED=false`。详见 reports 分支 [FIT source pointer lifetime report](../reports/h700-p1-spl2-fit-source-pointer-lifetime-20261209.md)。


## 2026-12-09 第 6 部分补充：SPL2 `gd->fdt_blob` 继承来源

- `0x24ad8` 建立初始 context `0x508c0`。helper `0x25c60` 只清零 `[0x50a00,0x50b38)`，没有清除旧 context 的 `+0x10`（`0x508d0`）。
- `0x251a4` 将旧 context 的 0x138 bytes 复制到新 GD `0x4fcffec0`，然后 caller 把 `x18` 切换到新 GD。FDT fallback 在 `0x2559c` 读取的是新 GD `+0x10`（`0x4fcffed0`），其值来自旧 context `0x508d0`。
- 因而 SPL2 并非完全没有 pointer provenance：它**继承并复制**旧 context 字段，然后消费该值；对 captured outer Boot0 的交叉扫描也只找到 `0x3659c/0x365b4` 两次读取，没有 `[x18,#0x10]` 直接写入；因此 outer Boot0 与 SPL2 都没有证明最初 producer，BROM/更早初始化或 stale DRAM 仍 UNKNOWN。fallback 只做 null check、读取 pointer+4 的 totalsize 并 memcpy；该 pointer 的有效范围和独立 size bound 未证明，也不能断言历史启动实际进入 fallback。
- 详见 reports 分支 [gd->fdt_blob provenance report](../reports/h700-p1-spl2-gd-fdt-blob-provenance-20261209.md)。仅限 stock SPL2 profile，不新增 stage-map range，不改变 P1 gate。


## 2026-12-09 第 7 部分补充：direct-SPL 安全控制器与 SRAM-C 访问者复核

### 1. 当前 production direct-SPL ELF #171：DMA / IOMMU / security-controller

- 固定输入为 direct SPL build audit #171 / run 48220501916，commit 8248b8aa877d015b69ec1ac9f05b9f5e83230da9；ELF SHA-256 bf36cf9e4b1ee06a71ef48666ce861062358d2b87fcf3a7b8774c164d64436d1，raw SPL SHA-256 808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999。
- spl.config 明确未启用 CONFIG_DMA、CONFIG_DMA_LEGACY、CONFIG_IOMMU；CONFIG_DMA_ADDR_T_64BIT=y 只是类型宽度选项，不是 DMA 子系统启用。
- 最终 ELF 无 DMA/IOMMU/TZPC/SPC/SMC/security-setup 实现符号；sunxi_sram_init、gtbus_init、clock_init_sec 均为 RET stub。针对 DMA 0x03002000/0x03002020、IOMMU 0x030f0000、SPC 0x03008000、SMC 0x03007000 的直接地址构造/内存操作扫描没有发现候选配置路径；最终 ELF 无 relocation。
- 当前活动 early clock path 确实会写若干 PRCM/CCU 地址（包括 0x07010310、0x03001500/1510/151c/1520/1540、0x03001524、0x0300190c），但这些不是 DMA/IOMMU/SPC/SMC 的配置证据。
- 这只支持“当前 direct-SPL 不链接/不启用已审计 DMA/IOMMU 子系统，MMC 仍走 PIO”的有限结论；不能排除 BootROM/Boot0/secure firmware、其他 master 或继承状态对 DRAM 的访问。

来源：[direct-SPL DMA/IOMMU linkage audit](../reports/h700-p1-direct-spl-dma-iommu-linkage-audit-20261209.md)。

### 2. DE/VE BGR 与 SRAM-C mux：跨阶段负扫描和正写入证据

- 当前 production direct-SPL #171 的活动 clock-init call path 已定位；该路径的 sunxi_sram_init、gtbus_init、clock_init_sec 均为 RET stub。对 H616 参考候选 DE BGR 0x0300160c、VE BGR 0x0300169c 未发现直接构造/写入证据。
- captured outer Boot0、embedded inner Boot0、SPL2 的 targeted BGR 扫描也没有找到这两个地址的直接写入；SPL2 early clock path 所见是 PRCM/CCU UART/PLL 设置，不包含上述 BGR 地址。所有这些都是有覆盖边界的静态负证据，不是完整 CFG 或硬件 idle 证明。
- 对 matched vendor BL31 的更细调用图审计**修正了此前“BL31 未发现 SRAM-C mux 写”的旧结论**：BL31 确有三组 SYS_CFG 写入序列：
  - set：0x03000000 <- 1、0x03000004 <- 0x01000000，直接 caller 位于 0x48002878 内，但其顶层消费者未解决；
  - clear：两字均写 0，直接 caller 位于 0x480026c4 内，生命周期未分类；
  - second set：同样写入 set 值，经过注册的 arm_svc SMC handler FID 0x8000ff14。BL33 client 位于正常 post-relocation initcall path，但调用受可变 global gate、initcall 成功和 BL31 status checks 限制，未观察到实际 SMC/MMIO。
- 上述 bit0/bit24 对 SRAM selector 的语义仍是 H616 reference-only；H700 专属 TRM/位域/复位默认值未取得。direct-SPL 绕过 matched BL31 与 stock BL33 initcall 路径，不能继承这些条件性写入，也不得把它们照搬到 direct-SPL。
- stock BL33 不访问 0x03000000/+4；它的数据表有 DE/VE clock descriptors（含 0x60c/0x69c），但直接 BGR store 未定位。不能据 descriptor 存在就认定 DE/VE 已被 gate，也不能据 BGR 负扫描就认定引擎 idle。

来源：[direct-SPL CCU/BGR audit](../reports/h700-p1-direct-spl-ccu-bgr-audit-20261209.md)、[Boot0/SPL2 BGR scan](../reports/h700-p1-boot0-spl2-bgr-scan-20261209.md)、[BL31 SYS_CFG selector callgraph](../reports/h700-p1-bl31-syscfg-selector-callgraph-20261209.md)、[stock BL33 SRAM-C register trace](../reports/h700-p1-stock-uboot-sram-c-register-trace-20261209.md)。

### 3. SRAM-C 地址几何不能当作 H700 可用内存

- 最新 SRAM-C audit 将 [0x28000,0x58000) 作为 H616 reference geometry；仓库没有 H700 专属 SRAM-C mapping、mux register/bitfield 或 live mux readback。
- SPL production ELF 的 .rodata/.data 与 .bss 部分落在该参考范围；early stack top 0x508c0 向下，已量化路径最低 SP 0x503e0。候选 guard [0x50044,0x503e0) 只有“当前已知路径未触达”的地址几何，不是已证明可写区间。
- Boot0 使用 trampoline [0x50000,0x50044) 与 saved-state [0x52000,0x52048)；两者的阶段顺序复用已证明，但不构成安全 paint 许可。vendor BL31 standby helper 的栈可进入更高 SRAM-C 区域；direct-SPL 不运行该 BL31，但不能凭绕过 BL31 推断 H700 mux/VE/DE alias 已自动切换。
- H616 参考资料提示 SRAM-C 与 VE/DE 存在借用/别名关系；H700 等价性、mux 当前状态、CPU 连续访问能力、secure attribution、VE/DE quiescence 与其他 master quiescence 均未证明。
- 最终判定：NO_SAFE_PAINT_RANGE_PROVEN。任何 SRAM-C paint/canary/stack guard 写入仍禁止。

来源：[SRAM-C ownership / alias / mux / stack-paint audit](../reports/h700-p1-sram-c-owner-stack-paint-audit-20261209.md)。

### 4. SPL2 alternate profile 的边界修正

- stock SPL2 clean-cold profile 的 [0x4fd00000,0x4fe00000) 是其正常 1 MiB bump allocator；这与 direct-SPL 中不可达的标准 board_init_r relocated allocator 同地址但属于不同 profile/phase。
- SPL2 在特定 header fallback 条件下会构造 spl_image_info，load/entry 为 0x4a000000、declared size 为 768 KiB；这只是条件式 image metadata，不是 768 KiB reservation，也不证明实际写入。不得据此扩大当前 direct-SPL 的 BL33 active range。
- 同一 stock SPL2 审计还确认 stock p4 是 Android boot image v2，p4 内没有 FIT；因此 p4 本身不能触发 SPL2 FIT configuration 的 FDT fallback。SPL2 实际 FIT source namespace/历史分支仍 UNKNOWN。以上仅属 stock SPL2 alternate profile，不改变当前 direct-SPL active stage map。

来源：[SPL2 arena audit](../reports/h700-p1-spl2-4a000000-arena-audit-20261209.md)、[stock boot p4/FIT audit](../reports/h700-p1-stock-boot-p4-fit-audit-20261209.md)。

### 5. 本部分结论

- 新证据增强了 direct-SPL “DMA/IOMMU 未启用、当前 early path 没有已识别 DE/VE BGR 配置”的静态判断。
- 新证据也纠正了旧的 BL31 SYS_CFG 负结论：matched BL31 存在 set/clear 写入，但其中两条生命周期未分类，一条经 SMC 的 cold-boot client 仍是条件式、未实测；direct-SPL 不经过这些路径。
- **没有任何新证据证明 active DRAM 三个区间的排他物理 owner、cacheability、权限或安全域归属。** SRAM-C 也没有 H700 mux/alias/CPU-access 证明，不能批准 paint。
- P1 memory gate、H700_MEMORY_LAYOUT_APPROVED=false、NO_SAFE_PAINT_RANGE_PROVEN、DMA disabled 与 payload execution authorization 均保持不变。



### 4.1 Outer Boot0 → inner Boot0 / SPL2 的实际写入边界

- captured outer Boot0 的选择器只会二选一：inner Boot0 源 [0x21000,0x31000) → 目的 [0x20000,0x30000)，或 SPL2 源 [0x31000,0x3d000) → 目的 [0x20000,0x2c000)。两条不是同一次启动中的连续阶段；历史设备实际选择哪条仍未观测。
- 外层明确复制的其他目的区间只有 trampoline [0x50000,0x50044) 和 saved CPU context [0x52000,0x52048)，随后在目的地址 0x20028 写 1-byte stage marker。以上均不覆盖 SPL2 后续消费的 context FDT-pointer field 0x508d0。
- outer selector/handoff 的栈从 0x57000 向下；审计到的正常选择器调用链最大静态栈深为 80 B，最低约 0x56fb0，不触及 0x508d0。该界限只覆盖所审计选择器/handoff 路径，不是 outer Boot0 全程序栈高水位。
- 因此，outer Boot0 的显式 copy destinations 与已审计 selector stack path 都没有为 SPL2 的 0x508d0 提供 producer。SPL2 仍将旧 context 的 +0x10 字段复制到新 GD 后作为 FDT pointer 使用；其初始值、最早 producer、有效范围和 fallback 历史可达性仍 UNKNOWN。
- 这属于 stock Boot0/SPL2 alternate profile，不得加入当前 direct-SPL 活动区间；也不能把 inner Boot0 的 0x58000 stack 当作 SPL2 同一次启动的前序 stack，因为两者是互斥选择分支。

来源：[outer Boot0 stage relocation/handoff](../reports/h700-p1-outer-boot0-stage-relocation-handoff-20261209.md)、[SPL2 context FDT-pointer provenance](../reports/h700-p1-spl2-gd-fdt-blob-provenance-20261209.md)。



## 2026-12-09 第 8 部分补充：stock outer-Boot0 / SPL2 alternate path 收敛（不并入 direct-SPL 活动集）

本节只记录 stock Boot0/SPL2 的历史启动分支证据。它不是当前 Linkslot direct-SPL 的活动阶段，不得把 SPL2 的地址、allocator 或回退路径加进 config/h700-stage-map.json 的 direct-SPL active set。

### 1. Outer Boot0 的 SPL2 选择器已经静态闭合，历史选择结果仍未知

- 捕获的 outer Boot0 同时包含 inner Boot0（源 0x21000、0x10000）与 SPL2（源 0x31000、0xc000），两者 FNV-1a 校验均匹配嵌入值。
- 选择器的状态谓词和两条分支已解码；成功路径会选择 SPL2，默认/失败路径保留 inner Boot0。运行时 0x700001f8、0x030090b8 及 GP14/GP15 的历史值没有采集，故不能声称该设备某次 stock boot 实际选择过 SPL2。
- SPL2 选择路径会写 GP14=0x8fb6d562（inner Boot0 hash），再写 GP15=BSP1 并读回验证。捕获的 inner Boot0、BL31、BL33 未找到 GP14/GP15 直接 clear；标准 H6 4.9 RTC reboot notifier 若启用，按 live DTB 的 GPR offset/len/cur_pos 只指向 GP6，不是 GP14/15。非标准 kernel/BL33 clear producer 仍 unknown；“sticky marker 导致下一次 fallback 到 inner Boot0”只是可能解释，不是事实。
- 来源：[outer selector](../reports/h700-p1-outer-boot0-spl2-selection-path-20261209.md)、[GP14/GP15 clear-path audit](../reports/h700-p1-outer-boot0-gp14-gp15-marker-clear-audit-20261209.md)。

### 2. SPL2 的继承 FDT pointer 是独立的 stock 分支风险，不是 direct-SPL owner

- 捕获的 SPL2 是 U-Boot SPL 2026.10，x18 作为 GD 基址；与匹配 v2026.10 layout 对照，x18+0x10 是 gd->fdt_blob。startup 未直接写该字段，global-data relocation 把旧 0x508d0 原样复制到 0x4fcffed0。
- outer Boot0 已审计的正常 selector/handoff 路径只写 trampoline [0x50000,0x50044)、saved context [0x52000,0x52048)、SPL2 destination [0x20000,0x2c000) 与 marker 0x20028；其 selector stack 高水位约 80 B、最低约 0x56fb0。这些写入/栈路径不产生 0x508d0。最初 producer 和字段值仍 unknown，可能来自 BROM/更早初始化或 stale SRAM 内容。
- SPL2 的 inherited-pointer fallback 不只在 fdt property 缺失时触发；malformed property、image-name/index 解析失败或找不到 FDT image node 等负返回也进入 fallback。fallback 只检查 pointer 非 NULL，再读取 pointer+4 的 totalsize 并 memcpy；没有可见 pointer-range、FDT magic、size cap 或 destination-overlap 验证。没有捕获设备 p4/FIT/config，因此不能断言历史 stock boot 进入此路径。
- 来源：[GD field/layout](../reports/h700-p1-spl2-gd-fdt-blob-version-layout-confirmation-20261209.md)、[pre-SPL2 pointer origin](../reports/h700-p1-pre-spl2-context-fdt-pointer-origin-20261209.md)、[early GD init](../reports/h700-p1-spl2-early-gd-initialization-audit-20261209.md)、[fallback trigger semantics](../reports/h700-p1-spl2-fdt-fallback-trigger-semantics-20261209.md)。

### 3. SPL2 FIT/read path：sector argument 已闭合，物理 source 仍有历史条件

- 后续 sector-to-MMC command trace 已补齐此前 FIT source attribution 报告未闭合的间接边：spl_load_info.read 的 start sector 经 block adapter 保留并进入 CMD17/CMD18 descriptor +8，controller routine 再写到 base+0x1c；controller 0 使用 PIO FIFO，而非 DMA。故不能继续沿用早期报告中“sector 尚未进入 MMC command argument”的中间结论。
- 按 captured eGON/boot-state 和 no-EXT_CSD sentinel 条件，候选 source sector 为 80；RG34XX 无 eMMC、TF1 启动、Linux inventory 的 SDHC 与 controller 0=sdc0/mmcblk0、card-level descriptor/no GPT partition offset 一起强烈支持 user-area LBA 80。该地址落在 primary Boot0 capture 内，稳定捕获字节没有 FDT/legacy U-Boot magic。因而在该 whole-TF1 namespace 条件下，FIT source 读入与已捕获 Boot0 bytes 存在强矛盾。
- raw fallback 另声明从同一候选 sector 读取 768 KiB；其中 160 KiB 有稳定、hash-corroborated Boot0 bytes，余下 608 KiB 未从匹配原始数据覆盖。该 fallback 在结构上很不合理，但不能形式化排除。
- 仍未知：outer selector 历史分支、历史 OCR/CCS 和真实 source namespace、实际读完成、raw fallback 余下 608 KiB，以及设备 p4 的 FIT/config。不要将“sector 80 指向 Boot0”升级为“已证明 SPL2 曾经启动并失败”。
- 来源：[sector-to-command argument](../reports/h700-p1-spl2-sector-to-mmc-command-argument-20261209.md)、[source-sector vs Boot0 placement](../reports/h700-p1-spl2-source-sector-vs-boot0-placement-20261209.md)、[FIT source attribution (intermediate trace)](../reports/h700-p1-spl2-fit-source-offset-attribution-20261209.md)。

### 4. SPL2 arena 与 image handoff 的解释边界

- SPL2 normal bump allocator 是 [0x4fd00000,0x4fe00000)。FIT source blob 分配在该 arena；0x25600 是 64-byte aligned、non-zeroing allocator wrapper，真正 zero-fill 在独立 helper 0x26098。FIT source read callsite 检查返回值非零；component read 路径检查返回长度达到请求长度。
- FIT source pointer 在 parser 返回后未发现继续被 generic loader/entry path 引用；但 monotonic allocation 没有 free、cursor reset 或 owner-transfer。因此“软件 reader 不再引用”不等于“物理区间已释放”。
- FIT component destination 来自 image metadata 的 load/entry，不能一概视为 arena 或 0x4a000000。raw fallback 的 load_addr=entry_point=0x4a000000、declared size 768 KiB 只在 fallback 分支被选中时成立。
- 来源：[FIT allocator semantics](../reports/h700-p1-spl2-fit-buffer-allocator-semantics-20261209.md)、[FIT source/destination trace](../reports/h700-p1-spl2-fit-buffer-and-image-destination-trace-20261209.md)、[image handoff/raw extent](../reports/h700-p1-spl2-image-handoff-and-raw-extent-20261209.md)、[FIT source pointer lifetime](../reports/h700-p1-spl2-fit-source-pointer-lifetime-20261209.md)。

### 5. 对当前 P1 的影响

- 上述 outer Boot0/SPL2 发现用于历史/备用启动分支归因；不改变 direct-SPL 的活动 stage map，也不提供 active DRAM 的排他 owner、cacheability、permissions、secure attribution 或 H700 SRAM-C mux 证明。
- 当前 direct-SPL 的 active owner gate 仍需独立闭合；H700_MEMORY_LAYOUT_APPROVED=false、candidate_eligible=false、hardware_qualified=false、bootable=false、payload_execution_authorized=false 保持不变。
- 不因 stock SPL2 的静态矛盾而推断设备实际经历过 watchdog/reset，也不因此安排额外实机测试。当前工作继续优先 active direct-SPL 区间的 owner/attribute evidence。

