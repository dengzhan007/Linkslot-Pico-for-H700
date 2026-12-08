# P4：generation provenance lock（2026-12-08）

**结论：** 两个 generation marker 仍不同，但差异根因已定位为**不等价构建模式**：部署复现使用 `raw_capsule=True`，Linkslot 重建使用默认 `raw_capsule=False`。Raw mode 同时改变 policy serialization 和 generation 输入文件集合。没有重生成任何 generation。

## 1. 原始身份记录（保持不变）

| 记录 | 值 | 来源 |
|---|---|---|
| `deployed_marker` | `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee` | 设备归档 marker / RG34XX stock |
| `rebuild_generation` | `4056a2de0685b8c1098897868b551842a29be621447c58dcb4d9a2f360cd1310` | Linkslot rebuild artifact，run 47751287753 |

两个值没有被修改。配置记录 `drift_status=explained-mode-mismatch`；`deployment_approved=false`、`regeneration_approved=false`。

## 2. 根因证据

- 部署复现 workflow：BaseOS-MultiFrontend run [45301188593](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/45301188593)，workflow commit `448d7f4f332cbfc4b316ad53aa361dbe53145ed7`，显式调用 `build.py --target rg34xx --raw-capsule`。
- Linkslot rebuild：run [47751287753](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47751287753)，commit `8d1daf8625e9390bd0fc7d9ea352e335ccebe095`，wrapper 调用 `native.build(target, inventory, output)`，没有传 `raw_capsule=True`。
- 固定 builder source commit 两端相同：`cbe253a43f46cf551cc9a6c79a84015bde3686cf`。
- `build.py` 的 generation 公式把 canonical policy JSON 和有序 `inputs` 文件原始字节都纳入 SHA-256；Raw mode 新增 `persistent_boot`、`raw_capsule` 两个 policy 字段，并额外加入 13 个源文件。

## 3. Policy / input 差分

Rebuild artifact `16030495236` 的 non-raw `policy.json` 是直接下载测得；deployed raw policy 因其 Actions artifact `14877904442` 已过期，以下 raw hash 是根据 pinned `build.py`、`capsule/contract.json` 与 rebuild policy 重建，明确不是部署 artifact 直接提取。

| 指标 | Non-raw rebuild | Raw-mode policy reconstruction |
|---|---:|---:|
| 顶层键数 | 20 | 22 |
| canonical JSON bytes | 3,396 | 4,945 |
| canonical SHA-256 | `a4ebda3c8504855bd3e16a478c7971e9919001a45871e558db223d828e89f910` | `505bc49457e22ec981fb42f3c450dd29b78d75ef59312f49c74253962bbcba1d` |
| pretty policy file SHA-256 | `036af6e68983ba6b55a68f6d94d5d6227a84edf118252e37658d3ab2a8e7c938` | `24b6a9b1ab90ab1ed3c8216b20106ee396508c0f2f3b094da5e07c5f5b4470ae` |

Raw mode 新增的输入文件（33 个基础输入之外）：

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

共同项也已核实：U-Boot archive PIN `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`、image SHA-256 `d71e5bd87b23fb409d7a837cf90d153ae117af518fe6ee330a96d2c7a5f76fc3`、prepared Boot0 SHA-256 `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b`。

## 4. Checker 语义

`tools/check-h700-generation-provenance.py` 仍因两个身份值不同而 exit 3；现在会报告 `explained-mode-mismatch`，而不是把它继续标成 unexplained。Exit 3 仍是 fail-closed：它不授权新 generation、不授权部署，也不允许改写原 marker。Mutation tests 与 generation lock run #8 / `47974789618` @ `059eac3b` 已通过；workflow step 的旧“unexplained”标签已在后续 commit `a43c0a40` 更正为“mismatch remains fail-closed”。

## 5. 边界

- 本轮只读现有 artifact、workflow、pinned source 和 policy/contract；未调用 builder，未重生成镜像/capsule，未部署，未写卡或上机。
- 两个 generation 值与两个 approval flags 均保持不变。
- 如果将来需要 mode-aligned reproduction，必须单独授权并显式使用 `raw_capsule=True`；当前不执行。
