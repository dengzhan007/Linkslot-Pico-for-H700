# H700 pre-BL33 只读入口状态快照设计（2026-12-08）

**状态：** `--entry-snapshot-halt` 独立诊断变体已由 H700 direct SPL build audit #166 / run `48053836340` 构建并通过 ELF/raw/map/stack 审计；不进入 production SPL/P4 shim，未执行设备操作。它在 DRAM init 与 checkpoint31 后、TOC package read / BL33 item copy 前输出 CPU0 EL1 状态并停留在 EL3。

## 1. 要回答的问题

当前 direct-SPL 的 EL3→AArch32 handoff 不设置 `SCTLR_EL1`、`TTBR0/1_EL1`、`TCR_EL1` 或 `MAIR_EL1`。P4 shim 的第一笔 UART0 MMIO 又早于它自己的 SCTLR M/C 清除。为避免触碰尚未批准的 TOC package buffer / BL33 目标区，本轮安全诊断采样点设在 `sunxi_board_init()` 与 checkpoint31 之后、TOC package read 和 u-boot item copy 之前。它是 post-DRAM-init / pre-handoff 快照，不宣称是 ERET 指令前最后一个 cycle 的寄存器读数；不能拿 Linux 启动后的 `/dev/mem` 读数代替。

## 2. 只读采样寄存器

在 EL3 执行 `MRS` 读取五个将由 AArch32 EL1 使用的 64-bit system registers。当前 halt logger 的实际调用点在 `baseos_vendor_handoff` 完成 `sunxi_board_init()` 与 checkpoint31 后；此时 `SCR_EL3` 尚未由 `h700_el3_enter_a32` 写为 `0x31`。

| 寄存器 | 采集内容 | 目的 |
|---|---|---|
| `SCTLR_EL1` | 完整 64-bit 值 | M/C/I 等控制状态 |
| `TTBR0_EL1` | 完整 64-bit 值 | lower VA translation base |
| `TTBR1_EL1` | 完整 64-bit 值 | upper VA translation base |
| `TCR_EL1` | 完整 64-bit 值 | translation regime / granule / address size |
| `MAIR_EL1` | 完整 64-bit 值 | memory attribute encodings |

