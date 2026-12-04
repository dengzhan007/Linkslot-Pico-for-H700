# 无需整卡重刷的载荷更新机制（方案，2026-12-04）

目标：更新第二级载荷（Linkslot 前端 + 核心）时，**不重写 1.5 GB 整卡、不碰 boot capsule/firmware**。本文只给设计，不改变任何闸门，也没有写卡动作。

## 1. 为什么可以做到

- 候选镜像的 boot 分区是 FAT，载荷是其中的**普通文件**；整卡重刷之所以必要，是因为 capsule 与 firmware 位于固定偏移，必须按字节改写。
- stock 启动时的 `/usr/sbin/baseos-update` 只把 loader（capsule body + firmware）写回，**不会碰 FAT 数据区的用户文件**。
- shim 已经从 FAT 读载荷（`h700_shim_fat_source`），校验 64 B 头 + 双 CRC32 后才跳转。

因此，"只换文件"天然是可行路径；缺的是版本、原子性与回滚。

## 2. 目录与文件

```
/linkSlot/payload.a.bin      A 槽（64 B 头 + 载荷）
/linkSlot/payload.b.bin      B 槽
/linkSlot/update.state       当前槽 + 代次 + 期望版本（单行文本，可人工修）
/linkSlot/payload.json       已安装版本清单（人读 + 工具读）
```

## 3. 更新流程（PC 侧，卡插读卡器）

1. 工具读 `update.state`，选**非当前**槽。
2. 写 `payload.<slot>.tmp`，按块写入并回读校验 SHA-256。
3. 重命名为 `payload.<slot>.bin`。
4. 写 `update.state`：`slot=<other> gen=<n+1> version=<v>`（最后写，作为提交点）。
5. 写 `payload.json`（版本、SHA-256、CRC、时间）。

FAT 没有真正的原子 rename，所以提交点放在 `update.state`；即使中途断电，当前槽仍是旧的且完整。

## 4. 启动侧（shim）流程

1. 读 `update.state` 得 `slot`、`gen`。
2. 打开 `payload.<slot>.bin`，走既有 `h700_shim_load_and_jump`（头校验 → 载荷拷贝 → 载荷 CRC）。
3. 失败时不跳转，打印 `H700_SHIM_LOAD <reason>`，**再试另一槽一次**（只一次，防循环）。
4. 两槽都失败：halt，诊断行给出两槽的原因；随后看门狗复位回 stock。
5. 成功后把实际启动的槽与 gen 记录到诊断行（`H700_PAYLOAD slot=a gen=3`），便于下一次更新判断。

## 5. 完整性

- 现有：头 CRC32、载荷 CRC32（shim 独立计算）。
- 新增：`payload.json` 里的 SHA-256，由 PC 工具与设备诊断共同核验；可选 Ed25519 签名（清单签名，公钥内置 shim），在 P5 决定。
- 规则不变：任何校验失败都不跳转。

## 6. 与现有工件的关系

| 已有 | 复用方式 |
|---|---|
| `tools/make-h700-shim-payload.ps1` | 产出容器 + 清单（已含 SHA-256/CRC） |
| `h700_shim_fat_source` | 直接作为文件读取层 |
| `h700_shim_payload` | 头/CRC 校验与跳转，不改 |
| `h700_p3_sd_*` | 只读识别，与更新路径无耦合 |

## 7. 需要新增

1. shim：`update.state` 解析（极小，固定格式）、A/B 选择、单次回退、诊断行（`h700_shim_ab.{h,c}`）。
2. 主机工具：`tools/update-h700-payload.ps1`（选槽、写临时文件、回读校验、提交 state、写 json）。
3. 清单合并：`payload.json` 与容器清单字段对齐，避免两份事实。
4. 测试：A/B 选择、提交点断电（模拟）、两槽皆坏、CRC 失败回退、版本回退保护。

## 8. 阶段

- **P4**：A/B + state + 回退；只在主机测试与 Unicorn 里验证。
- **P5**：PC 侧更新工具 + 设备端版本行；仍不涉及网络与在线更新。

## 9. 边界

- 本机制不解决启动权：仍需 P0/P1 的看门狗与槽位所有权结论。
- 不改变"每次 stock 启动会写回 loader"这一事实；更新的是载荷，不是 loader。
- 未写卡、未上电；所有安全门保持 false。