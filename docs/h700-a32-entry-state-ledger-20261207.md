# H700 直启 AArch32 入口状态 ledger（2026-12-07）

**范围：** SPL 直接 `ERET` 到非安全 AArch32 EL1/SVC 时的初始状态清单。  
**性质：** host/source 契约；无实机观测。所有“未证明”项保持 UNKNOWN，不得据寄存器命名推断。

入口数值已固定：`SCR_EL3=0x31`（NS=1、RW=0、RES1[5:4]=1、EA/IRQ/FIQ=0）、`SPSR_EL3=0x1d3`（SVC、A/I/F masked）、`ELR_EL3=entry`。CPU 身份为 MIDR `0x410fd034`（Cortex-A53 r0p4，见 `reports/rg34xx-inventory-20261202/cpuinfo.txt`）。

## 1. 状态表

| 状态 | 直启进入时的已知情况 | 来源 | 入口契约的处理 | A 阶段是否依赖 |
|---|---|---|---|---|
| 当前异常级别 | SPL 在 EL3 运行；`ERET` 后应为 EL1 | SPL 源码检查 `CurrentEL==EL3`；ERET 语义未实机验证 | 由 stub 程序 `SPSR/ELR/SCR` 后 `ERET` | 是，但只能到“按架构语义应为 EL1” |
| 安全态 / 执行态 | 目标 NS AArch32 | 既有 BL33 观测均为 NS；`SCR.RW=0` | `SCR_EL3=0x31`、`SPSR=0x1d3` | 是 |
| `SCTLR_EL1`（MMU/D-cache/I-cache） | **UNKNOWN**：SPL 未建立 | 无直启路径证据 | `h700_a32_prologue.S` 先 `ICIALLU`，再清 M/C/I，`dsb/isb` | 是；不继承任何上游值 |
| `VBAR_EL1` / AArch32 向量 | **UNKNOWN**，BL31 路径曾为 0 | 历史记录 `VBAR_EL1=0` | prologue 在进入 C 前写入镜像内 `.vectors`（32 B 对齐） | 是 |
| SVC banked SP / 栈 | **UNKNOWN**，SPL 不保证 | 无 | prologue 装 `h700_a32_stack_top`；要求 8 B 对齐且在槽内 | 是 |
| `CPACR` / FP / NEON | **UNKNOWN** | 无 | A 阶段不使用 FP；C 侧须以 soft-float 构建，禁止依赖 CPACR | 否（A 阶段） |
| Generic Timer（`CNTKCTL` 等） | **UNKNOWN** | 无 | A 阶段不访问；中断屏蔽 | 否（A 阶段） |
| GIC distributor / CPU interface | BL31 被跳过后无初始化 | 无 | A 阶段保持 IRQ/FIQ 屏蔽且不访问 GIC | 否（A 阶段） |
| Watchdog | SPL 在 handoff 前写 `0x14af` | `native-boot.c:292`、`vendor-handoff.c:92` | 不重复写；reload owner 与预算待定 | 未决 |
| 通用寄存器 / 参数 ABI | 无 SPL→payload 约定 | 无 | prologue 只使用 `r0-r3`/`sp`，C 入口无参数 | 是（最小 ABI） |
| 指令缓存同步 | prologue 自己关 I-cache，需清 stale lines | 架构要求 | `ICIALLU; DSB; ISB` 在 `SCTLR.I` 清零之前 | 是 |

## 2. 入口顺序契约

`platform/h700/boot/shim/h700_a32_prologue.S`（候选，不进入生产构建）：

1. `cpsid if` — 不信任继承 CPSR；
2. 装 SP；
3. `ICIALLU; DSB; ISB`；
4. 读 `SCTLR`，清 `M|C|I`，写回，`DSB; ISB`；
5. 写 `VBAR` 指向镜像内向量表，`ISB`；
6. 清 `.bss`；
7. `DSB; ISB` 后 `bl h700_shim_main`。

prologue 内**没有任何 UART/MMIO 访问**；首个字符由 C 在状态建立后输出。异常向量在进入 C 前已有效，任何早 fault 停在 `wfi` 循环，不依赖继承的 handler。

`scripts/check-h700-a32-prologue.py` 对汇编产物做机器码判定：首指令必须是 `cpsid if`；SP 先于任何栈访问/调用；`ICIALLU` 先于 SCTLR 写；SCTLR 掩码必须覆盖 `M|C|I`；SCTLR/VBAR 后必须有 barrier；`.bss` 清零先于调用；文本中不得出现 UART 字面量。

## 3. 与生产入口的关系

既有 `h700_shim_start.S`（`E` marker 先于 SP/SCTLR/VBAR）保留为 BL31 交接路径的历史入口，已有硅片证据只适用于该路径。直启路径未经实机验证前不替换它；两者不得混用。若后续实机验证通过，再把 prologue 合入生产入口并同步旧 marker 文档。

## 4. 未闭合项

- `ERET` 后实际 EL/NS 状态仍需实机或支持 EL3 状态寄存器的模型；
- 栈范围/对齐由链接脚本保证，尚未纳入机械检查；
- watchdog reload owner、GIC/timer bring-up 属 B 阶段；
- FP/NEON 使用策略需在 C 构建参数中固定并校验。
