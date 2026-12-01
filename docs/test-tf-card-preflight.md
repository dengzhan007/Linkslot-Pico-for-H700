# RG34XX 专用测试 TF 镜像：写卡前检查清单

**状态：** host-only 镜像组装器已提供；当前输出仍是 `bootable=false`、`installable=false` 的候选镜像。此清单不构成设备执行授权。

## 1. 输入要求

> **2026-12-01 更正：** 本节原先规定的“源镜像取自 BaseOS test-image artifact #14609459432”**已失效**。该 artifact 的 Boot0 / TOC1 / Android boot 三项与 pinned `kernel-gzip.json` RG34XX profile 全部不符，已被 boot-component pin gate fail-closed 拒绝（见 2026-11-30 journal “RG34XX source artifact rejected”）。与 pinned profile 匹配的整卡源镜像目前仍缺失，是镜像组装的前置未闭合项。同时，候选 LK raw 已从 6,252 B 静默版切换到 6,420 B UART opt-in 版，本文件不再手写产物 hash。

期望值不再硬编码在本文件或组装器里，而是由 `scripts/make-h700-image-profile.py` 从 pinned builder 自身产出的三份 manifest 派生为一份 profile JSON：

| profile 字段 | 来源 |
|---|---|
| `generation` / `stock_boot0_sha256` / `loader` / `bol4` / `boot_partition` | native manifest |
| `firmware.{bytes,sha256,fnv}` | native firmware 实体文件（与 manifest 交叉校验） |
| `spl.{bytes,sha256}` | SPL manifest |
| `capsule.{bytes,sha256}` | capsule 实体文件（与 capsule manifest 交叉校验） |
| `lk_override` | native manifest 的 `lk_bl33_override`；**control 模式必须为 null** |

组装器在缺少 `--profile` 时直接拒绝运行，因此不会再出现“脚本里写着上一代 hash”的漂移。

三种镜像共用同一组装器与同一源镜像要求：

| 模式 | 写入范围 |
|---|---|
| `candidate` | LBA16 128 KiB capsule + p4+40 MiB firmware |
| `control` | LBA16 128 KiB capsule + p4+40 MiB 同代 firmware（loader extent = 重建的 vendor u-boot） |

模式由 profile 的 `mode` 字段决定；命令行没有 `--mode` 覆盖入口。两种模式都写两个范围，差别只在 firmware 的 32 KiB BL33 loader extent——这是 control 与 candidate 之间**唯一**的变量。

## 1.5 先校验源镜像（不写任何东西）

1.5 GB 的 BaseOS 整卡镜像在下载后、组装前先跑一次独立校验；它不需要 profile，也不需要三份 manifest：

```sh
python3 scripts/verify-h700-source-image.py --source-disk /path/to/baseos-rg34xx.img \
  --report out/source-report.json
```

校验 GPT 主/备 CRC 与表项一致、`boot` 分区几何 `LBA 303104/131072`、LBA16 primary Boot0（pinned stock 64 KiB 或有效 128 KiB eGON）、LBA512 secondary Boot0、p4+40 MiB pinned stock firmware、p4+48 MiB pinned BOL4。通过才返回 0，并在 `source-report.json` 里记录 `source_sha256` 供写卡清单引用。

## 2. 镜像组装器做什么

`scripts/build-h700-test-tf-image.py` 只创建一个新的普通文件，不接收 `/dev/sdX`、`PhysicalDriveN` 或其他块设备路径：

1. 校验整盘镜像的主/备 GPT header 和 partition-array CRC。
2. 校验 `boot` 分区几何：起始 LBA 303104，长度 131072 sectors（64 MiB）。
3. 校验源镜像 LBA16 的 primary Boot0：允许精确 pinned 64 KiB stock eGON，或 checksum-valid 的 128 KiB BaseOS eGON；并校验 LBA512 的 64 KiB secondary Boot0 exact stock hash，以及 capsule 内嵌原厂 Boot0/SPL。BaseOS CI image 当前使用 128 KiB primary eGON。
4. 校验源 p4+40 MiB 原生 firmware 与 p4+48 MiB BOL4 的 pinned SHA-256。
5. 校验 LK raw、native manifest、SPL manifest、capsule manifest、generation、firmware extent、eGON checksum 与配套关系。
6. 在**输出副本**中替换两个范围：LBA16 128 KiB capsule 与 p4+40 MiB firmware（`candidate` 的 firmware 内是 LK raw，`control` 的 firmware 内是重建的 vendor u-boot）。
7. 读回验证新内容、LBA512 备份 Boot0 与 p4+48 MiB BOL4 未改变，并逐字节比较声明修改范围之外的全部数据。

