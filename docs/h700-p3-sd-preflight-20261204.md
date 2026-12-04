# H700 P3 SD 识别候选：构建参数与 preflight（2026-12-04）

本文件只描述**准备**：如何构建 P3 第一步的候选、构建出来的东西应当带哪些身份、上机时要看到什么、以及什么算通过。它不授权写卡或上电；实机执行必须另有"仅此 SHA"的一次性授权。

## 1. 目的与判据

在 BL33 内把 SDC0 初始化到只读，发出识别命令，读出 CID/CSD：

- 判据一：`DIAG_P3_SD_STAGE=0x00000000` 且 `DIAG_P3_SD_STAGE_NAME=ok`（CID CRC7 已在 `cid` 阶段强制）。
- 判据二：`SD_SECTORS_HI/LO` 解出的容量与该卡标称一致（采集 inventory 的那张卡为 **30,375,936** 扇区 / 14.5 GiB）。
- 判据三：捕获中出现完整的 `H700_P3_SD_BEGIN … H700_P3_SD_END`，且没有任何块读写命令。

**不做**：LBA 读取、FAT 挂载、写卡、DMA 提交、PIO 数据传输。P3 第二步（读 capsule 字节）不在本候选内。

## 2. 构建参数

`scripts/test-h700-lk-overlay.py` 的 P3 变体使用以下编译宏（`clang -marm`，AArch32）：

| 宏 | 值 | 作用 |
|---|---|---|
| `H700_BUILD` | 1 | 目标构建 |
| `H700_MINIMAL_BOOT` | 1 | 最小启动路径 |
| `H700_UART0_DEBUG_ENABLE` | 1 | 继承的 UART0 writer |
| `H700_WDT_P0_ENABLE` | 1 | 心跳喂狗，避免 16.7 s 窗口内复位 |
| `H700_WDT_P0_FEED_COUNT` | 48 | 与已通过的 P0 v3 一致 |
| `H700_WDT_P0_DELAY_ITERATIONS` | 4000000 | 同上；单步 ≤0.45 s |
| `H700_P2_MMU_ENABLE` | 1 | 安装 section 表（P3 的硬前置） |
| `H700_P3_SD_IDENTIFY_ENABLE` | 1 | 本步新增；缺 `P2_MMU` 时编译期 `#error` |

**刻意不带** `H700_SCRATCH_TEST_ENABLE`、`H700_P2_SYSTEM_REG_ENABLE`、`H700_P2_COHERENCE_ENABLE`：带上它们时 SD 闭包超出 32 KiB（链接实测 `runtime/BSS exceeds`），因此 P3 是独立镜像，不重复 P2 的 cache 证据；已执行过的 P0/P2 产物保持字节不变。

链接对象在 P0/P2 变体基础上追加：`h700_p3_sd_probe.o`、`sunxi_sd_card_init.o`、`sunxi_sd_cid.o`、`sunxi_sd_csd.o`、`sunxi_h616_sdc0_platform.o`、`sunxi_h616_sdc0_pins.o`、`sunxi_mmc_clock.o`、`sunxi_mmc_module_clock.o`。

SD 对象不使用 LK reference 的 include：那里的 `typedef int bool` 与自带 `size_t` 会和 clang freestanding 的 `stdbool.h`/`stddef.h` 冲突；改用仓库内的 freestanding `string.h`，并由 `h700_freestanding_mem.c` 提供 `memset`/`memcpy`，同时保留 `h700_p2_mmu_cache.o` 供 `init.c` 的判定表引用。

链接约束不变：`--no-undefined`、`_end ≤ 0x4a008000`、raw ≤ 32,768 B。

## 3. 产物与身份

| 产物 | 名称 | 必须核对 |
|---|---|---|
| raw | `lk-bl33-overlay-p3-sd-hardware-optin.bin` | 字节数、SHA-256（首轮构建 **23,572 B**，run 47243117985） |
| 清单 | `p3-sd-hardware-optin-link-only-manifest.json` | `schema=h700-p3-sd-hardware-optin-link-only-v1`、`checks` 五项 true、`limits` 六项 false |
| 整卡 | `h700-p0-wdt-minimal-lk-candidate-47250255595` | **1,498,415,104 B**，SHA-256 `3f9d287247873c7616d6239f2dd821edacaa26f2d267d83bbdd774bbb789eabd`（run 47250255595，p3 变体） |

