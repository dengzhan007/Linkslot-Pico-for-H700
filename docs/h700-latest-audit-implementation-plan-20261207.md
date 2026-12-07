# H700 最新启动链审计与实施方案（2026-12-07）

**目标仓库：** `dengzhan007/Linkslot-Pico-for-H700`  
**工作分支：** `porting/linkslot-1.0.45-feasibility`  
**审计基准 HEAD：** `824152b69c38723a4bc3d057bfd672689b586f54`  
**设备范围：** Anbernic RG34XX 非 SP / Allwinner H700 / 1 GiB DRAM  
**工作边界：** 本报告与后续方案均为 source / host / CI 工作；本轮没有设备 I/O。

## 1. 总结结论

1. **BL31 的 P1-B2 数据流追踪已经执行，但结果为 `incomplete`。** 1,849 条可达指令中没有识别到对 `[0x4a000000,0x4a008000)` 的内存访问；仍有 5 条运行期间接边目标无法限定。停止继续堆叠同一层次的静态扫描，不得将其写成 owner 已证明。
2. **下一条优先验证的启动路线是 SPL 直接交接 AArch32 payload、完全跳过 vendor BL31。** 该路线能消除“BL31 是否会使用 32 KiB BL33 extent”这一特定竞争源；但它尚未形成真正修改后的 SPL ELF/map/反汇编审计，也未证明所有其余内存 owner、EL1 初始状态和恢复状态机。因此它是 host-only feasibility candidate，不是已确认可启动路线。
3. **现有 AArch32 入口 stub 有一个需要先修正的架构问题。** 当前 `SCR_EL3=0x1` 未包含 Cortex-A53 TRM 要求的 RES1 位 [5:4]。在确认目标 CPU MIDR/Revision 与适用 TRM 后，按当前 NS=1、RW=0、EA/IRQ/FIQ=0 的意图，最小候选值应为 `0x31`；不能在身份确认前直接把候选值等同于最终正确值。
4. **4 MiB FAT32 fixture 已接入生产 shim loader 并在 host CI 通过。** 这项不再是待完成工作；现有结果不证明硅片上的 4 MiB DRAM 窗口、PIO 性能或 payload execution。
5. **32 KiB BL33 尺寸门仍然严格有效。** 两个旧 workflow 的失败是 P3 hardware-opt-in 变体超出 32 KiB linker assert，不是可以放宽上限的理由。该变体应改成明确的 over-budget rejection test，或把较大的 SD 服务移到第二级。
6. 当前分支最新 HEAD 的 workflow 结果并非全绿：最新 HEAD 只触发并通过 4 MiB FAT32 host fixture；A32 entry / compile workflow 有旧 run 通过但其常量假设需要修正；两个尺寸门相关 workflow 仍有失败。

## 2. P1：BL31 静态审计结果与边界

匹配的 BL31 monitor：

- 文件长度：107,216 B。
- SHA-256：`676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`。
- 可达指令：1,849。
- 对活动 32 KiB extent 的已识别内存访问：0。
- 地址 getter 物化：1，位于 `0x4800342c`，反汇编为 `mov x0, #0x4a000000; ret`。
- 未解析运行期间接边：5。
- 解码缺口：0。
- 最终判定：`incomplete`，P1 未闭合。

| PC / 指令 | 已确认的来源 | 未闭合原因 |
|---|---|---|
| `0x480075d8 blr x0` | global `0x4803c048` | 镜像内 `0x480075ec` 有 `str x0,[x1,#0x48]` 写入者，写入值未知 |
| `0x4800a790 br x0` | 跳转表基址 `0x4800a794` | 表索引来自未知 `x20` |
| `0x48016018 br x14` | 表基址 `0x48016038` | 寄存器偏移、索引和初始值未知 |
| `0x48015cc4 blr x2` | `ldr x2,[x0,#0x18]` | `x0` 来自函数返回值，结构体来源未知 |
| `0x48007b24 blr x0` | 上下文/结构体字段 | 定义位于条件前驱路径，当前线性追踪不能定界 |

**判定边界：** 当前工作证明了已遍历的指令路径中未识别到 extent 访存；它没有证明 5 条间接边的目标范围，也没有证明 secure-world、CPU1–CPU3、DMA/IOMMU 或其它 bus master 不访问该区域。B2 工具输出 `incomplete` 是正确的 fail-closed 结果。除非出现新的可验证数据来源，不再重复同类常量扫描。

