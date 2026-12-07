# H700 最新启动链审计与实施方案（2026-12-07）

**仓库：** dengzhan007/Linkslot-Pico-for-H700  
**分支：** porting/linkslot-1.0.45-feasibility  
**本轮审计起始分支快照：** 0a29da9731efabcd153f8ee17132860936fc10f9（文档同步前；固件/构建基线见下）  
**最新 SPL build：** 924a8134ac687a20f0d81322647c9da69d068b54  
**Patch / ELF audit 代码：** cf78863ad3a66c630c37cd729313c6d1c26b7a54  
**目标：** RG34XX 非 SP / H700 / 1 GiB DRAM  
**范围：** source / host / CI；本轮没有设备 I/O。

## 1. 审计结论

1. 原 BL31 P1-B2 仍为 incomplete：匹配 monitor 有 1,849 条可达指令、0 条已识别 32 KiB extent 访存、5 条运行期间接边无界。停止重复同层次扫描。
2. pinned BaseOS SPL + U-Boot v2026.10 已在 GitHub Actions 真实构建，ELF、map、SPL raw 和 audit JSON 已归档；当前 48 KiB SPL raw、ELF allocated span 与 BSS 数值门通过。
3. 当前 ELF audit 的 verdict=checked 不是 CFG 证明。脚本只在所有 executable segments 中搜索 handoff symbol 的直接 branch，未从 _start 追踪可达路径；38 条 indirect sites 被记录但不解析，也不触发 incomplete。
4. 当前 patch 只覆盖 TOC vendor-handoff.c 路径。它在 found==13（u-boot + dtbo + dtb）后立即 ERET，早于原 vendor header、FDT stamp 与末端 watchdog 操作；native-boot.c 路径没有被当前 build 覆盖。
5. SCR_EL3 已依据目标 MIDR 0x410fd034（Cortex-A53 r0p4）修正为 0x31，SPSR_EL3 为 0x1d3。入口 ledger 与 stackless prologue 已有 host 检查。**2026-12-07 更新：** 最终 SPL 已链接共享 `h700_a32_entry.S`，run 47769771465 @ `daf4b5ee` 的 `stub_verified=True`、`adapter=True`；prologue 仍未集成到项目 LK payload。
6. 当前固定跳转地址 0x4a000000 / VBAR 0x4a001000 尚未与项目 Linkslot/LK 32 KiB loader、second-stage payload、entry/vector symbols 和 SHA/generation manifest 绑定。
7. memory owner、watchdog transfer、attempt/recovery 仍有 UNKNOWN。stock #else monitor 路径留在源码中，不等于 direct 启动失败后 runtime rollback 已被证明。
8. P3 32 KiB over-budget 负向测试已修复：minimal link #208 / run 47742481547 与 Linkslot Rust feasibility #1518 / run 47742481552，均在 b9f2b504f87e1299b6dff8ddae62022dd3464415 通过。32 KiB 不得放宽。

**当前成果级别：真实 SPL 构建已闭合；direct handoff CFG、最终入口机器码、项目 payload binding、memory owner 和 recovery 仍进行中。** 不生成可刷写镜像，不把候选标记为 bootable/installable。

## 2. 分支、构建与 CI 证据

- 本轮审计起始分支快照：0a29da9731efabcd153f8ee17132860936fc10f9；后续只追加文档，不改变本报告所审计的 SPL 构建输入。
- 最新 SPL build commit：924a8134ac687a20f0d81322647c9da69d068b54。
- Direct patch/audit 代码 commit：cf78863ad3a66c630c37cd729313c6d1c26b7a54。
- BaseOS-MultiFrontend source pin：cbe253a43f46cf551cc9a6c79a84015bde3686cf。
- U-Boot v2026.10 archive SHA-256：f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739。

**H700 direct SPL build audit #27 / run 47763807147 @ 924a8134ac687a20f0d81322647c9da69d068b54：success。**  
[Workflow](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47763807147) · [Artifact](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47763807147/artifacts/16035637041)

