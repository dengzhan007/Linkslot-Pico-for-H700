# H700 P3 SD 识别候选：实机执行单（2026-12-04）

本执行单只描述**操作步骤与判据**，不构成授权。执行前必须由用户对下表这一张卡、这一个整卡 SHA、这一次上电做一次性书面授权。

## 1. 授权对象

| 项 | 值 |
|---|---|
| 镜像 | `rg34xx-h700-test-candidate.img` |
| 字节数 | 1,498,415,104 |
| SHA-256 | `3f9d287247873c7616d6239f2dd821edacaa26f2d267d83bbdd774bbb789eabd` |
| 来源 run | 47250255595（`lk_variant=p3`） |
| 构建期 raw | 23,572 B / `77366785858770890e13a4adf15ec8e1fa68fb761fa05359be2c20485d1ef8cd` |

若本地镜像解压后的 SHA 与上表不一致，**停止，不要写卡**。

## 2. 前置检查

1. 目标卡容量 ≥ 1,498,415,104 B，且不是系统盘；确认盘符（示例 `Disk 5`）。
2. 关闭占用该盘的资源管理器窗口；`mountvol /N` 解除盘符。
3. 确认 USB-TTL 接法：**GND→P1，RXD→P3，TXD 悬空**；适配器不得驱动板子。
4. 记录串口（示例 `COM3`，CH340）与协议 115200 8N1。
5. 确认 `H700_MEMORY_LAYOUT_APPROVED=false`、canary 禁止、`payload_execution_authorized=false` 未被任何前置步骤改写。

## 3. 写卡与读回

1. `diskpart`：`select disk <N>` → `clean`。
2. 以整盘方式写入镜像（数据区先、GPT 后），写入过程不得重试。
3. 写完后立刻 `Set-Disk -Number <N> -IsReadOnly $true`。
4. 整盘读回两次，分别计算 SHA-256；两次都必须等于上表 SHA。
5. 可选：让安全软件把 FAT32 boot 分区挂载后再次读回，验证只读钳制有效。

任一步不符：**停止**，不写第二张卡、不改镜像、不上电。

## 4. 观测

1. 启动串口采集到文件（示例 `F:\uart\uart-COM3-115200-<timestamp>.log` 与 `.bin`）。
2. 采集开始后人工上电一次，窗口 180 s。
3. 期间不插拔、不复位、不按键。

## 5. 判定

用 `scripts/parse-h700-p3-capture.py` 判读，不必人工数行：

```
python3 scripts/parse-h700-p3-capture.py \
  --capture <log> --expect-sectors 30375936 --json-out <log>.verdict.json
```

| 退出码 | 判定 | 含义 |
|---|---|---|
| 0 | `PASS_P3_SD_IDENTIFIED` | 阶段 0、CID CRC7 通过、容量与期望一致 |
| 2 | `FAIL_AT_STAGE` | 停在某个 `H700_P3_STAGE_*?`，该行即责任阶段 |
| 3 | `FAIL_CRC7` | CID 字段可读但 CRC7 不通过 |
| 4 | `FAIL_CAPACITY` | 容量与期望不符（换卡或读错） |
| 5 | `INCOMPLETE` | 缺 BEGIN/END/关键字段，或采集被截断 |

容量期望 `30375936` 只对采集 inventory 的那张卡成立；换卡时去掉 `--expect-sectors`，并把实测值记入板级 profile。

心跳结束后出现 stock `BOOT0` 属预期（`platform_halt()` 后无人喂狗），不影响 P3 判定，但也**不**代表取得启动权。

若判定为 PASS，同一工具可直接产出板级 profile 条目：

```
python3 scripts/parse-h700-p3-capture.py --capture <log> --emit-profile <profile.json>
python3 scripts/parse-h700-p3-capture.py --capture <log> --expect-profile <profile.json>
```

第一条把 MID/OID/产品名/扇区数写成 JSON，第二条在后续镜像上做字段比对（不一致退出码 6）。
## 6. 失败处置

- 停在 `PIO_CLOCK` / `BUS` / `PINS`：拍下最后一行与时间，停止；不重试、不改宏。
- 停在 `IDENTIFY`：可能是卡未上电或时钟不符；记录后停止。
- 停在 `CID`：CID 可读但 CRC7 失败，保留原始四字。
- 出现复位且无任何 P3 行：按 `PASS_WITH_FALLBACK_BOOT` 记录，视为未取得读数。

任何情况下都不得断电池、写 RTC/GP 寄存器或改卡内容来"复位尝试状态"。

## 7. 证据归档

1. 原始 `.log` / `.bin`、判读 JSON、写卡与读回记录（时间、耗时、SHA）。
2. 当日 journal 追加一条，注明判定与边界。
3. 若 `PASS_P3_SD_IDENTIFIED`：把 CID/CSD/容量填进 `docs/h700-mmc-board-profile.md` 的期望值，再开 `sunxi_sd_identity_check()` 的字段比对（P3 第二步）。

## 8. 授权模板

> 授权对 SHA-256 `3f9d287247873c7616d6239f2dd821edacaa26f2d267d83bbdd774bbb789eabd` 的 P3 SD 识别候选执行一次 RG34XX 非 SP 冷启动。范围仅限该镜像、该卡、该次上电；观测为 receive-only（GND→P1、RXD→P3、TXD 悬空、115200 8N1、≤180 s）。不延续到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 写入或任何额外探测；不改变 `bootable/installable/hardware_qualified/H700_MEMORY_LAYOUT_APPROVED` 与全局 `payload_execution_authorized`。