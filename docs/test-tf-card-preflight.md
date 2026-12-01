# RG34XX 专用测试 TF 镜像：写卡前检查清单

**状态：** UART-enabled 候选已由 CI 端到端重建、读回校验并上传压缩 artifact（见 §3.5）。**2026-12-01 已完成两次授权冷启动**（§6、§7），结果：入口 marker 达成，但候选在 capsule 协议下一次性、第二次按 stock 分派。`bootable=false`、`installable=false`、`hardware_qualified=false` 不变；BL33 slot memory ownership gate 未闭合，**任何进一步上机仍需另行授权**。此清单与 §4.5 记录操作条件，授权本身须逐次取得。

## 1. 输入要求

> **2026-12-01 二次更正（取代 11-30 的“源镜像缺失”结论）：** artifact `#14609459432` 作为**组装源**完全合格，已下载、解包、六项 pin 全通过。11-30 的拒绝针对的是 boot 分区**组件** pin（BaseOS 自己的 kernel），而组装器从不校验 boot 分区内容，只校验几何 `LBA 303104/131072` 与引导链四处区域。候选 LK raw 已从 6,252 B 静默版切换到 6,420 B UART opt-in 版。本文件的 profile/组装章节不手写期望值（一律由 profile 派生）；唯一例外是 §3.5 的写卡对象对照值，那是交付时给人核对的数值，不是组装器输入。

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

对照组在**当前这一代不需要组装**（更正于 2026-12-01，原写法为“control 输出 `rg34xx-h700-control.img`”）：不打 LK 补丁的重建链与 pinned 厂商 release 逐字节相同，control 镜像恒等于源镜像，组装器按设计拒绝它（`control capsule equals the source capsule`）。因此“对照组”就是未修改的源镜像本身，直接写卡即可；`--mode control` 的门禁保留为回归资产。详见 [control image plan](h700-control-image-plan.md)。

> 两种模式在语义上仍然都写两个范围，但 control 的 firmware 写入在当前代际是 no-op（重建的 vendor loader 与厂版一致）。这不是缺陷，而是“重建链忠实”的证据。

成功后生成候选或对照镜像、`preflight.json` 和 `SHA256SUMS.txt`。输出目录必须不存在；禁止覆盖先前的候选、对照或原始备份。

## 3.5 本次写卡对象（已固定，无需再组装）