artifact h700-spl-direct-audit 为 347,935 B，包含 audit.json、evidence.txt、spl.bin、u-boot-spl ELF 和 map。

| 对象 | 大小 | SHA-256 |
|---|---:|---|
| spl.bin | 49,152 B | 8ca027568c19d8f8e9095c8d0d1a2aeb7e622dd89af358eafd34231ca625f6f4 |
| u-boot-spl ELF | 915,696 B | 2997182cae796128c62aecee5ac79dd08e76163d5a4012d5387cf0ac009bbd71 |
| u-boot-spl.map | 258,978 B | 007467d269a32fc81ffe397d2e5b8cbe127fa586b97adca9fa00e16b106e2f90 |

审计报告：ELF entry 0x20060；allocated span 0x20060..0x2b288，45,608 B；BSS 0x30000..0x306c0；分支 b=384、bl=573、blr=24、br=14；间接边 38；baseos_direct_handoff 符号 0x23c38；handoff_call=true；verdict=checked。代码/BSS 数值符合当前 0x2c000 / 0x34000 限制。artifact 不含 boot0/capsule，不是安装包，workflow 声明 produces_image=false、installable=false。

相关 run：
- H700 direct SPL build audit #26 / run 47763121409 @ cf78863ad3a66c630c37cd729313c6d1c26b7a54：build/audit job success。
- H700 SPL ELF audit #6 / run 47763121279 @ 同 SHA：success。
- H700 direct handoff fixture #5 / run 47763121323 @ 同 SHA：success。
- H700 boot audit tools #2672 / run 47763121278 @ 同 SHA：success。

这些结果证明真实 SPL 构建和当前结构/尺寸扫描可复现，不证明 direct handoff 路径可达或设备可启动。

### 32 KiB 尺寸门

P3 hardware-opt-in 变体现为明确的预期拒绝测试：若 linker assert 不拒绝超限变体则测试失败。H700 minimal LK link regression #208 / run 47742481547 与 Linkslot LK Rust feasibility #1518 / run 47742481552，均在 commit b9f2b504f87e1299b6dff8ddae62022dd3464415 success。成功表示负向门按预期生效，不表示 P3 hardware-opt-in 已成功链接。

### 其它已完成 host 证据

- H700 4 MiB FAT32 host fixture #3 / run 47738314003 @ 824152b69c38723a4bc3d057bfd672689b586f54 success：真实生产 h700_shim_load_and_jump() fixture 读满 4,194,304 B，CRC 0x2dfd6387；2 MiB host window 拒绝且不跳转，4 MiB host window 测试成功。该结果不证明 DRAM owner、硅片吞吐或 payload execution。
- RG34XX BL31 static memory audit #652 / run 47733869018 @ a461e6b5a1ca9f2c660700a837cc4cfaa05ea3a8 success：B2 仍为 5/5 unknown、incomplete。
- SCR=0x31 修正提交 849f11bcd828413768278fccf4a4c93477f8fe5c；A32 ledger/prologue 提交 e5ff376a4f46ef9036835174cb9e7d74acdcedfe。Host pass 不能替代 ERET 硅片验证。

## 3. Direct patch 当前实际行为

当前 build driver 从固定 BaseOS source pin 的 TOC vendor-handoff.c 生成 direct 变体：

1. 保留 TOC package 整体 FNV 检查与 item offset/size bounds check。
2. 复制 u-boot、dtbo、dtb 到固定地址；direct 分支要求 found==13，即三项齐全且不包含 monitor。
3. 随即调用 baseos_direct_handoff(0x4a000000, 0x4a001000)，随后不返回。
4. 非 direct #else 分支保留 found==15、monitor copy、vendor parameter、watchdog 与 RVBAR/RMR handoff 源码。

