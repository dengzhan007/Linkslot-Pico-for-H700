# H700 direct-SPL P1 早期栈上界 — 独立复核（2026-12-09）

只读复核：未修改源码、构建脚本、workflow、分支或设备镜像；未写 TF 卡、未访问 MMIO、未执行任何固件或 payload。全部证据来自 CI 产物中的 ELF、`.su`、linker map 与反汇编，以及独立编写的 ELF64/AArch64 解析器（不复用仓库内 `tools/audit-h700-spl-*.py`）。

复核对象：`dengzhan007/Linkslot-Pico-for-H700`，分支 `porting/linkslot-1.0.45-feasibility`（复核时 `origin` HEAD `2309fe5d`），对照文档 `docs/h700-p1-spl-early-stack-bound-20261209.md`。

## 0. 结论速览

| 项目 | 文档值 | 复核结果 | 判定 |
|---|---:|---|---|
| A. SD/MMC 超时恢复路径 | 1024 B | 1024 B | 复现 |
| B. checkpoint 写超时普通路径 | 960 B | 960 B | 复现 |
| C. schedule 告警与外层 printf 嵌套 | 1216 B | 1216 B（schedule→告警 printf 入口）；**高水位 1248 B** | 部分修正 |
| D. `cyclic_register` 位置 | `0x28a0c`，注册后立即返回 | 一致（`0x28a0c bl`，`0x28a14 b 0x28658`） | 复现 |
| E. ERET 活跃帧 / SP | 208 B / `0x507f0` | 208 B / `0x507f0` | 复现 |
| F. 1216 B 路径最低 SP | `0x50400` | 1216→`0x50400`；按 1248 B 修正为 `0x503e0` | 修正 |
| 第 4 项 回调行为与 5 ms 可证明性 | 无循环/MMIO，5 ms 不可证明 | 一致 | 复现 |
| 第 5 项 非返回与不可达性 | 无 RET、WFI 退出，relocate/board_init_r 不可达 | 一致（RET=0，WFI=11） | 复现 |
| 是否存在 >1216 B 的路径 | 未识别 | **存在：1248 B**（同一路径内的 `_serial_putc` 瞬态帧） | 修正 |

## 1. 产物身份

artifact `16245436707`（workflow run `48220501916`，conclusion `success`，head `8248b8aa…`）解包后：

| 文件 | 字节 | SHA-256 | 对照 |
|---|---:|---|---|
| `spl.bin` | 49,152 | `808c15da…0b53c999` | 一致 |
| `u-boot-spl`（ELF） | 916,416 | `bf36cf9e…d64436d1` | 一致 |
| `u-boot-spl.map` | 261,104 | `c025fcf5…3b42c54f` | 一致 |

`.su` 共 133 个（111 个 SPL + 22 个 P4 shim），SPL `.su` 记录 1,047 条。本文所有栈帧值均取自与本 ELF 同批次的 `.su`，并用该 ELF 的序言（`stp x29,x30,[sp,#-N]!` / `sub sp,sp,#N`）逐一核对。

段布局：`.text` `[0x20060,0x2a248)`，`.rodata` 起始 `0x2a248`，`.bss` `[0x30000,0x306c0)`。ELF 虚拟地址到文件偏移为 `VA-0x10000`（已用 `0x2a248→0x1a248`、`0x20460→0x10460` 校准）。

## 2. 判定规则（本次复核口径）

1. 仅当调用点指令为 `bl` 且被调函数尚未返回时，被调帧计入；`b` 尾调用必须确认调用者已在 `b` 之前恢复栈帧。
2. `br` 间接尾分发（如 `mmc_send_cmd`、`serial_putc`）按 0 帧处理，但必须确认栈指针已恢复。
3. `.su` 的 `static` 帧值只在函数序言实际分配时计入（例如 `mmc_startup_v4.constprop.0` 的 608 B 对 SD 不成立）。
4. 高水位口径：任一时刻存活帧之和，包含输出字符时短暂存活的串口包装帧。

