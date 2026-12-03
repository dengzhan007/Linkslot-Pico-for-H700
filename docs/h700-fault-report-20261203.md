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

- 只做分类，不做打印、不读寄存器、不接异常向量：`h700_irq_entry.S` 目前只接 IRQ 槽，abort/undef 仍是 `wfi` 停放。
- 下一步：把 abort 槽接到 C 处理器，读 DFSR/DFAR 后调用本分类器输出一行诊断；这需要扩展向量表与新增一段 AArch32 保存/恢复代码。