限制：
- 当前 patch 仅替换 TOC vendor-handoff 路径；native-boot.c 默认 loader 路径没有被当前 workflow 构建或同步修改。
- Direct call 位于原 vendor header parameter、FDT stamp 和末端 watchdog reload 之前。必须定义哪些旧步骤不再需要、哪些必须在 ERET 前由新路径承担。
- 入口和 VBAR 是硬编码值；构建尚未将项目 LK 32 KiB loader、second-stage payload、entry/vector symbols 和 TOC item 做 SHA/generation binding。
- package FNV 是 package 级完整性筛查，不等于 payload 的密码学身份或可信签名。
- 当前 vendor source 使用 inline ERET；候选 h700_a32_entry.S / h700_a32_prologue.S 未被证明链接进最终 SPL 或 payload。需要统一单一实现，并由最终 ELF checker 验证。
- stock #else 源码保留不等于 direct execution 失败后 runtime recovery 已验证。watchdog/reset、attempt pair、vendor_resume 和 ack 必须共同建模。

## 4. SPL ELF audit 当前覆盖与不足

tools/audit-h700-spl-elf.py 已检查 ELF64/AArch64 身份、map symbols、allocated span、BSS end、可执行 PT_LOAD 分支清点，并报告 handoff symbol 和分支计数。

但它尚未：
- 从 ELF _start 建立函数 CFG / call graph，证明 baseos_vendor_handoff、payload preload、verify 到 direct handoff 的可达路径；
- 证明 handoff call 唯一，检查所有 predecessor、early return、错误路径和 ERET terminal behavior；
- 解析 38 条 indirect branches 中与 handoff 路径有关的目标；当前 indirect sites 只记录，不触发 incomplete；
- 核验最终 SPL ELF 中实际执行 stub 的 SCR=0x31、SPSR=0x1d3、ELR=0x4a000000、VBAR=0x4a001000、barrier 与 ERET 机器码；
- 把 U-Boot .config、toolchain/source pins、Boot0/package input hashes 绑定进同一审计报告。

代码当前的 verdict=checked 只表示脚本条件满足，不能称作 direct control flow verified。修复时无需解释 SPL 所有无关 indirect branch，但必须对 handoff 相关路径 fail-closed，并把 structural/path/payload binding 分级输出。

## 5. AArch32 入口状态

已完成 host/source 部分：
- MIDR 0x410fd034（Cortex-A53 r0p4）。
- Non-secure AArch32 EL1/SVC；SCR_EL3=0x31；SPSR_EL3=0x1d3。
- header、A64 stub、C tests 和 stub checker 已同步；entry 4-byte aligned、VBAR 32-byte aligned。
- h700-a32-entry-state-ledger-20261207.md 记录 SCTLR/MMU/cache、VBAR、SVC SP、CPACR/FP、timer、GIC、watchdog 和 ABI。
- 候选 h700_a32_prologue.S 为 mask IRQ/FIQ → set SP → ICIALLU/barrier → clear SCTLR M/C/I → install VBAR → clear BSS → enter C；prologue 无 UART/MMIO。

仍未闭合：
- 最终 SPL ERET machine code 没有由 checker 直接核实为同一 stub。
- 实际 TOC u-boot item 未证明在 0x4a000000 有项目 A32 entry、在 0x4a001000 有匹配 vector table。
- prologue 尚未集成并验证在项目 32 KiB LK raw 中；vectors/text/BSS/stack 的 linker ranges 与 SP 8-byte alignment 必须有 map 证据。
- A 阶段不依赖 FP/timer/GIC，应在 build flags 中锁定 no-FP/soft-float；B 阶段再分别初始化。
- watchdog owner 与 reset recovery 仍未闭合。

## 6. Memory / watchdog / recovery

已有 config/h700-boot-memory.json、tools/check-h700-boot-memory.py、config/h700-watchdog-ownership.json 和 h700_boot_sequence.{h,c}，但它们只是 host policy/model：

