# RG34XX 只读清单采集 — 2026-11-28 23:56（boot 分区格式视图）

本目录是 `scripts/run-rg34xx-inventory.ps1` 在目标 RG34XX 实机上的完整输出，
共 **44 个文件**。与 23:41 那轮相比仅新增 `boot-partition-metadata.txt`。采集全程只读。

## 采集条件

| 项 | 值 |
|---|---|
| 仓库 | dengzhan007/Linkslot-Pico-for-H700 |
| 分支 / HEAD | `porting/linkslot-1.0.45-feasibility` / `e712477a` |
| 采集时刻 | 2026-11-28 15:56:30 UTC（设备 23:56 +0800） |
| collector | `rg34xx-readonly-inventory-v1` |
| ADB | root（`id -u` = 0） |

采集前遇到一次 `adb.exe: no devices/emulators found`，`adb kill-server` 后设备立即
恢复（同一设备号，序列号不在此记录）。属 adb server 状态丢失，不是 USB 枚举问题，
全程未重插线、未改系统配置。

## 启动链：第四轮同值

Boot0 `bf886995…9289f`、TOC1 `e6c20e3a…ba4604`（checksum `0x5923eb81`，4 items，
16,777,216 B）、monitor `676bc020…31`、TOC1 dtb `c28c8738…03a1`。

`live-fdt.dtb` 原始哈希本轮为 `d0690adf…635b`，与 23:41 那轮（`8bae045d…`）
**仍只差 28 字节，区间仍为 95,505–95,634**。这已是第四次观测到同一不变量。

## 本轮新增：`boot-partition-metadata.txt`

采集方式是 sysfs `uevent`/`start`/`size`/`ro` 加 `blkid -p -o export` 只读探测，
文件头自证 `no_partition_mount=1`、`no_partition_write=1`。**未挂载任何分区**。

| 分区 | PARTNAME | start（扇区） | size（扇区） | 大小 | blkid 结果 |
|---|---|---|---|---|---|
| `mmcblk0p2` | `boot-resource` | 204,800 | 65,536 | 32 MiB | `LABEL="Volumn" TYPE="vfat"` |
| `mmcblk0p4` | `boot` | 303,104 | 131,072 | 64 MiB | **无输出**（无文件系统签名） |

三点值得记下：

1. **`blkid` 未输出任何 UUID**。该 busybox 版本只报 `LABEL`/`TYPE`，没有
   `UUID=`/`PARTUUID=` 字段，因此本文件不含可用于设备指纹的值。
2. **`p4`（boot）没有文件系统签名**。这解释了把它写作 boot 分区却探测不到 FAT/NTFS
   的原因：它是裸数据区，与 M1 讨论的"32 KiB payload 放入 p4 内偏移"一致——payload
   是裸字节，不需要文件系统。
3. **`p2` 的卷标是 `Volumn`**（原文如此，原厂拼写），不是 `Volume`。若脚本或工具按
   `Volume` 匹配会失败。

与 `gpt-fdisk.txt` 交叉印证：p2 204,800–270,335、p4 303,104–434,175，两处
`start`/`size` 完全吻合，说明 sysfs 与 GPT 两条路径读数一致。

`gpt-fdisk.txt` 里的 `Disk identifier (GUID): ab6f3888-…-80941dcb40bc` 是**镜像固有**
的 GPT 磁盘标识（同一固件所有设备相同），不是设备唯一指纹；该文件与本轮前两次采集
**逐字节相同**，可证其不随设备变化。前两轮已同样公开，此处延续。

## 其余与前轮一致的项

UART0 `0x05000000` / PH0-PH1 `uart0` / `ttyS0` 115200 / 24 MHz；CPU `0-3` online，
`cpufreq-dt` + `schedutil`，480–1,512 MHz；PMIC 绑在 `5-0034`（`axp2202`，
`axp20x-i2c`）@ TWI5，配置为 AXP2101 框架 + `AXP2202_POWER`，
`CONFIG_MFD_AXP20X_I2C is not set`；5 条 `uart0_jtag` pinctrl 告警。

## 脱敏记录

详见 `REDACTION.md`。五个文件、同一套幂等替换。脱敏后复扫：序列号 0、MAC 0、
本机主机名/用户名/路径 0。`env-report.json` 与 `toc1-extracted/dtb-report.json`
脱敏后的哈希仍与 2026-11-27 相同（`a815ef31…` / `dc3e662b…`），再次说明这三个文件
之间只差本机路径。

DTB 重解析仍 573 节点、`model=sun50iw9`、无序列号；8 个 JSON 全部有效。

## 判读边界

- `blkid -p` 是只读的超级块探测，但**它确实读取了分区起始处的介质内容**；
  本轮未从中提取任何文件、未挂载、未写入。若后续要求"零介质读取"，应把这一项
  从采集器里去掉。
- Linux post-boot 视图，不是 BL33 入口状态。
- 未读 `/dev/mem`、未做 MMIO/SMC、未执行 payload、未写存储。
  `hardware_applied = 0`，`H700_MEMORY_LAYOUT_APPROVED` 未设置。
