# P4 验收现状（2026-12-06）

对照 [roadmap.md](roadmap.md) 的 P4 验收条件逐项判定。**host、CI 和硅片证据分开记录**；旧镜像通过不代表 HEAD 的新性能路径已通过。

> **2026-12-07 审计更正：** 仓库已有 IDMAC descriptor builder/host test，但该实现的 H616 地址 shift 与链表字段假设存在来源冲突，不能称为已完成硬件契约。DMA 仍禁用。详见 [H700 最终目标可行性与实机前任务审计](h700-final-goal-prehardware-audit-20261207.md)。

## 验收矩阵

| # | 验收条件 | 状态 | 证据与剩余差距 |
|---|---|---|---|
| 1 | payload 打印自身版本并持续运行 | **已闭合** | v4 `e64277d9…` 在 RG34XX 上运行 35 分钟，70 条心跳按 30 s 间隔递增，全程无 BOOT0 复位；UART 命令 69/69 应答。另有 5 分钟看门狗窗口硅片验证。 |
| 2 | 载荷头/本体 CRC 不匹配时 fail-closed，不跳转 | **已闭合（host 契约）** | `h700_shim_payload` host tests 覆盖头字段、头 CRC、本体 CRC、长度/窗口错误和不调用 jump；硅片已验证有效载荷头 CRC 与本体 CRC 分别相等。硅片上尚未主动注入损坏文件，不把 UART 命令帧 BAD_CRC 混作 payload CRC 失败测试。 |
| 3 | 4 MiB 载荷冷启动加载 ≤ 1.5 s，读速保底 ≥ 3 MB/s、目标 ≥ 15 MB/s | **未达成（PIO 架构上限）** | 硅片实测 1 MB 载荷最快 2.264 s（镜像 `8dfb00bc`，I-cache 开启、CMD17 基线），外推 4 MiB ≈ 9 s，距 1.5 s 差约 6 倍。根因已定位为 PIO 的 uncached MMIO 访问延迟：每 32 位 FIFO 字约 8 µs、每字节约 2.14 µs，且 MMIO 不能被 D-cache 加速。详见下节「硅片实测」。 |
| 4 | AArch32 CRC32 ≥ 50 MB/s | **进行中** | x86 `-O2` 4 MiB benchmark 为 92.9 MB/s；A53 侧尚无独立 CRC 计时。当前 `SHIM_MARK_PAY_CNT` 已含 CRC，但未拆出单独的 CRC 区间。 |
| 5 | 第二级窗口属性与执行一致性明确 | **进行中** | 硅片读回 `SCTLR=0x30c00820`（M/C/I 全 0），确认当前 shim 以 MMU 关闭、物理地址方式运行。`SHIM_SCTLR_IC=0x30c01820` 仅证明 I-cache 可单独开启（无页表），不代表 D-cache 或 Normal-cacheable 属性。P2 在另一镜像完成的 MMU/cache/scratch 测试不能替代 P4 载荷窗口映射证据。 |
| 6 | DMA 仅在守卫全绿且实测 ≥ PIO + 30% 后启用 | **进行中（host 草案；硬件禁用）** | PIO 实测约 0.47 MB/s，4 MiB/1.5 s 性能门不可达。IDMAC builder 与 host test 已存在，但 2026-12-07 审计发现 H616 地址 shift、next-descriptor pointer、64 KiB 长度编码及末项标志与 Linux 主线 H616 参考配置不一致；现场 4.9.170 #19 精确驱动仍未匹配。当前测试不足以批准 DMA；先修正来源和独立 golden vectors，再分别闭合 memory ownership、IOMMU/cache 与 descriptor 生命周期。 |

## HEAD 上新增的读卡性能路径

自 `73dfc7977342820452a6b1eea7f3c6b3186efc7d` 到审查 HEAD `88dc5d10a70d99edb457aebee1e0f0128a48fdda` 的 24 个提交集中在：

- shim 在识卡后设置 24 MHz HOSC 数据时钟，避免把改动塞进已满的识别-only 32 KiB link；
- PIO 新增 CMD18 多块读、CMD12 stop，单扇区仍走 CMD17；
- FIFO 空轮询从 10 μs back-off 缩短至 1 μs，随后采用 1,024 次有界 spin 后才 delay；
- 记录 CLKCR 更新后的值，并修复 payload packer 的 mmap 生命周期与 CI 文件注入方式。

对应 host/CI 证据：
- H700 AArch32/AArch64 compile check #1011 / run [47635586907](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47635586907) @ `88dc5d10` success；storage host regression、CMD17/CMD18 PIO 单元测试、P4 FAT32-only shim 32 KiB size gate、shim build 和 Unicorn 合成入口均通过。
- H700 MMC FAT read host test #22 / run [47635586928](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47635586928) @ `88dc5d10` success；它打桩 PIO entry point，验证的是 FAT adapter 单扇区 cap，不是实际 SD 速率。
- H700 P0 watchdog native SPL capsule reproduction #198 / run [47635587856](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47635587856) @ `88dc5d10` success；仅构建/上传候选 artifacts，未执行设备操作。

## 当前代码审查项（必须先解决）

