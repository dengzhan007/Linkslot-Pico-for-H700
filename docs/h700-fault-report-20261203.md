# AArch32 数据中止故障分类（host-only，2026-12-03）

**状态：** 进行中（host 预集成）。B 阶段"异常与故障日志"的第一块可测组件。
**位置：** `platform/h700/arch/h700_fault_report.{h,c}`、`platform/h700/arch/tests/h700_fault_report_test.c`、`scripts/test-h700-fault-report.sh`。

## 1. 编码范围严格复用已审查的表

分类器只编码 `h700_data_abort_recovery.c` 里已经审查过的 FS 值：`0x01` 对齐、`0x03/0x06` 访问标志（段/页）、`0x05/0x07` 翻译（段/页）、`0x08` 同步外部中止、`0x09/0x0B` 域（段/页）、`0x0C/0x0E` 翻译表遍历 L1/L2 的外部中止、`0x0D/0x0F` 权限（段/页）、`0x19/0x1C/0x1E` 奇偶错误与遍历错误。

**表外一律 `UNKNOWN`**，包括 `0x00`、`0x02`、`0x04`、`0x0A`、`0x10`、`0x15`、`0x1F`。项目没有审查过的编码不做猜测——这一点有专门用例覆盖。

FS 的提取方式与既有代码一致：`FS = ((DFSR >> 6) & 0x10) | (DFSR & 0x0F)`（bit 10 与 bits[3:0]）。

## 2. 接口

- `h700_fault_classify_data(dfsr, &info)`：返回 `fs`、`cls`、`write`（DFSR.WnR）、`lpae`（DFSR.LPAE）。
- `h700_fault_class_name(cls)`：稳定名字，未审查编码返回 `"unknown"`。

**不做 IFSR**：指令中止需要自己审查过的映射，目前没有，所以不写。

## 3. host 证据

`sh scripts/test-h700-fault-report.sh`（CI 带 ASan/UBSan）3 个用例：15 个已审查编码逐个断言、7 个未审查编码必须 `UNKNOWN` 且名字为 `"unknown"`、WnR/LPAE 位与参数校验（NULL 输出返回 -1）。本地 TCC 通过。

## 4. 边界与下一步

- 不安装 VBAR、不映射向量页；没有恢复策略（故障即停放），也没有 IFSR 分类。
- 下一步：VBAR 安装与向量页映射属于 board bring-up，需要独立证据与授权；指令中止的映射要先单独审查。

## 5. 故障向量与诊断行（2026-12-03）

`h700_irq_entry.S` 现在有完整的 8 槽表：`reset/svc/hyp/fiq` 直接停放；`undef`、`prefetch abort`、`data abort` 进入故障入口；`IRQ` 进入中断入口。

| 槽 | 入口 | 行为 |
|---|---|---|
| undef | `h700_fault_undefined` | `kind=2`，fsr/far 置 0 |
| prefetch abort | `h700_fault_prefetch` | 读 IFSR(`c5,c0,1`)/IFAR(`c6,c0,2`)，`kind=1` |
| data abort | `h700_fault_data` | 读 DFSR(`c5,c0,0`)/DFAR(`c6,c0,0`)，`kind=0` |
| IRQ | `h700_irq_entry` | `bl h700_irq_bridge_dispatch`，返回经 SPSR |

三个故障入口都在保存 `r0-r3, r12, lr` 后调用 `h700_fault_bridge_report(kind, fsr, far)`，上报后 **`wfi` 停放**——没有恢复策略时不回到可能已损坏的现场。

诊断行格式：

```
H700_FAULT data translation-page write fsr=0x00000807 far=0x40001000
H700_FAULT prefetch unclassified fsr=0x00000005 far=0x4a000010
H700_FAULT undefined fsr=0x00000000 far=0x00000000
```

预取行的 `unclassified` 是刻意的：IFSR 还没有审查过的映射，不猜。

CI 断言（`scripts/test-h700-irq-vector.sh`）：五个入口符号存在；三处 `mrc` 分别读 DFSR/DFAR/IFSR；至少三条 `R_ARM_CALL → h700_fault_bridge_report` 重定位；寄存器保存；IRQ 以 `subs pc, lr, #0` 返回。桥接本身的分类与行格式由 host 回归覆盖。

## 6. 诊断行的 UART 落地（2026-12-03）

`platform/h700/runtime/h700_fault_uart.{h,c}` 把桥接的输出接到既有 inherited-state UART0 writer：`h700_fault_uart_install()` 注册 reporter，逐字节 `h700_uart0_putc_inherited()`；写入失败即停止该行，不重试、不配置任何寄存器。

host 回归 `platform/h700/runtime/tests/h700_fault_uart_test.c` 用 `H700_UART0_HOST_TEST` 把 MMIO 换成两个钩子（`USR` 恒报 `TFNF`，`THR` 写入被捕获），断言捕获到的字节流**逐字节等于**：

```
H700_FAULT data translation-page write fsr=0x00000807 far=0x40001000
```

并断言卸载 reporter 后不再写任何字节。

这让"故障 → 分类 → 一行诊断 → UART"在 host 上完整闭环；仍未包含的是真实 UART 时序（轮询上限、FIFO 背压）与向量页安装。

## 7. VBAR 安装契约（2026-12-03）

`platform/h700/arch/h700_vector_base.{h,c}` 把"装向量表"这一步单独隔离出来：

- `h700_vector_base_install(base)`：VBAR 的 bits[4:0] 是 RES0，所以要求 base 非零且 **32 字节对齐**；不满足返回 `EINVAL`，AArch32 上满足后才写 `mcr p15, 0, rX, c12, c0, 0`，其他目标返回 `ENOTSUP`（契约与对齐规则因此可以在 host 上测试）。
- `h700_vector_base_read()`：AArch32 读回 VBAR，其他目标返回 0。

**没有任何启动路径调用它**：向量页必须先被映射、且 board bring-up 单独批准。CI 在 freestanding 作业里断言 AArch32 目标确实生成 `mcr/mrc p15, ..., c12, c0, 0`，并用 host 用例锁定零基址/未对齐基址的拒绝行为。