## 3. 逐项核对

### A. SD/MMC 超时恢复路径 = 1024 B —— 复现

| 函数 | 帧 | 证据 |
|---|---:|---|
| `board_init_f` | 32 | `0x20460 a9be7bfd`（`stp x29,x30,[sp,#-0x20]!`）；`0x20534 bl baseos_early_mmc` |
| `baseos_early_mmc` | 64 | `0x23488 a9bc7bfd`；`0x234c0 bl mmc_init` |
| `mmc_init` | 320 | `.su` 320；`0x285f4 bl sd_get_capabilities` |
| `sd_get_capabilities` | 448 | `.su` 448；`0x27560/0x27588/0x27650 bl mmc_send_cmd` |
| `mmc_send_cmd` | 0 | 0 帧，`br` 到 `mmc->cfg->ops->send_cmd` |
| `sunxi_mmc_send_cmd_legacy` | 96 | `.su` 96；`sunxi_mmc_ops@0x2a278` 解析 |
| `mmc_update_clk` | 32 | `0x29af8 bl`（超时分支：`0x29ae0` 写复位位后调用） |
| `get_timer` | 32 | `0x295f8..0x2960c`：`0x2960c bl get_timer`，`get_timer` 序言 `a9be7bfd`+`stp x19,x20` |
| `get_ticks` | 0 | `0x23ec4`：`dsb / mrs / str / ret`，无栈分配 |

合计 **1024 B**。`get_ticks` 的 16 B `.su` 记录属未被链接的 `lib/time.c` 实现，未计入。

不纳入的旁支：`mmc_get_op_cond` 帧为 112 B（`.su`），其最深路径 688 B；`mmc_startup_v4.constprop.0` 的 608 B `.su` 与 `sub sp,#0x270`（`0x27cec`）仅在 `0x27ce8` 判定非 SD 后可达，SD 分支在 `0x27f2c` 提前返回，故排除。

### B. checkpoint 写超时普通路径 = 960 B —— 复现

| 函数 | 帧 | 证据 |
|---|---:|---|
| `board_init_f` + `baseos_early_mmc` + `baseos_vendor_handoff` | 32+64+112 | `0x23d5c/0x23dac bl baseos_checkpoint`（在 `0x23cb0 bl sunxi_board_init` 返回之后，故不含 `sunxi_board_init` 的 32 B） |
| `baseos_checkpoint` | 48 | `0x233c0 a9bd7bfd`（`[sp,#-0x30]!`） |
| `mmc_bwrite` | 176 | `0x2921c bl mmc_poll_for_busy`（`bl`，帧仍存活） |
| `mmc_poll_for_busy` | 64 | `0x278f0 bl printf`，序言至 `0x278c0` 才恢复 |
| `printf` / `_vprintf` | 176+144 | `.su` 176/144 |
| `schedule` | 80 | `0x25630 a9bb7bfd`（`[sp,#-0x50]!`），入口在列表/运行标志检查之后 |
| `mmc_cyclic_cd_poll` + `mmc_getcd` | 32+32 | `0x28de4 bl mmc_getcd`；`0x27fc8` 帧 32 |

合计 **960 B**。成立条件：handoff 状态位非零且 EL3/模式检查通过；`mmc_bwrite` 的 1000 ms 轮询超时（`0x29218 movz w1,#1000`）；回调耗时 <5000 µs（不触发告警打印）。

关键复核点：超时格式串 `0x2aeee` = `Timeout waiting card ready`，共 26 个字符，**末字节 `0x0a` 位于 `0x2af08`**，因此该 `printf` 确实会经 `ns16550_putc` 进入 `schedule`，外层 `printf/_vprintf` 同时存活。

### C. schedule 告警嵌套 = 1216 B —— 数值复现，但 1216 不是高水位

`schedule`（`0x2561c`）复核：

