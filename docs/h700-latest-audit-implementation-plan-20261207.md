# H700 直启最新审计与实施方案（2026-12-07）

**仓库 / 分支：** `dengzhan007/Linkslot-Pico-for-H700` / `porting/linkslot-1.0.45-feasibility`
**本轮审计 HEAD：** `444847ed91007c380a13ff7f076b01ba0d95d96f`（相对上一轮 `4e5d72f` 前进 22 个提交；HEAD 文档提交，不触发固件 CI）
**最新 direct SPL build/audit：** run `47812951422` @ `9e4a275d`；artifact `16056703414`（362,379 B）
**最新 direct-handoff fixture：** run `47818450251` @ `d6f69c44`；**P3 boot contract：** run `47815454967` @ `d501bd8f`
**目标：** RG34XX 非 SP / Allwinner H700 / 1 GiB DRAM。
**本轮边界：** 源码、CI、构建产物与文档审计；没有设备 I/O。

## 1. 审计结论

| 项 | 最新结论 | 证据边界 |
|---|---|---|
| P0 ERET stub | **host/ELF 子项已闭合**：共享 A32 stub 进入真实 SPL；ELF 检查 `VBAR_EL1`、`SCR_EL3=0x31`、`SPSR_EL3=0x1d3`、`ELR_EL3`、DSB/ISB/ERET | ELF/机器码证据，不是 silicon ERET 资格化 |
| P0a patch/CI 一致性 | **已闭合**：patch workflow 已按只要求 `u-boot` item 的契约检查；旧 inline ERET 死代码已移除；direct SPL workflow paths 覆盖 adapter/stub，artifact 归档 `.config` 和工具链信息 | synthetic patch + build workflow |
| P1 caller CFG | **子项已闭合**：SPL entry 可达 vendor handoff，唯一 adapter/direct call；handoff caller 在调用前无未解析间接边 | 不等于全 ELF 无间接调用；audit JSON 仍列出全局 indirect sites |
| P1a MMC callback | **send_cmd 回调已解析**：本次产物 `.config` + map 将 `mmc_bread → mmc_send_cmd → ops->send_cmd` 收敛到 `sunxi_mmc_send_cmd_legacy` | `sunxi_mmc_send_cmd_common()` 内部寄存器与错误路径还未逐项审计 |
| P2 shim / TOC / SPL | **同一 workflow、同一 `toc-project.bin` 已合流**：构建 32 KiB shim、替换 TOC `u-boot` item、核对 entry/vector/SHA，再把替换包交给 direct SPL builder；manifest 标记 `same_package_for_both=true` | Host artifact；不产生可安装镜像、不证明内存 owner |
| P3a recovery mapping | **host policy mapping 已闭合**：attempt pair、ack、generation、reset 与 vendor-resume 行为有 10 条场景断言 | 不证明真实持久化、掉电一致性或 watchdog 实测窗口 |
| P3b stage map | **进行中**：六个 stage 已登记 owner/lifetime/cacheability/permissions；未知值被 checker 保留为 incomplete | Boot0 runtime、BL33 slot、second-stage/staging/descriptor owner 仍未闭合 |
| P4 generation provenance | **漂移已锁定，原因未解释**：部署 marker 与 rebuild generation 保持不同；CI 防止静默改成相同值 | 未重生成、未部署新 generation |
| P5 MMC source | **未匹配**：目标 Linux `4.9.170 #19` / build ID `a1d211f8…` 的精确 `sunxi-mmc` 源码未找到；DMA disabled | CI success 是预期 incomplete，不是 source match |
| P6 CI | **15 个 workflow 最近状态已核对**；direct-handoff fixture 的陈旧红已修复 | 绿灯中包含“预期 incomplete”测试；HEAD 文档更新不代表 HEAD 全量 CI 通过 |

### 1.1 最新真实 SPL 构建产物

run `47812951422` 的 artifact `16056703414` 已下载核对，包含 `audit.json`、`binding-manifest.json`、`spl.config`、`toolchain.txt`、`evidence.txt`、SPL raw、ELF 与 map。

- direct ELF audit：`verdict=checked`、`errors=[]`、`incomplete=[]`；ELF entry `0x20060`，代码区 `45,624 B`，SPL raw `49,152 B`，BSS `[0x30000,0x306c0)`。
- direct handoff CFG：`vendor_reachable=true`、单一 adapter call site、`vendor_indirect_before_call=[]`；全 ELF 另有 37 个间接分支指令，不能概括成“整个 SPL 没有间接调用”。
- shim raw SHA-256：`09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1`。
- TOC project SHA-256：`bc2460467c809aeb67217e5b37936a19ee9af4b45339bb2ecd5c95328962bf93`；stock TOC SHA-256：`e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604`。
- SPL ELF SHA-256：`81e0d710729c395dd9e1742c90c521c4139f5cd97ab83567b7b4d525e338586f`；SPL raw SHA-256：`80da75751a9864611eef7f86ac31b1e9cd54a6732f9a1233a60faf2a2ebf0ec5`。
- manifest 的 `same_package_for_both=true`，且 direct build workflow 的 `--package` 输入是 `/work/toc-project.bin`；shim binding 的 item offset `2048`、size `32768`、entry `0x4a000000`、vector `0x4a001000`。
- 最终 `.config`：`CONFIG_SPL_MMC=y`、`# CONFIG_SPL_DM is not set`、`# CONFIG_SPL_DMA is not set`；`CONFIG_DM_MMC=y` 只影响 U-Boot proper。本次 `sunxi_mmc_send_cmd_legacy` 唯一目标来自 `.config` 与链接 map 联合判定。