AArch64 下，这五个 EL1&0 translation/control registers 不会因 `SCR_EL3.NS` 翻转而自动选择 Secure/Non-secure 两个独立副本；secure monitor 需软件维护这一组状态。现有 `h700_el3_enter_a32` 后续写入 `VBAR_EL1`、`SCR_EL3`、`SPSR_EL3`、`ELR_EL3`，不写本次采样的五个寄存器。因此该快照可观察 DRAM 初始化后的当前 EL1 register bank；但由于采样早于 `SCR_EL3=0x31`，报告不把它描述成“NS 状态已设置后的采样”，也不将其夸大为对整条 handoff 后续路径的硬件证明。Arm 的 address-translation guide 说明 AArch64 EL1 translation registers 不按 security state bank；参考 [Armv8-A Address translation](https://documentation-service.arm.com/static/5efa1d23dbdee951c1ccdec5#page=21)。

## 3. 首选输出路线：在 SPL EL3 通过已初始化的串口 `printf`

### 3.1 最终 SPL ELF 的控制流证据

取证对象为 direct SPL build audit #125 / run [47990149265](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47990149265) artifact `16136422188`，final SPL ELF SHA-256 `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`。其反汇编给出：

- `board_init_f @ 0x20460` 先调用 `preloader_console_init @ 0x245f8`（call site `0x2051c`），之后才调用 `baseos_early_mmc @ 0x23488`（call site `0x20534`）。
- `preloader_console_init` 调用 `serial_init @ 0x29dd0`，设置 GD console flag，随后通过 `puts @ 0x25458` 输出 SPL banner。
- `baseos_early_mmc` 在 `0x236d4` 调用 `baseos_vendor_handoff @ 0x23c60`；后者在 direct path 内调用 `baseos_direct_handoff`，最终到 `h700_el3_enter_a32` 执行 ERET。
- 同一 SPL ELF 已包含 `printf @ 0x268d8`、`_vprintf @ 0x26414`、`putc @ 0x25424`、`serial_putc @ 0x29df8`。`printf` 调用 `_vprintf`；`puts` / `putc` 均保留直接 serial 输出路径。logger 因此可在既有串口初始化之后、direct ERET 之前通过 SPL `printf` 输出。

这是当前 SPL 已编译的串口/控制流证据，不代表本轮已经调用 logger，也没有执行寄存器采样。

### 3.2 host-only C logger 候选

新增 `platform/h700/boot/diag/h700_spl_entry_snapshot_printf.c`。它使用 `MRS` 采样上面五个寄存器，然后把值作为 64-bit 参数传给现有 SPL `printf`。AArch64 使用 LP64，故类型为 `unsigned long`，格式使用 **`%016lx`**；不要用未经目标格式解析器验证的 `%llx`。 输出字符串以单个 carriage return `\\r` 结尾，**不包含 line feed `\\n`**。这是有意的栈安全约束：NS16550 `putc` 在输出 LF 时会调用 `schedule()`，而本 SPL 已启用 CYCLIC 并注册 MMC card-detect callback；CR-only 输出不会进入 cyclic scheduler。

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

**独立 diagnostic-only 链接结果（不进入默认生产构建）：** H700 direct SPL build audit [#141 / run `47997933090`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47997933090) @ `54e6a15489f2f3b20eea14a135973efbbdac0a75` success，artifact `16140186366`。诊断 raw 仍为 `49,152 B (0xc000)`，`_image_binary_end=0x2b350` / file offset `0xb350`，尾部零填充 `0xcb0 = 3,248 B`；与独立重建的默认生产 SPL raw 相比，生产 baseline SHA-256 仍精确匹配 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`。诊断 SPL raw SHA-256 `3889d5b63187b519c06fec1bc0f1426fb039cb6e4edd3ff1325a2656602bb242`，ELF SHA-256 `cb3f88221754788f6fa4a46b8edda433e845fb4464bbf22d3c8564034efb2378`。快照调用位于 PC `0x23dc4`，direct handoff call 位于 `0x23df4`；最终 ELF CFG 审计确认调用在成功找到 `u-boot` item 后、checkpoint 与 direct ERET 前。

特别注意：`baseos_early_mmc` / `baseos_vendor_handoff` 位于 `board_init_f` 路径，使用的是 early SPL stack，而不是 P4 shim 的 8,960 B stack reserve。logger helper 自身 stack frame 为 0，但已有 `printf` / `_vprintf` / `serial_putc` 的反汇编 frame 分别为 `0xb0` / `0x90` / `0x20`；`get_current` 还有条件路径。early SPL stack top `0x508c0` 已知，extent / high-water 仍 unknown。不能把“helper 自身 0 B stack”误解成“新增整条日志调用链不增加栈深”。

#141 的诊断 `.su` 审计纳入了命名调用帧：`board_init_f=32 B`、`baseos_early_mmc=64 B`、`baseos_vendor_handoff=112 B`、logger `=0 B`、`printf=176 B`、`_vprintf=144 B`、`putc=0 B`、`serial_putc=32 B`、`get_current=16 B`、`_serial_putc=32 B`、`ns16550_putc=0 B`，已知嵌套帧合计 **608 B**。SPL early stack top `0x508c0` 与已消费 Boot0 trampoline end `0x50044` 的地址间隔为 **2,172 B**；该已知帧合计低于此静态间隔，但这不是正式 stack allocation / guard，也不证明全局最大路径、间接 DM-serial callback 的全部深度或硅片 high-water。报告继续显式保留 `global_early_stack_maximum_proven=false`、`indirect_console_callback_paths_fully_accounted=false`、`silicon_early_stack_high_water_proven=false`。

**当前安全 halt 诊断构建（#166 / run `48053836340`）：** raw `49,152 B`，logical image end `0x2b140` / file offset `0xb140`，fixed-window tail `3,776 B`；raw SHA-256 `3441213f60ea920cb6d3897ade78bbd00bcc4cbfbfde97a8f06f66ec1d2d73e7`，ELF SHA-256 `d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326`，map SHA-256 `48f874d4878c37d6f863a0989b8b26d91c20b556ca43ab35985bb3f87bb98955`。最终 ELF 在 `baseos_vendor_handoff @ 0x23c58` 调用 logger `@ 0x23cc8` 后仅执行 `nop; b .` 自旋；没有 direct-handoff stub、TOC `mmc_bread`、`memcpy` 或 ERET。审计 JSON：`verdict=checked`、`halt_after_snapshot=true`、`direct_handoff_called=false`、`toc_package_read_before_halt=false`、`bl33_copy_before_halt=false`、已知嵌套帧 528 B、静态地址间隔 2,172 B、尾部零填充 3,776 B。全局 early-stack maximum 与 silicon high-water 仍未证明。生产 baseline raw SHA 仍为 `808c15da...53c999`，完全匹配；production build 与 diagnostic halt build 使用同一 package SHA `d1f720cf...5286e0f`。生产构建的 TOC FNV 审计为 true；halt 变体在读取 TOC 前停止，因此其 FNV 审计明确标记 not-applicable，而不是 pass。

## 4. 备选路线：EL3 GPR → AArch32 r4-r12

另一个独立样例 `platform/h700/boot/diag/h700_el3_entry_snapshot.S` 在 EL3 读取相同五个寄存器，将九个 32-bit word 放入 `x4-x12`，经 ERET 传递到 AArch32 SVC `r4-r12`。这是不依赖 DRAM scratch 的寄存器传输 ABI 证明，但需要 A32 侧保存并输出；当前 active P4 reset 路径在首次 C 调用前保留 `r4-r12`，并不意味着适合把 logger 塞进只有 120 B raw headroom 的 P4 shim。当前优先选择在 ERET 前用 SPL console 输出，GPR transport 保留为独立验证样例。

## 5. 目前尚未做的事

- 当前用于未来单次观测的候选为 opt-in `--entry-snapshot-halt`：**没有进入默认生产 SPL**。它在 DRAM init / checkpoint31 后输出五个寄存器，然后在 EL3 自旋；TOC package 尚未读取，u-boot item 尚未复制到 BL33，且没有 ERET / payload execution。旧 `--entry-snapshot-diagnostic`（found guard 后的 logger）可能先完成 BL33 copy，已被安全 halt 变体取代，禁止将旧 raw 用于实机读取。
- 未做实际系统寄存器读取；五个寄存器值在当前设备仍为 unknown。新 halt ELF 没有被写卡、启动或执行。
- 当前 halt 诊断的已知命名 early-stack 嵌套帧合计 528 B，低于 2,172 B 静态地址间隔。CR-only logger 不触发 LF-gated scheduler；`snapshot_logger_console_path_fully_accounted=true`。全局最大调用深度、其它早期回调路径与硅片 high-water 仍未证明。
- 当前 halt 诊断 SPL raw 为 48 KiB fixed window，logical end 后有 3,776 B 零填充；这只闭合链接容量与文件尾布局，不替代 silicon owner / cache / permission / stack qualification。
- 该快照只观察 CPU0 在 DRAM init 后的 EL1 translation/control state，不能证明 CPU1–CPU3 状态、secure-world、DMA/IOMMU、其他 bus master、物理 owner 或 cache clean/invalidate；也不等于 P1 已关闭。
- 没有修改现有 `h700_a32_entry.S`、`h700_spl_direct_handoff.c`、active P4 shim、TOC package 或 production boot flow。halt 宏只作用于独立 diagnostic build。

## 6. host 验证

- EL3 汇编 ABI：`tools/test-h700-entry-snapshot-abi.py`；19 条指令逐项匹配，64-bit 高低 word 拆分测试通过。
- SPL `printf` logger 候选：`tools/test-h700-entry-snapshot-printf.py`；检查 5 条 MRS 顺序、`printf` relocation、`%016lx` 格式串、32 B `.text`、73 B `.rodata`、helper 自身 0 B stack frame、无数据 store / system-register writes。
- H700 pre-BL33 entry snapshot ABI [#4 / run `47994511431`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994511431) @ `3ad36973` success；logger JSON `verdict=checked`。H700 boot audit tools [#2724 / run `47994511360`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994511360) 的 Linux / Windows job 均 success。
- final SPL console-path 与 48 KiB capacity checker 已接入 `h700-spl-direct-build.yml`；direct SPL build audit [#127 / run `47994893298`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994893298) @ `c06614b3` success，artifact `16138389234` 的 JSON 为 `verdict=checked`、`serial_console_initialized_before_early_mmc=true`、`vendor_handoff_reaches_direct_eret=true`、`fixed_window_tail_capacity_bytes=3360`。
- 诊断 patcher 默认关闭 / 开启 / 重复执行测试：direct SPL build audit #138 / run `47997783359` @ `e5727bf6` success；SPL direct patch #25 / run `47997783319` success。#132 / run `47996470571` 因重复 BaseOS clone step 产生 `remote origin already exists`；#133 / run `47996515516` 因 direct-call patch 锚点匹配失败；#134 / run `47996973403` 与 #135 / run `47996992309` 的诊断审计因 logger 最初被放在 TOC loop copy body，且旧审计错误地用指令地址大小推断 CFG 顺序而失败。修正后，logger 固定插入 `found & 1` 成功分支后、checkpoint/direct ERET 前。
- H700 direct SPL build audit [#140 / run `47997856746`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47997856746) @ `71d35377` success，console JSON 正确标记 logger-linked。扩展串口 callback `.su` 帧后的 H700 direct SPL build audit [#141 / run `47997933090`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47997933090) @ `54e6a154` success，artifact `16140186366` 的 `entry-snapshot-diagnostic.json` 为 `verdict=checked`，嵌套命名帧合计 608 B、静态间隔 2,172 B、诊断 raw tail 3,248 B；全局 early-stack max、callback 完整性和 silicon high-water 仍 false。
- cyclic callback / newline 风险复核：H700 direct SPL build audit [#145 / run `48002486863`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48002486863) @ `ba217979` success，artifact diagnostic JSON 证明 `CONFIG_CYCLIC=y` / `CONFIG_SPL_CYCLIC=y`、`baseos_early_mmc → mmc_init → cyclic_register(mmc_cyclic_cd_poll)`，NS16550 的 `cmp w1,#0xa; b.ne ret; b schedule` 分支只在 LF 时触发。logger format 已由 CRLF 改为 CR-only，最终 ELF/raw 里的字符串无 LF；报告字段 `mmc_cyclic_cd_poll_registered=true`、`ns16550_schedule_is_lf_gated=true`、`cyclic_callback_avoided_by_snapshot_logger=true`。最新 auditor 更新后的 H700 direct SPL build audit [#146 / run `48002576832`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48002576832) @ `0de3c3a7` success，artifact `16141554968` 增加 `snapshot_logger_console_path_fully_accounted=true`；diagnostic raw SHA `6777146ea550196529a2e3897541805c4b070987876863df3c8f2404a44e2ec3`，ELF SHA `1eeeff0c19f01bdabbccccb5679afab3de3e779b6b0ad71067af504668db7c7d`，其余 48 KiB / 3,248 B tail / 608 B frames / 2,172 B static gap 与 #141 相同。 完整 path-filter 复核 H700 direct SPL build audit [#147 / run `48002595162`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48002595162) success，artifact `16141612370` 再次验证相同诊断 raw/ELF SHA、no-LF 字段、cyclic callback exclusion 与 stack 结果。#144 / run `48002414952` 因 workflow 尚未传 `--config` 而失败；#145 后加上 config 参数通过。 去重 workflow test step 后的 direct SPL build audit [#142 / run `47998522012`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47998522012) @ `69156ad` success，diagnostic artifact `16139693547` 的同一组 ELF/raw SHA、PC、48 KiB tail 与 608 B stack 结果均复现。

- **当前安全 halt variant：** H700 direct SPL build audit [#166 / run `48053836340`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48053836340) success，artifact `16163179915` 的 `entry-snapshot-diagnostic.json` 为 `verdict=checked`：logger PC `0x23cc8`，direct handoff PC 为 null，`direct_handoff_called=false`、`toc_package_read_before_halt=false`、`bl33_copy_before_halt=false`、`parks_in_el3_after_snapshot=true`；raw SHA `3441213f60ea920cb6d3897ade78bbd00bcc4cbfbfde97a8f06f66ec1d2d73e7`，ELF SHA `d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326`，48 KiB raw / 3,776 B tail / 528 B known frame sum / 2,172 B static gap。生产 raw SHA 精确匹配 `808c15da...53c999`；生产与诊断构建 package SHA 相同 `d1f720cf...5286e0f`。生产构建 FNV audit `match=true`；halt 变体在 TOC read 前停止，`toc_read_performed=false`、FNV 明确 not-applicable。配套 H700 boot audit tools #2741 / run `48053836279` success。
## 7. 结论与停止条件

**结论：** 安全 halt 快照 variant 已成功链接到独立 host diagnostic SPL，并由 final ELF / raw / map / `.su` 复核；它在 DRAM init / checkpoint31 后、TOC package read 与 BL33 copy 前输出寄存器并停在 EL3。默认生产 SPL raw 仍与固定 SHA 完全一致。诊断 variant 的 48 KiB 范围、无 TOC read / 无 BL33 copy / 无 ERET、调用顺序与已知栈帧审计均为 `checked`。**这只证明 host 构建可行，不代表设备实际读取了寄存器，也不证明 early-stack 全局上限或硬件安全。**

下一步先制作独立、可替换 test-TF 的诊断启动介质并完成写盘前校验；不改动原系统卡。介质必须只包含本次 halt raw 和必要的启动封装，明确保持 no-TOC-read / no-BL33-copy / no-ERET。完成介质哈希、分区布局、回滚方式和单次启动预检后，再向用户请求这一个精确 raw SHA 的实机测试授权。当前不执行设备读取、写卡、启动或 payload execution。

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                         = disabled
```