1. ~~显式 opt-in~~ **已完成（`1a8909ff` + `55e60e45`）**：默认 `fat_max_blocks=1`（CMD17 基线），`-DSHIM_FAT_MULTIBLOCK_SECTORS=8` 显式开启，dispatch 表单新增 `shim_multiblock_sectors`。
2. ~~8 扇区与 CMD12 测试~~ **已完成（`0a2299a9`）**：覆盖 CMD18 路由、CMD12 恰一次、`BYTECNT=4096`、`BLKSZ=512`、AHB 通路与末字逐字节。
3. ~~CCU readback~~ **已完成（`8406325c`）**：`SHIM_CCU_MMC0_CFG` 与 `SHIM_CLKCR_AFTER` 同时报告，硅片已取到两者。
4. 当前 payload load window 固定在 `0x50000000`，但全局 `H700_MEMORY_LAYOUT_APPROVED=false`。它只能作为已批准单次测试产物中的显式窗口，不能被当作产品 allocator 或一般可用 DRAM。
5. `P4` 32 KiB shim 与完整 LK/Linkslot 第二级 runtime 必须分开链接。不得把完整 LK overlay 硬塞入 BL33，也不得通过放大 loader extent 规避 linker failure。

## 硅片实测（2026-12-06，RG34XX 非 SP）

全部为 `payload_pad_bytes` 载荷、CMD17/CMD18 单路径对照，观测点合并在同一镜像内取得；双 CRC 每轮相等，心跳 `TICK_MS=0x1f4` 正常。

| 镜像 | 配置 | LOAD_BYTES | LOAD_COUNTS |
|---|---|---|---|
| `8f829b8d` | 24 MHz + 8 扇区 CMD18 | 1,000,128 | 2.089 s |
| `10f9ce02` | 退避 10 µs → 1 µs | 1,048,704 | 2.243 s |
| `33794ed3` | 有界 spin 1024 次 | 1,048,704 | 2.259 s |
| `eaef89e2` | CMD17 基线 + 分段计量 + CCU 读回 | 1,048,704 | 3.009 s |
| `8adc27b1` | + CPU 标定循环 | 1,048,704 | 3.014 s |
| `3c389187` | + CPUX/PLL1 与 SCTLR 读回 | 1,048,704 | 2.998 s |
| `8dfb00bc` | + I-cache（`SCTLR.I=1`） | 1,048,704 | 2.264 s |

由此确立的事实（**仅硅片范围**）：

1. **时钟链正确**：`CCU_MMC0_CFG=0x80000000`（OSC24M ÷1）、`CLKCR_AFTER=0x00010000`（÷1、时钟使能）；24 MHz 不是瓶颈。
2. **卡与控制器仍在 1 线模式**：`sunxi_sd_card_init` 的命令序列只有 CMD0/CMD8/CMD55/ACMD41/CMD2/CMD3/CMD9/CMD7(/CMD16)，没有 CMD6/ACMD6；`h700_mmc_board_profile` 的 `bus_width=4` 只是元数据。但 1 线 24 MHz 的理论值 0.33 µs/byte 仍比实测 2.14 µs/byte 快 6 倍，说明线宽不是主因。
3. **CPU 并不低频**：`PLL1_CFG=0xba002900`（EN/LOCK 置位，N=41，P 字段 0=÷1），`CPU_AXI_CFG=0x03000301`（MUX=PLL_CPUX），即约 984 MHz。**此前「CPU 约 24 MHz」的推断被该读数否定。**
4. **caches 关闭**：`SCTLR=0x30c00820`，M/C/I 全 0。仅开启 I-cache 后 CPU 标定从 2.22 → 3.05 M 次/秒（1.38×），装载从 2.998 → 2.264 s（1.32×）。
5. **残余成本在 MMIO**：开 I-cache 后每字节仍 2.14 µs、每 512 B 扇区 1.10 ms，与缓存无关；该部分对应每次读 MMC FIFO 寄存器的 uncached 访问延迟，D-cache 无法改善。

**结论：** 在 PIO 架构下 4 MiB ≤ 1.5 s 不可达，P4 第 3 条性能门当前为**未达成**。唯一可能路径是让控制器自行搬运（IDMAC），但需先取得权威描述符定义并满足 ownership 守卫。

## 下一步验收顺序

执行顺序以 [2026-12-07 实机前任务审计](h700-final-goal-prehardware-audit-20261207.md) 为准：
1. 先匹配现场 Linux 4.9.170 #19 驱动来源并纠正 IDMAC descriptor；无法匹配时 DMA 继续禁用。
2. 将 32 KiB shim 和完整第二级 LK/H700/Linkslot 构建分离，保留 shim 尺寸硬门。
3. 建立 GPT/FAT32 4 MiB host fixture，覆盖绝对 LBA、连续/碎片簇、64 B header + body、CRC 和分块/窗口边界。
4. 增加 AArch32 CNTPCT 的读卡/CRC 分段计量。
5. 并行评估覆盖 BL31 执行时段的 P1 观测路径；重复 FEL/MMIO 读数不能替代该证据。
6. 第二级 memory owner/属性/执行契约和测试载体 attempt 闩锁分别收敛。
7. P1、第二级窗口和 host/构建/载体门均闭合，且获得精确 SHA 的新单次授权后，才做整合硅片验证。

**禁止的捷径：** 不扩大 32 KiB 槽、不跳过 memory owner gate、不把 Linux-time 读数当作 BL33 所有权、不把 x86 吞吐当成 A53 吞吐、不在 DMA 未资格化时启用 DMA。