**仍需补强的产物来源字段：** 当前 `binding-manifest.json` 缺 Boot0 输入 SHA-256 与本次 TOC package FNV；`toc-project.bin` 本体也未随 direct SPL artifact 一起归档。应补字段和原始输入归档，但不能因此推翻已确认的“同一包被同一 workflow 使用”。

## 2. 尚未解除的硬阻断

1. **内存所有权 / 生命周期**：`H700_MEMORY_LAYOUT_APPROVED=false`。`boot0-code` 只有文件偏移，运行时范围 unknown；32 KiB BL33 slot owner unknown；second-stage、TOC staging 与 descriptor 的 owner/cacheability/permissions 未闭合。
2. **MMC 寄存器 CFG**：`sunxi_mmc_send_cmd_legacy` 已解析，但 `sunxi_mmc_send_cmd_common()` 内部 AHB/FIFO 数据搬运、命令/状态寄存器、超时、stop、reset 与失败清理路径尚未逐项对照。
3. **窗口容量 / 性能边界**：stage map 与 payload binding 当前记录 second-stage 为 `0x50000000 + 2 MiB`；性能验收目标是 4 MiB payload。4 MiB FAT32 host fixture 只证明文件系统分块读取，不证明 4 MiB payload 能放入当前 2 MiB 窗口。PIO 实测约 0.47 MB/s，4 MiB ≤1.5 s 不能由当前 PIO 达成。
4. **Recovery 持久化**：P3a 目前只固定 host policy mapping；attempt pair/ack 的复位持久性、掉电原子性和真实 stock cold-boot fallback 未验证，watchdog contract 仍 `measured=false`。
5. **Generation provenance**：部署 marker `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee` 与 rebuild generation `4056a2de0685b8c1098897868b551842a29be621447c58dcb4d9a2f360cd1310` 不同，差异来源仍 unexplained。
6. **MMC source identity**：设备 kernel build ID 对应源码未匹配；IDMAC/DMA 不得启用。

## 3. 下一阶段实施方案（按依赖顺序）

### T1 — P1a-2：闭合 MMC `send_cmd_common()` 读取路径审计

- 输入：run `47812951422` 的 `spl.config`、ELF、map；pinned U-Boot v2026.10 与 BaseOS source pin。
- 工作：从 `sunxi_mmc_send_cmd_legacy → sunxi_mmc_send_cmd_common → mmc_trans_data_by_cpu` 逐项追踪寄存器地址、读写方向、FIFO/AHB 数据路径、响应等待、超时、CMD12/stop、错误返回与控制器恢复；确认 TOC read 可达路径内没有未解析函数指针或 DMA submit。
- 验收：每个可达 MMIO 访问有符号/偏移/语义来源；每条条件分支与失败出口可追踪；未知间接边必须保留 incomplete。只覆盖 MMC TOC read 路径，不扩展为无关外设扫描。
- 禁止：不运行设备读写，不启用 DMA，不做 MMIO 施加。

### T2 — P2a：补齐统一构建 manifest 的可复现输入链

- 在 direct SPL workflow 的 manifest 中补 Boot0（原始与 after-DRAM slice）SHA-256、stock/project TOC SHA-256、TOC package FNV、`u-boot` item offset/size、构建时 `BASEOS_TOC_FNV`、BaseOS/U-Boot pin、builder 参数与工具链版本。
- 将 `toc-project.bin` 与用于复核的 `replace.json`、`binding.json` 一并归档；manifest 对每个文件重新计算 SHA，禁止手填。
- 验收：独立 checker 重算所有哈希/FNV，并断言 binding manifest 的 TOC SHA 与 SPL builder 的实际 package 输入相同；产物继续标记 `produces_image=false`、`installable=false`。

### T3 — P3b：收敛 memory owner 与 2 MiB / 4 MiB 窗口契约