- 入口守卫：`0x2561c cbz x18`、`0x25620 ldr x1,[x18,#0x120]`（`cyclic_list`）、`0x25624 cbz`、`0x2562c tbnz`（`GD_FLG_SCHED_RUNNING`）→ 均在 `0x25724` 直接 `ret`，**序言 `0x25630` 尚未执行**。
- 计时：`0x25654 bl get_timer_us`（开始）→ `0x2569c blr x1`（回调）→ `0x256a4 bl get_timer_us`（结束）→ `0x256c8` 与 `w24=5000`（`0x25670 movz w24,#5000`）比较；`0x256cc b.ls` 跳过打印，即 **delta > 5000 µs 才打印**。
- 告警打印：`0x256f4 bl printf`，格式串 `0x2ae1a` = `cyclic function %s took too long: %lldus vs %dus max`，末字节同样为 `0x0a`。打印发生于回调 `blr` 返回之后，故回调的 64 B 不与告警帧共存。
- 重入：告警串的 LF 会再次进入 `schedule`，但 `GD_FLG_SCHED_RUNNING`（`0x25650` 置位）在 `0x2562c` 即拦截，不会第二次分配 80 B。

因此 `schedule` 内部 `printf` 与外层 `printf/_vprintf` **确实同时存活**，数值为：

`32 + 64 + 112 + 48 + 176 + 64 + 176 + 144 + 80 + 176 + 144 = 1216 B`

但这是“告警 `printf` 入口”的快照。告警输出每个字符时，`putc → serial_putc → _serial_putc` 链中 `_serial_putc` 的 32 B 帧在 `bl ns16550_putc('\r')`（`0x29e80`）期间仍然存活（序言 `0x29e50`，恢复在 `0x29e8c..0x29e90`）。故高水位为：

`1216 + 32 = 1248 B`

`serial_putc` 的 32 B 不计入：它在 `0x29e14..0x29e20` 先恢复再 `br x16` 进入驱动回调。

### D. `mmc_init` 注册点与错误打印 —— 一致

- 唯一注册点：`0x28a0c bl cyclic_register`（回调 `mmc_cyclic_cd_poll`），紧接着 `0x28a10 mov w20,#0`、`0x28a14 b 0x28658`（直接进尾声返回）。
- 注册前的打印：`0x28638 printf`（SD 初始化失败分支）。
- `0x28b6c`、`0x28c80` 两个 `printf` 地址虽大于 `0x28a0c`，但属 `0x28784` 决策子树（`0x28a1c`、`0x28a24` 均为 `b 0x28784`），不是 `0x28a0c` 的顺序后继；不存在“先注册、后打印”的路径。
- 因此注册前错误打印路径的 `schedule` 必在 `0x25620` 因链表空返回，不分配 80 B，也不执行回调。

### E. direct ERET 活跃帧 = 208 B，SP = `0x507f0` —— 复现

- `0x23dd0 bl baseos_direct_handoff`（`0x23c38` 仅 4 B：`b 0x23c3c`，0 帧）。
- `h700_el3_enter_a32`（`0x23c3c`，36 B）：写 `VBAR_EL1/SCR_EL3/SPSR_EL3/ELR_EL3`，`dsb`，`0x23c5c eret`，无栈分配。
- ERET 时存活：`board_init_f` 32 + `baseos_early_mmc` 64 + `baseos_vendor_handoff` 112 = **208 B**。
- 早栈顶：`board_init_f_alloc_reserve`（`0x250d8`）`movn x1,#0x2137`（= −8504）→ `0x52a00 − 0x2138 = 0x508c8`，`and #~0xf` → **`0x508c0`**。
- 故 SP = `0x508c0 − 0xd0 = 0x507f0`。

### F. 1216 B 路径最低 SP —— 数值正确，需随 C 修正

- `0x508c0 − 0x4c0 = 0x50400`（1216 B）算术正确。
- 按高水位 1248 B（`0x4e0`）修正后为 **`0x503e0`**。

### 第 4 项：cyclic 回调行为与 5 ms 可证明性

