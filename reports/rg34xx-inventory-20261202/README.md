# RG34XX 只读 Inventory 复采（2026-12-02）：启动链指纹与 11-22 完全一致

**结论：** 这次在 `porting/linkslot-1.0.45-feasibility` @ `865fca47` 上用仓库自带 `scripts/run-rg34xx-inventory.ps1` 重跑了一次完整只读采集。Boot0 两份副本、TOC1 整包与四个组件、运行内核 GNU build ID、磁盘容量和 MemTotal **与 2026-11-22 首轮逐项相同**，说明该卡的 stock 启动链在 10 天内没有漂移，也说明采集/解析链路可重复。本次新增的只读通道（显示、UART、I2C/PMIC、input、TEE/ION、CPU power + SID cell）给出 Linux 运行期状态，仍**不构成** BL33 交接时刻的任何所有权证据，P1 判据不变。

## 1. 执行方式

| 项目 | 值 |
|---|---|
| 仓库 / 分支 | `dengzhan007/Linkslot-Pico-for-H700`，`porting/linkslot-1.0.45-feasibility` |
| 提交 | `865fca479da898be2f41918219bb5af96c8b9c64`（拉取后 fast-forward，工作区干净） |
| 命令 | `powershell -ExecutionPolicy Bypass -File .\scripts\run-rg34xx-inventory.ps1` |
| 主机时间 | 2026-12-02 15:56:26 +08（脚本戳 `20261202-155626`） |
| ADB | 唯一一台已授权设备，`adb shell id -u` = 0（无需提权、未改启动参数） |
| 块设备 | `/dev/mmcblk0`，由 `/proc/cmdline` 的 `root=/dev/mmcblk0p5` 推导并校验一致 |
| 主机输出 | `build/rg34xx-inventory-20261202-155626`（32 个文件，18,623,787 B 拉回） |
| 退出状态 | 采集、Boot0 解析、TOC1 解包、FDT/env/memory-map/SID 解析全部成功；PFN 解码器给出 fail-closed 结论 |

设备端 RTC 未设置，`summary.txt` 的 `captured_at` 是 `Thu Jan 1 00:02:07 UTC 1970`；本报告一律使用主机时间，不用该字段。

## 2. 与 2026-11-22 的一致性

| 指纹 | 2026-11-22 | 2026-12-02 | 结果 |
|---|---|---|---|
| Boot0（LBA 16）整段 | `bf886995…19289f` | `bf886995…19289f` | 相同 |
| Boot0（LBA 512）整段 | `4701a85e…afa9f5d` | `4701a85e…afa9f5d` | 相同 |
| TOC1 整包 | `e6c20e3a…ba4604` | `e6c20e3a…ba4604` | 相同 |
| u-boot / monitor / dtbo / dtb | `4d60a22f` / `676bc020` / `4bee2817` / `c28c8738` | 同左 | 四个组件都相同 |
| 内核 GNU build ID | `a1d211f8…7b68` | `a1d211f8…7b68` | 相同 |
| 磁盘容量 | 30,375,936 × 512 B | 同 | 相同 |
| MemTotal | 996,700 kB | 同 | 相同 |

因此本轮不是"另一台机器"或"另一张卡"：同一台 RG34XX、同一张 stock SD 卡，boot 链字节级未变。这同时排除了 11-22 之后任何"固件被自动更新写回"的可能。

## 3. 启动链指纹（本次读回）

| 区域 | 长度 | 关键字段 | SHA-256 |
|---|---|---|---|
| Boot0 primary（LBA 16） | 头部声明 131,072 B（采集 128 KiB） | debug byte `3`，checksum `0x9f548d9c` 有效；`0x38` 候选 LPDDR4 672 MHz；首扇区后主体 `ff847db9…` | `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f` |
| Boot0 secondary（LBA 512） | 头部声明 65,536 B（采集 128 KiB） | debug byte `0`，checksum `0x0b9a22e5` 有效；`0x9f4`/`0xa74` 备用块分别为 LPDDR3/LPDDR4 672 MHz；主体 `1bdc26d9…` | `4701a85e4db7e8339b91b92f691a83cc954ec63a09369087c2e41d80eafa9f5d` |
| TOC1（LBA 32800） | 1,310,720 B | checksum `0x5923eb81`，4 items，边界与不重叠校验通过 | `e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604` |
| env（GPT `PARTNAME=env`，mmcblk0p3） | 16,777,216 B | CRC32 `0xe3b6e401` 有效，覆盖 131,068 B / 131,072 B 映像，25 个变量 | `8dd964ef0d525071626040d7cdce6c16925aaa6108d35558a0a5f032592b78a2` |

TOC1 组件：`u-boot` 1,048,576 B / `monitor` 107,216 B / `dtbo` 2,336 B / `dtb` 144,384 B，hash 见 `toc1-extracted/manifest.json` 与第 2 节。monitor 与 BaseOS 已固定的 BL31 指纹仍完全一致。

