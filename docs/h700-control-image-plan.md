# RG34XX 首测对照组镜像（control image）

**状态：** 工具链已实现并验证（host-only，`bootable=false`）；结论是 **Control-B 不需要单独构建**——重建链与 pinned 逐字节相同，对照组就是未修改的源镜像（Control-A），而该基线已于 2026-11-30 在实机上两次冷启动观测到 `rg34xx login:`（身份对照见 §3.2）。candidate 镜像已组装并冻结，下一步只剩写卡与 P3 观测，操作顺序见 [test-tf-card-preflight.md](test-tf-card-preflight.md) §4.6。
**作用：** 在把 Linkslot LK raw 放进 BL33 槽之前，先用同一套构建链证明“卡片 + 写入 + 启动链 + UART 观测”全部正常，使首测只剩一个变量。

## 1. 为什么需要对照组

首测候选同时改了两件事：

1. 用重建的 matched SPL 与他代 outer capsule 替换 LBA16；
2. 用 Linkslot LK raw 替换 32 KiB BL33 loader。

任何一次黑屏都无法区分“我的 LK 没跑起来”和“重建的 SPL/capsule 根本启动不了”。更麻烦的是当前 SPL 不在 pinned 容器里构建（pinned `ghcr.io/loveretro/h700-toolchain` 缺 `aarch64-linux-gnu-gcc`/`bison`，实际用 `ubuntu:24.04` + 发行版交叉工具链），**SPL 与历史 pinned 产物不逐字节等价**。

## 2. 三种对照，按成本递增

| 编号 | 对照内容 | 是否需要构建 | 是否需要写卡 | 排除的变量 |
|---|---|---|---|---|
| **Control-A** | 原始整卡镜像（不做任何替换） | 否 | **不需要：已实机观测（2026-11-30，见 §3.2）** | 卡片/写卡/读数/UART 接线/设备基线 |
| ~~Control-B~~ | 重建链的对照镜像 | **不需要** | — | 见 §3：重建链与 pinned 逐字节相同，Control-B 恒等于 Control-A |
| **Candidate** | 新 capsule（`a7ede232…`）+ firmware loader extent 换成 LK raw | 是（CI） | 是 | —（被测对象） |

**Control-A 已在实机上完成，不需要再写一次卡**（更正于 2026-12-01，原写法为"Control-A 是零成本前置项，需要写卡"）：2026-11-30 两次冷启动在 P3 上抓到 17 行 BaseOS 启动文本与 `rg34xx login:`，而那张卡的 `boot` 分区与 LBA16 capsule 与本镜像逐字节相同——身份对照见 §3.2。它证明"这套卡 + 这套写卡 + 这条接线 + 这台设备"是通的。若首测失败需要更强归因，再补写一次基线也不迟；先写一遍只是重复已观测的事实。

**Control-B 是本次实现的主体**：control 与 candidate 两张镜像**只有在 32 KiB BL33 loader extent 上不同**，其余字节完全一致。

## 3. 实测：重建链与 pinned 逐字节相同，Control-B 因此不存在

CI 连续两轮把整条链跑通后，得到的不是"近似"，而是**完全一致**：

| 项 | control 重建 | pinned（BaseOS 仓库 / 文档记录） | |
|---|---|---|---|
| capsule 128 KiB | `bf886995745a0e…` | `bf886995745a0e…` | ✅ |
| SPL 49,152 B | `cdfc6d480a257c5c…` | `cdfc6d480a257c5c…` | ✅ |
| firmware 287,232 B | `dc9dc3ae66b30244…` | `dc9dc3ae66b30244…` | ✅ |
| loader 32 KiB | `48b2a837ac5d8daa…` | `48b2a837ac5d8daa…` | ✅ |
| image 8,556,544 B | `d71e5bd87b23fb40…` | `d71e5bd87b23fb40…` | ✅ |
| generation | `022f0d88…` | `022f0d88…` | ✅ |

也就是说，**不打 LK 补丁、直接由 BaseOS 源码重建出的整条链与厂商 release 逐字节相同**，包括在 `ubuntu:24.04` 发行版交叉工具链里构建的 SPL。此前登记的"pinned 容器缺 `aarch64-linux-gnu-gcc`，SPL 与历史 pinned 产物不逐字节等价"这一风险，在这条链上被实测否掉了。

直接后果：control 镜像 = 源镜像 + 与原 capsule 相同的 capsule = **与源镜像完全一致**。组装器按设计拒绝它（`control capsule equals the source capsule; nothing would be tested`），这是正确行为，不是缺陷。因此对照组就是**未修改的源镜像**，Control-B 不必构建，也不该写卡。

## 3.1 candidate 与源镜像的实测差异