- `mmc_cyclic_cd_poll`（`0x28dc8`，帧 32）：`0x28de4 bl mmc_getcd`；返回 0 才走 `0x28df0 bl mmc_deinit` 并清标志，否则直接返回。无循环、无 MMIO、无延时调用。
- `mmc_getcd`（`0x27fc8`，帧 32）：`0x27fd8 bl board_mmc_getcd`（`0x273b4`：`mov w0,#-1; ret`）；随后取 `ops->getcd`（`+0x18`），该槽为 NULL（`sunxi_mmc_ops@0x2a278`），`0x28004 mov w0,#1` 返回“卡在位”。故 `mmc_deinit` 分支不成立。
- 5 ms 上界**无法从代码证明**：`spl.config` 中 `# CONFIG_IRQ is not set`、`# CONFIG_ARMV8_SPL_EXCEPTION_VECTORS is not set`；`0x201d8 msr daifclr,#4` 只解除异步异常（A 位）屏蔽，IRQ/FIQ 继承状态未知。回调本身约十余条指令，正常执行不可能达到 5 ms，但缺少“无抢占/无异常插入”的形式化依据。结论：保持条件路径，不能升级为无条件界。

### 第 5 项：非返回与不可达性

- `baseos_early_mmc`（`0x23488`，844 B）内 **RET 计数 = 0**，WFI = 11；`0x236d4 bl baseos_vendor_handoff` 之后即 `0x236d8 wfi` + `b 0x236d8` 自循环。
- handoff 分支不返回，故 `0x23700/0x23744` 两处 `baseos_checkpoint` 只存在于 handoff 状态位为 0 的分支（`0x236f4 cbnz` → `0x2373c`），该分支随后调用 `sunxi_dram_init`（`0x23750`）。
- `spl_relocate_stack_gd` 与 `board_init_r` 仅由 `_main`（`0x23f84`、`0x23fc4`）调用；`board_init_f` 无 RET（RET 计数 = 0，因其调用的 `baseos_early_mmc` 不返回），`_main` 中该顺序后继不可达。

## 4. 已量化路径总表

| # | 路径 | 组成（B） | 合计 | 性质 |
|---|---|---|---:|---|
| 1 | SD 初始化命令等待 | 32+64+320+448+96+32(`get_timer`) | 992 | 无条件（轮询循环内） |
| 2 | SD 超时恢复（A） | 992+32(`mmc_update_clk`)+32(`get_timer`) | **1024** | 条件：命令超时 |
| 3 | checkpoint 写超时（B） | 32+64+112+48+176+64+176+144+80+32+32 | **960** | 条件：handoff 使能 + 写超时 |
| 4 | 同上 + 告警打印（C） | 3 中回调 64 → 176+144 | **1216**（入口） / **1248**（高水位） | 条件：另需回调 >5 ms |
| 5 | 早期 checkpoint 写超时（handoff 未使能） | 96+48+176+64+176+144+80+64 | 880 / 1136 | 条件：写超时 |
| 6 | checkpoint 写 + `udelay` + 告警 | 496+48+80+176+144 | 944 | 条件 |
| 7 | TOC 读错误打印 | 208+144+176+144+80+64 | 816 | 条件 |
| 8 | DRAM `panic` + 告警 | 352+144+96+144+80+176+144 | 1136 | 条件（且格式串 LF 未逐字确认） |
| 9 | DRAM `udelay` + 告警 | 752−64+176+144 | 1008 | 条件 |
| 10 | TWI/PMIC 正常路径 | 208+32+32+48+96+48+48+48+80+64 | 704 | 条件 |
| 11 | 注册前 `mmc_init` 错误打印 | 32+64+320+176+144+32(`_serial_putc`) | **768** | 条件（链表空，无 schedule 帧） |
| 12 | 注册前 `mmc_set_ios→set_mod_clk` 打印 | 32+64+320+48+48+176+144+32 | **864** | 条件（同上） |

## 5. 是否存在超过 1216 B 的路径

**是，但只超出 32 B，且与 1216 B 是同一路径。**

