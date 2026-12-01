# RG34XX 首测对照组镜像（control image）

**状态：** 工具链与 CI 阶段已实现（host-only，`bootable=false`）；对照组镜像本身仍待与 pinned profile 匹配的整卡源镜像。
**作用：** 在把 Linkslot LK raw 放进 BL33 槽之前，先用同一套构建链证明“卡片 + 写入 + 启动链 + UART 观测”全部正常，使首测只剩一个变量。

## 1. 为什么需要对照组

首测候选同时改了两件事：

1. 用重建的 matched SPL 与他代 outer capsule 替换 LBA16；
2. 用 Linkslot LK raw 替换 32 KiB BL33 loader。

任何一次黑屏都无法区分“我的 LK 没跑起来”和“重建的 SPL/capsule 根本启动不了”。更麻烦的是当前 SPL 不在 pinned 容器里构建（pinned `ghcr.io/loveretro/h700-toolchain` 缺 `aarch64-linux-gnu-gcc`/`bison`，实际用 `ubuntu:24.04` + 发行版交叉工具链），**SPL 与历史 pinned 产物不逐字节等价**。因此对照必须先把第 1 件事单独验证掉。

## 2. 三种对照，按成本递增

| 编号 | 对照内容 | 是否需要构建 | 是否需要写卡 | 排除的变量 |
|---|---|---|---|---|
| **Control-A** | 原始整卡镜像（不做任何替换） | 否 | 是 | 卡片/写卡/读数/UART 接线/设备基线 |
| **Control-B** | 同代 SPL + capsule，BL33 保留原厂 loader | 是（CI） | 是 | 重建 SPL/capsule/packaging 链 + 工具链偏差 |
| **Candidate** | 同代 SPL + capsule + Linkslot LK raw | 是（CI） | 是 | —（被测对象） |

**Control-A 是零成本前置项**：把未经修改的整卡镜像写到专用测试卡，冷启动，在 P3 上看是否能读到 `rg34xx login:`。这一步不需要任何构建、不执行任何 payload，只证明“这套卡 + 这套接线 + 这台机器”是通的。它失败就没有必要讨论 Control-B。

**Control-B 是本次实现的主体**：整卡镜像里只有 LBA16 的 128 KiB capsule 变，firmware 必须与源镜像逐字节相同。

## 3. Control-B 的正确性条件（全部 fail-closed）

当 profile 的 `mode` 为 `control` 时，`scripts/build-h700-test-tf-image.py` 只写一个范围，并在写后逐项校验：

| 条件 | 失败含义 |
|---|---|
| native manifest 不含 `lk_bl33_override` | 这批 firmware 是用打过 LK 补丁的 builder 构建的，不是对照 |
| 控制 firmware 与源镜像 p4+40 MiB 逐字节相同 | 对照镜像会同时改 2 个变量，失去隔离意义 |
| capsule 是有效 128 KiB eGON、内嵌 stock Boot0 与 matched SPL | capsule 结构或代际不符 |
| capsule 与源镜像原 capsule 不同 | 没有任何东西被测试 |
| 写回读：capsule 精确、firmware 未动、LBA512 Boot0 未动、BOL4 未动、声明范围外全部未变 | 写越界 |
| 输出始终 `bootable=false/installable=false/device_io_performed=false` | 工具会误当授权证据 |

## 4. 操作路径

```sh
# 1. 取得整卡源镜像（必须与 profile 的 BOL4/firmware pin 匹配）
#    当前唯一在手的 BaseOS test-image artifact #14609459432 已被 boot-component
#    pin gate 拒绝，不能使用；匹配源镜像仍是未闭合项。

# 2. 从 CI 产物取同代组件：native-control / spl-control / capsule-control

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

## 5. 判读标准

| 观察 | 结论 |
|---|---|
| Control-A/B 都出现与 stock 相同的 17 行启动文本并以 `rg34xx login:` 结束 | 写卡链、SPL/capsule/packaging 链、UART 观测全部成立；此后 Candidate 的黑屏可直接归因到 LK 侧 |
| Control-A 正常、Control-B 静默或停在 SPL/BL31 之后 | 问题在重建 SPL 或工具链偏差，**不要**去调 LK；先修 SPL 复现或在 pinned 容器内重建 |
| Control-B 在 BL31 之后仍有输出但内容异常 | capsule 的代际/内嵌 payload 有问题，先查 generation 与 FNV |
| 两者都失败 | 卡、写卡、接线或设备不在可测状态，与软件无关 |

## 6. 边界（不证明什么）

- 不证明 BL33 入口 UART 可访问、不证明 APB2 时钟连续、不证明 SPC/fuse 权限——这些仍属 Candidate 首测的 A-risk。
- 不证明 BL33 槽硅片侧 ownership；`H700_MEMORY_LAYOUT_APPROVED=false` 不变。
- 不构成写卡授权、实机执行授权或固件安装授权；所有安全门保持 false。
- 对照镜像同样 `bootable=false/installable=false`，它只是把首测的变量数从 2 降到 1。

## 7. 相关

- 写卡前清单：[test-tf-card-preflight.md](test-tf-card-preflight.md)
- 首测计划：[h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)
- UART 通道决策：[m1-observation-channel-decision-20261129.md](m1-observation-channel-decision-20261129.md)