CI：**RG34XX BL31 static memory audit #651 / run 47732759767 @ `a461e6b5a1ca9f2c660700a837cc4cfaa05ea3a8`** success。Workflow 成功表示脚本与输入检查正常运行，不表示 P1 通过。  
[Workflow run](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47732759767)

## 3. 替代 handoff 路线决策

| 路线 | 审计结论 | 当前处理 |
|---|---|---|
| 改变 BL33 DRAM 地址 | BL31 getter 将 `0x4a000000` 作为常量返回；没有证明可配置参数入口 | 不作为当前方案 |
| 修改/替换 vendor BL31 | 没有可复现重建路径，可能破坏签名与信任链 | 不做 |
| 继续深化 BL31 B2 静态分析 | 5 条运行期间接边依赖运行时 BSS、参数表、结构体和调用上下文 | 当前层次停止，结论保留为 incomplete |
| 受控运行时采集 | 只覆盖一次观察，不能提供全生命周期证明，且需新的精确授权 | 不作为当前 host 工作 |
| **SPL 直接交接 payload，跳过 BL31** | 不运行 BL31，可消除该 monitor 对 BL33 extent 的竞争；需自行建立 EL3→AArch32 入口契约 | **选为下一条 host-only feasibility 路线** |

该路线只改变启动交接点，不意味着产品包含 BaseOS Linux userspace。BaseOS pinned SPL 是现有 native 启动链的源码起点；最终产品仍以 C/HAL + Rust `no_std` + 静态 C/C++ 核心的裸机架构为目标。

## 4. SPL 源码审计：已知事实与工具局限

SPL 源码 pin：`cbe253a43f46cf551cc9a6c79a84015bde3686cf`（BaseOS-MultiFrontend）。

- `native-boot.c:239-296` 默认路径和 `vendor-handoff.c:53-95` TOC 路径均将 payload/U-Boot 放到 `0x4a000000`，monitor 放到 `0x48000000`。
- 两条路径都会写 BL33 header fields、向 `0x030090b0` 写 `0x14af`、调用 `baseos_native_cache_off()`，选择 RVBAR 后写 `RMR_EL3` 并进入 monitor。
- `stock-resume64.S` 是 resume 路径，不是通用 payload 入口。
- 当前 `scripts/audit-h700-spl-entry.py` 是基于源码文本/正则的初筛工具；它可确认源码中的 RMR 路径，却不是实际链接 SPL 的 ELF CFG / call graph 证明，也没有证明 monitor 入口唯一、payload 装载后的所有 handoff predecessor 或 stock fallback 的完整控制流。

因此，源码层的 `via_monitor` 结果只定位了替换点，不能作为直启可行性最终审计。必须在 pinned SPL 的真实构建中拿到 ELF、map、objdump 输出和符号/重定位信息，沿真实入口与调用图验证。

## 5. EL3 → AArch32 入口契约：当前 stub 的缺口

现有产物：

- `platform/h700/boot/h700_a32_entry.h`
- `platform/h700/boot/shim/h700_a32_entry.S`
- `platform/h700/boot/tests/h700_a32_entry_test.c`
- `scripts/check-h700-a32-entry-stub.py`
- `config/h700-direct-boot-candidate.json`
- `scripts/build-h700-direct-boot-host.py`

当前 stub 写入 `SCR_EL3=0x1`、`SPSR_EL3=0x1d3`、`ELR_EL3=entry` 和向量寄存器后执行 `ERET`。已有 host checker 只校验机器码顺序和当前常量；它没有模拟真实 EL3 状态转换，Unicorn 2.1.3 的 ARM64 寄存器集合不包含所需 EL3 状态寄存器。

### 5.1 SCR_EL3 常量需要纠正

