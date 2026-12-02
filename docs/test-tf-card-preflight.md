# RG34XX 专用测试 TF 镜像：写卡前检查清单

**状态：** 历史 UART 候选见 §3.5，2026-12-01 两次冷启动见 §6、§7。**当前 P0 watchdog 候选见 §3.6**：CI 已完成同代 native loader/SPL/capsule/整卡镜像构建，整盘声明范围与读回检查通过；用户于 2026-12-02 授予该精确 SHA 的一次实机冷启动授权，现待专用测试卡写入/读回与 UART 采集。`bootable=false`、`installable=false`、`hardware_qualified=false` 不变；BL33 slot memory ownership gate 未闭合，**任何进一步上机仍需另行授权**。此清单与 §4.5 记录操作条件，授权本身须逐次取得。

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

## 3.6 P0 v1 watchdog 一次性实机测试候选（2026-12-02，已消费）

候选镜像已由 host CI 构建并独立复核，**仅用于本节指定的一次性诊断测试**。

| 项 | 值 |
|---|---|
| 文件 | `rg34xx-h700-test-candidate.img.zst` |
| 解压后镜像大小 | 1,498,415,104 B（2,926,592 × 512 B） |
| **解压后整卡镜像 SHA-256** | `4935c4e512af62cbebc29669beef44385f61eb594eb3406bafe37b5e077121c6` |
| 压缩文件大小 | 93,877,574 B |
| 压缩文件 SHA-256 | `8e0afb86907d7067171b25a70cbef4844d5c9444a441172429cd3d364cc88101` |
| 源整卡镜像 SHA-256 | `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0` |
| P0 LK raw | 7,924 B；SHA-256 `26cd79d354789efdff4cf48392ce27c31ed05c4719e72f3e66ff243ee13cce7f` |
| P0 参数（v1，缺陷配置） | feed count = **8**；CPU delay iterations = **750,000,000**（迭代数，不是秒数；≈ 一个完整窗口，见 §3.7） |
| 同代 firmware SHA-256 | `26c823a8d1642455f2fd374db34707387398d9b7f1c14573868f5d6408bea2da` |
| 同代 capsule SHA-256 | `5603b38683438cf091da174004fe4f5489275d7bd606ab948de5853e5bde8020` |
| generation | `b32ac527b8247e2a24fb2507ec778d70dc05883486c485b3a6b112aadac30f55` |
| CI 复现 | [run #36](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46793571144)，commit `2984d8b5b52f47d2515aba274c13bd9658034302`，artifact #15562654261 |
| `readback_checks` | capsule exact / secondary Boot0 unchanged / BOL4 unchanged / firmware exact / all outside declared ranges unchanged：**全部 true** |
| 源镜像 | `source_unchanged=true`；改动仅为 LBA16 128 KiB capsule 与 p4+40 MiB 287,232 B firmware |
| 资格标志 | `bootable=false` / `installable=false` / `hardware_qualified=false` / `device_io_performed=false` / `payload_execution_authorized=false` / `H700_MEMORY_LAYOUT_APPROVED=false` |

独立复核已对压缩文件执行 `zstd -t`，并将压缩文件解码后重算整卡 SHA，均与上述值相同。artifact 内 `candidate-artifact.json` 与 `preflight.json` 的 hash、generation、参数和五项读回检查一致。

**本次唯一验收目标：** 在一次冷启动中观测到从 `H700_WDT_HEARTBEAT=0x00000001` 连续递增到 `H700_WDT_HEARTBEAT=0x00000008`。750,000,000 是有界 CPU delay 迭代数，不能按迭代数推导实际秒数。完整 8 条序列若能出现，说明喂狗动作在本次运行中跨越了多个 watchdog 窗口；最后一次喂狗后进入 `platform_halt()`，预期 watchdog 再复位到 stock 启动链。UART chunk 时间只作粗略观测，不是校准时钟。

**v1 执行结果（2026-12-02 10:37 +08，已消费，未通过）：** 只观测到 1 条心跳（`+16.927 s`），随后静默 16.806 s，stock BOOT0 在 `+33.733 s` 出现；判读 `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8）。原因已定位到循环时序：v1 先打印心跳再喂狗，最后执行 750,000,000 次延迟（实测 ≥16.79 s，约等于一个窗口），于是第 2 条心跳永远来不及打印，捕获无法区分"喂狗延展了窗口"与"喂狗无效"。证据归档在 reports 分支 `reports/p0-wdt-heartbeat-20261202/`。修复见 §3.7。

**本次授权范围（v1，已消费）：** 仅对上表整卡 SHA `4935c4e512af62cbebc29669beef44385f61eb594eb3406bafe37b5e077121c6`，RG34XX 非 SP，专用可牺牲测试 TF，receive-only UART（GND→P1、RXD→P3、TXD 悬空，115200 8N1），执行**一次**冷启动，最长采集 120 秒。不得换镜像、换卡后重复启动、不得进行第二次冷启动、不得写内存 canary/RTC/GP 寄存器。原系统卡必须物理拔出并保留。授权只绑定此 SHA，不提升全局 memory ownership 或产品资格标志。

**执行步骤：**

1. 下载 run #36 的 artifact `h700-p0-wdt-minimal-lk-candidate-46793571144`，取其中 `candidate/rg34xx-h700-test-candidate.img.zst`；先核对压缩 SHA，再解压并核对整卡镜像 SHA。
2. 将原系统卡物理拔出并保存。只把解压后的整卡镜像写入专用牺牲测试卡；写卡后整盘读回镜像长度字节并校验 SHA 必须等于 `4935c4e5…`，不相同不得上机。
3. USB-UART 只接 GND→P1、RXD→P3，TXD 悬空；先启动采集，再给掌机上电。COM 端口号按本机设备管理器实际编号替换：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 -Capture -Port COM3 -Baud 115200 -Seconds 120 -Dir "F:\uart" -ExpectedHeartbeatCount 8
   ```
4. 等采集结束，保存并上传对应的 `.log` 与原始 `.bin`。不要为了“确认结果”再重启一次。若 stock fallback 启动后运行 `baseos-update` 并还原测试卡，是既有回退机制；本次观测结束后关机并移除测试卡，不再用这张卡进行第二次启动。

判读：P0 心跳序列合格时打印 `P0 verdict: PASS_HEARTBEATS_ONLY`；若 boot fallback 随后出现，整体 boot verdict 仍可能是 `PASS_WITH_FALLBACK_BOOT`（exit 6），这表示 P0 序列通过但没有取得持续启动权；心跳缺失、跳号或 feed error 则为 `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8）。任何结果都不代表 BL33 内存所有权已获批准。

## 3.7 P0 v2：已执行（2026-12-02 13:25），仍是 1/8 心跳

修复后的循环顺序固定为 **喂狗 → 打印本轮心跳 → 有界延迟**，因此"心跳 N"等价于"第 N 次喂狗已返回"。参数取值必须同时满足两个方向：

| 约束 | v2 取值 | 结果 |
|---|---|---|
| 单步延迟 | 150,000,000 次迭代（当时按"≈44.7 M 次/秒、约 3.4 s"估的） | **估算错误**：实测该步长仍 ≥16.774 s，速率实为 ≤8.94 M 次/秒 |
| 心跳首末跨度 | 原估 7 × 约 3.4 s ≈ 23.8 s | 未发生，只出现 1 条 |

**v2 实测（整卡 SHA `0279d25d…`，写卡读回逐字节一致后单次冷启动）：** `H700_WDT_HEARTBEAT=0x00000001` 出现在 `+26.724 s`，静默 **16.774 s**，stock `BOOT0 is starting` 在 `+43.498 s`，`rg34xx login:` 在 `+50.995 s`；无 `H700_WDT_P0_FEED_ERROR`；诊断块与 08:47、10:37 两次一致（`DIAG_WDT_CTRL=0x00000000`、`CFG=0x00000001`、`MODE=0x000000b1`）。判读 `PASS_WITH_FALLBACK_BOOT` + `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8）。

**这一轮不能读成"喂狗无效"。** 只有 1 条心跳说明第 2 条来不及打印，即单步延迟仍吃满整个窗口；"喂狗有效"与"喂狗无效"在捕获上依然同形。v2 的失败点是延迟量级估算，落在参数上，不在喂狗原语上。

## 3.8 P0 v3：48 × 4,000,000 —— 已执行并通过（`PASS_P0_FEED_EXTENDS_WINDOW`）

v2 给出了速率上界：150,000,000 次迭代 ≥16.774 s，故 **≤8.94 M 次/秒**。v3 不再用"估算速率"，而是用这个上界反推两侧预算：

| 约束 | v3 取值 | 理由 |
|---|---|---|
| 单步延迟 | **4,000,000 次迭代**（按上界算 ≈0.45 s，即使实际慢一倍也仅 ≈0.9 s） | 必须远小于 16.7 s 窗口，保证第 2..48 条心跳打印得出来 |
| 心跳条数 | **48** | 48 × ≈0.45 s ≈ 21.6 s，跨越一个窗口；即使实际更慢，跨度只会更长 |

**v3 判据：** 48 条心跳连续递增全部出现，**且**第 1 条与第 48 条的时间戳跨度 ≥16.7 s（`-P0MinimumSequenceSpanSeconds`，默认 16.7）→ 阳性：喂狗确实在延展窗口。若序列在第 48 条之前断裂，且断点距入口约一个窗口（16.7 s）→ 阴性：喂狗未生效，停在 P0。断点位置本身还给出一次真实速率标定（断在第 N 条 ≈ 16.7 s / N）。

跨度判据不能省：若只要求"48 条齐全"，一个单步极短、总时长不足一窗口的配置即使完全没喂狗也能跑完，判据就失效了。

**产出 v3 的绑定状态（2026-12-02 13:47 +08 已回填 pin）：** `scripts/test-h700-lk-overlay.py` 的 `P0_HW_FEED_COUNT = 48` / `P0_HW_DELAY_ITERATIONS = 4000000`、`init.c` 的 feed count 上限（1..64）、判读器 `-ExpectedHeartbeatCount` 范围（0..64）与 workflow `P0_FEED_COUNT` / `P0_DELAY_ITERATIONS` 已同步改好。三处 pin 已指向 v3 link-only artifact（run 46817897984 @ `42a13697`，artifact #15574297077，raw 7,924 B，SHA-256 `76ad3226…`），独立下载核对的 manifest 报 `feed_count=48`、`delay_iterations=4000000`、六项 limit 全 false。第一次 reproduction run 46817898007 之所以失败，正是因为 pin 还在 v2、被 step 7 的 manifest 断言拦住 fail-closed，只上传了诊断包——不是构建损坏。新一轮 run 46819655137 正在构建整卡镜像。

**v3 候选已产出并核验（2026-12-02 14:02 +08，**未授权**）：** reproduction run 46819655137 @ `3600fc8b` success，candidate artifact #15575043481（93,737,099 B）。artifact ZIP SHA-256 `9502ffe558f8cee1b19162319a6d874ab29bb79c25a8215cc0dd89fb3334919f`；内层 `.img.zst` 93,877,574 B、SHA-256 `f45d3f0e5d6cd6ceccbcd61ae5e04179e543773f62eb5c6244e6ace923ec1e11`，`zstd -t` 通过；解压整卡 1,498,415,104 B、SHA-256 `9733a8611e9e9a657ccb95583ce1ea542e8d250cc404cc51aa4c8d29334a0698`；`p0.feed_count=48`、`delay_iterations=4000000`，五项 readback 全 true，六个安全门全 false。

| 校验层级 | 值 | 用途 |
|---|---|---|
| artifact ZIP | `9502ffe5…` | 只验证下载完整性 |
| 内层 `.img.zst` | `f45d3f0e…` | 只验证压缩包 |
| **解压整卡** | **`9733a8611e9e9a657ccb95583ce1ea542e8d250cc404cc51aa4c8d29334a0698`** | **写卡后读回必须精确等于它** |

写卡前仍需一次新的“仅此 SHA”授权。

**v3 执行结果（2026-12-02 14:17 +08，已完成）：** 整卡 `9733a861…` 写入 Disk 5 后整盘读回两次均匹配，单次冷启动、COM6 115200 8N1、180 s 窗口。**心跳 `0x01`–`0x2f` 连续 47 条，`+16.962 s` → `+176.636 s`，间隔 3.429–3.522 s，LK marker 之后无任何 stock 标记**，判读 `PASS_P0_FEED_EXTENDS_WINDOW`（exit 9）。**P0 通过。**

**这次唯一的过程失误是采集窗口，不是硬件：** 实测步长 3.471 s（4,000,000 次迭代），48 条需要 `16.962 + 47×3.471 ≈ 180.1 s`，而窗口只有 180 s，最后一条差 3.5 s 落在窗口外。原先 180 s 是按"≤0.45 s/步、全长 22 s"估的，实际全长约 166 s。

**今后的窗口规则（硬性）：** 采集窗口 ≥ `(feed_count × 实测单步秒数) + 入口耗时 + 余量`。未知步长时先按最坏情况取 5 s/步；48 条对应 **≥240 s**，且首次上机不要少于这个数。窗口不足只会把阳性判成截断档，绝不会把阴性判成阳性，所以宁可给长。

**判读口径（已固化在 `tools/h700-firstboot-verdict.ps1`）：** 三条互斥路径 —— ① N 条全齐且跨度 ≥16.7 s → `PASS_HEARTBEATS_ONLY`；② 连续 1..N（N<期望）、跨度 ≥3×16.7 s、marker 后无 stock 标记 → `PASS_P0_FEED_EXTENDS_WINDOW`（exit 9，截断档，必须打印观测数/期望数并声明尾条未观测、不推断）；③ 其余（跳号、跨度不足、有 fallback、出现 `FEED_ERROR`）→ `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8）。`-P0TruncatedMinimumSpanWindows 0` 可关闭截断档，回到严格计数。fixture 回归 8 项全 PASS。

**采集命令（v3 授权后使用）：**
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 -Capture -Port COMx -Baud 115200 -Seconds 180 -Dir "<输出目录>" -ExpectedHeartbeatCount 48
```
序列本身约 22 s，但入口前还有约 26 s 的 SPL/BL31 时间，因此窗口放宽到 180 s，避免尾段被截断。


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

1. **先算源与候选的 hash**（在 PC 上，不碰卡）：当前 P0 watchdog 8-feed 测试使用 §3.6 的整卡 SHA-256；§3.5 只保留为历史 UART 候选，不得混用其旧 hash。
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
6. 写完后先做一次**断卡自检**（不上机）：确认 GPT 表项仍在（`boot` 分区仍为 LBA 303104/131072）——写卡若错位到这里会立刻暴露。自检只读分区表，**不要打开资源管理器、不要双击盘符、不要让任何程序访问该卷**；自检结束立即 `Set-Disk -Number N -IsOffline $true` 再拔卡。

### 4.5.1 宿主改写 GPT 头不影响测试；Windows 挂载 FAT32 分区会影响

镜像的 GPT 是按镜像长度（1,498,415,104 B）写的，而测试卡实际是 29.72 GB。写卡完成后，Windows 会按卡的真实容量把 LBA1 里的 `AlternateLBA` / `LastUsableLBA` 指向卡末端并重算 header CRC —— 实测就是 10 个字节（偏移 528–531、545–547、561–563）。这不是写卡错误。

**这 10 字节与启动无关，可以忽略：**

| 读者 | 是否看 GPT |
|---|---|
| Boot0（LBA16 capsule / LBA512 secondary boot0） | 否，固定偏移直读 |
| SPL / BL31 / LK | 否，不解析分区表 |
| Linux 内核 | 只读 primary entries（LBA2 起），备份表位置不符仅打印警告，不阻断启动 |

**真正会污染证据的是另一件事：** Windows 会自动挂载卡上的 FAT32 `boot` 分区，并在其中创建 `System Volume Information`，同时改写 FSInfo 空闲计数与 FAT 链。这改变的是**启动分区本身的字节**，破坏"同一镜像、同一字节、同一行为"的前提；而且在失败时无法排除"内核/initrd 读取被这些改写影响"。这跟 GPT 头那 10 字节是两回事。

因此写卡工具的结论是：**Rufus 可以用**（镜像内容写入正确），前提是写完立刻让盘离线/直接拔卡，不给 Windows 挂载窗口。若某次读回整卡 hash 只差 GPT 头那几个字节、其它区域逐字节相同，可判"内容合格、宿主改写"，允许上机；**只要差异落到 boot 分区或其他任何数据区，一律不合格**。

**别指望"不打开盘符"就安全。** 写入 boot 分区的不是杀毒软件，而是 automount 开启时 Windows 对到达卷的初始化：创建 `System Volume Information` 与 `$RECYCLE.BIN`、更新 FSInfo 空闲簇计数与 FAT 访问日期。杀软只是让这个过程更频繁（国产安全软件的 U 盘保护会主动挂载扫描），即使纯只读扫描，在 FAT32 上也会更新目录项访问时间。所以要在**挂载之前**就掐掉：

```powershell
mountvol /N                                        # 写卡前：关闭自动挂载新卷（全局，需恢复）
# ... Rufus（DD 镜像模式）写入 ...
Get-Disk | Format-Table Number,FriendlyName,BusType,Size -AutoSize   # 认准整盘号 N
Set-Disk -Number N -IsOffline $true                # 写完立刻离线，卷不再挂载
# 拔卡 -> 插掌机
mountvol /E                                        # 本次流程结束后恢复自动挂载
```

`mountvol /N` 是全局设置，期间插入的任何可移动盘都不会自动分配盘符；忘记 `/E` 会导致后续 U 盘"插了没反应"，流程结束务必恢复。

**实测补充（2026-12-02 14:12，v3 写卡）：`mountvol /N` 挡不住安全软件的卷级挂载，真正的防线是只读钳制。** 当次流程是 `mountvol /N` → `diskpart clean` → 整盘写入 → 写后立刻 `Set-Disk -IsReadOnly $true` → 读回。写入+读回 `RESULT=MATCH`，但随后火绒仍把卡扫了出来，Windows 又把 FAT32 boot 分区挂成 `I: BASEOS`（盘符分配发生在卷被驱动挂载之后，`/N` 管不到这条路径）。此时再读一次整盘：**SHA-256 仍然是 `9733a861…`，第二次 `RESULT=MATCH`，零字节变化。**

结论：火绒能不能"看到"盘不重要，能不能**写**才重要；`Set-Disk -IsReadOnly $true` 把设备钳成只读后，卷级挂载与扫描都写不进去。因此正确顺序是**写完立刻置只读，然后才谈离线或拔卡**（可移动介质不支持 `Set-Disk -IsOffline`，会返回 `Not Supported: Removable media cannot be set to offline`，别指望这条）。想减少挂载本身，再用 `mountvol I: /P` 或 `fsutil volume dismount` 收尾，但它们只是清理，不是保证。

判定口径不变：只读钳制后读回整卡 hash = 期望值 → 允许上机；出现任何数据区差异 → 重写，不得上机。

## 4.6 执行顺序建议（先基线，后候选）

| 轮次 | 写什么 | 观察 | 若失败说明 |
|---|---|---|---|
| 1（基线）**已完成，不必重写** | 未修改的源镜像（hash 见 §3.5 的“源镜像”行） | 2026-11-30 两次冷启动已在 P3 读到 17 行 SPL→BL31→Linux 文本与 `rg34xx login:`，且该卡的 boot 分区与 LBA16 capsule 与本镜像逐字节相同（[control plan](h700-control-image-plan.md) §3.2） | —— 已验证 |
| 2（候选）**已执行 2026-12-01** | §3.5 的候选镜像 | 冷启动，P3 上读到 `H700_MINIMAL_LK_ENTRY` → **达成**（`+5.844 s`）；但 `+16.781 s` 后复位回退，stock 链跑到 `login:`，判定 `PASS_WITH_FALLBACK_BOOT` | 入口 PASS，启动权未建立；见 §6 |
| 3（重复冷启动）**已执行 2026-12-01 19:51** | 同一张候选卡，未重写 | 前 450 字节与第一次逐字节一致；**但无 marker**，BL31 之后直接进内核，判定 `STOCK_DISPATCH_ATTEMPT_CONSUMED` | capsule 的 RTC attempt 状态跨断电保持，候选一次性；见 §7 |

基线这一轮**不需要再写**：2026-11-30 的两次冷启动已经把"这套卡 + 这套写卡 + 这条接线 + 这台设备"验证过，而且验的是同一份 boot 链（hash 级）。直接从候选开始，省一次写卡；如果候选静默需要更强归因，再回写基线做对照即可——那时它才真正派上用场。

若第 2 轮静默而第 1 轮正常，区分 SPL 与 LK 的办法是：把候选的 capsule 换回 stock capsule、只保留 LK loader，再试一次。若仍静默，问题在 LK；若恢复，问题在 capsule/SPL 侧。

## 5. 当前禁止事项与剩余门槛

**一般性/重复启动仍不得进行。** 仅 §3.6 精确 SHA 的 P0 候选已获一次性冷启动授权，且必须严格遵循该节的专用测试卡、整盘读回和 receive-only UART 条件；其他镜像、其他卡或第二次冷启动均未获授权。组装器验证的是文件和布局，不等于实机 BootROM 执行证明。当前 capsule 位于 stock primary LBA16（8 KiB）；独立 H700-family ROM 分析报告支持 128 KiB image load，并在 primary checksum failure 时回退 LBA512。该报告涉及 RG34XX-SP 与 RG40XX V，但原始 ROM dumps 未公开，因此对本机 RG34XX 非 SP 仍属家族级佐证，不是直接硅片资格化。通用 Allwinner 文档中的 LBA256 位置不能覆盖这份 H700-specific LBA512 证据，也不是把候选移位的理由。真正未闭合的门仍包括 BL33 槽硅片侧 ownership、跨 RMR3 的物理 WDT 保持，以及 BL33 入口处 UART0 的 clock/SPC/fuse 可访问性（P3/PH0/TX 板级 net 已实机确认；本机入口 access 仍未证实）。

因此当前状态仍为：

```text
bootable=false
installable=false
hardware_qualified=false
device_io_performed=false
payload_execution_authorized=false
H700_MEMORY_LAYOUT_APPROVED=false
```

“原卡不碰、测试卡可换”只解决测试介质可恢复性，不等于 DRAM ownership 批准。§3.6 的一次性 P0 执行授权已经给出，但不提升 memory ownership / hardware qualification，也不延续到重复启动或其他候选。首测输出验收采用 **UART0 可读字符及 8 条连续 P0 heartbeat**，不使用“亮灯/黑屏”替代验收。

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
