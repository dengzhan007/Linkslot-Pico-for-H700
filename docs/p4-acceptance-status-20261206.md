# P4 验收现状（2026-12-06）

对照 [roadmap.md](roadmap.md) 的 P4 验收条件逐项判定。**host、CI 和硅片证据分开记录**；旧镜像通过不代表 HEAD 的新性能路径已通过。

## 验收矩阵

| # | 验收条件 | 状态 | 证据与剩余差距 |
|---|---|---|---|
| 1 | payload 打印自身版本并持续运行 | **已闭合** | v4 `e64277d9…` 在 RG34XX 上运行 35 分钟，70 条心跳按 30 s 间隔递增，全程无 BOOT0 复位；UART 命令 69/69 应答。另有 5 分钟看门狗窗口硅片验证。 |
| 2 | 载荷头/本体 CRC 不匹配时 fail-closed，不跳转 | **已闭合（host 契约）** | `h700_shim_payload` host tests 覆盖头字段、头 CRC、本体 CRC、长度/窗口错误和不调用 jump；硅片已验证有效载荷头 CRC 与本体 CRC 分别相等。硅片上尚未主动注入损坏文件，不把 UART 命令帧 BAD_CRC 混作 payload CRC 失败测试。 |
| 3 | 4 MiB 载荷冷启动加载 ≤ 1.5 s，读速保底 ≥ 3 MB/s、目标 ≥ 15 MB/s | **进行中** | 当前无 4 MiB 硅片测量。FAT large-payload host fixture 为 2 MiB；最新 shim 代码将数据时钟候选提高到 24 MHz，并设置 `fat_max_blocks=8`，但该 clock/CMD18 组合尚无目标设备吞吐数据。 |
| 4 | AArch32 CRC32 ≥ 50 MB/s | **进行中** | 4 MiB host benchmark 在 x86 `-O2` 为 92.9 MB/s，且一次性/分块结果一致；不能外推到 Cortex-A53。需要目标 A32 CNTPCT 实测 CRC 单独耗时。 |
| 5 | 第二级窗口属性与执行一致性明确 | **进行中** | 当前 shim 的 `h700_shim_start.S` 关闭 SCTLR.M/C，后端按物理地址读写；因此当前路径不是 Normal-cacheable。P2 在另一镜像完成的 MMU/cache/scratch 测试不能替代 P4 载荷窗口映射证据。须单独证明第二级窗口的 owner/边界并在 P1 ownership gate 闭合后建立和验证映射，或经架构评审证明 uncached 路径满足速度和 I-cache 一致性。 |
| 6 | DMA 仅在守卫全绿且实测 ≥ PIO + 30% 后启用 | **未开始** | 当前数据搬运走 AHB/PIO，IDMA 被显式关闭；DMA guard 只有 host contract，没有 descriptor/IP/ownership 资格化。保持 DMA disabled。 |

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

1. `platform/h700/boot/shim/h700_shim_sd_backend.c` 的注释仍写“只有 CMD17 在板上完成过，应保留已验证路径”，但紧接着设置 `device.fat_max_blocks = 8u`，实际允许 CMD18。必须明确配置意图：默认 CMD17；仅带显式 opt-in 的测试 payload 才启用八扇区 CMD18，且镜像 manifest 必须记录此值。
2. PIO 单元测试目前验证 CMD18 四扇区，而 shim 设置八扇区；应补 8 扇区、最大长度、CMD12 失败、stop response error、FIFO refill/timeout 和恢复路径测试。
3. shim 只打印 `SHIM_CLKCR_AFTER`，未读回 `SUNXI_CCU_MMC0_CLK_CFG`。24 MHz 的 host 算法结果不是 SoC 时钟实际值；增加 CCU readback、计算/报告实际父时钟和 divider，并保证切换失败 fail-closed 或降回 400 kHz。
4. 当前 payload load window 固定在 `0x50000000`，但全局 `H700_MEMORY_LAYOUT_APPROVED=false`。它只能作为已批准单次测试产物中的显式窗口，不能被当作产品 allocator 或一般可用 DRAM。
5. `P4` 32 KiB shim 与完整 LK/Linkslot 第二级 runtime 必须分开链接。不得把完整 LK overlay 硬塞入 BL33，也不得通过放大 loader extent 规避 linker failure。

## 下一步验收顺序

1. 将 8-sector CMD18 变为显式 opt-in，补齐上述 host regression，并把 PIO/clock/FAT 测试纳入独立且必运行的 P4 CI。
2. 建立 4 MiB 真实 FAT32 host fixture，使用实际分区绝对 LBA、连续/碎片簇链和 loader 的 64 B + body 读法；逐字节比对读出内容、header CRC 和 payload CRC。
3. 在第二级 payload 构建中增加 CNTPCT 读耗时与 CRC 耗时报告；独立验证 A32 汇编/编译代码，不使用 x86 benchmark 代替。
4. 修复 workflow 架构：32 KiB job 只链接 shim；完整 GammaOS LK/H700 runtime + Linkslot overlay 在独立第二级窗口编译/链接，独立检查 BSS、heap、stack、entry 和 artifact manifest。
5. P1 的 32 KiB extent owner gate 与第二级 payload window owner/属性 gate 均闭合，并取得对应精确镜像的一次性授权后，才做一次硅片测量；同时观察 24 MHz readback、CMD17 基准、CMD18 八扇区、4 MiB 读/CRC、双 CRC、payload loop 与命令通道。性能不达标时先降回 CMD17/低时钟定位，不自动引入 DMA。

**禁止的捷径：** 不扩大 32 KiB 槽、不跳过 memory owner gate、不把 Linux-time 读数当作 BL33 所有权、不把 x86 吞吐当成 A53 吞吐、不在 DMA 未资格化时启用 DMA。