两份 Boot0 的整段 SHA 不同，但差异仍落在已知可变区（首扇区 training words + debug/Length 字段 + 主体），与 11-22 的结论一致，不能作为损坏判据。

env 中 `bootcmd = run setargs_nand boot_normal`、`nand_root=/dev/nand0p4`，而实际内核命令行来自 `setargs_mmc`（`root=/dev/mmcblk0p5`）；这是 stock 在 MMC 启动时改写 `bootargs` 的结果，本次采集没有验证该改写的具体代码路径。

## 4. 运行期内存地图

| 来源 | 结果 |
|---|---|
| `/proc/iomem` System RAM | `0x40000000`–`0x7fffffff`（1 GiB） |
| memblock memory | 1 段：`0x40000000`–`0x80000000`，共 1,073,741,824 B |
| memblock reserved | 46 段，首段 `0x40080000` + 17,620 KiB（kernel image 区） |
| `MemTotal` / `MemFree` / `MemAvailable` | 996,700 / 715,952 / 790,764 kB |
| CMA | `CmaTotal` 65,536 kB、`CmaFree` 64,416 kB；但 `/sys/kernel/debug/cma` 本次 **not_present**，故 `cma_areas` 为空 |
| framebuffer | base `0x7bf24800`，720×480、32 bpp、stride 2,880 → `[0x7bf24800, 0x7c076000)`，与 `disp_reserve=1382400,0x7bf24800` 精确吻合 |
| 标准 `/reserved-memory` | live FDT 中仍不存在 |

与 11-22 的差异只有一项：11-22 曾从 debugfs 拿到 64 MiB CMA 候选基址，本轮 debugfs 未导出 `/sys/kernel/debug/cma`，因此 **CMA 物理区间在本轮为 UNKNOWN**。`CmaTotal` 非零只证明 CMA 总量，不能推出地址；这属于接口可见性差异，不是内存布局变化，也没有被用来放宽任何判据。

`/proc/iomem` 中 `0x030f0000-0x030f0fff` 被 `/iommu@030f0000` 占用，显示引擎运行态 `mgr0 … iommu[1]`、framebuffer 以 IOVA `0xff800000` 呈现。这些是 **Linux 驱动已接管后**的事实，只能说明该 IOMMU 在运行期被使用，不能反推 BL33 时刻的归属或使能状态。

## 5. 新增只读运行时证据

| 文件 | 关键内容 |
|---|---|
| `display-runtime.txt` | de_rate 696 MHz，面板 720×480 输出 60.2 fps，`mgr0` 通道 `iommu[1]`、fb addr `0xff800000`，backlight 13，irq 计数 7,559 |
| `uart-runtime.txt` | 仅记录 `earlyprintk=sunxi-uart,0x05000000` / `console=ttyS0,115200` 与已挂载 procfs/sysfs 文本；显式标注 `no_devmem=1`、`no_mmio_reads_or_writes=1`、未做 UART CCU/reset/pinmux 写 |
| `i2c-pmic-runtime.txt` | PMIC 走 twi5 / `5-0034`（AXP2202），仅从已存在 sysfs/dmesg 读取；`no_i2c_device_open`、`no_i2c_bus_scan`、`no_pmic_register_read_or_write` |
| `input-runtime.txt` | 三个输入设备：`axp2202-pek`（PMIC 电源键，`event0`）、`ANBERNIC-keys`、`dierct-keys-polled`（厂商驱动名原样保留）；仅列设备节点，不读事件流 |
| `tee-ion-runtime.txt` | `CONFIG_ION=y`、`CONFIG_TEE=y`、`CONFIG_OPTEE=y`、`CONFIG_DMA_CMA=y`；`/dev/ion` 存在，`/dev/tee0` 与 `/dev/teepriv0` **NOT_PRESENT**，dmesg 记录 `optee: api uid mismatch`；不调用任何 ioctl |
| `cpu-power-runtime.txt` | CPU online/present、cpufreq policy 当前频率、thermal zone/trip、regulator/clk readback、NVMEM provider 元数据 |
| `sid-cell-report.json` | speed cell 原始 `0x6c00`：**不匹配** pinned vendor 字面集合，仅被 mainline 参考解码标为 candidate bin 5；thermal cell 四路 12-bit 校准原始值 2835 / 2841 / 2838 / 2842，出厂温度原始字 280（28.0 ℃）。`opp_authorization=not_approved`、`calibration_status=not_certified` |
| `kernel-build-id.json` | 从 `/sys/kernel/notes` 的 `NT_GNU_BUILD_ID` 解出 `a1d211f8…7b68`，notes 输入 SHA `6065c1a7…e12d` |

SID 结论必须按原文读：vendor `sun50i-cpufreq-nvmem.c` 存在 2-byte cell 被当 `u32 *` 解引用的长度不匹配风险，故 `0x6c00` 只作为原始证据，**不推导 OPP mask、不放行任何电压/频率**。

## 6. DRAM retention 页的 PFN 元数据（fail-closed）