清单里的 `configuration.p3_commands` 固定为 CMD0/CMD8/CMD55/ACMD41/CMD2/CMD3/CMD9/CMD7，SDSC 额外 CMD16；`p3_writes_blocks=false`。若清单与这些不符，**不要上机**。

**已接线（2026-12-04）：** reproduction 增加 `lk_variant` 输入（p0/p3）；p3 分支按 run id + 产物名解析、校验字节数/SHA、schema、命令清单与六项 limits，然后才交给打包步骤。首张 p3 整卡已产出（见上表）。**仍无任何实机授权。**

## 4. 观测接线

- 适配器：GND→P1，RXD→P3，**TXD 悬空**（receive-only，不得让适配器驱动板子）。
- 串口：115200 8N1，采集窗口 180 s，确认开始采集后人工上电一次。
- 现场：TF 卡当前内容是 `d46e893c…` 且已被 `baseos-update` 写回 stock；新实验必须整盘重刷并在写后读回校验，再 `Set-Disk -IsReadOnly $true`。

## 5. 采集必须包含的行（按顺序）

```
H700_MINIMAL_LK_ENTRY
H700_DIAG_BEGIN
DIAG_WDT_MODE / DIAG_SELF0 / DIAG_CPUCFG* / DIAG_GICD_*
H700_MMU_BEGIN
MMU_TABLE_DEV=0x00000000
DIAG_SCTLR_MMU=0x30c01827
DIAG_P2_BRANCH=cached
MMU_CANARY=0x5a5a1234
H700_MMU_END
H700_P3_SD_BEGIN
H700_P3_STAGE_PIO_CLOCK?
H700_P3_STAGE_BUS?
H700_P3_STAGE_PINS?
H700_P3_STAGE_IDENTIFY?
CID0..CID3 / CSD0..CSD3 / SD_RCA / SD_OCR / SD_SECTORS_HI / SD_SECTORS_LO
SD_CID_MID / SD_CID_OID / <product name>
H700_P3_SD_END
DIAG_P3_SD_STAGE=0x00000000
DIAG_P3_SD_STAGE_NAME=ok
DIAG_SYSCFG
H700_DIAG_END
H700_WDT_HEARTBEAT=... (连续 48 条)
```

## 6. 判定

| 观测 | 判定 |
|---|---|
| `STAGE=0` + `NAME=ok` + 容量与标称一致 | `PASS_P3_SD_IDENTIFIED` |
| 停在 `H700_P3_STAGE_*?` 且无后续行 | `FAIL_AT_<stage>`；该行即责任阶段 |
| `STAGE=0x6`（cid）/ `NAME=cid` | CID 字段非法或 CRC7 不通过 |
| 有心跳、`H700_P3_SD_END` 缺失但无复位 | 识别阻塞；记录最后一行与时间 |
| 出现块读写命令、DMA 提交或写卡 | **协议违规**，立即停止并报告 |

心跳结束后出现 stock `BOOT0` 属预期（`platform_halt()` 后无人喂狗），不构成本步失败；但它仍然说明**启动权未取得**，不改变任何闸门。

## 7. 时间预算

- 识别时钟 400 kHz，单条命令毫秒级；整个 P3 段应在心跳窗口内完成。
- 本变体的超时是**轮询计数**，不是毫秒：缺卡会在有界次数后停在 `identify`，不会挂死。
- 采集窗口 180 s 只覆盖心跳；若 P3 段异常耗时，以最后一行时间戳判断卡在哪一步。

## 8. 禁止与边界

- 不写卡、不上电，除非有"仅此 SHA"的一次性授权。
- `H700_MEMORY_LAYOUT_APPROVED=false`、canary 禁止、`payload_execution_authorized=false` 全部不变。
- 不断电池、不写 RTC/GP 寄存器来"复位尝试状态"。
- 不把本步结果表述为 P3 完成：CID/CSD 与板级 profile 的比对、以及 capsule 字节读取都还没做。

## 9. 授权模板（待用户填写 SHA 后生效）

> 授权对 SHA-256 `<整卡 SHA>` 的 P3 SD 识别候选执行一次 RG34XX 非 SP 冷启动。范围仅限该镜像、该卡、该次上电；观测为 receive-only（GND→P1、RXD→P3、TXD 悬空、115200 8N1、≤180 s）。该授权不延续到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 写入或任何额外探测，也不改变 `bootable/installable/hardware_qualified/H700_MEMORY_LAYOUT_APPROVED` 与全局 `payload_execution_authorized`。
