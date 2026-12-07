# H700 最终目标可行性与实机前任务审计（2026-12-07）

**审计对象：** Anbernic RG34XX 非 SP / Allwinner H700  
**工作分支：** `porting/linkslot-1.0.45-feasibility`  
**审计时分支 HEAD：** `c7a3ae60b9b2595029d7c54e8f21cb7692769d70`  
**最近代码提交：** `21cdf811d9fafcaa462706e843eae904b70ba808 ci(p4): run the IDMAC descriptor contract test`  
**产品移植基线：** Linkslot main 1.0.49，pin `6122c8f2357ecae43295fdb1a158ff5ef7488325`

## 1. 结论

**当前没有证据证明最终目标在 H700 硬件上必然无法实现；但有一项未解决的启动链安全硬门，以及一项已被实测否定的 PIO 性能路线。**

- **P1 是 A→B 硬门：** 32 KiB BL33 extent `[0x4a000000, 0x4a008000)` 的排他所有权仍未证明。当前 FEL 与 BL33 命令通道分别位于 BL31 执行之前和之后，均不能观察 BL31 活动期间的 owner 状态。现有材料不构成关闭该门的充分证据。
- **PIO 性能路线不达标：** 1 MiB 读取最快实测 2.264 s，约 0.47 MB/s；按此速度，4 MiB 约需 9 s，无法满足 1.5 s 冷启动加载目标。继续微调 PIO 轮询参数不是解决这一差距的合理主路线。
- **IDMAC 仍是候选，不是已验证解决方案：** 仓库已有 descriptor builder 和 host 测试，但本轮发现其 H616 地址编码及链表字段假设与 Linux 主线 H616 配置不一致。必须先修正来源与契约，且在 ownership/cache/窗口等门槛闭合前保持 DMA 禁用。
- **构建分层属于可在主机解决的工程问题：** 32 KiB BL33 只能放最小 shim；完整 LK/H700 runtime 与 Linkslot 应独立构建为第二级 payload。不能通过扩大 BL33 槽位解决完整 LK overlay 链接失败。

这意味着当前是“有明确阻断和待验证的工程路线”，不是已经证明的硬件死路。若后续无法取得覆盖 BL31 执行期间的可靠 owner 证据，必须停止当前 32 KiB 槽位方案并评估替代启动交接；不得通过降低安全门来继续。

## 2. 本轮仓库状态与提交审查

### 分支与提交

- 活动分支 HEAD 为 `c7a3ae60b9b2595029d7c54e8f21cb7692769d70`。
- 最近代码提交为 `21cdf811d9fafcaa462706e843eae904b70ba808`；其后的 8 个提交为 P1 证据、状态和索引文档整理，没有新的固件代码变更。
- 从上一轮代码审查基线 `88dc5d10a70d99edb457aebee1e0f0128a48fdda` 到 `21cdf811` 共前进 27 个提交，集中于 MMC 24 MHz 时钟、CMD18 多块读、8 扇区边界测试、计时/状态读回和 IDMAC descriptor 初始契约。

### 当前 CI

- **H700 MMC FAT read host test #25 / run 47652336192 @ `21cdf811`：success。** Job 完成 FAT adapter/cap 测试与 IDMAC descriptor host 测试。
- 该结果只证明上述 host tests 通过；不证明 IDMAC 描述符已符合 RG34XX 控制器，也不证明 DMA 在硅片上工作或安全。
- 本轮没有新的实机操作，也没有新的实机授权。

## 3. 关键代码审查发现

### 3.1 IDMAC descriptor 当前契约不能用于硬件启用

审查文件：

- `platform/h700/storage/mmc/h700_mmc_dma_desc.h`
- `platform/h700/storage/mmc/tests/h700_mmc_dma_desc_test.c`
- `scripts/test-h700-mmc-dma-desc.sh`

