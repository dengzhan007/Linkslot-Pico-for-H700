# T7：定向 CI 与文档纪律（2026-12-07）

**结论：** 本轮 6 项改动各自只触发了相关 workflow（路径过滤有效），未做全量重跑；16 个 workflow 的最近状态已逐条核对，仅 1 个在本快照时仍在运行。所有 `INCOMPLETE` 绿灯都已在文档中标明"门未闭合"。

## 1. 路径过滤的实际效果

收口提交 `00436b7f` 只改了一个头文件（`platform/h700/storage/mmc/h700_mmc_dma_desc.h`），实际触发：

| workflow | 结果 |
|---|---|
| H700 4 MiB FAT32 host fixture | success |
| H700 AArch32/AArch64 compile check | success |
| H700 minimal LK link regression | success |
| H700 MMC FAT read host test | success |
| Linkslot LK Rust feasibility | 快照时 in progress |

5 个，而不是 16 个——说明 `paths:` 过滤器按预期工作，不需要人工挑选。

## 2. 本轮各项的 CI 证据

| 项 | workflow | run | commit |
|---|---|---|---|
| T1 | H700 MMC readpath audit | 47821641452 | `1c3e0de9` |
| T2 | H700 direct SPL build audit | 47822337377 | `70f0f9f1` |
| T3 | H700 P3 boot contract | 47823346990 | `cb1a7244` |
| T4 | H700 P3 boot contract | 47824669578 | `637997b3` |
| T5 | H700 generation lock | 47826297546 | `0ed5720` |
| T6 | H700 MMC identity | 47827054740 | `98a78e6f` |

## 3. 判读纪律（写入 CURRENT-STATE）

1. **docs-only HEAD 不宣称全量 CI。** 文档提交不触发固件 workflow，其"绿"只代表文档仓库状态。
2. **接受 `INCOMPLETE` 的 workflow，绿灯≠门闭合。** 这类步骤断言的是"缺口仍被如实记录"，例如 generation lock 期望 exit 3、MMC identity 与 stage map 期望 exit 5。
3. **断言"漂移仍在"的步骤，变 PASS 反而失败。** 防止把 mismatch 静默抹平。
4. **陈旧红必须解释或修复。** 本轮之前 direct-handoff fixture 挂了数天无人发现，就是缺这条。

## 4. 本轮过程中被 CI 拦下的两个真实问题

| 提交 | 失败原因 | 处理 |
|---|---|---|
| `322707dc` | `int` 与 `uint32_t` 比较触发 `-Werror=sign-compare` | 修正字段类型 |
| `fefad227` | JSON 多了一个逗号（`},,`），`JSONDecodeError` | 修正逗号 |

两条都不是"flaky"，是实打实的提交错误——记录在此，作为"CI 不是走过场"的例证。

## 5. 未做与边界

- 未做全量矩阵重跑；未触发无关 workflow；
- `Linkslot LK Rust feasibility` 在快照时仍在运行，未把它写成成功；
- 未上机、未写卡、未启用 DMA；
- 安全门未变：`H700_MEMORY_LAYOUT_APPROVED=false`、`bootable=false`、`installable=false`、`payload_execution_authorized=false`。

## 6. 收口后的状态

T1–T6 全部完成并有对应 CI 证据；剩余阻断集中在三处，且都已写进 CURRENT-STATE：

1. **内存所有权**（Boot0 runtime、BL33 slot owner、cacheability）——需要新的观测手段；
2. **窗口策略**（4 MiB 已强制 blocked，尚未设计替代）；
3. **源码归属**（candidate 未归属设备构建；厂商 IDMAC 与 mainline 契约不同源）。
