# H700 candidate direct-SPL EL1 entry / MMU / cache audit（2026-12-08；2026-12-09 mixed-mode scope correction）

**范围：** 当前 direct-SPL handoff 与实际装入 TOC 的 P4 shim；仅审查 hash-pinned host ELF / binding manifest，不访问设备。

## 1. 精确构建身份

- Direct SPL build audit #125 / run [47990149265](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47990149265) @ `65252e93563577a2706b84fb4a2cba3386191d59` success；artifact `16136422188`。Final SPL ELF SHA-256：`357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`。
- P4 shim build audit #115 / run [47983262190](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47983262190) @ `c548257e8ed092da811e69ae9ebae41caaba0d6d` success；artifact `16133333817`。Shim ELF SHA-256：`9f14b38642637cd05e3076fd0279c63f37ae7be6a4fbfb56026a84ea130b1b97`；32 KiB raw SHA-256：`09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1`。
- #125 的 `binding-manifest.json` 将 `shim_elf` / `shim_raw` 绑定到上述 P4 shim SHA；因此本审计查看的是同一份被当前 direct-SPL 包装并装入 TOC 的 shim，不是另一份未绑定的工作区文件。

## 2. EL3 → AArch32 handoff 做了什么

`h700_el3_enter_a32` 位于 final SPL ELF `0x23c3c`。反汇编顺序为：

```asm
msr VBAR_EL1, x1
mov x2, #0x31
msr SCR_EL3, x2
mov x2, #0x1d3
msr SPSR_EL3, x2
msr ELR_EL3, x0
dsb sy
isb
eret
```

该 stub 设置 exception vector base、Non-secure AArch32 返回状态与入口地址；**不设置 `SCTLR_EL1`、`TTBR0/1`、`TCR` 或 `MAIR`，不安装 EL1 translation tables，也不执行 cache/TLB maintenance。** 因而 direct ERET 进入 AArch32 EL1 时的 MMU/cache/内存属性状态不是由该 handoff 明确建立的。

## 3. Active P4 shim 的首批指令顺序

`h700_shim_reset` 位于 `0x4a001020`。来自绑定 ELF 的完整关键序列：

| PC | 指令 / 操作 | 含义 |
|---:|---|---|
| `0x4a001020` | `mov r1, #0x05000000` | UART0 基址 |
| `0x4a001024` | `ldr r2, [r1, #0x7c]` | 首次 UART0 LSR 读取 / polling |
| `0x4a001028` | `tst r2, #2` | 等待 TX FIFO 可写 |
| `0x4a001030` | `mov r0, #69` | ASCII `E` |
| `0x4a001034` | `str r0, [r1]` | 首次 UART0 数据写入 |
| `0x4a00103c` | `mrc p15, 0, r0, c1, c0, 0` | 读取 AArch32 SCTLR |
| `0x4a001040` | `bic r0, r0, #5` | 清 `SCTLR.M` bit 0 与 `SCTLR.C` bit 2 |
| `0x4a001044` | `mcr p15, 0, r0, c1, c0, 0` | 写回 SCTLR |
| `0x4a001048` | `isb sy` | 指令同步屏障 |
| `0x4a001058` | `mcr p15, 0, r3, c12, c0, 0` | 设置本 shim 的 VBAR |

关键事实：**第一笔 UART0 读取/写入发生在 shim 读取并清除 SCTLR.M/C 之前。** 所以 `E` 标记的成功与否依赖 ERET 时继承的地址转换/访问权限/设备映射状态；后续清除 M/C 不能追溯性地证明这笔 MMIO 安全。

## 4. Cache/TLB 指令检查

