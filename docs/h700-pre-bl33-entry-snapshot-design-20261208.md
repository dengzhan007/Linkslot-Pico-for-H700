# H700 pre-BL33 只读入口状态快照设计（2026-12-08）

**状态：** 已有两个独立的 host-only 采样/输出候选及 ELF 证据；未接入 production SPL/P4 shim，未执行设备操作。

## 1. 要回答的问题

当前 direct-SPL 的 EL3→AArch32 handoff 不设置 `SCTLR_EL1`、`TTBR0/1_EL1`、`TCR_EL1` 或 `MAIR_EL1`。P4 shim 的第一笔 UART0 MMIO 又早于它自己的 SCTLR M/C 清除。因此，要得到可信的入口状态，采样点必须在 EL3、紧邻 `ERET` 之前，而不能拿 Linux 启动后的 `/dev/mem` 读数代替。

## 2. 只读采样寄存器

在 EL3、设置既有 `SCR_EL3=0x31`（NS=1）之后，执行 `MRS` 读取五个将由 AArch32 EL1 使用的 64-bit system registers：

| 寄存器 | 采集内容 | 目的 |
|---|---|---|
| `SCTLR_EL1` | 完整 64-bit 值 | M/C/I 等控制状态 |
| `TTBR0_EL1` | 完整 64-bit 值 | lower VA translation base |
| `TTBR1_EL1` | 完整 64-bit 值 | upper VA translation base |
| `TCR_EL1` | 完整 64-bit 值 | translation regime / granule / address size |
| `MAIR_EL1` | 完整 64-bit 值 | memory attribute encodings |

