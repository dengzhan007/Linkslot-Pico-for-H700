# T8 P1 内存所有权问题拆解与第 1 部分：活动区间与阶段边界（2026-12-08）

**状态：** 第 1 部分完成（host/source/ELF 静态证据）；后续部分未完成。本文不批准任何 DRAM 区间，不代表设备验证。

## 目标与拆分

将 P1 memory-owner blocker 拆成五个可独立审查的部分，每部分单独报告：

1. **活动区间与阶段边界（本报告完成）：** 固定当前 direct-SPL profile 的实际区间、范围端点、软件 actor、读写/执行阶段、已证明的顺序复用，以及不应混入的非活动/未来区间。
2. **排他 owner 与完整 lifetime（本报告第 2 部分完成 source-level actor inventory）：** 对 TOC package、BL33 slot、second-stage window 追踪 Boot0/SPL/BL33/payload/secure-world/CPU1–CPU3 的所有已知访问者；证明释放/交接点，不能证明的保留 unknown。物理排他 owner 仍未闭合。
3. **Cacheability、translation 与权限：** 将 EL3→A32 入口状态、首笔 UART MMIO、BL33 后续状态、payload 入口约定分别建模；不继承旧 vendor-BL31 P2 结果。
4. **非 CPU 访问与一致性：** 有针对性地核对 DMA/IOMMU/其他 bus master、secure-world 与副核访问；DMA 保持 disabled。
5. **冲突审计与 gate 决议：** 将前四部分证据合并，运行 stage-map/checker/CI；明确哪些仍 blocked，以及是否具备提出独立只读实机观测的条件。静态检查不能替代实机 owner 证明。

## 第 1 部分结论：当前 direct-SPL 活动区间清单

以下地址均为运行时 DRAM 地址，不是文件偏移。区间采用半开区间 `[base, end)`。

| 区间 | 当前范围 | 软件访问证据 | 阶段边界 | 物理排他 owner |
|---|---|---|---|---|
| TOC package | `[0x42e00000, 0x42f40000)`，1.25 MiB | SPL 读取整个包做 FNV，遍历 TOC 元数据，并复制 u-boot item；final ELF 已定位 SPL 最后软件读取在 direct ERET 前 | SPL staging；ERET 后 SPL actor 不再读取，但缓冲区没有清零/释放/重分配证据 | **unknown** |
| BL33 slot | `[0x4a000000, 0x4a008000)`，32 KiB | SPL 将 32 KiB u-boot item 写入；当前绑定的 P4 shim raw/ELF/map 精确描述内部 code/header/vector/BSS/stack | SPL load → BL33 shim；当前 shim `_end=0x4a007f88`，只余 120 B | **unknown** |
| Second-stage window | `[0x50000000, 0x50200000)`，2 MiB | BL33 loader 分块写入并校验 payload；CRC 成功后跳转 | loader-write → payload-execution，stage map 已证明是顺序阶段，不是并发 writer | **unknown** |

### 已证明的阶段复用（不等于物理 owner 批准）

- Boot0 outer image、inner Boot0、stock SPL2 与 project direct-SPL 共用低地址 stage window `0x20000`，但属于互斥 selector/stage profile；stage-map v7 通过 `reuse_group`、`phase` 与来源证据表示。
- Boot0 saved-state helper `[0x52000,0x52048)` 在 trampoline 跳转前被消费；随后 SPL early malloc arena `[0x50a00,0x52a00)` 才建立，二者是顺序复用。SPL early stack 从 `0x508c0` 向下增长，但没有固定 extent/guard，仍有 stack-overlap 风险。
- SPL post-DRAM relocated GD `[0x4fcffec0,0x4fd00000)` 与 simple malloc `[0x4fd00000,0x4fe00000)` 已由 config/final ELF/source 追踪。其与 second-stage 起点 `0x50000000` 之间有 2 MiB 地址间隔；这只是地址几何，不证明其他 agent 不访问。
- monitor `[0x48000000,0x4801a2d0)`、DTBO `[0x4a100000,0x4a100920)`、DTB `[0x4a200000,0x4a223400)` 属于 vendor-handoff-only；当前 direct-SPL patch 在 memcpy 前跳过非 u-boot item，不列入当前 direct-SPL 活动 load 集合。
- `config/h700-memory-ranges.json` 中 staging/descriptor 是测试 fixture；`config/h700-boot-memory.json` 是未来 4 MiB 目标契约。它们不是当前已证明的活动区间。当前 2 MiB window 不足以满足 4 MiB payload 目标，维持 blocked。

## 第 2 部分结论：软件访问者与生命周期边界（静态 source audit）

### 发现：payload 存在条件式广域只读访问接口

- 当前 `--payload` 构建变体在 `scripts/build-h700-shim-image.sh` 中明确链接 `h700_payload_demo_main.c`、`h700_service.c`、`h700_payload_wdt.c`；并非只存在于未引用的测试文件。
- `platform/h700/boot/shim/h700_service.h` 将 `H700_SERVICE_MEM_READ` 的有效地址限制为 `[0x03000000, 0x50200000)`，4 字节对齐，单次长度 1–32 B。`h700_service.c::dispatch()` 收到有效 UART 帧后，逐字调用 `io->read32()`；`h700_payload_demo_main.c::payload_read()` 对传入物理地址执行 volatile 32-bit load。
- 这是**条件式读取**：只有收到有效的 MEM_READ 命令才执行，不是后台扫描；接口无通用 DRAM 写命令。当前 payload 的 `payload_write()` 仅通过 `H700_CMD_WDT_STATUS` 之外的服务流程用于 WDT reload 地址（服务代码中的 `io->write32`），没有对候选 DRAM 区间的写路径。
- 该读取 aperture 覆盖 TOC package、BL33 slot、second-stage window，以及 SPL relocated GD / simple-malloc；也覆盖若干 vendor-handoff-only 地址。对后者的可读性不等于该 profile 实际加载或初始化它们。

