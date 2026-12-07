# H700 直启最新审计与实施方案（2026-12-07）

**仓库 / 分支：** `dengzhan007/Linkslot-Pico-for-H700` / `porting/linkslot-1.0.45-feasibility`  
**本轮审计 HEAD：** `fa8fa20e18e31c0a32eccffb786b55e66521ec8a`（docs-only；当前代码证据基线至 `0f5335d8df45d19e85be63c69c7513f0e56a860a`）  
**direct SPL build / audit：** `da44e7ea0c112cd9dae301d8dd7428829d8efa46`，run `47777852684`  
**P3 contract：** `7104645146284429c30bb04b6c81d35f02f6aab8`，run `47781442874`  
**P5 MMC identity：** `0f5335d8df45d19e85be63c69c7513f0e56a860a`，run `47782230412`  
**目标：** RG34XX 非 SP / Allwinner H700 / 1 GiB DRAM。  
**范围：** 只读源码、host、CI 和构建产物审计；本轮没有设备 I/O。

## 1. 审计结论

1. **P0 ERET stub：host/真实 SPL ELF 层已闭合。** 最终 SPL 已链接共享 `h700_a32_entry.S`，审计检查 adapter → stub，以及 `VBAR_EL1`、`SCR_EL3=0x31`、`SPSR_EL3=0x1d3`、`ELR_EL3`、`DSB`、`ISB`、`ERET`。执行顺序为 TOC 校验/读取 → 只复制 `u-boot` item → checkpoint → watchdog reload → stub → ERET。它不代表 silicon ERET 已验证。
2. **P1 direct handoff 控制流子项：vendor handoff 到唯一 direct call 的可达 CFG 已通过。** 从 SPL entry 可达 vendor handoff；direct call 唯一；改为直接 `mmc_bread()` 后，vendor handoff 内 direct call 前没有未解析间接边。这个结果仅覆盖 vendor handoff 调用者路径，**不覆盖 `mmc_bread()` 内部的 MMC host callback**，也不证明内存 owner。
3. **P1 总体硬门仍未闭合。** 32 KiB BL33 slot、Boot0/SPL2 runtime 区域、第二级 4 MiB window、staging 与 descriptor 区域的硅片侧 owner/lifetime/cacheability/权限没有闭合；stage map 的 `boot0-code` confidence 仍是 `unknown`，memory checker 返回 `INCOMPLETE`。因此 Milestone A 仍进行中。
4. **P2 payload binding 只有分离的 host 验证，尚未接入同一个 direct SPL build。** `h700-payload-binding` workflow 已证明项目 32 KiB shim 可替换 stock TOC1 的 `u-boot` item，且 item bytes / ELF entry / vector symbols / SHA 相符；但 `h700-spl-direct-build.yml` 仍从 `reports` 分支读取原始 stock `toc1-package.bin`。两条 workflow 尚未以同一 `toc-project.bin` 作为输入，因此当前 SPL ELF/raw 不能声称已与项目 shim 的 TOC 包完成端到端绑定。
5. **P3 recovery 仍是 host policy，不是真实回滚。** watchdog reload 前置、reset-before/after-commit、attempt budget、generation mismatch、post-commit reset 和 `vendor_resume=refuse` 都有 host 测试；尚未证明重启后持久 attempt pair / ack 与 stock cold-boot fallback 的真实关联。watchdog 时间预算仍为 policy，`measured=false`。
6. **P5 MMC 设备身份已记录，源码未匹配。** 设备侧 kernel `4.9.170 #19`、build ID、`sunxi-mmc v3.35 2019-12-11 14:29` 和 controller `0x04020000` 已进入契约；CI 成功是因为 checker 按预期返回 `INCOMPLETE`（exit 5），不是 source match。DMA 必须保持 disabled。
7. **Generation 来源仍未对齐。** 设备归档 marker 为 `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee`，当前 pinned rebuild 产物为 `4056a2de0685b8c1098897868b551842a29be621447c58dcb4d9a2f360cd1310`。后者不是设备部署 generation。现有 generation-lock workflow 仅用临时测试文件验证 checker 行为，没有对仓库内实际部署 manifest / rebuild artifact 做锁定比较。

**当前结论：** direct SPL P0 stub 与 vendor handoff CFG 子项已有 host/ELF 证据；P2 package replacement 未与真实 direct SPL build 串联；P1 内存 owner、MMC 内部 callback、P3 durable recovery 和 generation provenance 仍未闭合。当前没有可刷写镜像，不得将 candidate 标记为 bootable / installable。

## 2. 分支、构建与 CI 证据

