# BaseOS generation 重建改动清单（2026-12-06）

目的：让 capsule 在**不改选择逻辑**的前提下打印启动判定状态，并让它成为某一次正式
generation 的一部分（哈希自洽、cookie 更新、可复现），而不是临时补丁。

## 0. 为什么不能直接改 capsule.c

`experiments/h700-boot-speed/native/capsule/build.py`：

```python
SOURCES = ("contract.json", "build.py", "entry.S", "capsule.c", "payloads.S", "include/string.h")
capsule_pins = {path: sha(file) for name in SOURCES}
assert all(native["persistent_source_hashes"].get(name) == digest for name, digest in capsule_pins.items())
```

`capsule.c` 在被锁定的源文件清单里，锁值写在 manifest 的 `persistent_source_hashes`。
改文件 ⇒ 断言失败；要过就必须重新生成 generation/manifest，cookie 随之改变。

## 1. 要触碰的文件（仅 3 个）

| 文件 | 改动 | 理由 |
|---|---|---|
| `native/capsule/capsule.c` | 增加 `CAPSULE_RET/GP14/GP15/RESUME/PATH` 打印，全部包在 `#if CAPSULE_STATE_PRINTS` 内 | 选择逻辑不动；打印可关 |
| `native/capsule/build.py` | 增加参数（默认 `False`），为 `True` 时追加 `-DCAPSULE_STATE_PRINTS=1` | host proof 用默认值 ⇒ 仿真里不写 UART，`UC_ERR_READ_UNMAPPED` 不会出现 |
| `native/build-release.py` | 调用 capsule 构建时传 `state_prints=True` | 只有最终发布产物带打印 |

契约文件 `contract.json` **不动**：打印不改变 `selection`、`pending_magic`、`outer_layout`。

## 2. 顺序（必须按此顺序）

1. **改上述 3 个文件**（分支上完成，不推 audit 分支）。
2. **重新生成 generation/manifest**：跑 `rg34xx-native-generation-rebuild.yml` 的正规流程，
   让 `persistent_source_hashes` 与新源一致、`generation.bin`、`CAPSULE_COOKIE`、`NATIVE_FNV` 一并更新。
3. **host proof 门**：确认 raw-capsule 仿真矩阵仍全绿（默认不定义 `CAPSULE_STATE_PRINTS`）。
4. **链接/尺寸门**：capsule 仍为 131072 B，`ASSERT(SIZEOF(.header)==0x400)`、
   `ASSERT(ADDR(.copy)+SIZEOF(.copy)<=0x21000)`、`stock` 65,536 B、`native` 49,152 B 不变。
5. **镜像组装门**：`FIRMWARE_OFFSET=40<<20`、`IMAGE_OFFSET=48<<20` 边界断言通过；
   manifest 里 `NATIVE_*_SHA256` 与实际字节一致。
6. **一次上机**：写卡 → 上电，成组取数（见第 4 节）。

## 3. 每一步的判定依据

| 步骤 | 判定 |
|---|---|
| 2 | manifest 中 `persistent_source_hashes` 覆盖全部 6 个 SOURCES，且与文件实际 SHA 相等 |
| 3 | host proof 无 `UC_ERR_READ_UNMAPPED`，`selected` 与 `route` 的对应关系与改动前一致 |
| 4 | 构建日志中的 slot/ASSERT 全部通过，capsule 长度仍为 131072 |
| 5 | `NATIVE_IMAGE_SIZE`/`NATIVE_FIRMWARE_SIZE` 与产物字节数一致，SHA 自检通过 |
| 6 | 串口出现 `CAPSULE_PATH=...` 且后续分支与预期一致 |

## 4. 上机时的成组观测点（一次取全）

```
CAPSULE_RET=0x........      RTC+0x1f8（bit16 = resume）
CAPSULE_GP14=0x........     attempt cookie
CAPSULE_GP15=0x........     attempt state
CAPSULE_RESUME=0x0/0x1
CAPSULE_PATH=STOCK_RESUME | STOCK_PAIR | NATIVE
```

若 `PATH=NATIVE`，同一轮继续给出：

```
H700_SHIM_ENTRY
SHIM_SD_DATA_CLOCK=0x00000000      ← 25 MHz 是否切换成功
SHIM_LOAD_COUNTS / SHIM_LOAD_BYTES ← 加载耗时（counts/24MHz）与速率
SHIM_CRC_HDR/PAY_CALC == WANT
H700_PAYLOAD_V4 / TICK_MS=500 / HEARTBEAT
```

## 5. 风险与不可逆点

- **cookie/generation 变化**：`CAPSULE_COOKIE`、`NATIVE_FNV`、`manifest.generation` 都会变，
  属于产品标识变更；旧卡上的 attempt pair 与新 generation 不再匹配（这正是我们想要的复位效果，
  但必须在记录里写明）。
- 打印本身消耗极小的栈与代码体积，但仍需过第 4 步的尺寸断言。
- 若 host proof 因其他原因变得不稳定，**不得**用"跳过 proof"的方式换取构建通过。

## 6. 本轮不做的事

- 不改 `contract.json`、不改选择规则、不改 watchdog 逻辑；
- 不在 audit 分支上直接推临时补丁；
- 不在没有 generation 重建的情况下写卡。