### 各活动区间的 source-level actor/lifetime

| 区间 | 当前可证明访问者 | 阶段交接 | 仍未知 / 不能推出 |
|---|---|---|---|
| TOC package `[0x42e00000,0x42f40000)` | SPL 写入并校验/解析/复制；P4 payload 可通过有效 MEM_READ 请求条件式读取 | SPL 最后软件读取在 direct ERET 前；SPL 不清零、不释放、不重分配 | ERET 后物理保留状态、Boot0/BROM、CPU1–CPU3、secure-world、DMA/其他 master、cache alias；不能称 buffer 已释放 |
| BL33 slot `[0x4a000000,0x4a008000)` | SPL 写入 32 KiB；P4 shim 在此执行并使用 BSS/stack；payload 可条件式读取 | shim loader 在 CRC 通过后跳转至 second-stage；当前 payload main 为无限服务循环 | SPL/BL33 的排他物理 owner、payload 返回/异常后的状态、其他 CPU/secure-world/DMA/其他 master；120 B link headroom 不是 RAM 所有权余量 |
| Second-stage `[0x50000000,0x50200000)` | BL33 loader 分块写入并回读 CRC；payload 执行且可条件式读取自身/该窗口 | copy → CRC → jump 是源代码顺序；当前 payload main 不返回 | payload 后续写入集合（未来 payload）、其他 master、CPU1–CPU3、secure-world、缓存一致性与权限 |
| SPL relocated GD `[0x4fcffec0,0x4fd00000)` / malloc `[0x4fd00000,0x4fe00000)` | SPL 创建/使用；payload 可条件式读取 | SPL ERET 后无返回路径 | 是否仍有异步/其他 master 引用；不能把“软件阶段结束”推导成物理可复用 |

### 交接链结论

- `baseos_direct_handoff()` 调用 EL3→A32 ERET stub；该路径不返回到 SPL，因此可闭合的是**SPL 控制流终止点**，不是内存释放点。
- P4 shim 的 `h700_shim_load_and_jump()` 对 2 MiB 窗口执行 header read、分块写入、payload CRC read-back；CRC 成功后调用 `target->jump()`。`shim_jump()` 将控制转移到 payload entry。当前 payload 的入口使用相同窗口内的 vectors/text/data/BSS/4 KiB stack。
- `target->jump()` 的 C 调用约定并未强制 payload 永不返回；当前 `h700_payload_demo_main.c` 是无限循环，所以当前构建不返回。若未来 payload 返回，控制流会回到 shim 的 loader caller 并最终 WFI；不得把当前 demo 的行为推广到未来 payload。
- 当前 payload 的 MEM_READ 接口使 TOC package、BL33 slot 和 SPL relocated runtime 区间在 payload 阶段仍有潜在软件 reader。因此 stage map 新增 `additional_readers` + 明确条件，`second-stage-runtime.reader=payload`。这些字段描述可达接口，不表示请求已在设备上发生。

### 第 2 部分验收

- [x] SPL ERET 控制流终止与“不等于释放”区分。
- [x] BL33 loader 的写入、CRC 读取、跳转顺序与 payload 入口范围区分。
- [x] P4 payload 的可达条件式内存 reader 已从构建脚本追到 service dispatch 与 volatile load。
- [x] stage map 支持额外条件式 reader，保留原 reader 字段且不误标成写入者。
- [ ] 物理排他 owner、跨核/secure-world/DMA/其他 master 与 cache alias 仍 unknown；需第 4 部分与实机证据，不能由本部分关闭。



- `config/h700-stage-map.json` schema v7，blob SHA `fe1a1caa371d8ec4996d5466ed92b2888246e866`。
- [T8 memory ownership audit](h700-t8-memory-ownership-20261207.md)：TOC1 item offsets/length、Boot0/SPL2 阶段复用、P4 shim 内部 footprint、SPL early/relocated runtime ranges。
- [direct-SPL entry cache audit](h700-direct-spl-entry-cache-state-audit-20261208.md)：EL3 handoff 未建立 EL1 MMU/cache contract；P4 首笔 UART MMIO 先于 SCTLR M/C 清除。
- [direct-SPL CPU startup audit](h700-direct-spl-cpu-startup-audit-20261208.md)：当前 SPL build 未发现启用的副核启动路径，但 CPU1–CPU3 live reset/power/parking 仍 unknown。

本部分完成的是**区间归类、软件访问阶段和已知顺序复用**，不是排他 owner 证明。不得将 actor（例如 SPL writer）等同于 physical owner；不得由“软件最后一次读取”推导缓冲区已释放。

## 第 1 部分验收

- [x] 活动 direct-SPL DRAM 区间以半开区间列出。
- [x] SPL / BL33 / payload 软件 actor 与阶段转换明确区分。
- [x] Boot0 saved-state / early malloc 顺序复用保留证据。
- [x] vendor-only 与 fixture/future 区间排除在当前活动集之外。
- [x] 未知物理 owner、属性、权限继续标记 unknown。
- [x] 软件访问者与阶段交接清单（第 2 部分 source audit）；物理排他 owner 与完整硬件 lifetime 仍 blocked。
- [ ] cacheability / translation / permissions（第 3 部分）。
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