## 3. 生成镜像

先用 profile 工具把三份 manifest 与实体文件绑定成一份 profile，再交给组装器。**profile 是唯一的 hash 来源**，命令行不再传 raw/期望值：

```sh
python3 scripts/make-h700-image-profile.py \
  --mode candidate \
  --native-manifest  native/manifest.json \
  --spl-manifest     spl/manifest.json \
  --capsule-manifest capsule/manifest.json \
  --capsule          capsule/capsule.egon.bin \
  --firmware         native/firmware.bin \
  --lk-raw           lk-bl33-uart0-optin.raw \
  --output           profiles/uart-profile.json

python3 scripts/build-h700-test-tf-image.py \
  --source-disk      /path/to/matching-source.img \
  --profile          profiles/uart-profile.json \
  --lk-raw           lk-bl33-uart0-optin.raw \
  --capsule          capsule/capsule.egon.bin \
  --firmware         native/firmware.bin \
  --native-manifest  native/manifest.json \
  --spl-manifest     spl/manifest.json \
  --capsule-manifest capsule/manifest.json \
  --output-dir       out/candidate
```

对照组把 profile 换成 `--mode control` 生成的那份并去掉 `--lk-raw`，输出 `rg34xx-h700-control.img`；详见 [control image plan](h700-control-image-plan.md)。

成功后生成候选或对照镜像、`preflight.json` 和 `SHA256SUMS.txt`。输出目录必须不存在；禁止覆盖先前的候选、对照或原始备份。

## 4. 写卡前人工检查

- [ ] 确认设备是 RG34XX **非 SP**，不是 RG34XX SP / RG353PS。
- [ ] 源镜像来自已核验的 BaseOS-MultiFrontend CI artifact；build commit 与 SHA-256 记录在 `preflight.json`，不把用户原卡当构建输入。
- [ ] 原卡已物理拔出并妥善保存；后续只使用可牺牲、可替换的专用测试卡。
- [ ] 候选镜像 `preflight.json` 中所有 `readback_checks` 均为 `true`，且 `source_unchanged=true`。
- [ ] 候选镜像 SHA-256 与 `SHA256SUMS.txt` 一致。
- [ ] 目标测试卡容量不小于镜像文件大小，逻辑扇区大小为 512 B；确认系统识别出的整盘设备路径，不使用分区路径。
- [ ] 目标卡所有分区已卸载；确认不会误选电脑内置盘、原系统卡或其他外接盘。
- [ ] 写入前再次核对目标设备型号、容量、可移动属性和设备路径；写入后整盘读回并与候选镜像逐字节/哈希核对。
- [ ] 保留原卡不动；若测试失败，断电后移除测试卡，恢复原卡。

## 5. 当前禁止事项与剩余门槛

**当前不得据此镜像直接上机启动。** 组装器验证的是文件和布局，不等于实机 BootROM 执行证明。当前 capsule 位于 stock primary LBA16（8 KiB）；独立 H700-family ROM 分析报告支持 128 KiB image load，并在 primary checksum failure 时回退 LBA512。该报告涉及 RG34XX-SP 与 RG40XX V，但原始 ROM dumps 未公开，因此对本机 RG34XX 非 SP 仍属家族级佐证，不是直接硅片资格化。通用 Allwinner 文档中的 LBA256 位置不能覆盖这份 H700-specific LBA512 证据，也不是把候选移位的理由。真正未闭合的门仍包括 BL33 槽硅片侧 ownership、跨 RMR3 的物理 WDT 保持、UART0 板级接入与观测。

因此当前状态仍为：

```text
bootable=false
installable=false
hardware_qualified=false
device_io_performed=false
payload_execution_authorized=false
H700_MEMORY_LAYOUT_APPROVED=false
```

“原卡不碰、测试卡可换”接受的是测试介质可恢复性，不等于 DRAM ownership 批准，也不等于允许上机执行。真正首测前仍须完成独立 memory/observation/execution gates，并由现场操作者取得明确的该次启动授权。首测输出验收采用 **UART0 可读字符**，不再使用“亮灯/黑屏”作为替代验收。