AArch64 下，`TTBR0_EL1` / `TTBR1_EL1` / `TCR_EL1` 不会因 `SCR_EL3.NS` 翻转而自动选择 Secure/Non-secure 两个独立副本；EL3 monitor 负责世界切换时保存和恢复这一组 EL1 translation registers。因此，在现有 direct handoff 已将 `SCR_EL3.NS` 设为 1 后读取，可得到随后交给 NS AArch32 EL1 的同一组 EL1 状态。Arm 的 address-translation guide 明确说明 AArch64 EL1 translation registers 不按 security state bank，secure monitor 需软件维护；参考 [Armv8-A Address translation](https://documentation-service.arm.com/static/5efa1d23dbdee951c1ccdec5#page=21)。

## 3. 首选输出路线：在 SPL EL3 通过已初始化的串口 `printf`

### 3.1 最终 SPL ELF 的控制流证据

取证对象为 direct SPL build audit #125 / run [47990149265](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47990149265) artifact `16136422188`，final SPL ELF SHA-256 `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`。其反汇编给出：

- `board_init_f @ 0x20460` 先调用 `preloader_console_init @ 0x245f8`（call site `0x2051c`），之后才调用 `baseos_early_mmc @ 0x23488`（call site `0x20534`）。
- `preloader_console_init` 调用 `serial_init @ 0x29dd0`，设置 GD console flag，随后通过 `puts @ 0x25458` 输出 SPL banner。
- `baseos_early_mmc` 在 `0x236d4` 调用 `baseos_vendor_handoff @ 0x23c60`；后者在 direct path 内调用 `baseos_direct_handoff`，最终到 `h700_el3_enter_a32` 执行 ERET。
- 同一 SPL ELF 已包含 `printf @ 0x268d8`、`_vprintf @ 0x26414`、`putc @ 0x25424`、`serial_putc @ 0x29df8`。`printf` 调用 `_vprintf`；`puts` / `putc` 均保留直接 serial 输出路径。logger 因此可在既有串口初始化之后、direct ERET 之前通过 SPL `printf` 输出。

这是当前 SPL 已编译的串口/控制流证据，不代表本轮已经调用 logger，也没有执行寄存器采样。

### 3.2 host-only C logger 候选

新增 `platform/h700/boot/diag/h700_spl_entry_snapshot_printf.c`。它使用 `MRS` 采样上面五个寄存器，然后把值作为 64-bit 参数传给现有 SPL `printf`。AArch64 使用 LP64，故类型为 `unsigned long`，格式使用 **`%016lx`**；不要用未经目标格式解析器验证的 `%llx`。

在 final SPL ELF 的 `_vprintf` 中，单个 `l` length modifier 分支与 `x` 转换分支使用 64-bit 参数装载（`ldr x1, [...]`）。logger 源码因此采用 `%016lx`。该格式解析路径已由 final SPL ELF 反汇编核对。

host CI 编译对象的结果：

| 项 | 结果 |
|---|---:|
| helper `.text` | 32 B |
| format `.rodata` | 73 B |
| helper 自身 stack frame | 0 B（tail-call `printf`） |
| `MRS` | 5 条，顺序为 SCTLR / TTBR0 / TTBR1 / TCR / MAIR |
| helper 内的数据内存 store | 0 |
| helper 对被采样 system registers 的写入 | 0 |
| 对 `printf` 的 relocation | 存在 |

helper 由五条 MRS、format address 形成及 tail branch 到 `printf` 组成；没有自己的 stack frame。串口输出本身会沿现有 SPL console path 写 UART TX，这是预期的日志输出，不是对 SCTLR/TTBR/TCR/MAIR 或其他 SoC 控制寄存器的写入。

### 3.3 48 KiB SPL 镜像容量与栈边界

同一 #125 artifact 的 `spl.bin` 为 `49,152 B (0xc000)`。final ELF/map 的 `_image_binary_end=0x2b2e0`，按 SPL raw 起始 VMA `0x20000` 换算为 file offset `0xb2e0`，固定 `0xc000` 窗口在 logical image end 后还剩 `0xd20 = 3,360 B` 零填充空间。host logger object 的 `.text + format` 为 105 B；从容量数字看有空间容纳该候选，但**这不是实际链接后的尺寸证明**。仍需把候选 object 临时纳入 SPL 诊断构建，重新检查 `_image_binary_end`、raw SHA、stage-map extent 和所有 section overlap；默认生产构建不纳入。

特别注意：`baseos_early_mmc` / `baseos_vendor_handoff` 位于 `board_init_f` 路径，使用的是 early SPL stack，而不是 P4 shim 的 8,960 B stack reserve。logger helper 自身 stack frame 为 0，但已有 `printf` / `_vprintf` / `serial_putc` 的反汇编 frame 分别为 `0xb0` / `0x90` / `0x20`；`get_current` 还有条件路径。early SPL stack top `0x508c0` 已知，extent / high-water 仍 unknown。不能把“helper 自身 0 B stack”误解成“新增整条日志调用链不增加栈深”。

## 4. 备选路线：EL3 GPR → AArch32 r4-r12

另一个独立样例 `platform/h700/boot/diag/h700_el3_entry_snapshot.S` 在 EL3 读取相同五个寄存器，将九个 32-bit word 放入 `x4-x12`，经 ERET 传递到 AArch32 SVC `r4-r12`。这是不依赖 DRAM scratch 的寄存器传输 ABI 证明，但需要 A32 侧保存并输出；当前 active P4 reset 路径在首次 C 调用前保留 `r4-r12`，并不意味着适合把 logger 塞进只有 120 B raw headroom 的 P4 shim。当前优先选择在 ERET 前用 SPL console 输出，GPR transport 保留为独立验证样例。

## 5. 目前尚未做的事

- C logger 仍是独立 host-only object，**未接入** `spl/vendor-handoff.c` 或 `baseos_vendor_handoff`，没有运行时调用。
- 未做实际系统寄存器读取；所有寄存器值在当前设备仍为 unknown。
- 未证明 early SPL stack 的全局最大调用深度 / 硅片 high-water；必须在临时诊断 SPL 链接后测量并做静态 frame/CFG 对照。
- 未将候选 logger 编入最终 48 KiB SPL raw；3,360 B 只是基于 #125 当前 logical image end 的容量余量，不替代新镜像 linker/map/readback 检查。
- 该快照只说明 CPU0 即将进入 EL1 的 translation/control state，不能证明 CPU1–CPU3 状态、secure-world、DMA/IOMMU、其他 bus master、物理 owner 或 cache clean/invalidate。
- 没有修改现有 `h700_a32_entry.S`、`h700_spl_direct_handoff.c`、active P4 shim、TOC package 或 production boot flow。

## 6. host 验证

- EL3 汇编 ABI：`tools/test-h700-entry-snapshot-abi.py`；19 条指令逐项匹配，64-bit 高低 word 拆分测试通过。
- SPL `printf` logger 候选：`tools/test-h700-entry-snapshot-printf.py`；检查 5 条 MRS 顺序、`printf` relocation、`%016lx` 格式串、32 B `.text`、73 B `.rodata`、helper 自身 0 B stack frame、无数据 store / system-register writes。
- H700 pre-BL33 entry snapshot ABI [#4 / run `47994511431`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994511431) @ `3ad36973` success；logger JSON `verdict=checked`。H700 boot audit tools [#2724 / run `47994511360`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994511360) 的 Linux / Windows job 均 success。
- final SPL console-path 与 48 KiB capacity checker 已接入 `h700-spl-direct-build.yml`；direct SPL build audit [#127 / run `47994893298`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994893298) @ `c06614b3` success，artifact `16138389234` 的 JSON 为 `verdict=checked`、`serial_console_initialized_before_early_mmc=true`、`vendor_handoff_reaches_direct_eret=true`、`fixed_window_tail_capacity_bytes=3360`。

## 7. 结论与停止条件

**结论：** 已有一条基于已初始化 SPL console 的 EL3 日志路径候选；host logger object 很小、无自身栈帧，能只读采样五个 EL1 system registers 并通过已有 `printf` 输出。final SPL ELF 还表明 serial console init 先于 direct handoff，48 KiB raw 的当前 logical image end 后有 3,360 B capacity。**当前没有 logger 实际接入或运行，内存/栈/系统寄存器真实值仍未知，Milestone A 与所有安全门均不变。**

下一步只做临时 host build：在独立诊断配置中把 helper 接入 `baseos_vendor_handoff` 的 direct ERET 前，重建 SPL，核对实际 raw/ELF/map 仍在 `0xc000` stage window 内、新增字符串没有越界、early stack 调用链可接受且 stock production default 不受影响。该镜像不刷卡、不启动、不执行；只有这项静态构建与安全审查通过后，再单独评估是否需要一条只读实机观察授权。

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                         = disabled
```