- second-stage window 0x50000000 + 4 MiB 的 owner/cacheability/permissions 仍 unknown。
- staging 0x50200000 + 0x10000、descriptor 0x50300000 + 0x1000 owner unknown。
- watchdog model measured=false；16 s timeout 与 phase budgets 是 policy values，不是实测。当前 direct call 还跳过 vendor handoff 尾部原有 watchdog reload。
- handoff state machine / mutation tests 没有完整绑定新的 direct candidate artifact 和 generation/attempt/ack/vendor_resume recovery。
- stock fallback 需要区分“源码保留”与“reset 后确实能恢复”。

## 7. 接下来实施方案

### P0 — direct patch 集成与单一 ERET stub（2026-12-07 已完成主体）
1. **[done]** patcher 只插入 `extern void baseos_direct_handoff(...)` 与调用；构建驱动把 `h700_spl_direct_handoff.c`、`h700_a32_entry.S` 复制进真实 U-Boot worktree，并追加 Makefile object。
2. **[done]** 删除内联 ERET 重复实现；最终 ELF checker 校验 adapter→stub 分支和 9 条机器码（SCR/SPSR/ELR/VBAR/barrier/ERET）。run `47769771465` @ `daf4b5ee`：`stub_verified=True`。
3. **[done]** direct 顺序确定为：TOC 校验/装载 → `checkpoint 34` → `writel(0x14af, 0x030090b0)` → stub → ERET；不写 vendor uboot 头部块，不做 monitor/RVBAR。FDT stamp 暂跳过，归 P2 决定。
4. **[done]** 构建驱动要求 patched 源码包含 `found != 13` 与 direct call，否则 fail-closed；native default 路径不会被静默采用。
5. 验收状态：最终 ELF 中 adapter 与 stub 各唯一、机器码匹配；尚未从 `_start` 证明可达/唯一，留 P1。

### P1 — handoff path CFG / dataflow（2026-12-07 部分完成）
1. **[done]** 从 ELF entry `0x20060` 建可达 CFG：7,063 条可达指令，`baseos_vendor_handoff` 可达。
2. **[done]** 指向 `baseos_direct_handoff` 的可达直接调用恰好 1 处（`0x23dd4`）；adapter→stub 与 stub 机器码匹配。
3. **[done]** vendor handoff 内 direct call 之前曾发现 `0x23cf4 blr x4`（`blk_dread()` 内联后的 `blk_desc::block_read`）。direct 分支已改为直接 `mmc_bread()`，run `47772387779` @ `757e2e6f` 的 `vendor_indirect=[]`，verdict=checked；非 direct 分支仍保留 `blk_dread()`。
4. **[done]** 审计 JSON 已包含 `cfg.reachable / vendor_reachable / adapter_call_sites / vendor_indirect_before_call`；.config/toolchain/pins/ELF/map/raw 仍由 workflow artifact 归档。
5. 尺寸门保持：code <0x2c000、BSS end <0x34000、SPL raw ≤0xc000。

P1 收口状态：direct 路径已无 handoff 相关间接边，verdict=checked；`mmc_bread` 内部实现仍不在 CFG 范围。CI 已收紧为任何 incomplete/error 都失败。

### P2 — 项目 Linkslot/LK payload binding（2026-12-07 host 部分完成）
1. **[done]** direct target 定为项目 32 KiB BL33 shim（`h700-bl33-shim`），不以 stock u-boot item 冒充项目 payload。
2. **[done]** `tools/h700-payload-binding.py` + `tools/h700-payload-package.py` 把真实 `shim.bin` 装入 TOC `u-boot` item；run `47773650414` @ `f4d19c21` 的 `bind-real-payload` job 通过。
3. **[done]** checker 校验 ELF entry、`h700_shim_bl33_entry`、`h700_shim_vectors=0x4a001000`、8 个向量槽及 second-stage 不重叠；binding manifest 恒为不可安装。
4. **[done]** 变异测试覆盖坏尺寸、坏向量、缺 item、重复 item、截断、item size/SHA 错误与 second-stage 重叠，CI 全通过。
5. **[done]** stock TOC1 的 `u-boot` item 已由项目 payload 替换并通过 binding 检查（run `47774957716` @ `d38ae483`）；direct 路径决定跳过 vendor `baseos_stamp_fdt()`，身份由 binding manifest 承担。
6. **[done]** 只产 host artifact/manifest，不产 capsule；`memory_layout_approved=false`。