- 1,216 B 是 `schedule` 进入告警 `printf` 时的帧和；告警文本逐字符输出时，`_serial_putc` 的 32 B 帧在 `bl ns16550_putc` 期间存活，峰值 **1,248 B**（SP `0x503e0`）。
- 除该瞬态帧外，逐一检查的候选（DRAM panic 1136、TWI 704/992、早期 checkpoint 880/1136、TOC 读 816、注册前打印 768/864、`mmc_get_op_cond` 链 688）**均不超过 1216 B**。
- 未发现第二个 `cyclic_register`，也未发现 handoff 内更深的外层帧：四个 checkpoint 调用点（`0x23ca0/0x23cdc/0x23d5c/0x23dac`）均直接位于 `baseos_vendor_handoff` 帧内（`0x23ca0` 在 `sunxi_board_init` 之前，其余在其之后）。
- 因此：**1,024 B 是除告警嵌套外的最大可达路径（SD 初始化/超时恢复骨架）；1,248 B 是最大已识别条件路径（高水位口径）。**

## 6. 具体纠正建议

1. **把 1,216 B 标注为“schedule 入口快照”，或把界值改为 1,248 B。** 高水位应计入告警输出期间的 `_serial_putc` 32 B（`0x29e50` 序言，`0x29e80 bl ns16550_putc('\r')`，`0x29e8c..0x29e90` 才恢复）。相应地把 F 项的 SP 改为 `0x503e0`（若保留 1,216 口径则保留 `0x50400`，但需注明口径）。
2. **修正 800 B / 896 B 两处 +32 B 重复计数。** `serial_putc` 的 32 B 在 `0x29e14..0x29e20` 已恢复后才 `br x16`，与 `_serial_putc`（32 B）从不同时存活。注册前 `mmc_init` 错误打印应为 **768 B**，`mmc_set_ios→set_mod_clk` 打印应为 **864 B**。
3. **修正“告警格式串无换行”的表述。** `0x2ae1a` 末字节为 `0x0a`，确实含 LF；“不产生第二个 scheduler 帧”的正确依据是 `GD_FLG_SCHED_RUNNING` 在 `0x2562c` 的入口拦截（`tbnz → 0x25724 ret`），而非格式串无 LF。结论不变，依据需替换。
4. **术语建议：** “1,024 B 是最大无条件路径”宜改为“最大可达错误恢复路径（命令超时分支，`0x29af8`）”；其轮询等待骨架为 992 B，二者相差一个 `mmc_update_clk` 帧。
5. **保留但补注：** 早期（handoff 未使能）分支的 checkpoint 写超时路径为 880 B / 含告警 1,136 B，可与 B/C 并列，用来说明最大条件路径只在 handoff 深度出现。

## 7. 未验证项与不可静态证明项

- 5,000 µs 判定不可形式化证明（IRQ 未配置、无异常向量、DAIF 继承状态未知）；1,248 B 路径仍属条件路径。
- 文档中 DRAM `panic` 路径的 1,136 B 依赖 panic 格式串含 LF；本次未逐字确认该格式串，数值按文档口径引用。
- `mmc_bwrite` 超时的 1000 ms 循环次数与真实卡行为相关，属运行时属性，未在实机验证。
- 未覆盖异常/SError 异步栈、替代 stdio 配置、eMMC/MMC profile 与被破坏的回调状态。
- 本文为静态路径和，不是实测高水位，也不是安全栈容量。

## 8. 复现要点

- 产物：artifact `16245436707`（run `48220501916`），三份哈希见第 1 节。
- 工具：自写 `ElfScan.exe`（符号/调用边/间接边，输出 `scan2.json`）与 `ElfQuery.exe`（按 VA 反汇编）；`ElfScan` 解析 ELF64 symtab 与 AArch64 `bl/b/blr/br`，`ElfQuery` 直接按段映射 `VA-0x10000` 读取。
- `.su` 与 ELF 同批配对；帧值以序言指令复核（`a9be7bfd`=32、`a9bc7bfd`=64、`a9bd7bfd`=48、`a9bb7bfd`=80）。