当前头文件将 H616 描述为沿用 A64 的 `idma_des_shift=0`，并按此构造 buffer 地址；链式模式将每个 descriptor 的 `buf_addr2` 设为 0。host test 也按这套本地假设断言。

但可查到的 Linux 主线 H616 配置明确为：

- `sun50i_h616_cfg.idma_des_size_bits = 16`
- `sun50i_h616_cfg.idma_des_shift = 2`

而 `sun50i_a64_cfg` 未设置 shift（即 0）。驱动将 buffer 地址和 descriptor 地址右移 `idma_des_shift` 后写入字段。Linux 主线的 chained descriptor 路径还会把下一 descriptor 地址写入 `buf_addr_ptr2`；64 KiB 最大长度编码为 0；末项设置 LD/ER、清除 DIC，并将 next pointer 清零；启动 IDMA 前执行写屏障。

参考来源（**H700-family/Linux 主线参考，不等于已匹配现场 Linux 4.9.170 #19**）：

- [Linux sunxi-mmc.c（固定源码提交 007722b8211f7b34fdf21b1e6a9c32497633ea29）](https://linux.googlesource.com/linux/kernel/git/torvalds/linux.git/+/007722b8211f7b34fdf21b1e6a9c32497633ea29/drivers/mmc/host/sunxi-mmc.c)
- [Linux 主线 sunxi-mmc.c](https://github.com/torvalds/linux/blob/master/drivers/mmc/host/sunxi-mmc.c)

因此当前 builder 至少存在这些待纠正/待证明点：

1. H616 地址右移编码与当前 raw address 写法不一致；
2. chained descriptor 的 next-descriptor pointer 未构造；
3. 64 KiB 长度的特殊编码未体现；
4. 末项 ER/DIC 语义与 descriptor 链的 owner/屏障时序需要按目标驱动逐项核对；
5. 现有 host test 主要验证自身 builder 的假设，不是独立 golden reference。

**处理决定：** 当前 descriptor builder 仅作为 host 草案，不可用于硅片；IDMAC 不得启用。先固定现场 Linux 4.9.170 #19 的精确驱动来源/配置，再以目标匹配来源为准修正实现。若精确来源无法恢复，标记未知并维持 DMA disabled，不以 Linux 主线参考单独批准硬件操作。

> **2026-12-07 后续（任务 1 第一轮）：** 已按固定提交的 Linux 主线 `sunxi-mmc.c`（`007722b8211f7b34fdf21b1e6a9c32497633ea29`）重写 builder：H616 `idma_des_shift=2`、链式 `buf_addr_ptr2`、64 KiB 长度编码为 0、末项 `LD|ER` 并清 `DIC`、DLBA 同 shift，另加显式写屏障。测试改为手算 golden vectors。现场 4.9.170 #19 的 `sunxi-mmc.c`/`sunxi_mmc_cfg` 仍未取到，因此该实现标记为 **H616-family 参考、非设备匹配**，DMA 继续禁用。记录见 [IDMAC descriptor 契约与来源](h700-idmac-descriptor-contract-20261207.md)。

### 3.2 PIO 性能已被实测否定

P4 硅片测量（详见 [P4 验收现状](p4-acceptance-status-20261206.md)）显示：

- 24 MHz MMC 时钟链读回正确；CPUX/PLL1 读回约 984 MHz；
- 设备路径仍是 1-bit、AHB/PIO FIFO 搬运；
- I-cache 开启后 1 MiB 载荷最快 2.264 s，FIFO MMIO 访问仍是主要成本；
- PIO 实测约 0.47 MB/s，4 MiB 约 9 s，远高于 1.5 s 预算。

因此 PIO 保留为安全基准/回退路径，不再把纯 PIO 微调当作达到 4 MiB ≤1.5 s 的预期方案。DMA 是否可行，取决于 descriptor 正确性、内存 ownership、cache coherency 和同一 workload 下的实测收益。

### 3.3 4 MiB host fixture 与载荷窗口尚未对齐

当前 `h700_shim_large_payload_test.c` 的 payload 是 2 MiB，合成卷为 FAT16；shim 源码的 payload window 当前为 `0x50000000`、大小 2 MiB。它不能证明 4 MiB FAT32 文件的端到端读取，也不能证明 4 MiB payload 可整体放入当前 2 MiB window。

新的 host 测试必须明确采用以下哪一种模型：

- **分块/流式读取：** 4 MiB 文件按有界块读入经批准的 staging/window，边读边算 CRC；或
- **整体载入：** 先完成目标内存窗口 owner、边界和属性证明，再使用足以容纳完整载荷的独立窗口。

在 owner 未批准前，host fixture 可使用模拟内存验证算法，但不得将其地址/大小声明为已批准的真实 DRAM。

### 3.4 二级构建必须与 32 KiB shim 分离

保留 32 KiB BL33 的 link/runtime/BSS 保护。完整 LK/H700 runtime、Rust Linkslot frontend 与静态核心必须使用独立的第二级 linker script、entry、窗口 manifest 和尺寸预算。之前把完整 LK overlay 链入 32 KiB 槽导致失败，是构建目标分层不符，不应放宽尺寸保护。

## 4. 实机验证前任务与执行顺序

下面任务均可先在 host/CI 推进；其中任何 host 通过都不改变 A/B/C 硬件状态。

| 顺序 | 任务 | 主要产物 | 通过条件 / 停止条件 |
|---|---|---|---|
| 1 | **纠正 IDMAC 来源与 descriptor 契约** | 精确驱动来源记录、正确的 descriptor builder、独立 golden vectors | 地址 shift、next pointer、长度编码、FD/LD/ER/DIC/OWN、barrier 与错误路径逐项匹配目标来源；来源无法匹配时保持 DMA disabled |
| 2 | **拆分 shim 与完整第二级构建** | 独立 second-stage linker script、build target、manifest、尺寸和范围检查 | BL33 仍 ≤32 KiB；第二级 LK/H700/Linkslot 可独立链接；manifest 校验 entry、text、BSS、stack、heap、load range 与版本 pin；不得因此标记窗口获批 |
| 3 | **构建真实结构的 4 MiB FAT32 host fixture** | GPT + FAT32 host image、连续/碎片簇样例、4 MiB loader round-trip test | 覆盖绝对分区 LBA、64 B header + body 读取、跨簇/碎片簇、CRC、截断/损坏和窗口越界；测试明确区分分块与整体载入 |
| 4 | **完善 AArch32 计量与性能报告** | 目标 A32 的 CNTPCT read/CRC 分段计量、报告解析器和 host fixture | 分别报告 bytes/sectors/read time/CRC time/overall time；host/x86 基准不能代替 Cortex-A53 实测 |
| 5 | **P1 owner 观测路径决策** | 精确固件/source identity 表、BL31 运行期观测可行性报告 | 聚焦 CPU1–CPU3、secure world、DMA/IOMMU/其他 master；先证明观测时段能覆盖 BL31。若插桩/外部 trace 均不可行，明确停止当前槽位路径并评估替代 handoff；不得重复相同扫描 |
| 6 | **第二级窗口 memory contract** | 单一 memory-range manifest、映射/属性与 jump contract tests | 代码、栈、BSS、页表、payload/staging、descriptor 范围机械检查无重叠；owner、Normal/Device 属性、I-cache 同步仍需分别取证，未知项保持 UNKNOWN |
| 7 | **解决测试载体 attempt 闩锁** | 版本锁定 capsule generation/rebuild、可恢复测试介质流程 | 用正式 generation/capsule 逻辑处理 native-attempt/vendor_resume/Linux attempt_ack；不写 RTC/GP、不伪造 generation、不绕过源码锁 |

> **2026-12-07 后续（任务 2/3 第一轮）：** 任务 2 已落地独立构建入口 `scripts/build-h700-second-stage.sh` 与 ELF manifest 校验（入口/加载区间/窗口/BSS/栈/BL33 重叠/pin，`memory_layout_approved` 恒为 false）；任务 3 已落地真实 GPT/FAT32 4 MiB host fixture，覆盖碎片链、64 B 头 + 分块读、CRC、截断与坏簇 fail-closed，并显式区分分块与整体载入。两者均为 host/CI，未改变任何硬件门。记录见 [任务 2/3 记录](h700-prehardware-tasks-2-3-20261207.md)。

> **2026-12-07 后续（任务 4/6 第一轮）：** 任务 4 已把加载预算拆成读 / CRC / other 三段（`h700_meter.h` + loader 括号 + 后端强覆盖），输出 `SHIM_LOAD_*_CNT` 并以 `parse-h700-meter-report.py` 机械校验三段和与扇区数；任务 6 已完成单一内存范围契约检查（重叠、窗口、BL33 尺寸、unknown owner），`memory_layout_approved` 仍恒 false。记录见 [任务 4/6 记录](h700-meter-memory-contract-20261207.md)。

> **2026-12-07 后续（任务 5/7 第一轮）：** 任务 5 已完成观测通道矩阵与决策：没有任何已证实通道能覆盖 BL31 执行期间，停止重复 FEL/MMIO/PSCI 探测，优先做路线 B（BL31 静态控制流证明），P1 保持打开；任务 7 已落地 generation 锁校验工具（源哈希、generation、capsule 131072 B、stock/native 尺寸），不匹配即停。记录见 [P1 观测路径决策](h700-p1-observation-decision-20261207.md)。

### 建议的依赖关系

- 任务 1 优先完成；在此之前不把 IDMAC 作为可用实现。
- 任务 2 和任务 3 可并行，但任务 3 的测试模型必须先明确 2 MiB window 与 4 MiB 文件的关系。
- 任务 4 依赖第二级目标和实际读取/CRC 路径就绪；先完成可测试的计量代码，再等待硅片数据。
- 任务 5 与任务 1–4 并行，但它是重新打开 A→B 与后续 payload memory gate 的硬依赖。若没有 BL31 时段观测方案，不继续安排同类 FEL/MMIO 探测。
- 任务 6 跟随第二级链接布局，但“manifest 检查通过”不等于 silicon owner/属性获批。
- 任务 7 独立于 DMA 和二级编译；应在制作下一张整合测试卡前闭合。

## 5. 下一次实机验证准入条件

只有以下条件同时满足，才制作下一份整合镜像并申请新的单次授权：

1. 32 KiB BL33 extent 排他所有权获得足够证据，P1 硬门闭合；
2. 第二级 payload window 的 owner、边界、映射属性和执行一致性分别闭合；
3. 第二级完整目标可重复构建，artifact manifest 与实际镜像一致；
4. 4 MiB FAT32 host 端到端测试通过，且数据路径和 window 预算一致；
5. DMA descriptor 已匹配目标来源并通过独立测试；若 ownership/cache 门未满足，继续使用 PIO，不启用 DMA；
6. 测试载体有版本锁定的重复启动与恢复流程；
7. 镜像 SHA、分区布局、读回校验和 UART 观测方案通过独立 preflight；
8. 用户对精确镜像、介质和操作方案给出新的明确授权。

满足这些条件后，将 MMC clock、CMD17 基准、经资格化的 CMD18/DMA、4 MiB 读取、CRC、payload jump、心跳、UART 压力和复位行为合并到一次实机验证。当前没有新的实机授权；本审计不授权任何写卡、MMIO、DMA 或 payload 执行。

## 6. 当前安全状态

以下状态保持不变：

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
```

本文件是本轮可行性、IDMAC 代码审查和实机前任务排序的专题记录。当前安全门和里程碑状态以 [CURRENT-STATE.md](CURRENT-STATE.md) 为唯一事实源；阶段路线以 [roadmap.md](roadmap.md) 为准。