- 逐阶段建立 Boot0 → SPL2 → SPL → TOC staging → 32 KiB BL33 → second-stage 的来源、运行时范围、owner、lifetime、cacheability、permissions。
- 单独解释 `boot0-code` 的运行时地址；不能从文件偏移 `0x21300` 推导运行时地址。
- 决定 4 MiB 目标是需要一个连续 4 MiB payload window，还是采用可证明安全的分块/双窗口策略；当前 2 MiB manifest 不得冒充 4 MiB 容量。
- 验收：每个区间无 overlap，所有 owner/lifetime/cacheability/permissions 有来源；仍有 unknown 时 checker 必须保持 incomplete，`H700_MEMORY_LAYOUT_APPROVED=false`。

### T4 — P3a：扩展 host fault-injection（仅限可由正式实现支持的语义）

- 在不写 RTC/GP/WDT、不执行持久写入的前提下，覆盖 capsule decode、attempt pair 两端值不一致、ack 前后复位、generation mismatch、预算耗尽及提交中断。
- 验收：所有状态转换 fail-closed；异常输入拒绝；stock fallback 语义无歧义。若正式持久化实现与可用源码不匹配，停止并记录 unknown，不构造伪模型。

### T5 — P4：解释 generation mismatch

- 对比归档设备 marker、真实 rebuild inputs、BaseOS source pin、U-Boot/工具链版本与 generation 计算规则；先找到导致漂移的字段。
- 验收：解释链可从受控输入重算；不重生成、不部署、不把记录值改成相等来消除 CI 的预期失败。

### T6 — P5：精确 MMC source match 与性能决策

- 通过 kernel Build ID / 对应 SDK / 原始构建缓存找回 `sunxi-mmc` 源码、`.config` 与板级参数；必须逐字匹配 `v3.35 2019-12-11 14:29` 或证明 build ID 归属。
- 在精确源码和内存/cache/descriptor 生命周期均闭合前维持 PIO、DMA disabled；不要按 H616 family 参考猜测 H700 配置。
- 对 4 MiB ≤1.5 s 目标，先明确 payload window，再用同一 workload 测量；当前 PIO 结果不能满足该目标。

### T7 — P6：定向 CI 与文档纪律

- 仅对 T1/T2/T3/T4 改动涉及的 workflow 定向运行；不做全量重跑。
- docs-only HEAD 不宣称全量 CI；预期 `INCOMPLETE` 的 checker 返回 success 时必须同时写清门仍未闭合。
- 不重复已修复的 P0a patch assertion、direct-handoff fixture 契约或已合流的 P2 build pipeline。

## 4. CI 证据快照

| Workflow | Run | Commit | 结果 |
|---|---:|---|---|
| H700 direct SPL build audit | `47812951422` | `9e4a275d` | success；同 workflow 产出绑定 manifest 与 SPL ELF/raw/map |
| H700 direct handoff fixture | `47818450251` | `d6f69c44` | success；修正 fixture 调用链 |
| H700 P3 boot contract | `47815454967` | `d501bd8f` | success；host recovery + stage map checks |
| H700 generation lock | `47816074327` | `2d142ca8` | success；断言未解释 drift 仍存在 |
| H700 MMC identity | `47816947406` | `9518f8ee` | success；source 仍 unmatched（预期 incomplete） |
| H700 SPL direct patch | `47806911884` | `3824d07` | success；synthetic source patch checks |

P6 文档记录了 15 个 workflow 的最近状态；direct-handoff fixture 的陈旧失败已修复。以上 run 不是同一 commit 的全量 CI 结论。

## 5. 安全门与停止条件

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                          = disabled
```

本轮未写卡、未上电、未运行 FEL/MMIO/SMC/PSCI、未写 RTC/GP/WDT、未启用 DMA、未执行 payload。host/ELF/CI 通过不得表述为硬件通过；任何后续设备操作都需要新的、针对精确 artifact SHA、介质、观测方式和恢复路径的一次性明确授权。

## 6. 接手入口

- 当前单一事实源：[CURRENT-STATE.md](CURRENT-STATE.md)
- 阶段路线：[roadmap.md](roadmap.md)
- 索引与 CI 导航：[INDEX.md](INDEX.md)
- P1a MMC callback：[h700-p1a-mmc-callback-trace-20261207.md](h700-p1a-mmc-callback-trace-20261207.md)
- P2 绑定状态：[h700-p2-binding-status-20261207.md](h700-p2-binding-status-20261207.md)
- P3a recovery：[h700-p3a-recovery-mapping-20261207.md](h700-p3a-recovery-mapping-20261207.md)
- P3b memory stage map：[h700-p3b-stage-attributes-20261207.md](h700-p3b-stage-attributes-20261207.md)
- P4 generation provenance：[h700-p4-generation-provenance-20261207.md](h700-p4-generation-provenance-20261207.md)
- P5 MMC source match：[h700-p5-source-match-20261207.md](h700-p5-source-match-20261207.md)
- P6 CI matrix：[h700-p6-ci-matrix-20261207.md](h700-p6-ci-matrix-20261207.md)