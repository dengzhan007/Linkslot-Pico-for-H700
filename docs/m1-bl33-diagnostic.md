> **作废 / 历史规格（2026-11-30）**：本文件中的旧 M1 编号、PI12 首选信号及无拆机 TF1 测试流程均不再构成有效执行要求。保留本文仅供历史追溯；不得按本文单独构建或执行诊断 payload。当前唯一有效里程碑为 Milestone A/B/C，当前 A 状态与验收定义以 [CURRENT-STATE.md](CURRENT-STATE.md) 和 [h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md) 为准。首测建议采用 UART0 可读字符作为验收信号，但仍须先完成板级接入核对、测试镜像交付及独立安全门；此标注不授权任何硬件操作。

---

# M1 — RG34XX AArch32 BL33 诊断启动规格

**状态：** M1 已改为无拆机 / 独立 TF1 测试路线；尚未生成 M1 设备 payload、尚未写入测试卡、尚未执行实机启动。  
**目标设备：** Anbernic RG34XX（非 SP），Allwinner H700，AArch32 SVC BL33 handoff。  
**上游/构建 pin：** Linkslot main 1.0.49（本阶段不链接 Linkslot）；BaseOS-MultiFrontend native builder `cbe253a43f46cf551cc9a6c79a84015bde3686cf`。

## 1. 交付目标

准备一个极小的 AArch32 BL33 诊断 payload，用于验证受控 BL33 启动路径的入口与可观测性；payload 本身不引入完整 Linkslot、mGBA、Linux loader、PMIC 控制或多核功能。前置 A64 native SPL 的 board-init 依赖单独管理，不能与 A32 payload 的能力边界混为一谈。

活动 native firmware 中 BL33 loader 的文件 extent 是 `0x8000` bytes（32 KiB），目标装载地址为 `0x4a000000`。这是 raw input 文件边界，**不是**对整个 1 MiB BL33 区间、BSS、stack、heap、page table、DMA 或应用 DRAM 的内存授权。

## 2. payload 的最小功能

1. AArch32 ARM-state entry/vector contract，与当前活动 BL33 loader 的头区及入口偏移匹配。
2. 在改变处理器模式、VBAR、stack 或启动运行时之前捕获入口寄存器；复用现有 `h700_bl33_entry_snapshot` ABI（CPSR、SP、LR、r4 与 publish-last magic），并保持字段/发布顺序回归测试。
3. 仅在有资格且经审查的 proof-of-life 输出接口确定后，发出一个固定、可重复识别的短信号；不得扫描设备、探测未知总线或循环访问外围设备。
4. 不包含业务调度器、动态内存分配、外部应用载入、文件系统、模拟器或 UI。

入口快照要到 BSS 清理后的 publish point 才存在，不能记录 publish point 之前的早期故障，也不能单独证明 CPU1–CPU3 的 reset/RVBAR 状态。

## 3. Proof-of-life 信号资格

**M1 首选资格化方向：PI12 工作灯；UART0 不再是前置条件。** PI12 必须有精确 RG34XX 非 SP DTS/source 依据，明确 pin mux、APB1/PIO clock 与 BL33 访问权限，限定寄存器位域，保留 PI11，并具备确定的异常 fail-stop 路径。PI12 可从机身外观察，不需要 UART 焊盘；但 BL33 handoff 时访问权限、abort 处理和实际极性尚未通过。

The detailed pinned-source side-effect audit and proposed replacement contract are recorded in [m1-oneshot-capsule-audit.md](m1-oneshot-capsule-audit.md). It distinguishes ordinary SPL scratch-sector/watchdog writes, raw-capsule RTC/WDT adoption, and native-handoff PMIC/CCU/display effects. No one-shot implementation has been built.

### Native SPL initialisation dependency correction (2026-11-27)

The deployed 128 KiB Boot0-primary image is the BaseOS A32 outer capsule
executed by BROM. On the current native route it selects the embedded A64
SPL directly; the embedded 64 KiB stock eGON Boot0 is the fallback, not a
prior DRAM-training stage. The pinned native SPL build uses U-Boot
v2026.10 `anbernic_rg35xx_h700_defconfig`: AXP717 + SPL I2C, DCDC2 940 mV,
DCDC3 1100 mV, LPDDR4 672 MHz. Its `baseos_vendor_handoff()` calls
`sunxi_board_init()`, which applies the AXP settings, calls
`sunxi_dram_init()`, and may set CPU PLL before accessing the firmware
package in DRAM.

Consequently, a strict "no PMIC/TWI" M1 SPL cannot simply reuse the current
native handoff while skipping this call: it must independently prove that
DRAM is already usable or supply a separately qualified initialization
path. The lower-delta candidate is to preserve the exact currently deployed
board-init sequence and voltage settings unchanged, while removing the v2
RTC/WDT state protocol and excluding the additional PMIC scratch, CCU PLL,
display, watchdog-reload and Linux-image operations. That candidate still
has PMIC/TWI access and must be declared as such; it is not a no-PMIC build.
No profile has been selected or hardware-authorized yet.

The exact U-Boot sequence and config pins are recorded in
[m1-oneshot-capsule-audit.md](m1-oneshot-capsule-audit.md).

