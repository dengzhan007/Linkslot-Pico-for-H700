# 实机前任务 2/3：二级构建分离与 4 MiB FAT32 fixture（2026-12-07）

**范围：** 2026-12-07 审计任务 2（构建分层）与任务 3（4 MiB FAT32 host fixture）。  
**边界：** 纯 host/CI；不写卡、不上电、不启用 DMA。`H700_MEMORY_LAYOUT_APPROVED=false` 与 `payload_execution_authorized=false` 不变。

## 1. 任务 2：BL33 与二级构建分离

### 两个产品，两套契约

| | BL33 shim | 第二级 payload |
|---|---|---|
| 链接脚本 | `h700_shim_bl33_image.ld` | `h700_payload_image.ld` |
| 入口 | `0x4a000000`（`h700_shim_bl33_entry`） | `0x50000000`（`h700_shim_vectors`） |
| 窗口 | 32 KiB `[0x4a000000,0x4a008000)` | 2 MiB `[0x50000000,0x50200000)` |
| 产物 | `shim.bin` 补齐到 32,768 B | `shim.bin` 为实际长度 |

构建入口：`scripts/build-h700-second-stage.sh --out DIR`，内部调用现有
`build-h700-shim-image.sh --bl33` 与 `--payload`，不做任何槽位放宽。

### manifest 检查

`tools/h700-second-stage-manifest.py` 直接解析 ELF32，输出
`manifest.json`（schema `h700-boot-products/v1`）：

- 入口地址与期望值一致；
- 所有 `SHF_ALLOC` 段的加载区间落在窗口内；
- 分配区间不与 BL33 extent 重叠；
- BSS 末端与 `h700_shim_stack_top` 不越过窗口；
- BL33 原始镜像恰好 32,768 B；
- 版本 pin 必须是 40 位 SHA；
- **`memory_layout_approved` 恒为 false**。

拒绝路径的退出码：3 入口、4 越界、5 与 BL33 重叠、6 BSS/栈越界、7 pin 非法。

### 已验证

| 项 | 结果 |
|---|---|
| `scripts/test-h700-second-stage-manifest.py`（合成 ELF32） | `PASS: second-stage manifest checks` |
| 覆盖 | 合法镜像、入口错、BL33 重叠、窗口下方、栈越界、坏 pin、非 ELF、`--bl33` |
| 脚本语法 | `bash -n` 通过 |
| 实际 ARM 链接 | 由 CI `h700-second-stage.yml` 执行（本机无 clang） |

**proven 的是：** 两个镜像可以分别链接，且 manifest 能机械地拒绝越界、重叠与未批准声明。  
**未 proven 的是：** 这些地址在硅片上的 owner 与属性；manifest 通过不等于内存获批。

## 2. 任务 3：4 MiB GPT/FAT32 host fixture

### 卷结构（测试内构造）

| 项 | 值 |
|---|---|
| 保护性 MBR + GPT | 头在 LBA 1，项在 LBA 2，basic-data 分区 |
| 分区 | LBA 2048，81,920 扇区（40 MiB） |
| FAT32 | 32 保留扇区，2×640 扇区 FAT，1 扇区/簇 |
| 数据簇 | **80,608**（> 65,525，合法 FAT32） |
| 文件 | 4 MiB，8,192 簇，链 `100, 107, 114, …`（每簇都跳转） |

### 用例与实测输出

| 用例 | 结果 |
|---|---|
| GPT 自检（签名、分区起始 LBA、类型非空） | 通过 |
| 挂载 | `fat32=1 clusters=80608 data_start=3360` |
| 64 B 头 + 64 KiB 分块读 4 MiB | `4194304` 字节，CRC `0x2dfd6387`，逐字节匹配 |
| 2 MiB 窗口整体载入 4 MiB | **拒绝**（`plan_load` 返回 0） |
| 64 KiB staging 分块 | 允许（返回 1） |
| 8 MiB 窗口整体载入 | 允许（返回 2） |
| 截断链（第 4096 簇提前结束） | 读到 `2,097,664` B 后停止，fail-closed |
| 坏簇（`0x0ffffff7`） | 读到 `51,712` B 后停止，fail-closed |

模型区分已写进测试：**分块/流式** 与 **整体载入** 是两种决策，2 MiB 窗口下前者可行、后者必须拒绝，不能把 host 模拟地址当成已批准 DRAM。

### 未覆盖

- 硅片上的真实读速与 CMD18/DMA 行为；
- exFAT（本 fixture 只测 FAT32）；
- 大于 2 MiB 的真实窗口（owner 未批准，不能假设）。

> **2026-12-07 后续（生产 loader 接入）：** fixture 已增加第二个文件 `LOADER.BIN`（4 MiB 容器，64 B 头 + 双 CRC），并用真实 `h700_shim_load_and_jump` 驱动：2 MiB 窗口返回 `H700_SHIM_BAD_PAYLOAD_SIZE(-10)` 且不跳转；4 MiB 窗口返回 `OK`、仅跳转一次到 `0x50000000`、CRC 与 fixture 一致。这证明 4 MiB FAT32 读路径与生产 loader 的窗口/CRC/跳转决策已端到端打通；仍不代表真实 DRAM 地址获批。

## 3. 与审计顺序的关系

- 任务 2、3 的 host 部分完成，但**不改变**任务 1 的 DMA 禁用状态，也不改变 P1 硬门。
- 下一批可做：任务 4（AArch32 CNTPCT 分段计量的 host 逻辑）、任务 6（第二级 memory contract，把 manifest 扩展为单一 memory-range manifest）。

## 4. 安全状态（不变）

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
payload_execution_authorized = false
DMA                          = disabled
```
