# RG34XX 首测对照组镜像（control image）

**状态：** 工具链与 CI 阶段已实现（host-only，`bootable=false`）；整卡源镜像路径已定位到 BaseOS-MultiFrontend 仓库，实际组装待镜像落到本地。
**作用：** 在把 Linkslot LK raw 放进 BL33 槽之前，先用同一套构建链证明“卡片 + 写入 + 启动链 + UART 观测”全部正常，使首测只剩一个变量。

## 1. 为什么需要对照组

首测候选同时改了两件事：

1. 用重建的 matched SPL 与他代 outer capsule 替换 LBA16；
2. 用 Linkslot LK raw 替换 32 KiB BL33 loader。

任何一次黑屏都无法区分“我的 LK 没跑起来”和“重建的 SPL/capsule 根本启动不了”。更麻烦的是当前 SPL 不在 pinned 容器里构建（pinned `ghcr.io/loveretro/h700-toolchain` 缺 `aarch64-linux-gnu-gcc`/`bison`，实际用 `ubuntu:24.04` + 发行版交叉工具链），**SPL 与历史 pinned 产物不逐字节等价**。

## 2. 三种对照，按成本递增

| 编号 | 对照内容 | 是否需要构建 | 是否需要写卡 | 排除的变量 |
|---|---|---|---|---|
| **Control-A** | 原始整卡镜像（不做任何替换） | 否 | 是 | 卡片/写卡/读数/UART 接线/设备基线 |
| **Control-B** | 同代 SPL + capsule + 同代 firmware（BL33 = 重建的 vendor u-boot） | 是（CI） | 是 | LK 本身；只剩“重建链是否能在硅片上跑起来” |
| **Candidate** | 同代 SPL + capsule + 同代 firmware（BL33 = Linkslot LK raw） | 是（CI） | 是 | —（被测对象） |

**Control-A 是零成本前置项**：把未经修改的整卡镜像写到专用测试卡，冷启动，在 P3 上看是否能读到 `rg34xx login:`。这一步不需要任何构建、不执行任何 payload，只证明“这套卡 + 这套接线 + 这台机器”是通的。它失败就没有必要讨论 Control-B。

**Control-B 是本次实现的主体**：control 与 candidate 两张镜像**只有在 32 KiB BL33 loader extent 上不同**，其余字节完全一致。

## 3. 为什么 control 也要写 firmware（重要更正）

早先的设计假设是“源镜像里已经带着重建链，所以 control 只改 LBA16 capsule”。这个假设是错的，证据在 BaseOS 仓库本身：

- `BaseOS-MultiFrontend/build-image.sh` 把 `--native-release` 目录里的 `capsule.bin` / `firmware.bin` / `image.bin` 原样写进镜像（`dd` 后还 `cmp` 校验）；
- 仓库内 `manifest/native/rg34xx/` 就是 **stock 代际**：firmware `dc9dc3ae…`、capsule `bf886995…`、BOL4 `d71e5bd8…`、stock Boot0 `b6edbf39…`。

也就是说，任何由 BaseOS 构建出的整卡镜像，其 p4+40 MiB 都是 **stock firmware**。而重建代际（generation `f401d3d8…`）的 matched capsule 内嵌的 firmware FNV 指向重建 firmware（`37af672c…`），它**无法 adopt stock firmware**。因此：

- control 不可能“只改 capsule 而不动 firmware”，否则写进去的 capsule 一定配不上源镜像里的 firmware；
- 真正的隔离点不是“control 与源镜像”，而是 **control 与 candidate**：两者 firmware 只差 32 KiB loader extent（vendor u-boot vs LK raw），capsule 完全相同。

## 4. Control-B 的正确性条件（全部 fail-closed）

`scripts/build-h700-test-tf-image.py` 在 `mode=control` 时写两个范围（LBA16 128 KiB capsule + p4+40 MiB firmware），并逐项校验：

| 条件 | 失败含义 |
|---|---|
| native manifest 不含 `lk_bl33_override` | 这批 firmware 是用打过 LK 补丁的 builder 构建的，不是对照 |
| firmware 内的 32 KiB loader extent 等于 profile 的 `loader.sha256` | firmware 不是这份 manifest 描述的那一代 |
| control firmware 与源镜像 p4+40 MiB **不同** | 没有东西被测试（源镜像已是重建链） |
| capsule 是有效 128 KiB eGON、内嵌 stock Boot0 与 matched SPL | capsule 结构或代际不符 |
| capsule 与源镜像原 capsule **不同** | 没有东西被测试 |
| 写回读：capsule 精确、firmware 精确、LBA512 Boot0 未动、BOL4 未动、声明范围外全部未变 | 写越界 |
| 输出始终 `bootable=false/installable=false/device_io_performed=false` | 工具会误当授权证据 |

报告里另外记录 `override.loader_extent_matches_source`：control firmware 的 loader 段若与源镜像（stock）逐字节相同，说明重建的 vendor u-boot 与厂版一致；若不同，说明工具链偏差也进了 BL33。这是**记录项，不是门禁**——两种情况都不影响 control 的隔离意义，但会影响失败归因。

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

## 7. 判读标准

| 观察 | 结论 |
|---|---|
| Control-A/B 都出现与 stock 相同的 17 行启动文本并以 `rg34xx login:` 结束 | 写卡链、SPL/capsule/packaging 链、UART 观测全部成立；此后 Candidate 的黑屏可直接归因到 LK 侧 |
| Control-A 正常、Control-B 静默或停在 SPL/BL31 之后 | 问题在重建 SPL 或工具链偏差，**不要**去调 LK；先修 SPL 复现或在 pinned 容器内重建 |
| Control-B 在 BL31 之后仍有输出但内容异常 | capsule 的代际/内嵌 payload 有问题，先查 generation 与 FNV |
| 两者都失败 | 卡、写卡、接线或设备不在可测状态，与软件无关 |

## 8. 边界（不证明什么）

- 不证明 BL33 入口 UART 可访问、不证明 APB2 时钟连续、不证明 SPC/fuse 权限——这些仍属 Candidate 首测的 A-risk。
- 不证明 BL33 槽硅片侧 ownership；`H700_MEMORY_LAYOUT_APPROVED=false` 不变。
- 不构成写卡授权、实机执行授权或固件安装授权；所有安全门保持 false。
- 对照镜像同样 `bootable=false/installable=false`，它只是把首测的变量数从 2 降到 1。

## 9. 相关

- 写卡前清单：[test-tf-card-preflight.md](test-tf-card-preflight.md)
- 首测计划：[h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)
- UART 通道决策：[m1-observation-channel-decision-20261129.md](m1-observation-channel-decision-20261129.md)