### Boot0/SPL capsule safety gate (2026-11-27)

The pinned BaseOS native v2 raw-capsule path is **not yet approved for M1**.
Its outer capsule writes RTC GP14/GP15 attempt state and arms the H700
watchdog; the AArch64 SPL then adopts the outer-owned attempt. The reference
capsule contract still lists physical watchdog retention across the BL31
RMR3 reset and early refusal recovery as unresolved. This project has not
qualified those hardware behaviors, and M1 does not implicitly authorize
new RTC/watchdog MMIO writes.

The existing BaseOS `native/capsule/build-diagnostic.py` is not an M1
shortcut: it produces an outer protocol control with a non-adopting old inner
solely to test the outer commit path. It does not produce a capsule that
launches this A32 LK payload.

Before M1-T3, one of the following must be designed and independently
reviewed:

- a dedicated M1 one-shot Boot0/SPL handoff capsule with no RTC attempt-pair
  writes, no watchdog programming, no hidden durable media writes, and a
  documented manual recovery by power-off plus original-card swap; or
- a separately approved and hardware-qualified v2 RTC/watchdog adoption
  protocol, including WDT survival across BL31 RMR3 and refusal recovery.

Until then, do not use the normal release capsule, raw-capsule v2, or the
diagnostic outer-protocol control to boot M1 on hardware. A disposable TF card
does not remove RTC/watchdog state or electrical risks.

### Packaging input contract and native pairing (2026-11-27)

There are two distinct host-side paths and their inputs are **not
interchangeable**:

1. `scripts/package-h700-bl33.py` accepts an unwrapped A32 raw image whose
   bytes `[+4,+0x640)` are zero. It copies the header bytes from the
   SHA-pinned deployed 32 KiB loader template, checks entry/vector branches,
   pads to a 512-byte boundary and rejects any raw or wrapped output above
   `0x8000`. This standalone wrapped file is still
   `not_installable=true`; it is not the input expected by the BaseOS native
   override patcher.
2. `scripts/patch-baseos-native-lk-override.py` sets
   `BASEOS_LK_BL33_RAW` for the pinned BaseOS native builder. That builder
   also requires the raw header reservation `[+4,+0x640)` to be zero, then
   inserts the header bytes from the current native package template itself.
   The raw bytes are included in the builder generation/hash inputs, and the
   loader extent is kept exactly 32 KiB. Do **not** feed the output of
   `package-h700-bl33.py` back as `BASEOS_LK_BL33_RAW`.

The native builder then regenerates the p4+40 MiB firmware package and
`native-generated.h` firmware size/FNV constants. The matching AArch64 SPL
must be rebuilt from those constants and paired with the correct Boot0
capsule before a TF image can be assembled. Replacing only the 32 KiB loader
file while retaining the old firmware FNV/SPL is not a valid boot package.