### P3 — memory / watchdog / recovery（2026-12-07 部分完成）
1. **[done]** `config/h700-stage-map.json` 已汇总 boot0-code、spl2、spl、toc-package、bl33-slot、second-stage；boot0-code 仍为 `unknown` confidence，checker 保持 `INCOMPLETE`。
2. **[partial]** `toc-package` owner 为 `spl`（来源 `vendor-handoff.c:41`）；dtbo/dtb 不再被 direct 路径写入，因此从 manifest 移除；其余 unknown 仍使 checker 保持 `INCOMPLETE`。
3. **[done]** `h700_boot_sequence` 要求 commit 前至少一次 watchdog reload，并拒绝 handoff 后的 reload；direct SPL 顺序为 checkpoint → `writel(0x14af,0x030090b0)` → stub → ERET。run `47776061153` @ `04896944` 通过；`measured` 仍 false。
4. **[partial]** `h700_boot_seq_reset()` 覆盖 reset-before/after-commit；`h700_recovery_policy` 覆盖 attempt 预算、提交后复位、generation mismatch、预算耗尽、stock fallback 与 vendor_resume 拒绝。generation/ack 仍由既有 update-flow 测试覆盖；真实 stock fallback 触发仍未验证。
5. **[done]** 不写 RTC/GP/WDT，不执行 payload；模型只描述策略。

### P4 — 变更后定向 CI
direct SPL / A32 / minimal link / Rust / P3 contract / second-stage / FAT32 workflows 按 paths 定向运行。#208/#1518 的尺寸负向用例已有通过证据，除非相关脚本变化，不重复。每个 run 记录 workflow、run、SHA；docs-only HEAD 不冒称全量 CI 通过。

### P5 — 低优先级（2026-12-07 身份已记录）
设备观测身份已固定：kernel `4.9.170 #19`、build ID `a1d211f8…`、`sunxi-mmc v3.35 2019-12-11 14:29`、controller `0x04020000`；`config/h700-mmc-identity.json` + checker 在源码未匹配时保持 `INCOMPLETE` 且 DMA 禁用（run `47782230412` @ `0f5335d8`）。精确源码 commit 仍未匹配；只对 4 MiB loader 的新错误边界增加测试，不重复基础 fixture。PIO 约 0.47 MB/s、4 MiB ≤1.5 s 性能目标仍未解决。

## 8. 安全门与停止条件

以下状态保持不变：

- H700_MEMORY_LAYOUT_APPROVED=false
- candidate_eligible=false
- hardware_qualified=false
- bootable=false
- installable=false
- payload_execution_authorized=false
- DMA=disabled

任何 handoff 路径 unknown、payload/hash 未绑定、memory owner 未知、watchdog recovery 未证明时停止在 host/source/CI，不产可刷写镜像。若之后需要 device I/O，必须先确定精确 artifact SHA、介质、观察线路、恢复步骤并取得单次授权。

本轮没有写卡、上电、FEL、MMIO、SMC/PSCI、RTC/GP/WDT 写入、DMA 启用或 payload execution。

## 9. 接手入口

先读 CURRENT-STATE.md、DEVELOPMENT-EXECUTION-PRINCIPLES.md，再读 h700-spl-direct-boot-audit-20261207.md 与 h700-a32-entry-state-ledger-20261207.md。按 P0→P1→P2→P3 顺序推进；不要重复 BL31 B2、4 MiB 基础 fixture 或 P3 32 KiB expected-rejection。