| 工作流 | Run / commit | 结果与边界 |
|---|---|---|
| H700 direct SPL build audit | #27 / run [47777852684](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47777852684) @ `da44e7ea0c112cd9dae301d8dd7428829d8efa46` | build/audit 成功；真实 SPL ELF、map、raw；只证明该 SPL build 输入下的 host 构建与静态检查 |
| H700 P3 boot contract | run [47781442874](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47781442874) @ `7104645146284429c30bb04b6c81d35f02f6aab8` | 状态机、memory/watchdog/stage-map 检查及变异测试成功；UNKNOWN 仍为 INCOMPLETE |
| H700 payload binding | run [47781442916](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47781442916) @ 同上 | 真实 shim 与替换后的 stock TOC1 item 的 host binding 检查成功；未传给 direct SPL build workflow |
| H700 second-stage build split | run [47781442893](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47781442893) @ 同上 | BL33 与 second-stage 构建分离及 manifest 单测成功；不批准目标 DRAM window |
| H700 AArch32/AArch64 compile check | run [47781443058](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47781443058) @ 同上 | freestanding objects 与 storage host regression 成功 |
| H700 MMC identity | run [47782230412](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47782230412) @ `0f5335d8df45d19e85be63c69c7513f0e56a860a` | identity workflow 成功；checker 的预期 verdict 是 `INCOMPLETE`，source 仍 unmatched |
| H700 native artifacts rebuild | run [47751287753](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47751287753) @ `8d1daf86` | pinned builder 重建成功；生成 generation 与设备 marker 不同，不能视为设备部署版本 |

HEAD `fa8fa20e18e31c0a32eccffb786b55e66521ec8a` 是文档快照提交，没有因该提交运行完整 CI。不得表述为“最新 HEAD 全绿”。4 MiB FAT32 fixture 已在 run `47738314003` @ `824152b69c38723a4bc3d057bfd672689b586f54` 通过；这是 production loader 的 host fixture，不是 silicon throughput 或 memory-owner 证明。32 KiB over-budget expected-rejection 已由 minimal LK #208 / run `47742481547` 和 Linkslot Rust feasibility #1518 / run `47742481552` @ `b9f2b504f87e1299b6dff8ddae62022dd3464415` 通过，不重复运行，除非相关代码/脚本变化。

## 3. Direct SPL patch 与构建输入审计

### 3.1 当前 direct 路径

`scripts/patch-h700-spl-direct.py` 对 pinned BaseOS `vendor-handoff.c` 的 direct 分支执行：

1. 读取 TOC package 并检查 package FNV 与 item bounds；
2. direct 分支只消费目的地址为 `0x4a000000` 的 `u-boot` item，其他 item 不复制；
3. TOC 读取使用直接 `mmc_bread(card, 32800, 0xa00, package)`，非 direct 路径保留 `blk_dread()`；
4. 找到 `u-boot` 后执行 checkpoint、`writel(0x14af, 0x030090b0)`、共享 A32 stub 和 ERET；
5. 不走 vendor monitor/RVBAR/RMR，也不调用 stock FDT stamp。

### 3.2 发现的实现 / CI 漂移

- `.github/workflows/h700-spl-direct-patch.yml` 的 synthetic assertion 仍检查 `if (found != 13)`，当前 patcher 实际条件已变为 `(found & 1) != 1`（仅要求 `u-boot` item）。该 workflow 的断言必须与真实规则同步，否则以后触发时会检验旧契约。
- 同一 patcher 保留未使用的 `VENDOR_BLOCK` 字符串，其中有旧 inline ERET / `SCR_EL3=0x1`。它目前没有被注入，但与真实共享 stub 的 `0x31` 契约冲突，容易被后续修改误用，应删除死代码。
- `.github/workflows/h700-spl-direct-build.yml` 的 push path 未覆盖被构建驱动复制的 `platform/h700/boot/shim/h700_a32_entry.S` 和 `h700_spl_direct_handoff.c`。这两个文件变化时，push 可能不会触发真实 SPL rebuild。
- direct SPL build artifact 上传 ELF/map/raw/audit，但没有一并归档该次构建的完整 `.config`、工具链版本清单、输入 Boot0/TOC SHA-256 与 package FNV。应将它们绑定到同一 audit manifest，避免只凭 workflow source pin 推断构建输入。

## 4. CFG 证明边界：下一处要解析的是 MMC host callback

P1 的 CFG 当前证明的是：从 SPL entry 到 vendor handoff，再到唯一 direct call 的可达路径；direct call 前的 vendor caller path 没有未解析间接边。它没有证明 `mmc_bread()` 内部实现。对 pinned U-Boot v2026.10 的 source inspection 可见：