The full feasibility run [#931](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46031541947)
passed 84/84 steps (zero failures, zero skipped); artifact
[15215206088](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46031541947/artifacts/15215206088),
SHA-256 `0f6c6294f43fb734317be550815da2aa5bd2d89451e3c3e66e1b35025c1b4f6a`.
It includes the pinned BaseOS side-effect audit, BL33 32 KiB boundary checks,
LK overlay/link and Linkslot/mGBA/VFS/SD host regressions, plus the new six-case
host-only M1 capsule pre-entry selection model. The model is not linked into a
real capsule/SPL.
The audit verifies that ordinary SPL writes scratch/result sectors and watchdog state, raw-capsule v2 depends on RTC GP14/GP15 and watchdog adoption, and native handoff includes PMIC/CCU/PIO/watchdog side effects. The packager accepts exactly 32,768 bytes and rejects 32,769 bytes. These are host-side source/tool checks only; no M1 raw payload was packaged through the real BaseOS builder, no matching M1 SPL/capsule was generated, and no TF card was written.

### APB1/PIO clock-source evidence refinement (2026-11-27)

A closer SoC-family source is now pinned: vendor `sun50iw9p1` clock code
at `chainsx/u-boot-sun55i-vendor@a0723c51581c90bc4f060e9f251afff2ce76453f`
defines APB1 at CCU offset `0x520` (candidate absolute address
`0x03001520`) and registers the PIO clock provider as a child of APB1.
That PIO provider has no separately declared gate/reset fields. This is
stronger than the H616-only parent-clock reference, but not provenance for
the exact deployed RG34XX binary; the matching source DTS labels its PIO
compatible as `sun50iw12p1-pinctrl`. It does not prove APB1's BL33-entry
value, hidden PIO reset/power state, fuse effect, or effective Non-secure
access. See [BL31 PIO/CCU audit](h700-bl31-pio-ccu-audit.md).

The PIO clock-parent audit now has an exact-compatible cross-reference: the target live FDT uses `allwinner,sun50iw9p1-pinctrl`; a pinned `sun50iw9p1` kernel source binds that controller to logical `pio`, which inherits `apb1` from CCU register candidate `0x03001520`. That source's pinctrl probe enables the `pio` clock, while its clock provider declares no separate PIO gate/reset register. It is not verified as the exact source of the deployed Linux 4.9.170 build and does not prove BL33-entry APB1 state or effective SPC permission. PI12 stays default-off. See [PIO/CCU audit](h700-bl31-pio-ccu-audit.md).

### PI12 access-gate evidence refinement (2026-11-27)

The pinned `sun50iw9p1` vendor clock implementation adds a further
initialization limit: its `clock_get_apb1()` only reads `apb1_cfg`;
`clock_init_uart()` configures APB2/UART, not APB1. No use of the
`CCM_APB1_DEFAULT` constant was found in the reviewed source set. Thus this
source identifies the APB1 register and PIO parent, but does not establish
that APB1 is initialized by this U-Boot clock path before BL33. Earlier
Boot0-stage setup and the exact deployed firmware remain unproven.

The exact target BL31 binary has a statically identified pre-BL33 security
setup routine that writes SPC decode-port set registers 0–13 to
`0xffffffff`, the CCU security switch at `0x03001f00`, the R_PRCM
security switch at `0x07010290`, and a DMA security mask. Pinned H616 TF-A
source describes the same family routine as preparing Non-secure peripheral
access, but warns that SPC changes may not take effect unless a fuse is
programmed. The target-specific write at `0x030080e0` remains unexplained.

This is positive static ordering evidence that BL31 attempts to prepare
Non-secure peripheral access before BL33. It does not identify the applicable
SPC decode port for PIO, prove the fuse condition, or establish APB1/PIO clock
and access state at BL33 entry. The latest device inventory did not capture
the relevant fuse. PI12 therefore remains default-off; no unverified SID
offset may be read. Details and pinned references are in
[h700-bl31-pio-ccu-audit.md](h700-bl31-pio-ccu-audit.md).

### 备用候选：UART0（静态证据较多，但不作为首启依赖）

**已取得的正向证据：**

- reports 分支当前设备的 Linux bootargs 包含 `earlyprintk=sunxi-uart,0x05000000` 与 `console=ttyS0,115200`；当前 dmesg 中 pinctrl 对 `uart0_jtag` / `uart0` mux 有状态报告。
- 匹配 RG34XX（非 SP）路径的 KNULLI boot DTS（固定 commit [`57afa662009641d181f57241bcc480119b131530`](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts)）声明 `uart@05000000` 为 `okay`，寄存器窗口 `0x05000000/0x400`、UART0 clock phandle `0x29`、default pinctrl phandle `0x1a0`。该 pin group 将 PH0/PH1 配置为 `uart0_tx/uart0_rx`、muxsel 2；sleep pinctrl 则使用 muxsel 7。该 DTS 还将 UART3（`0x05000c00`）设为 disabled。
- 独立 RG34XX [bootlog/pinctrl capture](https://gist.github.com/macromorgan/3e12146a63b53c5b61e4e3c7d4547a0e) 中有 Boot0、BL31、U-Boot 的串口输出；启动后的 pinmux snapshot 显示 PH0/PH1 由 uart0 claim。这支持 UART0 在至少一台 RG34XX 上曾作为实际调试控制台工作，不等于当前测试机的 PCB 焊盘位置或 BL33 可访问性已经验证。

**新增的 SPL→BL31→BL33 静态链证据（2026-11-27）：**

- BaseOS pinned U-Boot v2026.10 H616 `board_init_f()` 在进入 native
  handoff 之前按顺序调用 `clock_init()`、`gpio_init()`、
  `preloader_console_init()`。H616 的 UART0 console-index-1 分支把 PH0/PH1
  设为 UART0 mux（mux value 2），PH1 pull-up；`clock_init_uart()` 将
  APB2 配为 24 MHz、打开 UART gate 并解除 reset；console init 调用
  `serial_init()`。精确 reproduction 的 SPL symbol map 中有
  `board_init_f`、`clock_init_uart`、`preloader_console_init`、
  `serial_init`、`eserial1_device` 和 `eserial1_init`，没有 eserial2–6。
  legacy/non-DM `serial_ns16550.c` 仅在 COM1 被定义时生成
  `eserial1_device`，`default_serial_console()` 按
  `CONFIG_CONS_INDEX` 选择该设备；`sunxi-common.h` 将 COM1 映射到
  `SUNXI_UART0_BASE=0x05000000`。Kconfig 对 non-DM SPL serial 默认启用
  `SPECIFY_CONSOLE_INDEX` 且 `CONS_INDEX=1`。这些是强链接/源码推断；
  生成的完整 `.config` 未随 artifact 发布，不能称为直接 config readback。
- 目标机 exact vendor monitor（SHA-256
  `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`）
  在 BL33 准备路径调用 UART gate selector：若 SPL 留下已有 gate bit，
  BL31 选择最低已启用 UART、缓存其 base 并跳过 clock/reset/divisor
  重配置；若未启用则走 APB2/16550 fallback（24 MHz / 115200）。
- 同一 BL31 路径还调用 SPC/CCU/PRCM/DMA security setup；其意图是让外围
  资源可被 non-secure world 使用，但 H616 TF-A 明确警告 SPC 写入可能
  需要特定 fuse 才生效。目标 fuse、实际 permission readback 与额外
  `0x030080e0=1` 写入的语义未知。

这补齐了此前只检查 BaseOS `native-boot.c` / `loader.c` 时漏掉的继承
U-Boot SPL 和 vendor BL31 层；但它仍然是 source/target-binary 静态证据，
不是 BL33 入口寄存器或物理引脚的实机读回。详细偏移、寄存器和固定
source pin 见 [UART handoff audit](rg34xx-uart-bl31-handoff-audit.md)。
M1-S1 仍 OPEN；FCC 共板声明不构成当前非 SP 实机的 PH0/PH1 焊盘映射或电气连线证据。

**当前明确的阻塞：**

- **板级焊盘/物理连线：** 2026-06-17 制造商签署的 FCC model-difference declaration（document 9400819，SHA-256 `28138824031a0f7e4ff395ce800b8b4bb9062184b114bf60d55884d3130a8bcf`）明确列出 RG 34XX，并声明与 RG34XXSP 等型号共用 PCB/电路/内部；FCC Internal Photos document 9400823 的第 3/4 页提供 SP 样机 H700 主板正反面照片。但附件没有 PH0/PH1 test-pad、TX/RX、GND、网络名或当前非 SP 实机 PCB revision 对照，故这是强共板旁证而非物理焊盘映射，不能关闭物理信号资格。不得直接采用其他 SP 设备的焊点说明。详见 [UART handoff audit](rg34xx-uart-bl31-handoff-audit.md)。
- H700 MMU hook 已 host-test 增加第二个 shared Device/XN section `[0x05000000,0x05100000)`，覆盖 UART0 register aperture `0x05000000/0x400`。这只是 ARM translation descriptor，不会访问 UART、启用 clock、改变 reset/pinmux，也不赋予 security/firewall 权限；section-table 粒度同时映射相邻 peripheral address space，但没有驱动会访问它们。
- 当前 GammaOS LK H700 项目仍没有自己的 UART console/driver；先前限定审查的 BaseOS A32 loader 文件没有 UART 初始化，但现在已补齐 inherited U-Boot SPL 与 vendor BL31 的初始化/复用路径，详见上述静态证据。目标设备 TOC1 的 stock-fallback `u-boot` item SHA-256 为 `4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127`；`/chosen/uboot_message=2018.05(05/26/2026-13:55:09)` 是 BaseOS `native/build.py` 从该 TOC1 item 读取版本字面量并写入 bootargs 的元数据，不是该 U-Boot 执行过的证据（当前活动链由 native SPL 将 A32 loader 放在 BL33 slot）。BaseOS-MultiFrontend pin 确实包含 `rg34xx` prepared-source profile，v2026.10 是其 AArch64 SPL 构建使用的上游 U-Boot 源；但该实验的物理 `LIVE_TARGETS` 只有 RG34XX SP / RG40XX V。当前非 SP 的 native active path 已有现场证据，且 BaseOS workflow #45301188593 已在 host 侧精确重建 generation、loader、firmware、image 与 capsule（capsule byte-exact）；CI 明确未进行 hardware qualification，因此这不关闭 UART/BL33 状态资格；Boot0/BL31 输出串口日志也不能单独证明替换链在 BL31→BL33 时 UART clock、reset、security/firewall 权限保持不变。
- 当前 inventory collector 已新增 `uart-runtime.txt`。2026-11-27 已在目标 RG34XX（非 SP）实机采集并上传完整报告：[reports/rg34xx-inventory-20261127-uart](https://github.com/dengzhan007/Linkslot-Pico-for-H700/tree/reports/reports/rg34xx-inventory-20261127-uart)，reports HEAD `7217907f57408b714c55a872c6afc5cfc34fdac9`。本机 Linux post-boot view 显示 `ttyS0`→UART0 (`0x05000000`)、115200 console、PH0/PH1 function=`uart0`、pull-up/20 mA drive，以及 `apb2`/`uart0` 均为 24 MHz。`/proc/tty/driver/serial` 不可读，因此没有 divisor/FIFO 回读。dmesg 的六条 `uart0_jtag` / muxsel(3) 告警与参考 DTS 的 PF0–PF5 `sdc0_pins_c` 组合组逐 pin function 映射一致，且 vendor pinctrl driver 对这种组级名称与单 pin 名称差异只发 warning 后继续建图；它更可能不是 PH0/PH1 的 JTAG 冲突。目标机 redacted live FDT 已直接解析出告警组来源 `sdc0@2`（PF0–PF5、group function `uart0_jtag`、muxsel 3），并解析出 UART0 `serial0` alias、0x05000000/0x400 aperture，以及 PH0/PH1 default muxsel 2 / sleep muxsel 7。该结果只证明 FDT 静态声明，不是 live PIO 或 BL33 handoff 状态；详见 UART 专项审计。报告仍不提供物理 pad、电气连线或 BL33 handoff 证明。报告已附 redaction 说明与 SHA256 manifest；采集未访问 `/dev/mem`、未读写 MMIO、未挂载 debugfs、未写存储。M1-S1 仍 OPEN：尚需精确板号/revision 的物理 test-pad/electrical 确认，以及能说明 BL31→BL33 时 UART clock/reset/pinmux/security access 的匹配 handoff source 或可信最早期只读证据。
- 本轮额外审查了固定 BaseOS-MultiFrontend source pin `cbe253a43f46cf551cc9a6c79a84015bde3686cf` 下的 `native/entry32.S`、`native/loader.c`、`spl/native-boot.c`、`spl/vendor-handoff.c` 与 `spl/handoff32.S`：这些限定文件中没有 UART 初始化/控制台调用或 `0x05000000` UART aperture 访问；`loader.c` 中的 `serial` 仅是从 SID 生成设备序列号字符串。该负面结果不覆盖 U-Boot 公共代码、Boot0/BL31、未包含的依赖或目标机实际部署的 SPL binary；部署 SPL 精确构建输入目前也未完全可重建。因此它不能作为 BL33 handoff state proof。 进一步核对发现，目标非 SP TOC1 的 U-Boot item 为 1 MiB、SHA-256 `4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127`，live FDT `uboot_message` 报告 vendor U-Boot `2018.05(05/26/2026-13:55:09)`；而上述 BaseOS pin 的 SPL README 使用 upstream U-Boot v2026.10，`lab_devices.py` 仅列 RG34XX SP / RG40XX V。故它不是当前非 SP 设备的精确启动源，不能用其 UART 或 DRAM 路径作目标机证明。该 pin 文档中的 vendor-monitor A32 SVC entry `0x4a000000` / monitor `0x48000000` 仅作为同族 ABI 参考，仍需用当前设备实际 monitor/SPL 构建资料匹配确认。

**构建来源状态更新（2026-11-27）：** native generation provenance 已由 BaseOS host-only workflow #45301188593 精确重建，输入/输出哈希与 reference capsule 全部匹配；这使得后续 UART/BL33 分析可以使用精确 pin 的 loader/SPL 来源，不再需要以“build inputs 未知”作为阻塞。CI 仍明确 `hardware_qualified=false`，所以该结果不证明 BL33 入口时的 UART clock/reset/pinmux/firewall 状态，也不提供实机信号授权。详见 [native generation provenance](rg34xx-native-generation-provenance.md)。

因此 UART0 继续作为**可选备用诊断路径**，不是无拆机首启的前置条件。项目不因缺少 PH0/PH1 物理 test-pad 资料而阻塞 M1；首轮优先资格化 PI12。UART 未经单独批准仍不可写，也不得改变 PH0/PH1 pinmux/clock。

### 首轮输出优先级

1. **PI12 工作灯（首选待资格化）：** 精确 RG34XX 非 SP DTS 将 PMU work_led 映射到 bank I / PI12；现有驱动只改 PI12 DATA/MUX 位并保留 PI11。production wrapper 仍 default-off；BL33 APB1/PIO handoff 权限、访问失败路径和实际极性必须先闭合。
2. **UART0（备用）：** 保留现有静态审计结果，不要求拆机寻找 PH0/PH1 焊盘，也不作为首启阻塞项。
3. **LCD/framebuffer（后续）：** framebuffer/scanout ownership 尚未向 BL33 批准，不进入首轮。
4. **SD / DRAM marker：** 不作为 proof-of-life；首轮不访问存储控制器，也不写外部 DRAM scratch。

## 4. 必须维持的硬件与执行边界

M1 采用**专用介质可写、设备内部状态不改**的分层边界：

- 全局 `H700_MEMORY_LAYOUT_APPROVED=false` 必须保持；不提供或猜测通用 `H700_MEMBASE`、`H700_MEMSIZE`。M1 若需要运行时空间，只能建立独立、可审计的 BL33-slot-only 局部布局，不能批准完整 DRAM 或 Linkslot 应用 arena。
- 允许 host 侧构建、验证独立测试 TF 镜像；实际写卡只限一张可擦写的专用 TF1 测试卡。原系统卡永不作为写入目标。
- 仅当配对 builder、manifest、hash、extent、分区和精确写入范围审计全部通过，才允许将该完整 M1 测试镜像（包括其镜像定义中的 Boot0/TOC1/native package）写入专用测试卡。不得把单独 capsule 或猜测的 sector offset 当作通用刷写命令。
- 不修改 SoC fuse/OTP，不访问 PMIC，不发起 I2C/TWI transaction，不改 CPU PLL/电压，不执行设备 SMC。M1 仅允许在 PI12 路径单独资格化后访问其精确 PIO 位域；不扫描其他外设。
- 不读取/写入未知 DRAM，不使用候选 Linux arena、BOL4、BL31 或未知保留区。首轮只允许经 ELF/map 审计的 BL33-slot 运行区。
- 不启动 CPU1–CPU3，不调用 PSCI CPU_ON，不启用 SMP/GIC/timer/IRQ/DMA/SD/LCD/Wi-Fi/Bluetooth/音频/Linkslot。
- PIO 访问若无法得到确定的异常 fail-stop 行为，则不进入实机测试；不得以尝试其他外设地址作为恢复方式。
- 测试卡启动失败时关机并换回原系统卡；异常发热、异味或供电异常时立即停止。

未完成配对与写入范围审计的产物必须标记 `NON-INSTALLABLE / NOT FOR DEVICE`。只有逐项核验过的测试镜像才可标记 `M1-TEST-TF1-ONLY`，不得称为正式发行镜像。

## 5. M1 阶段验收

| 阶段 | 内容 | 通过标准 | 允许动作 |
|---|---|---|---|
| M1-S0 | 本规格与边界 | 范围/输出候选/禁止项/验收标准明确 | 文档 |
| M1-S1 | PI12 proof-of-life 资格 | 精确板型 DTS、APB1/PIO handoff 权限、abort fail-stop、PI11 保留与可观察极性均有证据 | 只读审查、host tests；不需 UART 焊盘 |
| M1-S2 | 最小 payload | A32 entry/vector 与 snapshot tests 通过；ELF/map/BSS/stack 边界有报告；raw ≤ 32768 bytes；8 KiB early stack 与 16 KiB page table 不重叠 | host 编译/链接/静态分析 |
| M1-S3 | 配对 package | pinned builder 生成 matched SPL/firmware/capsule；header、FNV、extent、padding 可复验；源树恢复干净 | 隔离 host checkout 构建；产物保持 NON-INSTALLABLE |
| M1-S4 | 独立 TF1 无拆机实测 | BL33-slot-only 布局、CPU0-only、PI12 probe/异常路径、配对镜像与恢复流程均通过审查 | 仅写入 M1-TEST-TF1-ONLY 测试卡；不拆机、不焊线 |

**策略调整不代表硬件 gate 已通过。** 当前实际状态：M1-S0 规格已建立；M1-S1 转为 PI12 首选资格化、仍 OPEN；UART0 降为备用；M1-S2/S3 尚未完成；尚无可写入测试卡的配对镜像或实机结果。

### 2026-11-27 host layout evidence (not device approval)

Feasibility [#924](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46021131707)
passed 75/75. Artifact [15208527176](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46021131707/artifacts/15208527176)
contains the actual LK early-MMU/PI12 source-layout map, which records:

- Raw flat ELF: 7,940 bytes; active native loader file extent: 32,768 bytes.
- Linked `_end=0x4a00c024`; runtime span from BL33 base: `0xc024`.
- Pinned LK CRT0 `abort_stack=[0x4a004000,0x4a006000)`, exactly 8 KiB; stack top `0x4a006000`, AAPCS aligned.
- Real AArch32 section table `tt=[0x4a008000,0x4a00c000)`, 16 KiB aligned.
- Stack/table intervals are disjoint with an 8 KiB gap. CI now asserts these symbols, extents, bounds, stack alignment and non-overlap.

This is only a link-map/layout check for the pinned CRT0/MMU objects. The `0x4a000000–0x4a0e0000` linker ceiling remains a researched bound, not a proven reservation or safe physical allocation. Boot0/BL31 access/lifetime, CPU1–CPU3 initial hold-off, APB1/PIO handoff permissions and LED polarity remain unresolved. This evidence does not mark M1-S1/S2/S3 complete and does not make the ELF installable.

## 6. 退出条件与后续

M1 的首个目标是独立 TF1 启动后通过 PI12 给出可观察信号；它只证明最小 BL33 控制流与该 LED 路径，不等于完整 LK、通用 DRAM、应用 arena 或 G2/G3 已获批准。M1 之后按路线图推进 HAL 垂直切片：先输入/显示/SD 读，再在文件系统/flush/断电风险审查后做受控写入。PMIC 完全关机、BL31 suspend/TWI、120 Hz 与 CPU DVFS 不会因 M1 通过而自动解冻。


### 2026-11-29 early no-MMIO proof-of-life review

The new project-level T0–T5 strategy adds an earlier CPU-only diagnostic workstream, but it does not silently replace the existing M1 PI12 proposal. These are different proof-of-life mechanisms:

- **CPU-only / no-MMIO candidate:** preferred for the earliest execution because it avoids touching peripheral registers. It still needs a proven observation/return channel and an exact runtime memory owner. No approved channel or reusable scratch address is established yet.
- **PI12 work-light candidate:** remains the existing M1 externally visible signal proposal. It requires PIO/MMIO access and therefore remains a separately gated peripheral test; it is not a no-MMIO test. APB1/PIO clock, BL31→BL33 access permission, abort behavior, PI11 preservation and polarity remain OPEN.
- **UART0:** remains an optional later path; no UART writes, pinmux changes or clock changes are authorized.

A review of the pinned BaseOS A32 `native/entry32.S` shows its current stock loader entry sets SP to `0x4a0f0000`, clears BSS, calls `baseos_loader_boot`, then enters a WFI loop. It has no generic return-to-stock hook. Its optional `BASEOS_NATIVE_DIAGNOSTIC` checkpoints write RTC GP15 (`0x0700013c`), so that diagnostic mode is explicitly **not** an acceptable no-MMIO proof-of-life implementation. The stock source is a control-flow reference, not permission to reuse its RTC writes.

The existing `h700_bl33_entry_snapshot` C reader and host regression establish a five-word data ABI and publish-last magic convention. The host test manually populates the structure; it does **not** prove that the actual target CRT0 captures those values, that the BSS-backed record survives the full startup path, or that an external observer can retrieve it. Its comment identifies the intended CRT0 producer, but the producer implementation and exact linked placement still need to be traced in the pinned LK source and final A32 ELF/map.

**Next T1 audit tasks:**

1. Locate and pin the exact LK A32 CRT0/entry assembly used by this branch; verify the first-instruction capture, ARM-state vector branches, mode/interrupt assumptions, stack selection, BSS clear ordering and publish-last store in the final linked disassembly.
2. Determine whether the diagnostic can safely return through a documented caller contract. Do not assume that returning from `kmain`, branching to the stock loader, or issuing the Linux-start SMC is valid.
3. Trace the actual snapshot symbol address, BSS lifetime and all writers/readers. Do not use `0x4a300000` (native handoff record), `0x4a100000`/DTBO, `0x4a200000`/DTB, the active stack/table, or an unowned DRAM address as scratch.
4. If no safe return/observation channel exists without MMIO, record that limitation and keep CPU-only execution blocked; separately finish PI12 qualification rather than relabeling it as no-MMIO.

This review found no new hardware permission. No payload was executed, no device registers accessed, and no media changed.


### 2026-11-29 observation-channel decision and PI12 gate narrowing

The project-level T0–T5 early-test strategy and this M1 specification describe different things and must not be conflated:

- **CPU-only snapshot/WFI** is the lowest-peripheral-risk control-flow baseline. It is not an externally observable proof-of-life by itself: the five-word BSS snapshot remains inside the BL33 image, and the WFI loop does not return to stock code or emit a log.
- **PI12** remains the preferred first *externally observable, no-teardown* signal because it is visible on the device exterior and does not depend on locating/soldering UART pads. It is explicitly an MMIO test, not a no-MMIO test.
- **UART0** has stronger boot-stage setup provenance than PI12: the exact SPL configures UART0/PH0/PH1, and the matched BL31 monitor's existing-gate branch caches the selected UART base and bypasses UART clock/reset/divisor reprogramming. However, the exact non-SP PCB pad/electrical route is not identified, there is no target BL33-entry live register readback, and using UART TX still performs peripheral MMIO. It therefore remains a fallback, not the first no-teardown path.
- Do not claim a no-MMIO first test unless a genuinely pre-existing observation/return channel is demonstrated. Do not count an internal DRAM marker as observable without a separately qualified reader.

**PI12 clock prerequisite is now more sharply bounded:**

1. The target-compatible `sun50iw9p1` pinctrl/clock source maps logical `pio` to APB1; the candidate APB1 register is `0x03001520`.
2. The same reviewed U-Boot clock source's `clock_get_apb1()` is read-only, and its `clock_init_uart()` configures APB2/UART, not APB1. No use of `CCM_APB1_DEFAULT` was found in that reviewed source set. Thus that source does not establish APB1 initialization before BL33.
3. The exact target BL31 monitor attempts SPC decode-port/security setup before BL33, but the target-specific extra write at `0x030080e0` remains semantically unresolved; the matching TF-A source warns SPC writes may be ineffective depending on fuse state. The target fuse and effective Non-secure PIO permission remain unknown.
4. The exact PI12 service accesses only PIO Bank-I `MUX1` offset `0x124` and `DATA` offset `0x130`, and preserves every other bit in those words, including PI11. Host tests verify preload-before-mux, readback failure, bit preservation, and default-off physical access. These tests do not prove bus-clock/security accessibility or electrical polarity at BL33 entry.

**Current decision:** do not enable `H700_RG34XX_PI12_EARLY_ACCESS_ENABLE`. Do not add an APB1 write as a workaround: changing APB1 in early BL33 would add a second unqualified MMIO operation and could disturb consumers. The next useful audit is to identify the exact H700 SPC decode-port mapping for PIO and the source of APB1 state before BL33, then reconcile those with the monitor's SPC sequence and target live-FDT. If no exact source exists, preserve the blocker rather than guessing the decode port or reading an unverified fuse offset.

The dedicated test-TF recovery path remains useful for software/boot failure, but it does not waive the above clock/security prerequisites or authorize physical access.


### 2026-11-29 T1: entry snapshot producer verified in final linked disassembly

The minimal LK regression now checks the final linked CRT0 disassembly, not only the generated assembly source. The test requires:

- The first linked BL33 wrapper instructions to capture CPSR, SP and LR before VBAR/mode changes; PC-relative vector-base calculation and VBAR installation follow without a pre-VBAR data load.
- The linked CRT0 to establish its mode stacks before the BSS clear loop.
- The BSS zeroing loop to complete before the snapshot pointer is loaded.
- The snapshot pointer literal to resolve to the actual linked `h700_bl33_entry_snapshot` symbol.
- The linked stores to publish SP, LR, r4 and CPSR in order, write the magic word at offset +0x10 last, and call `kmain` only afterward.

H700 minimal LK link regression [run 46251311857](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46251311857) passed on code commit `286086a470fc22a79b220208808448ee494920a8`. Artifact [15306440963](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46251311857/artifacts/15306440963) was downloaded and its final ELF disassembly and map independently inspected.

The linked addresses are:

| Item | Address / extent |
|---|---|
| BL33 entry wrapper | `0x4a001024` |
| A32 vector table | `0x4a001000` |
| CRT0 reset | `0x4a00103c` |
| BSS | `[0x4a001868, 0x4a00388c)` |
| 8 KiB exception/SVC stack | `[0x4a001868, 0x4a003868)` |
| Five-word entry snapshot | `[0x4a003874, 0x4a003888)` |
| Linked `_end` | `0x4a00388c` |
| `kmain` call site | `0x4a00114c` |

The actual machine code clears BSS with the conditional word-store loop at `0x4a001124..0x4a00112c`; loads the snapshot address at `0x4a001130`; writes SP/LR/r4/CPSR at `0x4a001134..0x4a001140`; writes magic `0x48374553` at `0x4a001148`; and calls `kmain` at `0x4a00114c`. The mode setup contains six CPSR control-field writes and five additional mode-stack assignments before BSS clearing. It changes the mode field while preserving the inherited non-mode CPSR control bits; the matched BL31 ERET tuple has SPSR `0x1d3`.

**What this closes:** the five-word snapshot producer, its linked address, BSS-clear ordering, stack separation and publish-last machine-code sequence are now verified for this minimal host-linked CRT0 composition.

**What remains open:** the snapshot is still internal BSS. No qualified external reader, return-to-stock path or other observation channel is established. The linked image still uses minimal stubs and is not a bootable/paired candidate; this test does not qualify physical memory ownership, exception delivery or hardware behavior. CPU-only snapshot/WFI therefore remains a control-flow baseline, not observable proof-of-life. No payload was executed and no hardware/media state was changed.


### 2026-11-29 T1: no safe return-to-stock or external snapshot reader

The return/observation audit is now bounded by the actual startup and halt contracts:

- BL31 transfers to BL33 through `ERET`, restoring PC from `ELR_EL3` and processor state from `SPSR_EL3`. This is an exception return into an entry point, not a normal AAPCS function call. The captured AArch32 `LR` is retained as diagnostic data only; there is no documented contract making it a valid return address into BL31, SPL or the stock loader.
- The minimal `kmain` branch calls `h700_minimal_boot()`. That hook sends a marker through `_dputs()`, then calls `platform_halt()`.
- The current H700 `_dputc()` is deliberately a no-op unless the separately gated inherited-UART writer is enabled. `platform_halt()` disables interrupts and loops on `WFI`; it is non-returning. There is no return-to-stock branch or external reader in this path.
- `h700_bl33_entry_snapshot_read()` reads the five-word BSS record inside the same image. It is not a transport or observation channel.

**Decision:** do not branch through the captured LR, return from `kmain`, invoke the Linux-start SMC, or invent a stock-loader continuation. None has a documented matching caller contract. The CPU-only snapshot/WFI path remains a safe control-flow baseline for host analysis, but cannot demonstrate proof-of-life to an operator.

This closes the static return-path question negatively. A visible signal still requires a separately qualified external channel: PI12 remains default-off pending APB1/PIO permission and electrical/polarity qualification; UART0 remains secondary pending its physical route/access qualification. No new MMIO probe or guessed memory marker is justified. No target payload was executed and no hardware/media state changed.


### 2026-11-29 PI12 SPC register-map cross-check (reference-only; target mapping still open)

A pinned upstream TF-A reference was checked to avoid guessing the meaning of the target monitor's extra write at `0x030080e0`:

- ARM Trusted Firmware commit `87cc230066271910096e025cf07376dba6c361d8`, `plat/allwinner/sun50i_h616/include/sunxi_mmap.h`, defines `SUNXI_SPC_BASE=0x03008000`.
- The matching `sunxi_spc.h` defines `SUNXI_SPC_NUM_PORTS=14` and per-port status/set/clear offsets `0x00/0x04/0x08 + 0x10*p`. For the published 14-port range (p=0..13), the last defined registers are `0x030080d0/d4/d8`; `0x030080e0` is not assigned by these macros.
- The H616 User Manual describes SPC as always secure and accessible only by a secure CPU. That supports keeping SPC inspection out of non-secure BL33; it does not establish the target H700 monitor's register map or permission behavior.

Sources: [TF-A H616 memory map](https://github.com/ARM-software/arm-trusted-firmware/blob/87cc230066271910096e025cf07376dba6c361d8/plat/allwinner/sun50i_h616/include/sunxi_mmap.h), [TF-A H616 SPC definitions](https://github.com/ARM-software/arm-trusted-firmware/blob/87cc230066271910096e025cf07376dba6c361d8/plat/allwinner/sun50i_h616/include/sunxi_spc.h), and [H616 User Manual, SPC overview](https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf).

**Disposition:** this is a useful negative cross-check, not a target decode-port identification. The target monitor's write at `0x030080e0` may be a target-specific extension or another register; the public H616 header does not explain it. Do not infer that it makes PIO non-secure, do not read it from BL33, and do not change it. Exact H700/sun50iw9p1 register semantics, fuse-dependent decode behavior and APB1 handoff state remain unresolved. PI12 stays default-off.