针对 stock BL31 DRAM 源窗口 `[0x40000000,0x40000140)` 所在页：

- PFN `0x40000`，页 `0x40000000`–`0x40001000`，窗口完整落在页内。
- `kpageflags = 0x2c`（`KPF_UPTODATE` + `KPF_LRU`），`page_mapcount = 0`，`page_owner` 不可用。
- 分类 **`NO_MAPPING_OBSERVED_AT_SAMPLE`**，闸门 **`BLOCKED_OWNERSHIP_NOT_PROVEN`**。
- 对照页 `0x60000000`：`kpageflags = 0x400`（`KPF_BUDDY`）但 `kpagecount = 0xffffffffffffff81`，被标为 **`INCONSISTENT_OR_RACY_KPAGE_METADATA`**，同样不可用。

即：没有观察到映射**不等于**该页空闲或可写。`H700_MEMORY_LAYOUT_APPROVED` 仍为 `false`，本轮不产生 scratch，也不构成 canary 授权。

## 7. 安全边界

- 设备侧只对 `/dev/mmcblk0` 执行 `dd if=…` 读取，输出全部写在 `/tmp/rg34xx-inventory-20261202-155626`，未向块设备发任何写命令；未执行 `fw_setenv`、`flashcp`、`reboot`、`sunxi-fel`，未进入 FEL，未改 U-Boot 环境或启动参数。
- 主机侧只做 `adb push` 脚本、`adb pull` 结果与离线解析；未读取 `/dev/mem`、未做 MMIO、未调用 SMC/PSCI、未加载模块。
- 全程一次采集，无重启、无冷启动、无镜像写入。
- 安全闸门保持：`bootable=false`、`installable=false`、`hardware_qualified=false`、`H700_MEMORY_LAYOUT_APPROVED=false`、`payload_execution_authorized=false`；`hardware_applied` 不变（仍为 5）。

## 8. 未公开的原始数据（脱敏说明）

原始 `cmdline.txt`、`live-fdt.dtb`、`live-fdt.json` 含设备序列号，`env-partition.bin` 与 Boot0/TOC1 原始二进制属于厂商固件，**均未进入本归档**，仅在本机 `build/` 保留。归档内的 JSON/TXT 已把主机绝对路径改写为 `build/rg34xx-inventory-20261202-155626/…`；已复查不含序列号、MAC 或主机路径。

## 9. 归档清单

| 文件 | 说明 |
|---|---|
| `summary.txt` | 采集器自述：块设备、容量、扇区、root 推导、env 来源 |
| `raw-sha256.txt` | 五份原始捕获的 SHA-256 与两份 Boot0 比较结论 |
| `boot0-primary.json` / `boot0-secondary.json` | Boot0 头部、checksum、DRAM 候选与 DRAM.ext 表解析 |
| `toc1-extracted/manifest.json` | TOC1 容器校验与四个组件 hash |
| `env-report.json` | env 变量、CRC 覆盖范围与限制说明 |
| `kernel-build-id.json` | GNU build ID 解码结果与来源 |
| `memory-map-report.json` | memblock / framebuffer / CMA 交叉引用 |
| `iomem.txt`、`meminfo.txt`、`partitions.txt`、`cpuinfo.txt`、`gpt-fdisk.txt`、`device-and-block-layout.txt` | 运行期资源与分区原始视图 |
| `dmesg-hardware-lines.txt` | DRAM/面板/PMIC/MMC/串口/保留内存相关内核日志行 |
| `kernel-driver-provenance.txt`、`cpu-power-runtime.txt`、`tee-ion-runtime.txt`、`display-runtime.txt`、`uart-runtime.txt`、`i2c-pmic-runtime.txt`、`input-runtime.txt` | 只读运行期 provenance 与各子系统状态 |
| `sid-cell-report.json` | SID speed/thermal cell 离线解码（OPP 未授权） |
| `dram-pfn-metadata/` | PFN 元数据解码与 v4.9.170 定义来源 |
| `SHA256SUMS.txt` | 上述文件校验和 |

## 10. 对 P1 的影响

无正向前进，只增加约束：

1. 复采证明 stock 启动链指纹稳定，P1 讨论的对象（`e6c20e3a…` TOC1、`676bc020…` monitor）没有变化，既有静态审计结论继续有效。
2. 新增运行期事实（IOMMU aperture 被 `/iommu@030f0000` 占用、显示引擎 `iommu[1]`）进一步说明 **DMA/IOMMU 在 Linux 阶段是活跃 owner**，但这属于 Linux 驱动接管之后的状态，不能替代 BL33 交接时刻证据，也不能据此排除或确认其他 master。
3. CMA 物理基址本轮缺失，`0x40000000`–`0x80000000` 仍只是"内核可见 RAM"，不是可用裸机窗口。
4. `H700_MEMORY_LAYOUT_APPROVED` 仍 `false`，没有获批 scratch，也没有新的实机授权；下一步仍是按 P1 前置判据补齐 CPU1–CPU3、DMA/IOMMU 与 secure world 的独立证据。
