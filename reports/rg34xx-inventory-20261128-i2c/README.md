# RG34XX 只读清单采集 — 2026-11-28（含 I2C/PMIC 运行时视图）

本目录是 `scripts/run-rg34xx-inventory.ps1` 在目标 RG34XX 实机上的完整输出，
共 **43 个文件**。采集全程只读：未写 `/dev/mmcblk0`、未读 `/dev/mem`、未做
MMIO/SMC、未打开 I2C 字符设备、未扫描 I2C 总线、未读写 PMIC 寄存器、
未挂载 debugfs。

## 采集条件

| 项 | 值 |
|---|---|
| 仓库 | dengzhan007/Linkslot-Pico-for-H700 |
| 分支 / HEAD | `porting/linkslot-1.0.45-feasibility` / `0df36565` |
| 采集时刻 | 2026-11-28 15:27:00 UTC（设备 23:27 +0800） |
| collector | `rg34xx-readonly-inventory-v1` |
| 设备 | `/dev/mmcblk0`，15,552,479,232 B，逻辑扇区 512 |
| ADB | root（`id -u` = 0） |
| root 来源 | cmdline `/dev/mmcblk0p5` |

## 启动链身份：与 2026-11-27 采集逐项一致

| 组件 | 大小 | SHA-256 |
|---|---|---|
| Boot0 primary | — | `bf886995…9289f`（stable body `ff847db9…ede4b50`） |
| Boot0 secondary | — | `5f143679…0a5ef9`（stable body `1bdc26d9…046a5608`） |
| TOC1 package | 16,777,216 B | `e6c20e3a…ba4604`，checksum `0x5923eb81` |
| u-boot | 1,048,576 B | `4d60a22f…127` |
| monitor | 107,216 B | `676bc020…31` |
| dtbo | 2,336 B | `4bee2817…ec2` |
| dtb（TOC1 内） | 144,384 B | `c28c8738…03a1` |

与 11-27 报告完全同值，可确认是同一固件、未刷写。

一个需要说明的差异：`live-fdt.dtb` 的原始哈希本次为 `ea42d49d…9873`，
上次为 `b761cbcc…`。逐字节比对显示**只有 28 字节不同**，全部落在
`memreserve` / reserved-memory 区域（偏移 95,505–95,634），属每次启动的
KASLR / 预留区分配差异；其余 143,908 字节完全相同，且 `cmdline.txt`
脱敏后哈希与上次逐字节一致（`f597cff0…`）。这不是固件变化，也不是敏感
信息新增。

## 本次新增：`i2c-pmic-runtime.txt`（唯一的新采集项）

上次 42 个文件，本次 43 个，唯一新增是 I2C/PMIC 运行时视图（98 行）。采集
方式为 sysfs/procfs 元数据 + 已存在的 dmesg 文本，文件头自证
`no_i2c_device_open=1`、`no_i2c_bus_scan=1`、`no_pmic_register_read_or_write=1`。

实测到的稳定事实：

| 项 | 值 |
|---|---|
| PMIC 客户端 | `/sys/bus/i2c/devices/5-0034`，`name=axp2202`，`modalias=i2c:axp2202` |
| PMIC 驱动 | `axp20x-i2c`，compatible `x-powers,axp2202`，OF alias `pmu0` |
| 挂载总线 | TWI5 @ `0x07081400`（`twi@0x07081400`），`allwinner,sun50i-twi` |
| 另一条 TWI | TWI3 @ `0x05002c00`，无 PMIC 客户端 |
| I2C 字符设备 | `/dev/i2c-3`、`/dev/i2c-5`，均 `crw------- root:root`，本次未打开 |
| 内核配置 | `CONFIG_I2C=y`、`CONFIG_I2C_CHARDEV=y`、`CONFIG_I2C_SUNXI=y` |

这与 `docs/PROJECT-STATUS.md` 在 2026-11-28 记录的
「AXP2202 / AXP717 naming reconciliation」相符（Allwinner BSP 用 AXP2202
指称与 AXP717 同一 PMIC 家族，AXP717 是其 DTS/内核软件框架名），
**不构成新的矛盾**。本次提供的增量是：设备侧 runtime 绑定确实在
**TWI5 / `0x07081400` / 地址 `0x34`**，而不是文档早期按 R-TWI0 讨论时
假定的总线编号。PMIC 寄存器内容、DCDC 实际电压、probe 顺序仍未读取，
本报告不支持任何 PMIC 写入结论。

## 其余关键运行时数据（与前次一致的项）

| 项 | 值 |
|---|---|
| UART0 | `0x05000000`，PH0/PH1 function=`uart0`，`ttyS0` 115200，uart0 时钟 24 MHz |
| pinctrl 告警 | 5 条 `expect_func as:uart0_jtag, but muxsel(3) is func:jtag/uart0`（与 11-27 相同） |
| CPU | `online=0-3`，`cpufreq-dt` + `schedutil`，480 MHz–1,512 MHz |
| 内核 | `4.9.170 #19 SMP PREEMPT`，build-id 见 `kernel-driver-provenance.txt` |

`kernel-driver-provenance.txt` 中的 `flower@flower-B85M-D2V` 是**固件构建方**
（厂商内核编译机）的身份字符串，随 `/proc/version` 公开，不是本机或设备
持有者信息，按证据保留。

## 脱敏记录

详见 `REDACTION.md`。摘要：

| 文件 | 处理 | SHA-256 前 → 后 |
|---|---|---|
| `cmdline.txt` | `snum=` / `androidboot.serialno=` 共 2 处 → 19×`X` | `99b96313…` → `f597cff0…` |
| `live-fdt.dtb` | 偏移 94,984 / 95,105 等长替换，大小仍 143,936 B | `ea42d49d…` → `2aed0028…` |
| `live-fdt.json` | 序列号 ×2 + `file` → `live-fdt.dtb` | `78c22071…` → `c09648b3…` |
| `env-report.json` | `source` → `env-partition.bin` | `1e44569e…` → `a815ef31…` |
| `toc1-extracted/dtb-report.json` | `file` → `toc1-extracted\items\dtb.bin` | `c0e8fe12…` → `dc3e662b…` |

脱敏后全目录复扫：设备序列号 0 命中、MAC 0 命中、本机主机名/用户名/路径
0 命中。`live-fdt.dtb` 重解析仍为 **573 节点**、`model=sun50iw9`、
`chosen_bootargs` 无序列号；8 个 JSON 全部有效。

`raw-sha256.txt` 与 `memory-map-report.json` 的 `fdt_sha256` 保留脱敏**前**
的原始哈希，作为捕获记录；与当前文件哈希的差异属预期，见 `REDACTION.md`。

## 判读边界

- 这是 **Linux post-boot 视图**，不是 BL33 入口状态。UART0 的 pinmux/时钟、
  PMIC 的 TWI5 绑定都是内核建立之后的状态，不能作为裸机可继承的证据。
- `pinmux-pins` 的 `(GPIO UNCLAIMED)` 仅表示 GPIO request 状态，不代表外设
  未使用。
- I2C 视图不含寄存器值、不含 DCDC 电压、不含 probe 顺序；不支撑 M1 profile
  A/B 的任何结论，只能提供"总线与地址"这一层事实。
- 未访问 `/dev/mem`、未做 MMIO、未执行任何 payload；`hardware_applied = 0`，
  `H700_MEMORY_LAYOUT_APPROVED` 未设置。
