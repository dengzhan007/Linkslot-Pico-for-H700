# H700 pre-BL33 只读入口状态快照设计（2026-12-08）

**状态：** host-only ABI 可行性验证；未接入 production SPL/P4 shim，未执行设备操作。

## 1. 要回答的问题

当前 direct-SPL 的 EL3→AArch32 handoff 不设置 `SCTLR_EL1`、`TTBR0/1_EL1`、`TCR_EL1` 或 `MAIR_EL1`。P4 shim 的第一笔 UART0 MMIO 又早于它自己的 SCTLR M/C 清除。因此，要得到可信的入口状态，采样点必须在 EL3、紧邻 `ERET` 之前，而不能拿 Linux 启动后的 `/dev/mem` 读数代替。

## 2. 只读采样寄存器与传输 ABI

新增的独立样例 `platform/h700/boot/diag/h700_el3_entry_snapshot.S` 对五个 EL1&0 地址转换/控制寄存器执行 `MRS`：

| AArch32 SVC 接收寄存器 | 采样内容 | 说明 |
|---|---|---|
| `r4` | `SCTLR_EL1[31:0]` | 包括 M/C/I 等 EL1 控制位；AArch32 SCTLR 对应其低 32 位 |
| `r5:r6` | `TTBR0_EL1[31:0] / [63:32]` | 完整 64 位 TTBR0 |
| `r7:r8` | `TTBR1_EL1[31:0] / [63:32]` | 完整 64 位 TTBR1 |
| `r9:r10` | `TCR_EL1[31:0] / [63:32]` | 完整 64 位 TCR |
| `r11:r12` | `MAIR_EL1[31:0] / [63:32]` | 完整 64 位 MAIR |

EL3 `MRS` 将 64 位值拆为两个 32 位 word，再分别交给 `x4-x12`。AArch32 视图使用 AArch64 通用寄存器低 32 位；因此这九个 word 可经 ERET 到达 SVC 的 `r4-r12`。Arm 文档说明 AArch32 通用寄存器映射到 AArch64 通用寄存器的低位，并且 `SCTLR_EL1` 的 `MRS` 在 EL3 有定义。参考：[Armv8-A 64-bit architecture overview](https://support.arm.com/documentation/100961/1107-00/Armv8-A-Foundation-Platform-Introduction/Armv8-64-bit-architecture-overview?lang=en)、[SCTLR_EL1 register access](https://support.arm.com/documentation/ddi0601/2026-09/AArch64-Registers/SCTLR-EL1--System-Control-Register--EL1-)。

该样例先设置与 production 路线相同的 `VBAR_EL1` 和 `SCR_EL3=0x31`，执行 `ISB`，然后采样寄存器，最后设置 `SPSR_EL3=0x1d3`、`ELR_EL3=x0` 并 ERET。它不执行 `LDR/STR`、不访问 MMIO、不写入被采样的 SCTLR/TTBR/TCR/MAIR，也不执行 SMC/HVC。`VBAR_EL1` 写入与 SCR/SPSR/ELR 写入属于既有 handoff 控制流，不是数据采样副作用。

## 3. 与当前 active P4 shim 的兼容性证据

当前 active shim 的身份仍以 direct SPL build audit #125 / run [47990149265](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47990149265) 的 binding manifest 为准；P4 raw SHA-256 为 `09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1`。对应 P4 shim ELF 来自 build audit #115 / run [47983262190](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47983262190)，SHA-256 `9f14b38642637cd05e3076fd0279c63f37ae7be6a4fbfb56026a84ea130b1b97`。

对该 ELF 的 `h700_shim_reset` 反汇编显示，从入口到 `bl h700_shim_main` 之前，代码使用 `r0-r3`、SP 和 LR；`h700_shim_early_putc` 只使用 `r0-r2` 与 LR。**`r4-r12` 在进入第一个 C 函数前没有被写入**，因此上述九个 word 在当前启动汇编路径中有可保留的寄存器窗口。当前序列仍然先发 `E`、再设 SP、清 SCTLR.M/C；若要记录快照，必须在 SCTLR 清除后、第一次进入 C 前将 `r4-r12` 存入当前 P4 stack，再由诊断输出路径读取。该栈记录占 36 B；这不是新的 DRAM scratch 区。

## 4. 限制：ABI 样例不是可运行的观测器

- 新增样例是单独汇编对象，不链接到当前 SPL、TOC 或 P4 shim；它只证明寄存器采样与跨 ERET 传递的编译/编码契约。
- 当前代码尚未把九个 word 输出到 UART，也未选择最终记录格式。若采用 stack record，需要在 SCTLR.M/C 清除后写入，且必须先核算诊断路径的实际栈增量。
- 若仍保留最早的 `E` UART marker，采样数据只有在该次 UART 访问成功、后续 shim 继续执行时才可输出；它不能证明首笔 MMIO 本身安全。可替代的观察方式是在 EL3 使用 SPL 已有串口输出路径打印采样值，但需先审查该调用点的 console 初始化与代码尺寸。
- 不能用这些寄存器读数单独证明 CPU1–CPU3 状态、secure-world 访问、DMA/IOMMU、其他 bus master、物理 owner 或 cache clean/invalidate 状态。采样点只回答 CPU0 即将进入的 EL1 translation/control register 值。
- 本轮没有修改 `h700_a32_entry.S`、`h700_spl_direct_handoff.c`、active P4 shim、TOC package 或 production build flags。

## 5. 可重复 host 验证

- 样例：`platform/h700/boot/diag/h700_el3_entry_snapshot.S`。
- 测试：`tools/test-h700-entry-snapshot-abi.py` 编译为 AArch64 ELF object，检查完整反汇编与预期指令序列完全一致；并用高低半部不同的 64 位样本检查九个 32 位 word 的拆分顺序。
- Workflow：`H700 pre-BL33 entry snapshot ABI`；只运行 clang/llvm-objdump host 检查，不构建或修改可启动镜像。

## 6. 结论与停止条件

**结论：** 已证明一种不需要在 EL3 采样时读写 DRAM 或 MMIO 的寄存器传输 ABI；当前 active P4 启动汇编在首次 C 调用前保留 `r4-r12`，因此存在将该快照交给诊断代码的窗口。**尚未形成可打印的 probe，也没有设备观察。**

下一项 host-only 工作应比较两种输出路径的代码尺寸和栈开销：SPL EL3 侧在 ERET 前用既有 console 输出，或 P4 A32 在清 M/C 后用 stack record 输出。停止条件是产出明确、可编译、无新增设备寄存器写入的诊断构建，并证明不会超出 32 KiB BL33 slot；在此之前不替换当前 handoff，不做实机启动或 payload execution。

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                         = disabled
```