Arm Cortex-A53 MPCore Technical Reference Manual DDI 0500E 的 SCR_EL3 Table 4-82 指明 [5:4] 为 RES1、[10] 为 RW、[3:0] 分别包含 EA/FIQ/IRQ/NS。当前选择 NS=1、RW=0、EA/IRQ/FIQ=0 时，`SCR_EL3=0x1` 缺少强制 RES1 位；相同策略下的最小候选常量为 `0x31`。  
来源：[Arm 官方 Cortex-A53 MPCore TRM，SCR_EL3 Table 4-82](https://documentation-service.arm.com/static/5e9075f9c8052b1608761519#page=142)。

**执行状态（2026-12-07，host 层完成）：** CPU 身份已由归档 `reports/rg34xx-inventory-20261202/cpuinfo.txt` 固定：implementer `0x41`、variant `0x0`、part `0xd03`、revision `4` → MIDR `0x410fd034`（A53 r0p4）。header、assembly、C 测试、掩码式 stub checker 与 candidate manifest 已同步为 `0x31`，并新增缺失 RES1、NS=0、RW/EA/IRQ/FIQ 置位与越界位负向用例。ERET 后的实际 EL 状态仍无模型，P0 不因此变成实机闭合。

**修正准入：** 先从目标设备现有只读报告或已存档 CPU register inventory 中核实 MIDR/Revision，并确认适用的 Cortex-A53 TRM revision 与实现特性；再推导 RES1/RES0、RW、NS、异常路由及其它相关位。完成后同步更新 header、assembly、C tests、机器码 checker、candidate manifest 和文档。增加负向测试，确保遗漏 RES1、误置 RES0、误开 RW/IRQ/FIQ/EA 时均 fail-closed。没有 MIDR/feature 证据前，`0x31` 仍是待验证候选，不可称为最终值。

### 5.2 AArch32 入口状态 ledger 尚未完成

必须逐项注明“设定值 / 来源 / 是否可直接依赖 / 若未知如何初始化”：

| 状态 | 当前证据 | 仍需处理 |
|---|---|---|
| 当前异常级别 | 当前 SPL 代码检查 `CurrentEL == EL3` | 对实际链接 SPL 路径做 ELF/控制流确认 |
| 目标安全态与执行态 | 计划为 Non-secure AArch32 EL1 / SVC | 正确 SCR/SPSR/ELR 与 ERET 语义证明 |
| `SCTLR_EL1` / MMU / D-cache / I-cache | BL31 现有交接状态不能直接套用于 SPL 直启 | 取得 SPL 实际 EL1 状态来源；设计可验证的清洁进入/关闭/启用序列 |
| VBAR / 异常向量 | stub 当前写 `VBAR_EL1` | 核实 EL3 写入时的寄存器映射/banked alias 与目标 AArch32 VBAR |
| SVC banked SP / 栈 | 真实 EL1 栈状态未建立 | 确认 stack top、对齐、范围和 owner；设置前保持 stackless |
| CPACR / FPEXC / FP | 未证明由 SPL 设置 | A 阶段不使用 FP 时明确禁用/屏蔽策略；不能依赖未知 reset state |
| CNTKCTL / Generic Timer | 未证明 | A 阶段先屏蔽/不访问；B 阶段单独初始化和资格化 |
| GIC distributor / CPU interface | BL31 被跳过后没有可假定的初始化 | A 阶段保持 IRQ/FIQ 屏蔽且不访问 GIC；B 阶段独立 bring-up |
| watchdog | SPL 现有路径在 handoff 前写 `0x14af` | 明确 reload 窗口、payload owner、故障回退与避免重复写寄存器 |
| 通用寄存器 / 参数 | 现有 BL31→BL33 约定不能自动视为 SPL→payload ABI | 为直启定义并测试最小 register ABI |

### 5.3 当前 shim 入口第一段不满足未知状态下的安全假设

`h700_shim_start.S` 当前在设置自身 SP、处理 SCTLR.M/C 和安装有效 AArch32 vectors 之前就输出 UART marker。SPL 直启不能假设这与 BL31 交接时的 EL1/MMU/cache 状态相同。

必须先把入口做成可审计的 stackless prologue：在 SP 未建立前不得执行依赖栈的指令；在地址转换与 Device mapping 未确定前不得访问 UART 或其它 MMIO；在异常尚未有有效向量处理前维持中断屏蔽；明确从入口 SCTLR 状态过渡到项目所需状态，并对指令缓存同步与数据屏障给出来源。不能靠“先打印 marker 看起来正常”代替契约。

**执行状态（2026-12-07，host 层）：** 新增候选 `platform/h700/boot/shim/h700_a32_prologue.S`：`cpsid if` → 装 SP → `ICIALLU` → 清 `SCTLR.M/C/I` → 写 VBAR → 清 BSS → `bl`，全程无 UART/MMIO；`scripts/check-h700-a32-prologue.py` 按机器码校验顺序、掩码与 barrier。生产 `h700_shim_start.S` 保持原样，其历史 `E` marker 证据仍只适用于 BL31 路径。状态来源与未决项见 `h700-a32-entry-state-ledger-20261207.md`。

## 6. 4 MiB FAT32 生产 loader 集成：已闭合范围

**H700 4 MiB FAT32 host fixture #3 / run 47738314003 @ `824152b69c38723a4bc3d057bfd672689b586f54`** success。  
[Workflow run](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47738314003)

本次 workflow 将生产文件 `h700_shim_payload.c`、`h700_sunxi_mmc_fat.c` 与 FAT/GPT 路径一起链接，fixture 实际调用 `h700_shim_load_and_jump()`：

- GPT/FAT32 mount：`fat32=1`，数据簇数 `80608`，data start `3360`。
- 4,194,304 B 文件读取完成，CRC32 `0x2dfd6387`。
- 2 MiB 窗口：返回 `-10`，跳转次数 0。
- 4 MiB 窗口：返回 0，跳转 1 次，entry `0x50000000`，CRC 一致。
- truncated chain 与 bad cluster 均在不完整长度处 fail-closed。

**这项结果只闭合 host 生产 loader 集成。** 它不批准实际 DRAM 的 4 MiB 窗口、不证明板上 4 MiB PIO 达标、不证明 DMA 或真实 payload execution。不要重复基础 fixture；只有明确新增的边界缺口才增加用例。

## 7. 尺寸门与 CI 状态

### 已通过的相关 host workflow

| Workflow | Run / commit | 结论 |
|---|---|---|
| RG34XX BL31 static memory audit | #651 / run [47732759767](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47732759767) @ `a461e6b5a1ca9f2c660700a837cc4cfaa05ea3a8` | 工具执行成功；分析结果 incomplete |
| H700 AArch32 entry contract | #4 / run [47738052587](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47738052587) @ `c9708b32de42a41321dcb49033a5746512322dc3` | 机械检查成功，但将 SCR=0x1 的错误假设固化，不能算架构闭合 |
| H700 AArch32/AArch64 compile check | #1030 / run [47738052565](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47738052565) @ `c9708b32de42a41321dcb49033a5746512322dc3` | 两种目标编译成功 |
| H700 second-stage build split | #5 / run [47737203429](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47737203429) @ `ef38c1d7d28eee306fc00c1b5fb4ae2d7fa0c639` | host build split 检查成功 |
| H700 4 MiB FAT32 host fixture | #3 / run [47738314003](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47738314003) @ `824152b69c38723a4bc3d057bfd672689b586f54` | 生产 loader host 集成成功 |

### 尚未解决的失败

- **H700 minimal LK link regression #205 / run [47738052576](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47738052576) @ `c9708b32de42a41321dcb49033a5746512322dc3`**：P3 hardware-opt-in 变体链接时触发 `minimal LK runtime/BSS exceeds the active 32 KiB BL33 slot`。
- **Linkslot LK Rust feasibility #1515 / run [47738052617](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47738052617) @ `c9708b32de42a41321dcb49033a5746512322dc3`**：同一超限 P3 链接门导致 workflow 失败，后续阶段被跳过；这不是 Rust 交叉编译器故障证据，也不等于 Rust feasibility 已通过。

**处理原则：** 保持 32 KiB 硬限。优先把 P3 hardware-opt-in over-budget 情形改成明确、可断言的负向测试；若其功能本来就属于第二级，则移动到第二级 build，不得扩大 BL33 slot，也不得通过隐藏 linker assert 让 workflow 变绿。

**执行状态（2026-12-07，host 层）：** `scripts/test-h700-lk-overlay.py` 已改为对 P3 hardware-opt-in 链接做**预期拒绝**断言：要求链接非零退出且日志包含 `minimal LK runtime/BSS exceeds the active 32 KiB BL33 slot`；若意外链接成功则失败并提示该预期已过期。不再生成该变体的 ELF/raw，改写 `h700-p3-sd-hardware-optin-over-budget-rejection-v1` manifest（记录退出码与日志尾部，所有硬件门为 false）。32 KiB 上限与默认 minimal/UART0 链接不受影响。

最新 HEAD `824152b` 只关联到 4 MiB fixture #3；不能把上表里不同 commit 的旧 workflow 拼成“当前 HEAD 全绿”。

## 8. 后续实施方案（严格按顺序）

除注明可并行的事项外，按以下顺序推进；全部为 host/source/CI。每项必须给出明确 pass/fail 和停止条件。

### P0 — 修正 EL3→AArch32 入口常量与测试（第一优先级）

1. 取得并固定目标 RG34XX H700 CPU MIDR/Revision 的只读证据；将其与 Cortex-A53 TRM revision 对应。
2. 根据适用架构手册重新推导 SCR_EL3 的 RES1/RES0 与控制位。对当前预期策略，`0x31` 作为最小候选值进入验证，不直接预设为最终答案。
3. 同步修正 `h700_a32_entry.h`、`h700_a32_entry.S`、C contract tests、机器码 checker、candidate manifest 和相关文档。
4. 测试必须拒绝缺失 RES1、置位 RES0、RW/NS/EA/IRQ/FIQ 不符合目标策略，以及入口/向量未对齐的组合；machine-code checker 应验证掩码而不只是匹配当前立即数。
5. **通过条件：** CPU 身份、TRM 位表、常量推导、header/assembly/test/checker/manifest 一致；A32/A64 编译和 host tests 均通过。若无法证明 CPU 对应版本或寄存器约束，停止，不把 stub 标作有效。

### P1 — 完成 AArch32 入口状态 ledger 与 stackless prologue

1. 把 §5.2 中每个状态项补上来源和确定性；明确哪些寄存器由 SPL 设定、哪些必须由 stub 初始化、哪些 A 阶段不使用。
2. 验证 VBAR_EL1 到目标 Non-secure AArch32 VBAR 的映射/banked semantics；不得根据寄存器命名自行推断。
3. 重新设计 shim 最早期指令：SP 初始化前保持 stackless；完成必要状态设置前不得访问 UART/MMIO；中断保持屏蔽直到有效 vectors 与栈准备完成。
4. 逐项定义 SCTLR/MMU/cache 迁移、I-cache/branch predictor 同步、栈范围与异常返回约定；不在未解析初态时写一个“通用关闭 MMU”序列。
5. **通过条件：** ledger 没有未声明的 inherited-state dependency；stub checker 对入口指令顺序、无早期栈/MMIO访问和屏障进行可重复验证。无法证明的初始状态明确标 UNKNOWN，不能伪称通过。

### P2 — 对 pinned SPL 做真实 ELF/map/CFG 审计

1. 固定 SPL 源码 pin `cbe253a43f46cf551cc9a6c79a84015bde3686cf`，建立无本地污染的可复现 host build。
2. 在“payload preload + verify 完成”后替换最终 monitor/RMR handoff；保留 stock fallback 分支，不改 Boot0 信任根，不生成可刷写镜像。
3. 从实际 ELF、map、objdump、符号表和重定位记录中提取入口与调用图；把当前 regex scanner 升级成针对构建产物的 checker。
4. 验证所有可达 handoff predecessor、唯一最终分支、目标地址、EL3 状态设置、缓存状态、watchdog 和 payload 验证顺序；任何未知 indirect edge、未解码区域或多条未审查路径均 fail-closed。
5. 保持 SPL code < `0x2c000`、BSS < `0x34000`；stock resume/fallback 未被覆盖或破坏。
6. **通过条件：** pinned 源码可重复构建；真实链接产物与源 pin 绑定；控制流和 size gate 全部通过；manifest 仍为 `produces_image=false`、`installable=false`。不得把 host ELF 宣称为硬件可启动。

**执行状态（2026-12-07，基线层）：** U-Boot v2026.10 归档 SHA 与 pin 一致；CI `h700-spl-elf-audit.yml` 可复现构建 `anbernic_rg35xx_h700_defconfig` SPL（按 BaseOS 布局设 `SPL_BSS_START_ADDR=0x30000`），并用 `tools/audit-h700-spl-elf.py` 校验 ELF 身份、入口、`0x2c000`/`0x34000` 尺寸门与分支统计；run 47746620929 @ `4834f214` succeeded。直接 handoff overlay 仍需 generation 输入（`after-dram-boot0.bin`、package、native loader 产物），尚未接入；`--mode direct` 已实现但当前会正确报 incomplete。

### P3 — 完成 payload / memory / watchdog / recovery 契约

1. 对 `0x4a000000` payload 区、第二级窗口、stack、BSS、vectors、loader staging 与 descriptor buffer 建立单一 memory manifest；明确 owner、生命周期、物理地址、cacheability、权限与来源。
2. 将 SPL preload 已完成、payload hash/CRC 验证、cache maintenance、EL3→A32 handoff 和失败回退连成一个显式状态机。
3. 明确 watchdog 在 SPL 与 payload 之间的 owner 与 reload budget；只基于已固定的寄存器契约生成 host 模型，不增加真实 WDT 写操作。
4. 核对 capsule generation、native attempt pair、vendor_resume、ack 与 stock fallback 的正式流程；测试 clean build、拒绝路径、损坏/部分数据、重复启动和恢复状态。不得伪造 generation，也不写 RTC/GP/WDT。
5. **通过条件：** 所有内存范围无重叠、未知 owner fail-closed；恢复和拒绝路径有 host tests；对外仍保持所有硬件资格门 false。

**执行状态（2026-12-07，host 层）：** 新增 `config/h700-boot-memory.json` + `tools/check-h700-boot-memory.py`（未知 owner 输出 INCOMPLETE，exit 5）；新增 `h700_boot_sequence.{h,c}` 与 host 测试（preload→verify→cache→handoff→commit，失败进 FALLBACK，commit 后拒绝回退）；新增 `config/h700-watchdog-ownership.json` + 校验器（阶段连续、单一 spl→payload 移交、reload ≤ 半预算、total ≤ timeout、measured=false）。CI `h700-p3-contract.yml` 已覆盖。详细见 `h700-p3-boot-contract-20261207.md`。

### P4 — 修复 32 KiB CI 负向测试与构建分层

1. 定位 `scripts/test-h700-lk-overlay.py` 中 P3 hardware-opt-in 变体的目标与链接内容。
2. 若 P3 硬件段明确超过 32 KiB，改为“预期超限、预期 linker assert 拒绝”的专门测试，并确保整个 workflow 报告清楚；或把 SD read service 移到第二级产物。
3. 保留 32 KiB runtime/BSS/raw 全部限制；不得改变 slot size。
4. 重新跑 minimal-link 与 Rust feasibility 对应 jobs，确认 failure 分类清晰、后续不相关阶段按设计执行。

### P5 — 并行低优先级工作

- **MMC exact source identity：** 从已有报告、内核工件、符号与模块信息恢复 Linux 4.9.170 #19 的精确 `sunxi-mmc.c` / `sunxi_mmc_cfg` 来源；未匹配前 DMA 一律 disabled。该项不阻塞使用 SPL 自带只读 MMC preload 做 host feasibility。
- **4 MiB loader：** 生产 loader 集成已经 host 通过；只在发现新的 GPT absolute LBA、header、CRC、fragmented chain、staging 或错误恢复缺口时补测试，不重复基础测试。
- **计量与 memory manifest：** 保持 A32 CNTPCT parser、分段守恒和第二级 ELF 区间表独立；host 通过不代表 A53 真实性能或内存 owner 通过。

## 9. 安全边界与停止条件

以下值必须保持：

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                          = disabled
```

本方案不授权写卡、上电、FEL、MMIO、SMC/PSCI、RTC/GP/WDT 写入、DMA 启用或 payload execution。不生成 flashable capsule/image，不改变原始 TF 卡。每一项后续设备操作都必须绑定精确 artifact SHA、专用介质、观察方式、恢复步骤，并取得新的单次明确授权。

## 10. 接手入口

- 当前唯一状态源：[CURRENT-STATE.md](CURRENT-STATE.md)
- 阶段目标与验收：[roadmap.md](roadmap.md)
- P1 观测决策：[h700-p1-observation-decision-20261207.md](h700-p1-observation-decision-20261207.md)
- 替代 handoff 比较：[h700-alternative-handoff-feasibility-20261207.md](h700-alternative-handoff-feasibility-20261207.md)
- SPL 源码初审：[h700-spl-direct-boot-audit-20261207.md](h700-spl-direct-boot-audit-20261207.md)
- 文档更新规范：[DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md)
