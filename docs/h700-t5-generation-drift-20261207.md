# T5：generation 漂移根因（2026-12-08）

**结论：** 已找到并由两端 workflow 源码确认的根因：比较的不是同一种构建模式。部署复现启用了 `raw_capsule=True`，Linkslot 重建 artifact 使用默认 `raw_capsule=False`。该开关同时改变 policy serialization 和 generation 输入文件集合；两者都进入 generation SHA-256。原先“剩余原因不明”的结论已被本报告取代。

## 1. Generation 计算式

固定 BaseOS 源码 `experiments/h700-boot-speed/native/build.py`：

```python
generation = hashlib.sha256(
    json.dumps(policy, sort_keys=True).encode()
    + bytes.fromhex(sha(image))
    + bytes.fromhex(PIN)
    + source_boot0
    + b"".join(path.read_bytes() for path in inputs)
).digest()
```

这里的 `PIN` 是 U-Boot archive SHA-256，不是 BaseOS Git commit。准确值为 `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`；BaseOS builder source commit 则为 `cbe253a43f46cf551cc9a6c79a84015bde3686cf`。

## 2. 两端构建模式

| 端 | 证据 | 实际调用 | 模式 |
|---|---|---|---|
| 部署复现 | BaseOS workflow run [45301188593](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/45301188593)，workflow commit `448d7f4f332cbfc4b316ad53aa361dbe53145ed7` | `build.py --target rg34xx --raw-capsule` | `raw_capsule=True` |
| Linkslot 重建 | artifact run [47751287753](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47751287753)，workflow commit `8d1daf8625e9390bd0fc7d9ea352e335ccebe095` | `native.build(target, inventory, output)`，未传 `raw_capsule` | 默认 `raw_capsule=False` |

两端都固定到 BaseOS builder source commit `cbe253a43f46cf551cc9a6c79a84015bde3686cf`。差异是调用模式，不是源码 pin。

## 3. Policy serialization 差异

Linkslot rebuild artifact `16030495236` 的 `native/policy.json` 已直接下载并检查。Raw policy 则根据同一 rebuild policy、固定 `build.py` 的 `raw_capsule` 分支和固定 `capsule/contract.json` 重建用于审计的序列化；它不是从已过期的部署 artifact 直接提取。

| 指标 | rebuild artifact：non-raw | deployed mode：raw policy reconstruction |
|---|---:|---:|
| 顶层字段数 | 20 | 22 |
| canonical JSON bytes（`json.dumps(policy, sort_keys=True)`） | 3,396 | 4,945 |
| canonical SHA-256 | `a4ebda3c8504855bd3e16a478c7971e9919001a45871e558db223d828e89f910` | `505bc49457e22ec981fb42f3c450dd29b78d75ef59312f49c74253962bbcba1d` |
| pretty `policy.json` SHA-256 | `036af6e68983ba6b55a68f6d94d5d6227a84edf118252e37658d3ab2a8e7c938` | `24b6a9b1ab90ab1ed3c8216b20106ee396508c0f2f3b094da5e07c5f5b4470ae` |

Raw mode 新增两个 policy 顶层键：

- `persistent_boot`：version 2、pending magic、generation cookie、outer commit owner、inner adopt-only mode、healthy-media-write 禁止策略和失败恢复策略；
- `raw_capsule`：固定的 `native/capsule/contract.json` 内容。

因此，policy 序列化本身就不可能相同。

## 4. Generation input 集合差异

Non-raw 模式的基础 `inputs` 列表为 33 个源文件。Raw-capsule 模式额外加入 13 个文件：

```text
experiments/h700-boot-speed/spl/early-mmc.c
experiments/h700-boot-speed/spl/build-early-mmc.py
experiments/h700-boot-speed/spl/persistent-attempt.h
experiments/h700-boot-speed/spl/stock-resume64.S
experiments/h700-boot-speed/spl/dram-retry64.S
src/native-attempt.h
experiments/h700-boot-speed/variant-survey/fdt-contract.py
experiments/h700-boot-speed/native/capsule/contract.json
experiments/h700-boot-speed/native/capsule/build.py
experiments/h700-boot-speed/native/capsule/entry.S
experiments/h700-boot-speed/native/capsule/capsule.c
experiments/h700-boot-speed/native/capsule/payloads.S
experiments/h700-boot-speed/native/capsule/include/string.h
```

这些文件的原始字节被按顺序拼接进入 generation 计算。Raw mode 与 non-raw mode 的输入字节流因此也不同。

## 5. 共同项与原 generation 值

| 项目 | 两端共同值 |
|---|---|
| BaseOS builder source commit | `cbe253a43f46cf551cc9a6c79a84015bde3686cf` |
| U-Boot archive PIN | `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739` |
| image SHA-256 | `d71e5bd87b23fb409d7a837cf90d153ae117af518fe6ee330a96d2c7a5f76fc3` |
| prepared stock Boot0 SHA-256 | `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b` |

| 记录 | Generation |
|---|---|
| deployed marker | `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee` |
| Linkslot non-raw rebuild | `4056a2de0685b8c1098897868b551842a29be621447c58dcb4d9a2f360cd1310` |

旧报告把 loader/firmware 字节差异解释为“编译器/链接器环境不同”的证据不再成立：Raw-capsule 模式会改变 policy、generation 和额外源输入，因而派生 loader/firmware 字节不同并不能单独证明 toolchain 不同。

## 6. 证据边界与安全约束

- 部署 workflow 的 artifact `14877904442`（run `45301188593`）目前已无法从 GitHub Actions API 获取；部署侧 raw policy SHA 是基于 pinned source、contract 和可下载的 rebuild policy 重建的，不应标成“部署 artifact 直接提取”。
- Rebuild artifact `16030495236` 可下载，non-raw policy file SHA 为直接测得值。
- 本报告没有调用 builder、没有重新生成镜像/capsule、没有部署，也没有修改任一 generation marker。
- `deployed_marker` 和 `rebuild_generation` 保持原值；`deployment_approved=false`、`regeneration_approved=false`。
- 生成身份差异已解释为 build-mode mismatch，但两值仍不同。Generation lock checker 继续 exit 3；不能把“原因已解释”误读为两代产物可互换。

## 7. 后续规则

任何未来的 mode-aligned reproduction（如另行授权）必须明确使用 `raw_capsule=True`，并同时导出 policy canonical bytes 与按序 input manifest。当前不启动该重建；本任务以现有 artifact 和 pinned source 的只读差分完成。
