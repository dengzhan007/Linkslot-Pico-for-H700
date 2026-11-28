# RG34XX 只读清单采集 — 2026-11-28 23:41（PMIC 符号与绑定视图）

本目录是 `scripts/run-rg34xx-inventory.ps1` 在目标 RG34XX 实机上的完整输出，
共 **43 个文件**，与 23:27 那一轮的文件清单完全相同。采集全程只读。

## 采集条件

| 项 | 值 |
|---|---|
| 仓库 | dengzhan007/Linkslot-Pico-for-H700 |
| 分支 / HEAD | `porting/linkslot-1.0.45-feasibility` / `a623682d` |
| 采集时刻 | 2026-11-28 15:41:53 UTC（设备 23:41 +0800） |
| collector | `rg34xx-readonly-inventory-v1` |
| collect 脚本 | `collect-rg34xx-readonly-inventory.sh` @ `a623682d`（本版有改动，见下） |
| 设备 | `/dev/mmcblk0`，逻辑扇区 512 |
| ADB | root（`id -u` = 0） |

## 启动链：与前两轮完全一致

Boot0 primary `bf886995…9289f`（stable body `ff847db9…ede4b50`）、secondary stable body
`1bdc26d9…046a5608`、TOC1 `e6c20e3a…ba4604`（checksum `0x5923eb81`，4 items）、
monitor `676bc020…31`、TOC1 dtb `c28c8738…03a1`。同一固件。

## 三次独立观测确认的一条规律

`live-fdt.dtb` 每次采集的哈希都不同，但**每次只差 28 字节，且区间恒为
95,505–95,634**（FDT `memreserve` / reserved-memory 区域）：

| 采集 | 原始 DTB SHA-256 | 与下次差异 |
|---|---|---|
| 11-27 18:59 | `b761cbcc…` | 28 B，95505–95634 |
| 11-28 23:27 | `ea42d49d…` | 28 B，95505–95634 |
| 11-28 23:41 | `8bae045d…` | — |

其余 143,908 字节三轮完全相同，`cmdline.txt` 脱敏后三轮同为
`f597cff0…4061`。这三次观测足以把"每次启动仅在预留区产生 28 字节差异"当作
稳定事实，而不是单次噪声。

## 本轮新增的采集内容

`collect-rg34xx-readonly-inventory.sh` 在本版扩了三处能力，全部落在
`kernel-driver-provenance.txt`（164 → 730 行）：

1. `/proc/config.gz` 过滤扩展到 AXP 相关项；
2. `/proc/kallsyms` **只取匹配的符号名、丢弃地址列**（文件内自注
   `addresses discarded; no symbol execution`，已核验无地址行）；
3. `/sys/bus/i2c|platform/drivers/axp*` 与 `5-0034` 的绑定元数据。

### PMIC 绑定树（sysfs 元数据）

```
/sys/bus/i2c/drivers/axp20x-i2c/5-0034
  -> devices/platform/soc/twi5/i2c-5/5-0034
/sys/bus/platform/drivers/axp2101-pek/axp2101-pek.0
/sys/bus/platform/drivers/axp2101-regulator/axp2101-regulator.0
/sys/bus/platform/drivers/axp2202-bat-power-supply/axp2202-bat-power-supply.0
/sys/bus/platform/drivers/axp2202-usb-power-supply/axp2202-usb-power-supply.0
```

PMIC 在 **TWI5 `i2c-5` / 地址 `0x34`**，与 23:27 那轮的 `i2c-pmic-runtime.txt` 互相印证。
这些 driver 目录的 `uevent` 均返回 `Permission denied`，脚本按原样记录，未提权、未改
SELinux。

### 一个值得注意的命名分裂

内核配置里实际启用的是 **AXP2101 框架 + 独立 AXP2202 电源驱动**：

```
CONFIG_INPUT_AXP2101_PEK=y
CONFIG_MFD_AXP2101=y
CONFIG_MFD_AXP2101_I2C=y
CONFIG_REGULATOR_AXP2101=y
CONFIG_AXP2202_POWER=y
# CONFIG_AXP2202_GPIO_POWER is not set
# CONFIG_MFD_AXP20X_I2C is not set
```

但运行时 driver 名是 `axp20x-i2c`（`/sys/bus/i2c/drivers/axp20x-i2c/5-0034`）。
即 **`CONFIG_MFD_AXP20X_I2C is not set` 与驱动名 `axp20x-i2c` 并存**——说明该驱动名
由 AXP2101 框架路径提供，而非 upstream 的 AXP20X 模块。这是 AXP2202 / AXP717 /
AXP2101 三个名字在该固件里混用的直接来源，也是 `docs/PROJECT-STATUS.md`
2026-11-28 命名对账的底层原因。**本报告只陈述配置与绑定事实，不推断寄存器兼容性**，
也不支撑 M1 SPL 直接复用 upstream AXP717 代码的结论。

### 关机路径相关符号（仅名字）

`pm_power_off`、`kernel_power_off`、`orderly_poweroff`、`pm_generic_poweroff`、
`axp20x_device_shutdown` 均存在，另有 `__initcall_axp20x_pek_driver_init6`、
`__initcall_axp2101_i2c_init4`、`__initcall_axp2101_regulator_init4`、
`__initcall_axp2202_bat_power_driver_init6`、`__initcall_axp2202_usb_power_driver_init6`、
`__initcall_axp_nvmem_driver_init6`。

这些只能证明"这些代码被编进内核"，**不能证明运行时的 `pm_power_off` 被哪一方独占**，
也不能证明关机时序。与同日 `docs/rg34xx-axp2202-kernel-poweroff-driver-audit-20261128.md`
的"竞争 owner"讨论一致，属待静态核实项。

## 脱敏记录

详见 `REDACTION.md`。五个文件、同一套幂等替换：`cmdline.txt`（序列号 2 处）、
`live-fdt.dtb`（偏移 94,984 / 95,105，大小仍 143,936 B）、`live-fdt.json`（序列号 ×2 +
`file` 字段）、`env-report.json`（`source`）、`toc1-extracted/dtb-report.json`（`file`）。

脱敏后复扫：序列号 0、MAC 0、本机主机名/用户名/路径 0。DTB 重解析仍 573 节点、
`model=sun50iw9`；8 个 JSON 全部有效。

`kernel-driver-provenance.txt` 里的 `flower@flower-B85M-D2V` 是厂商内核编译机身份
（随 `/proc/version` 公开），非本机信息，保留为 provenance 证据。

## 判读边界

- Linux post-boot 视图，不是 BL33 入口状态；不能作为裸机可继承的证据。
- kallsyms 只保留符号名，无地址、无 `%pS` 解析，不能用于定位函数或推导调用关系。
- 未打开 `/dev/i2c-3` / `/dev/i2c-5`，无总线扫描，无 PMIC 寄存器读。
- 未读 `/dev/mem`、未做 MMIO/SMC、未执行 payload、未写存储。
  `hardware_applied = 0`，`H700_MEMORY_LAYOUT_APPROVED` 未设置。