- `drivers/mmc/mmc.c:mmc_bread()` 调用 `mmc_read_blocks()`；
- `mmc_read_blocks()` 通过 `mmc_send_cmd()` 提交命令；
- legacy MMC 路径的 `mmc_send_cmd()` 通过 `mmc->cfg->ops->send_cmd` 函数指针进入 host driver；
- `mmc_get_b_max()`、hardware-partition selection 等也需要确认是否落入该 SPL 配置与实际调用路径。

因此不能把“vendor handoff 内 indirect = 0”扩大为“整条 MMC 读取路径无 indirect”。下一轮只追踪这条有界依赖：核对最终 `.config` 的 BLK/DM 配置、实际链接到的 sunxi MMC 实现、ops 赋值点与可达调用；不再重做 BL31 B2 或全镜像宽扫描。所有与 direct TOC read 相关的未知 callback 必须 fail-closed。

## 5. P2：host binding 与真实 SPL build 尚未合并

当前两条验证链是分离的：

- `.github/workflows/h700-payload-binding.yml` 从 pinned 项目构建 32 KiB BL33 shim，把 shim 替换到 reports 分支 stock TOC1 的 `u-boot` item，检查 ELF entry、`h700_shim_bl33_entry`、vectors、item bounds 与 payload/item SHA。
- `.github/workflows/h700-spl-direct-build.yml` 直接从 reports 分支取原始 `toc1-package.bin` 传给 `build-h700-spl-direct.py`，没有消费前一 workflow 的 `toc-project.bin`。

故当前 payload-binding 成功并不表示 direct SPL build 的实际 package 输入已换成项目 shim。P2 下一验收必须在**同一 workflow / 同一 artifact set**内完成：

1. build BL33 shim，保留 ELF、raw、map 与 entry/vector symbols；
2. 用 `h700-toc-replace-item.py` 生成 `toc-project.bin`；
3. 用 `h700-payload-binding.py` 对该 package 复核 item bytes/SHA/entry/vector；
4. 将同一个 `toc-project.bin` 传给 direct SPL build，重新计算并核对 package FNV；
5. 输出一个 binding manifest，关联 shim SHA、TOC package SHA、item offset/size、SPL ELF/map/raw SHA、`.config`、toolchain 与 BaseOS/U-Boot pins；
6. 对 missing/duplicate item、wrong raw SHA、stale FNV、package mismatch、entry/vector drift 做 fail-closed mutation tests。

这一步仍只产 host audit artifact，不产 Boot0/capsule/installable image，不写卡、不执行 payload。

## 6. P3：memory、watchdog 与 recovery

### 已有 host 证据

- `config/h700-boot-memory.json`、`config/h700-stage-map.json` 分别记录地址区间与 Boot0/SPL/SPL2/TOC/BL33/second-stage stage map；所有 `approved=false`。
- `boot0-code` 目前只有 file offset `0x21300`，运行时地址/范围 confidence 为 `unknown`；second-stage/staging/descriptor 与 image-relative payload 部分的 owner/cacheability 不明，checker 应保持 `INCOMPLETE`。
- `h700_boot_sequence` 有 watchdog reload 前置、commit/reset-before/after 语义；`h700_recovery_policy` 有有限 attempt、generation mismatch、post-commit reset、预算耗尽和 `vendor_resume` 拒绝。
- watchdog contract 的 `measured=false` 必须保留；预算不是 silicon measurement。

### 尚未证明

- host state 在 reset 后回到 IDLE，并不代表真实 capsule attempt pair、native attempt、ack 和记忆代际状态已安全持久化；
- recovery policy 返回 `boot-stock`，不代表 watchdog reset 后 stock SPL 必然接管并能完成 cold boot；
- direct path 不加载 vendor monitor，因此 `vendor_resume` 必须拒绝，不能把 RMR resume 当成回退手段；
- stage map 是静态/host 聚合，不能批准 BL33 32 KiB slot 或第二级 4 MiB DRAM window。

下一轮 host-only 任务应把 pinned capsule/update-flow 的真实 generation / attempt pair / ack 语义映射到 recovery 测试，并做每个提交点的 power-cut/fault-injection。任何持久存储、RTC/GP/WDT 写路径仍不实施；需要实机时另行设计、审查和单次授权。

## 7. Generation 与 MMC 的次级阻断

### Generation