| 范围 | 差异字节数 |
|---|---|
| LBA16 128 KiB capsule | **59 字节**（`bf886995…` → `a7ede232…`） |
| p4+40 MiB firmware 内 32 KiB loader extent | **19,582 字节，全部落在 extent 内**；extent 之外 **0 字节** |
| 其余全盘 | **0 字节**（组装器逐字节比较 `all_outside_declared_ranges_unchanged=true`） |

59 字节与仓库早已记录并逐项分类过的 capsule delta 一致（外层校验和、capsule 内 native-FNV/cookie、内层 SPL 校验和、SPL cookie/firmware-FNV 立即数、内嵌 generation）。所以首测的真实变量只有一个：BL33 那 32 KiB。

## 3.2 基线是否已经观测过：设备卡与本镜像的身份对照

2026-11-30 在 P3 上抓到的 `rg34xx login:` 到底是不是"这份镜像"跑出来的，可以直接用 hash 回答，不必靠印象。设备侧 2026-11-22 清点时保存了原始分区哈希（`reports` 分支 `rg34xx-inventory-20261122-214708/raw-sha256.txt`），把它们与本镜像对应区域逐一对照：

| 区域 | 设备侧采样 | 本镜像 | 一致 |
|---|---|---|---|
| `boot` p4，67,108,864 B | `41cfaa8f9ade4a5e05a89188abb7db154243e38b8e19c53b730f0a45ff325516` | 同 | ✅ |
| LBA16 128 KiB capsule | `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f` | 同 | ✅ |
| LBA512 64 KiB secondary Boot0 | `5f143679e0d2c5293d22fee47a47ea6c17120c7a19e6007247c8b13710aa5ef9` | `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b` | ❌ |

镜像字节里也找得到捕获文本中的构建标识：`U-Boot SPL 2026.10 (Oct 02 2026 - 00:00:00 +0000)`（LBA16 内 offset 122,875）、`Linux version 4.9.170 (flower@flower-B85M-D2V) ... #19 SMP PREEMPT Tue May 26 13:58:08 CST 2026`（p4 内 offset 164,628,648）、`v1.0(debug)` / `f30a720` / `cpuidle init version V2.0` / `Next image address`（p4+40 MiB firmware 内 offset 197,132,336 起）。

**判读：** 引导链上真正会被我们改动的两区（LBA16 capsule）与永远不会碰的一区（boot 分区）都与本镜像逐字节相同，因此 2026-11-30 那次启动就是本镜像在本机上的启动，Control-A 的结论成立，基线轮可以跳过。

**边界：** LBA512 secondary Boot0 对不上，且设备侧当时的 dump 口径没有记录，所以只能说**引导链关键两区同一**，不能说"整卡 hash 同一"。该区组装器从不写入、只校验未变，因此不影响候选镜像；但这个缺口本身值得记着——若哪天需要整卡级同一性，得先在设备上重新按明确偏移采一次 LBA512。

## 4. 组装器在 control 模式下的门禁（保留，用于回归）

即使 Control-B 当前不产生新镜像，`--mode control` 的逻辑仍是回归资产：它证明"重建链忠实"这件事，一旦哪天不再忠实就会立刻报错。门禁：

| 条件 | 失败含义 |
|---|---|
| native manifest 不含 `lk_bl33_override` | 这批 firmware 是用打过 LK 补丁的 builder 构建的，不是对照 |
| firmware 内的 32 KiB loader extent 等于 profile 的 `loader.sha256` | firmware 不是这份 manifest 描述的那一代 |
| capsule 与源镜像原 capsule **不同** | 没有东西被测试（当前正是这种情况，因此拒绝组装是正确的） |
| control firmware 与源镜像是否相同记录为 `override.firmware_matches_source` | 记录项，不是门禁；相同说明重建忠实 |
| 写回读：capsule 精确、firmware 精确、LBA512 Boot0 未动、BOL4 未动、声明范围外全部未变 | 写越界 |
| 输出始终 `bootable=false/installable=false/device_io_performed=false` | 工具会误当授权证据 |

## 5. 源镜像从哪里来

源镜像 = BaseOS-MultiFrontend 的 RG34XX 整卡测试镜像，由 `build-image.sh rg34xx --native-release manifest/native/rg34xx` 产出，CI 上传为 artifact `RG34XX-MultiFrontend-Test-<sha>`（保留 21 天）。

已核对同源关系（仓库内 vs Linkslot pinned）：

| 项 | BaseOS `manifest/native/rg34xx` | Linkslot pinned |
|---|---|---|
| stock Boot0 | `b6edbf39…` | `b6edbf39…` ✅ |
| firmware | `dc9dc3ae…` / 287,232 B | `dc9dc3ae…` ✅ |
| stock capsule | `bf886995…` | `bf886995…` ✅ |
| BOL4 | `d71e5bd8…` / 8,556,544 B | `d71e5bd8…` ✅ |
| prepared bundle | `86a0186b…` | `86a0186b…` ✅ |
| firmware/BOL4 偏移 | `P4*512 + 41943040` / `+50331648` | 同 ✅ |