| 项 | 值 |
|---|---|
| 文件 | `rg34xx-h700-test-candidate.img` |
| 大小 | 1,498,415,104 B（2,926,592 × 512 B） |
| 候选 SHA-256 | `88d6ec7501379c6caa769a20dcc60047065154481a70f38ff842e228536b8918` |
| 基线（源镜像）SHA-256 | `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0` |
| 模式 | `candidate`（UART opt-in，非静默版） |
| 源镜像来源 | BaseOS-MultiFrontend artifact `#14609459432`，六项 pin 通过 |
| 写入范围 1 | offset 8,192 / 131,072 B，capsule `a7ede232742e76ee754a863d34f66d58c593523b985b612c402fe3f8bb9ff4dc` |
| 写入范围 2 | offset 197,132,288 / 287,232 B，firmware `37af672c5aa2e0e06832d67894aa2afeeb1d3cc1b7a39e21eaf5dee06380b52c`（内含 6,420 B raw `3ce4ce1e5a9c147e47b8a3a38a188e65dab933a31b26e93181a9ec587fdae41a`） |
| 与源镜像差异 | capsule 59 B + firmware 19,582 B（全部在 32 KiB loader extent 内）+ 其余 0 B |
| 读回 | `readback_checks` 五项全 true，`source_unchanged=true` |
| CI 复现 | `h700-uart-native-reproduction` run [#46561380945](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561380945)，artifact #15446063411（`h700-uart-minimal-lk-candidate-46561380945`） |
| 压缩交付 | `rg34xx-h700-test-candidate.img.zst`，93,876,875 B；SHA-256 `6cbcc52dd830ba12c127eb13b4e39fc19911caa721888fc32fbaae8dcd5d4cd2`；下载后 `zstd -t` 通过 |
| 候选资格 | `bootable=false` / `installable=false` / `hardware_qualified=false` / `device_io_performed=false` / `payload_execution_authorized=false` / `H700_MEMORY_LAYOUT_APPROVED=false` |

**预期观察**（对应验收）：唯一成功标记是 P3 上读到 LK 自己打印的 `H700_MINIMAL_LK_ENTRY`。

**2026-12-01 实测修正（重要）：**原先写"不会走到 Linux、不会出现 `rg34xx login:`"**已被实机证否一半**。实际观测是：marker 正常打印（`+5.844 s`），之后静默 16.781 s，然后 stock `BOOT0` 重新启动并完整走到 `rg34xx login:`。也就是说**同一份采集可以同时包含 marker 和 login**。因此：

- 出现 `login:` **不能**单独作为"刷错卡"的证据，必须同时看 marker 是否存在、以及两者的先后顺序；
- 出现 marker **也不能**单独作为干净通过，必须确认 marker 之后没有 stock 链重新启动；
- 判定脚本已按此新增 `PASS_WITH_FALLBACK_BOOT`（exit 6）。

**采集与判定脚本：** `tools/h700-firstboot-verdict.ps1` 把一次冷启动采集与判据合成一步（复用同目录的 `tools/uart-capture.ps1`，只接收、TXD 悬空、不接触任何块设备）：

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 -Capture -Port COM3 -Seconds 90 -Dir "F:\uart"
```

判定分类，且区分「工具没通」与「板子静默」：`PASS_MINIMAL_LK_ENTRY`（exit 0，命中 marker 且其后无 stock 标记）、`PASS_WITH_FALLBACK_BOOT`（exit 6，命中 marker 但之后 stock 链重新启动到 Linux/login，**记为入口 PASS + 启动权未建立**）、`FAIL_BL33_NOT_REPLACED`（exit 1，无 marker 却出现 U-Boot proper banner / `Linux version 4.9.170` / `rg34xx login:`）、`FAIL_BL33_ENTERED_NO_OUTPUT`（exit 2，SPL 与 BL31 打印后彻底静默）、`SILENT_NO_BYTES`（exit 3）、`UNKNOWN_TEXT_NO_KNOWN_MARKER`（exit 4）、端口打不开（exit 5）。各分支均已用历史 BaseOS 采集、本次实机采集与合成样本验证过。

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

## 4.5 写卡与整盘读回（操作流程，不是授权）

> 本节只描述动作顺序。是否执行、何时执行由现场操作者在当次决定；仓库内的 `device_io_performed=false` 指**手持设备**未被读写，写测试卡属于可恢复的介质操作，但不因此获得上机执行授权。

1. **先算源与候选的 hash**（在 PC 上，不碰卡）：`Get-FileHash <img> -Algorithm SHA256` 必须等于 §3.5 表里的候选 SHA-256。
2. **确认整盘设备**：Windows 用 `Get-Disk | Format-Table Number,FriendlyName,Size,BusType` 找到测试卡对应的 `PhysicalDriveN`（`BusType` 应为 `USB` 或 `SD`），核对容量 ≥ 1.4 GB 且不是系统盘。**只用整盘号，不用分区号**。
3. **写卡**：Win32DiskImager 选择该 `.img` 与上述物理盘写入；不勾选“仅读取”。balenaEtcher 等效。
4. **整盘读回校验**（只读，等价于 Python 侧 `O_RDONLY` 纪律）：以管理员 PowerShell 执行，逐块读取前 `Length` 字节并计算 SHA-256，必须等于候选镜像 hash。若卡容量大于镜像，读满镜像长度即停。

```powershell
$img = '<候选镜像路径>'                # 换成候选镜像的绝对路径
$dev = '\\.\PhysicalDriveN'          # 换成第 2 步核对的整盘号，逐字确认
$len = (Get-Item $img).Length
$h   = [Security.Cryptography.SHA256]::Create()
$fs  = [IO.File]::Open($dev, 'Open', 'Read', 'ReadWrite')
$buf = New-Object byte[] 4194304
$done = 0
try {
  while ($done -lt $len) {
    $n = [Math]::Min($buf.Length, $len - $done)
    $r = $fs.Read($buf, 0, $n)
    if ($r -le 0) { throw "short read at $done" }
    $h.TransformBlock($buf, 0, $r, $buf, 0) | Out-Null
    $done += $r
  }
} finally { $fs.Dispose() }
$h.TransformFinalBlock($buf, 0, 0) | Out-Null
'card : ' + (($h.Hash | ForEach-Object { $_.ToString('x2') }) -join '')
'img  : ' + (Get-FileHash $img -Algorithm SHA256).Hash.ToLower()
```

5. 两行 hash 相同才算写卡成功；不同则**不要上机**，重写或换卡。
6. 写完后先做一次**断卡自检**（不上机）：在 PC 上让系统重新挂载该卡，确认 GPT 表项仍在（`boot` 分区仍为 LBA 303104/131072）——写卡若错位到这里会立刻暴露。

## 4.6 执行顺序建议（先基线，后候选）

| 轮次 | 写什么 | 观察 | 若失败说明 |
|---|---|---|---|
| 1（基线）**已完成，不必重写** | 未修改的源镜像（hash 见 §3.5 的“源镜像”行） | 2026-11-30 两次冷启动已在 P3 读到 17 行 SPL→BL31→Linux 文本与 `rg34xx login:`，且该卡的 boot 分区与 LBA16 capsule 与本镜像逐字节相同（[control plan](h700-control-image-plan.md) §3.2） | —— 已验证 |
| 2（候选）**已执行 2026-12-01** | §3.5 的候选镜像 | 冷启动，P3 上读到 `H700_MINIMAL_LK_ENTRY` → **达成**（`+5.844 s`）；但 `+16.781 s` 后复位回退，stock 链跑到 `login:`，判定 `PASS_WITH_FALLBACK_BOOT` | 入口 PASS，启动权未建立；见 §6 |
| 3（重复冷启动）**已执行 2026-12-01 19:51** | 同一张候选卡，未重写 | 前 450 字节与第一次逐字节一致；**但无 marker**，BL31 之后直接进内核，判定 `STOCK_DISPATCH_ATTEMPT_CONSUMED` | capsule 的 RTC attempt 状态跨断电保持，候选一次性；见 §7 |

基线这一轮**不需要再写**：2026-11-30 的两次冷启动已经把"这套卡 + 这套写卡 + 这条接线 + 这台设备"验证过，而且验的是同一份 boot 链（hash 级）。直接从候选开始，省一次写卡；如果候选静默需要更强归因，再回写基线做对照即可——那时它才真正派上用场。

若第 2 轮静默而第 1 轮正常，区分 SPL 与 LK 的办法是：把候选的 capsule 换回 stock capsule、只保留 LK loader，再试一次。若仍静默，问题在 LK；若恢复，问题在 capsule/SPL 侧。

## 5. 当前禁止事项与剩余门槛

**当前不得据此镜像直接上机启动。** 组装器验证的是文件和布局，不等于实机 BootROM 执行证明。当前 capsule 位于 stock primary LBA16（8 KiB）；独立 H700-family ROM 分析报告支持 128 KiB image load，并在 primary checksum failure 时回退 LBA512。该报告涉及 RG34XX-SP 与 RG40XX V，但原始 ROM dumps 未公开，因此对本机 RG34XX 非 SP 仍属家族级佐证，不是直接硅片资格化。通用 Allwinner 文档中的 LBA256 位置不能覆盖这份 H700-specific LBA512 证据，也不是把候选移位的理由。真正未闭合的门仍包括 BL33 槽硅片侧 ownership、跨 RMR3 的物理 WDT 保持，以及 BL33 入口处 UART0 的 clock/SPC/fuse 可访问性（P3/PH0/TX 板级 net 已实机确认；本机入口 access 仍未证实）。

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

## 6. 2026-12-01 19:30 首次执行实测结果
| 项 | 值 |
|---|---|
| 采集文件 | `uart-COM3-115200-20261201-193022.log` / `.bin` |
| 字节数 / 块数 | 3,739 B / 32 块，首块 `+0.019 s`，末块 `+30.220 s` |
| 判定 | `PASS_WITH_FALLBACK_BOOT`（exit 6） |
| 前置 | 适配器自环自检通过；`GND→P1`、`RXD→P3`、`TXD` 悬空；采集先起、后上电 |

**时间线**

| 时刻 | 内容 |
|---|---|
| `+5.210 s` | `U-Boot SPL 2026.10 (Oct 02 2026 …)` |
| `+5.274 / +5.337 s` | `DRAM:` / `1024 MiB` |
| `+5.844 s` | BL3-1 banner → `Next image address = 0x4a000000` → `Next image spsr = 0x1d3` → **`H700_MINIMAL_LK_ENTRY`**（同一 402 B 块内） |
| `+5.844 → +22.625 s` | UART 全静默，16.781 s |
| `+22.625 s` | `[277]HELLO! BOOT0 is starting!` …… `DRAM BOOT DRIVE INFO: V0.651`、`chip id 0x6c00`、DRAM training、`Loading boot-pkg Succeed(index=0)`、`Jump to second Boot` |
| `+25.179 s` | 第二轮的 BL3-1 banner，`Next image spsr = 0x1d3` |
| `+26.817 s` | `Booting Linux on physical CPU 0x0` / `Linux version 4.9.170 #19` |
| `+30.220 s` | `rg34xx login:` |

**字节级证据（marker 处，bin 偏移 400–476）**

```
… Next image spsr = 0x1d3 \r\n  48 37 30 30 5f 4d 49 4e 49 4d 41 4c 5f 4c 4b 5f 45 4e 54 52 59 \n  5b 32 37 37 5d …
                               H 7 0 0 _ M I N I M A L _ L K _ E N T R Y   LF   [ 2 7 7 ]
```

- marker 只有 **LF**，而之前每一行 BL3-1 输出都是 **CRLF**：两者不可能出自同一个 writer，排除"stock 输出重放"。
- marker 与 BL3-1 末行在同一字节流内连续，中间无空档 → LK 在 BL33 入口**立即**具备了写能力。
- `HELLO! BOOT0` 紧接 marker 之后，中间无其他字节 → 静默期没有第三方输出，回退是从复位开始的干净重入。

**由此确证（可写入结论）**

1. 候选 LK 在 BL33 入口执行到了 `kmain`，并用自身 UART0 writer 输出了完整一行 —— A 的核心验收点达成。
2. BL33 入口处 UART0 至少对首字节序列可写，无需 LK 自行改 pinmux/clock。

**由此不能确证（不得写入结论）**

1. 候选是否保有启动权：**否**，复位后被 stock 链接回。
2. marker 之后 16.781 s 静默期内发生了什么、复位由谁触发：**未确定**。可检验假设包括 capsule/SPL 布防的 watchdog 无人喂狗、capsule 的 RTC GP14/GP15 尝试状态被判为已尝试后 fail-closed、以及其他复位源。
3. 为什么第二次启动走的是 BOOT0 miniloader 路径、而第一次走 SPL 路径：**未解释**。
4. 长时运行的 UART0 clock 连续性、SPC/fuse 权限、DRAM ownership、B 运行时：均未涉及。

## 7. 2026-12-01 19:51 第二次冷启动实测结果

同一张候选卡，**未重写**，操作与第一次完全相同。

| 项 | 第一次 19:30 | 第二次 19:51 |
|---|---|---|
| 采集 | 3,739 B / 32 块，`+0.019 → +30.220 s` | 783 B / 8 块，`+0.020 → +5.587 s` |
| SPL banner | `+5.210 s` | `+2.747 s` |
| `DRAM: 1024 MiB` | `+5.274 / +5.337 s` | `+2.810 s`（单块） |
| BL3-1 序列 | `+5.844 s`，402 B，末行后接 marker | `+3.317 s`，380 B，末行后接内核 banner |
| marker | **有** `H700_MINIMAL_LK_ENTRY` | **无** |
| BOOT0 重入 | 有（`+22.625 s`） | **无** |
| 内核 / login | `+26.817 s` / `+30.220 s` | `+3.821 s` / `+5.587 s` |
| 判定 | `PASS_WITH_FALLBACK_BOOT`（exit 6） | `STOCK_DISPATCH_ATTEMPT_CONSUMED`（exit 7，需 `-PriorLog`） |

**前 450 字节逐字节相同。** 两份 bin 在偏移 0–449 完全一致；第 450 字节处分岔：

```
第一次: … Next image spsr = 0x1d3 <CR><LF>  "H700_MINIMAL_LK_ENTRY" <LF>  "[277]"
第二次: … Next image spsr = 0x1d3 <CR><LF>  "[    0.000000] Booting Linux on physical CPU 0x0" …
```

**结论**

1. SPL 与 BL31 路径是确定的（字节级重复）。
2. 第二次 BL31 之后加载的是 **stock BL33**（u-boot 静默，与 2026-11-30 基线一致），候选没有参与。
3. 这符合 raw-capsule v2 的持久状态机语义：outer 依据 RTC GP14/GP15 attempt pair 与 retention 状态选择 stock 或 native（[M1 one-shot capsule audit](m1-oneshot-capsule-audit.md) §2.3）。第一次已提交 attempt pair，第二次按 stock 分派 —— **设计行为，不是刷错卡**。
4. 因此该候选在当前协议下**一次性**。要让 native 再跑一次，必须先让 attempt pair 回到未尝试状态；重写卡预期无效（RTC retention 与卡内容无关，属推断）。

**为什么旧判据会误报：**无 marker 却出现 Linux/login 时，`FAIL_BL33_NOT_REPLACED` 会判成"刷错卡"。脚本已加 `-PriorLog <上一份日志>`：当上一份含 marker、且本次前缀与上一份到 marker 处完全一致时，输出 `STOCK_DISPATCH_ATTEMPT_CONSUMED`（exit 7），不再误判。