设备归档 marker 为 `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee`，当前 rebuild 结果为 `4056a2de0685b8c1098897868b551842a29be621447c58dcb4d9a2f360cd1310`。现有 `h700-generation-lock.yml` 的 CI 单测在临时目录里创建示例源文件和示例 manifest；它只验证 checker 的退出码/负向行为，没有对当前真实设备 manifest 或 rebuild artifact 执行锁定比较。下一步要把真实 source pins、部署 marker、rebuild artifact manifest 接入检查，再判断 mismatch 的具体来源；不得直接重生一个 generation 来抹平差异。

### MMC / DMA

设备身份契约已固定，但 `source.status=unmatched`。精确匹配需要同一 kernel Build ID 对应源码、`sunxi-mmc` 版本/配置与 commit/tree 证据；H616-family descriptor 只能作参考。匹配及 ownership/cache/descriptor 生命周期评审完成前，DMA 保持 disabled。PIO 约 0.47 MB/s，4 MiB 目标加载 ≤1.5 s 不能由当前 PIO 实测达到；不通过猜测寄存器配置或启用 DMA 来绕过。

## 8. 下一轮实施顺序（均为 host/source/CI）

| 顺序 | 任务 | 明确交付与通过判据 | 停止条件 |
|---|---|---|---|
| **P0a** | patcher / workflow 一致性 | 修复 synthetic patch assertions；删除旧 `VENDOR_BLOCK`；给 direct SPL build paths 加入 stub/adapter 依赖；检查 patcher 两种源码输入均按当前规则；定向 CI 通过 | 任一 patch anchor 不唯一、路径契约不符、重复 handoff 即失败 |
| **P1a** | MMC read callback CFG | 归档本次 `.config`/toolchain；追踪 `mmc_bread → mmc_read_blocks → mmc_send_cmd → sunxi host ops` 和相关 callback 初始化；所有与 TOC read 可达的 indirect edge 有唯一可证明目标 | 任一 callback target / build config 不明，P1 CFG 子项保持 incomplete |
| **P2** | 绑定项目 shim 的真实 TOC + direct SPL build | 同一 CI workflow 构建 shim、替换 stock TOC item、复核 SHA/entry/vector、用同一个 `toc-project.bin` 构建 direct SPL，生成总 binding manifest | package/FNV/SHA/ELF/raw 不一致或 artifact 输入不是同一 TOC 时失败 |
| **P3a** | durable recovery host contract | 对 pinned update-flow/capsule 的 generation、attempt pair、ack、missing ack、reset-before/after-commit、预算耗尽、stock cold fallback 做故障注入；不写真实 retention/MMIO | 找不到正式语义来源时保持 UNKNOWN，不自行定义写入格式 |
| **P3b** | memory owner / stage map | 对 Boot0 → SPL2 → SPL → TOC → BL33 与 second-stage 地址建立来源、runtime range、owner、lifetime、cacheability/permissions；无法从现有证据解析的字段明确留 unknown | 未形成 owner 证据前 `H700_MEMORY_LAYOUT_APPROVED=false`，不做 canary |
| **P4** | generation provenance lock | 把真实 generation manifest 和设备 marker 加入 reproducible comparison；输出具体 hash/source drift 列表 | marker mismatch 未解释前不发新部署 generation |
| **P5** | MMC 精确 source match / 性能路线 | 搜索和匹配 kernel Build ID 对应精确源码、driver cfg；重新评估 PIO/DMA，但先不启用 DMA | 来源不精确或 memory/cache ownership 未获批时 DMA disabled |
| **P6** | 定向 CI 汇总 | 上述变更完成后只运行 direct SPL / patch / A32 / minimal link / payload binding / P3 contract / generation / MMC 等受影响 workflow | docs-only HEAD 不宣称全量 CI 通过 |

## 9. 安全门与操作边界

以下值不变：

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                          = disabled
```

本轮没有写卡、上电、FEL、MMIO、SMC/PSCI、RTC/GP/WDT 写入、DMA 启用或 payload execution。任何新设备测试必须绑定精确 artifact SHA、介质、观测线路、恢复流程并取得新的单次明确授权；历史授权均已消费，不延续。

## 10. 接手入口

先读 [CURRENT-STATE.md](CURRENT-STATE.md)、[DEVELOPMENT-EXECUTION-PRINCIPLES.md](DEVELOPMENT-EXECUTION-PRINCIPLES.md) 和 [DOCUMENTATION-RULES.md](DOCUMENTATION-RULES.md)。直接从 **P0a → P1a → P2** 开始；内存 owner 与 recovery 可并行做有界 host-only 任务。不要重复 BL31 B2、4 MiB 基础 loader fixture 或 32 KiB expected-rejection。