- Active P4 shim ELF 的完整 `llvm-objdump -d --no-show-raw-insn` 反汇编共 4,029 条指令；SCTLR 仅有上述一条 MRC 与一条 MCR，另有一条 VBAR MCR。
- 整份 P4 shim 未检出 CP15 `c7` MRC/MCR 编码，也未检出 `DC` / `IC` / `TLBI` 指令；没有 clean、invalidate 或 TLB maintenance 序列。SCTLR 清位掩码 `#5` 不触及 I-cache enable bit。
- 对同一 run #125 的 final SPL ELF，**primary A64 CPU0 reachable path** 未检出 `SCTLR_EL3` / `TTBR` / `TCR` / `MAIR` system-register read/write，也未检出 `DC` / `IC` / `TLBI` 或 CP15 `c7` maintenance 指令。不能将此结论扩大为整个混合模式 ELF。
- 以上是精确 ELF 的静态指令结论，不是 live register snapshot；不能由“没有维护指令”反推缓存已经关闭或为空。
- 2026-12-09 对 direct-SPL audit #167 artifact 的二次解码发现：ELF A64 mapping 中 `0x20068–0x20164` 被标为 data，内部含 A32 SoC Boot0/FEL hook（`0x200e4`），读取 CP15 SCTLR/VBAR 并将 A32 context 保存到 `fel_stash`（`.data` VMA `0x2b110`）；随后按 SoC variant 选择 RVBAR MMIO `0x08100040` / `0x09010040` 指向 A64 entry `0x20060`，并写 `RMR_EL3=3` 请求 reset into AArch64。`return_to_fel` 使用该 stash 并通过 `RMR_EL3=2` 返回 A32 FEL。该 hook 不在 primary A64 CPU0 控制流中；其 A32 SCTLR 值不能作为 A64 `SCTLR_EL3` 值。U-Boot reset-entry contract 预期 A64 初始 M/C/I 关闭，但未直接读取。详见 [state-transfer timeline](h700-p1-direct-spl-state-transfer-20261209.md)。

## 5. 对 P2 / P1 状态的影响

- 2026-12-03 的旧 P2 SCTLR/cache 诊断属于 vendor-BL31 入口 profile。当前 direct-SPL 路线绕过 vendor BL31，不能继承旧入口读数或映射窗口结论。
- 2026-12-09 同路径 checkpoint31 snapshot 将候选 EL1 状态收敛为 `SCTLR_EL1.M/C/I=0`、`TCR_EL1=0`；candidate A64 path 与 ERET stub 在首笔 UART0 MMIO 前没有写入这些寄存器，因此首笔 UART 的 EL1 translation/cache 状态预期关闭。仍未证明的是 Non-secure UART0 bus permission / SPC/CCU attribution，以及 A32 Boot0/FEL context 在 RMR reset-to-A64 前的 cache/dirty-line 可见性；DRAM cacheability、owner 与缓存一致性也未闭合。
- shim 在首笔 UART 后清除 M/C，只表明后续路径尝试使用物理地址；不证明任何 DRAM 区间为 Normal-cacheable，也不证明该范围排他 owner 或其他 CPU / secure-world / DMA / bus master 已停止访问。
- 2026-12-08 对 `platform/h700/boot/shim/h700_shim_start.S` 的修改只纠正了过时注释，commit `c6c4e8fe91f8eddb5b1018592eddf956c6459c34`；未改变汇编指令。AArch32/AArch64 compile check #1049 / run `47991602743` success。

## 6. 结论与停止条件

本轮将 direct-SPL 的入口/MMU/cache 问题从旧 BL31 P2 结果中拆开。v2 checkpoint31 实测与无写入路径共同支持首笔 UART 前 EL1 M/C/I 与 TCR 关闭；但 Non-secure peripheral permission 未证明，A32 Boot0/FEL→A64 RMR 边界的缓存可见性、DRAM owner/cacheability、CPU1–CPU3 与 DMA 仍未闭合。**首笔 UART 的 EL1 translation/cache 子问题已收敛，但整体 P1 memory-owner gate 不关闭。**

当前不要求重复采集 EL1 snapshot：checkpoint31 值与 no-write path 已足以将首笔 UART 的 EL1 translation/cache 子问题收敛。只有未来代码改变、或某个具体 P1 决策确实依赖 ERET 指令边界值时，才单独设计可信 pre-BL33 只读观测点，并先证明记录通道不依赖未知 UART 映射；在独立审查与授权前不改活动 handoff、不启动 payload、不做 canary。现有 Linux-time `/dev/mem` 读数不能代替 ERET 入口快照。

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                         = disabled
```

未执行设备寄存器读取、MMIO 写入、实机启动、写卡或 payload execution。