因此**任何**由该仓库（`test/rg34xx-multi-frontend` 分支）构建出的镜像都能满足组装器的 pin，不需要特定 commit。boot 分区内容（BaseOS 自己的 kernel）不参与 pin，组装器只校验其几何 `LBA 303104 / 131072 sectors`。

## 6. 操作路径

```sh
# 1. 取得整卡源镜像（BaseOS actions artifact，需鉴权），先跑源校验并记录 SHA-256
python3 scripts/verify-h700-source-image.py --source-disk /path/to/baseos-rg34xx.img \
  --report out/source-report.json

# 2. 从 Linkslot CI 取同代组件：native-control / spl-control / capsule-control

# 3. 生成 profile（唯一 hash 来源，不再手写常量）
python3 scripts/make-h700-image-profile.py \
  --mode control \
  --native-manifest  native-control/manifest.json \
  --spl-manifest     spl-control/manifest.json \
  --capsule-manifest capsule-control/manifest.json \
  --capsule          capsule-control/capsule.egon.bin \
  --firmware         native-control/firmware.bin \
  --output           profiles/control-profile.json

# 4. 组装（只写普通文件，不接触块设备）
python3 scripts/build-h700-test-tf-image.py \
  --source-disk      /path/to/matching-source.img \
  --profile          profiles/control-profile.json \
  --capsule          capsule-control/capsule.egon.bin \
  --firmware         native-control/firmware.bin \
  --native-manifest  native-control/manifest.json \
  --spl-manifest     spl-control/manifest.json \
  --capsule-manifest capsule-control/manifest.json \
  --output-dir       out/control
```

候选镜像把 profile 换成 `--mode candidate` 生成的那份并加 `--lk-raw`，其余相同；profile 会绑定 6,420 B 的 UART opt-in raw。

## 6.5 证明「只有一个变量」

两张镜像组出来之后，用下面这条命令把“只在 32 KiB loader 不同”变成可检验的结论，而不是文档里的约定：

```sh
python3 scripts/compare-h700-test-images.py \
  --control   out/control/preflight.json \
  --candidate out/candidate/preflight.json \
  --loader-offset 254464 --loader-bytes 32768 \
  --report out/control-vs-candidate.json
```

它逐块比较两张镜像，断言：尺寸一致、generation 一致、LBA16 capsule 完全相同、firmware 只在 loader extent 内不同、两处声明写入范围之外逐字节一致。任何一项不成立都返回非零。`--loader-offset` 取自 native manifest 的 `firmware_regions` 里 `destination == 0x4a000000` 那一项的 `offset`（当前代际是 254,464）。

## 6.6 本轮交付物已冻结

基线（未修改源镜像）与 candidate 两份镜像的 hash、写入范围与读回结论，单点记录在 [test-tf-card-preflight.md](test-tf-card-preflight.md) §3.5，本文件不复述以免漂移。本轮**不需要再重新组装**任何镜像；写卡、整盘读回与轮次顺序同样在 preflight 的 §4.5 / §4.6。

## 7. 判读标准（按当前结论更新）

| 观察 | 结论 |
|---|---|
| 未修改的源镜像冷启动能读到 `rg34xx login:`（**2026-11-30 已观测，两次冷启动**，见 §3.2） | 卡片、写卡、接线、设备基线全部成立；这一项就是过去的 Control-A，现在同时承担 Control-B 的角色 |
| 源镜像正常、candidate 静默 | candidates 只改了 capsule 59 字节 + loader extent 19,582 字节，问题必然在这两处之一；先换回 stock capsule 再试，就能区分是 SPL 还是 LK |
| 源镜像就静默 | 卡、写卡、接线或设备不在可测状态，与软件无关 |

## 8. 边界（不证明什么）

- 不证明 BL33 入口 UART 可访问、不证明 APB2 时钟连续、不证明 SPC/fuse 权限——这些仍属 Candidate 首测的 A-risk。
- 不证明 BL33 槽硅片侧 ownership；`H700_MEMORY_LAYOUT_APPROVED=false` 不变。
- 不构成写卡授权、实机执行授权或固件安装授权；所有安全门保持 false。
- 对照镜像同样 `bootable=false/installable=false`，它只是把首测的变量数从 2 降到 1。

## 9. 相关

- 写卡前清单：[test-tf-card-preflight.md](test-tf-card-preflight.md)
- 首测计划：[h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)
- UART 通道决策：[m1-observation-channel-decision-20261129.md](m1-observation-channel-decision-20261129.md)
