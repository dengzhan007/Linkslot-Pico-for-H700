# SPL 直启审计：payload 入口契约（2026-12-07）

**目的：** 为替代 handoff 方案 B（SPL 直接启动 payload、跳过 BL31）锁定现状：SPL 现在如何到达 payload，直启需要替换哪一段。

对象：BaseOS-MultiFrontend 固定提交 `cbe253a43f46cf551cc9a6c79a84015bde3686cf` 的 `experiments/h700-boot-speed/spl`。只读源码，无实机操作。

## 1. 现状：两条路径都通过 monitor

| 项 | 事实 | 位置 |
|---|---|---|
| 默认路径 | 从 firmware 包按 extent 拷贝：`u-boot` → `0x4a000000`、`monitor` → `0x48000000` | `native-boot.c:239-246` |
| TOC 路径 | 解析 TOC，按名字落到相同固定地址 | `vendor-handoff.c:53-64` |
| 头部字段 | 写 `+0x30` 参数块、`+0xe4`、`+0x4e8..+0x4ea`、`+0x4f4`、`+0x4f8` | `native-boot.c:252-260` / `vendor-handoff.c:65-73` |
| watchdog | 入口前写 `0x14af` 到 `0x030090b0` | `native-boot.c:280` / `vendor-handoff.c:84` |
| cache | 入口前 `baseos_native_cache_off()` | `native-boot.c:281` |
| 进入方式 | 选 RVBAR（`0x08100040` 或 `0x09010040`），写入 `0x48000000`，`msr rmr_el3` 热复位 | `native-boot.c:282-296` / `vendor-handoff.c:85-95` |
| 寄存器契约 | `x0=0x48000000`（monitor），`x1=rvbar+4`，`x2=3`，`x3=rvbar+4` | 同上 |
| resume 路径 | `stock-resume64.S` 只做 `mrs/msr rmr_el3` 续跑，不是入口 | `stock-resume64.S:51,54` |

工具判定（`scripts/audit-h700-spl-entry.py`）：

```
verdict = via_monitor
rmr writes = native-boot.c:292, vendor-handoff.c:92
direct branch to 0x4a000000 = none
```

**结论：SPL 从不直接跳 BL33；它把控制权交给 monitor，由 BL31 完成 EL3 → AArch32 BL33 的切换。**

## 2. 直启必须替换的契约

SPL 当前运行在 **AArch64 EL3**（`vendor-handoff.c` 检查 `CurrentEL == 12`）。payload 是 **AArch32**，现在由 BL31 负责下降。直启要自己完成这一步，至少包括：

| 项 | 现状由 BL31 完成 | 直启需要 |
|---|---|---|
| 异常级别切换 | EL3 → AArch32 SVC | 设置 `SCR_EL3`（`RW=0`、`NS`、IRQ/FIQ 路由）、`SPSR_EL3`、`ELR_EL3=0x4a000000`，再 `ERET` |
| 向量基址 | BL31 设置 | 设置 AArch32 `VBAR` |
| 通用寄存器 | 约定 `x0/x1/x2/x3` | 明确 payload 入口期望（目前未知） |
| GIC / 定时器 | BL31 初始化 | 重新初始化或显式声明不需要 |
| 安全世界 | BL31 常驻 | 不存在；SMC 调用将不可用 |

**未决问题（host 可继续，但必须逐项定案）：**

1. payload 应运行在 AArch32 的哪个 EL/模式（SVC？EL3？）；
2. 是否需要 `SCR_EL3.NS=1`；
3. 丢失 PSCI 后，Milestone A/B 是否有任何依赖（当前判断：无）；
4. watchdog 在直启后由谁 reload（P0 已证明 `0x14af` 会 reload）。

## 3. 服务缺口

| 能力 | 现状 | 直启后 |
|---|---|---|
| `PSCI CPU_ON` / 多核 | BL31 提供 | 不可用；单核启动 |
| `SMC` / EL3 服务 | BL31 提供 | 不存在 |
| 安全定时器虚拟化 | BL31 提供 | 需自行处理或不用 |
| BL33 头部字段写入 | SPL 写，BL31 读取 | SPL 写后无人读取；可保留但无意义 |
| stock 回退 | `stock-resume64.S` 经 RMR | 必须保留独立路径 |

## 4. 可行性判断（根据真实构建修正）

- 原始 SPL 有 TOC vendor-handoff 与 native default 两条 monitor handoff 路径；当前 direct patch 只覆盖 TOC vendor-handoff 路径，不能声称两条都已覆盖。
- TOC direct 变体已有真实 ELF/map/raw 构建，但当前 audit verdict=checked 不是可达 CFG 证明。
- AArch32 host contract 和 stackless prologue 已有独立检查；最终 SPL ELF 的 ERET machine code 与项目 LK payload 尚未绑定。
- 方案 B 仍是优先 host-only 路线，但状态为进行中，不是可启动。



## 6. 入口契约定案（host，2026-12-07）

选择**非安全 AArch32 EL1 / SVC**，与 BL31 当前交给 BL33 的世界一致：

| 项 | 值 | 理由 |
|---|---|---|
| `SCR_EL3.NS` | 1 | 现有 BL33 观测都在非安全世界 |
| `SCR_EL3.RW` | 0 | 目标是 AArch32 |
| `SCR_EL3.IRQ/FIQ` | 0 | 未建模的路由保持关闭，避免“看起来有效”的错误配置 |
| `SPSR_EL3` | `0x1d3`（SVC + A/I/F） | 与标准 BL33 入口一致 |
| `ELR_EL3` | payload 入口 | 4 字节对齐 |
| `VBAR` | A32 向量基址 | 32 字节对齐 |

拒绝规则：`RW=1`、`NS=0`、置位 IRQ/FIQ、非 SVC 模式、未屏蔽中断、入口/向量未对齐，一律判无效。

契约已落在 `platform/h700/boot/h700_a32_entry.h`，host 测试 `PASS: AArch32 entry contract`。

**仍未定：** GIC/定时器是否需要重初始化、watchdog reload 归属、以及 `ERET` 后第一条 A32 指令的实际约束（需一次实机验证或更完整的 Unicorn 模型）。

### 6.1 Stub 与机器码校验

新增 `platform/h700/boot/shim/h700_a32_entry.S`（`h700_el3_enter_a32(entry, vbar)`）：按契约写 `VBAR_EL1`、`SCR_EL3=0x31`、`SPSR_EL3=0x1d3`、`ELR_EL3=entry`，`dsb/isb` 后 `ERET`。

**CPU 身份与 RES1 修正（2026-12-07）：** 归档的 `/proc/cpuinfo`（`reports/rg34xx-inventory-20261202/cpuinfo.txt`，四个 CPU 一致）给出 implementer `0x41`、variant `0x0`、part `0xd03`、revision `4`，即 MIDR `0x410fd034`（Cortex-A53 r0p4）。按 DDI 0500E SCR_EL3 Table 4-82，[5:4] 为 RES1，旧值 `0x1` 不合格；在 NS=1、RW=0、EA/IRQ/FIQ=0 策略下契约为 `0x31`。这与既有 BL31 仿真记录（`h700-generic-timer-gic-evidence-20261129.md` 记录的 `SCR_EL3=0x31`）一致。机器码 checker 改为按掩码判定：必须置 RES1[5:4]、NS=1，且 RW/EA/IRQ/FIQ 与所有未建模位为 0；C 测试覆盖缺失 RES1、NS=0、RW/EA/IRQ/FIQ 置位与越界位。

`scripts/check-h700-a32-entry-stub.py` 反汇编编译产物，逐条校验顺序与常量，并拒绝 `ERET` 前的任何分支。

**为何不用 Unicorn：** 2.1.3 的 ARM64 寄存器集合不提供 `SCR_EL3/SPSR_EL3`，无法可信模拟 ERET 的 EL/状态切换。当前验证停在机器码序列层；ERET 后的实际状态仍需实机或具备 EL 支持的模型。

### 6.2 候选集范围门

`config/h700-direct-boot-candidate.json` 声明直启候选组件；`scripts/check-h700-direct-boot-candidate.py` 机械检查：

- 每个组件存在；
- 没有任何组件被三个生产构建脚本引用（误链即失败）；
- CI workflow 确实点名 stub、契约头与机器码校验器。

候选集状态为 `candidate`，`memory_layout_approved` 恒为 false；它只防范围漂移，不批准任何地址。

### 6.3 P2 本机前置阻塞已由 GitHub Actions 构建取代

此前本机没有 U-Boot 树、aarch64 cross-toolchain 和 WSL distro，只代表本地环境不能 build。该状态已被 run 47763807147 @ 924a8134ac687a20f0d81322647c9da69d068b54 取代：GitHub Ubuntu runner 已使用 pinned U-Boot v2026.10 构建 SPL，并归档 ELF/map/SPL raw/audit evidence。

新的阻塞不再是“无法生成 ELF”，而是 ELF audit 还没有 handoff 相关 CFG/dataflow，见 §6.5。verdict=checked 不得解释成控制流已证明。



## 5. 安全状态（不变）

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
payload_execution_authorized = false
DMA                          = disabled
```

### 6.4 真实 direct-handoff SPL 构建通过（2026-12-07）

GitHub run `47763121409` @ `cf78863a` 首次产出可审计的真实 SPL：

- step 7 `Build the direct-handoff SPL` 成功（U-Boot v2026.10 + `anbernic_rg35xx_h700_defconfig`，`SPL_BSS_START_ADDR=0x30000`）；
- step 9 `Audit the direct SPL ELF` 成功，`verdict=checked`、`handoff_call=True`、`baseos_direct_handoff=0x23c38`；
- 分支普查：`b=384`、`bl=573`、`blr=24`、`br=14`；38 个间接分支点只记录、不判失败（完整 SPL 必然存在间接跳转，不能把它们当作 handoff 缺失）。
- artifact `h700-spl-direct-audit` 现同时包含 `audit.json`、`spl.bin`、`u-boot-spl`、`u-boot-spl.map` 与 `evidence.txt`（大小/哈希）；run `47763807147` @ `924a8134` 验证为 340 KB。

为使该构建成立，修正了四个真实缺陷：

1. `build-early-mmc.py:137` 要求带 TOC1 包时 `dram=True`；驱动改为 `True`。
2. `baseos_direct_handoff` 原被插到 `baseos_vendor_handoff()` 内部，成为无外部符号的嵌套函数；改为在 `int baseos_vendor_handoff(...)` 前以文件作用域定义。
3. 预置宏 `BASEOS_DIRECT_HANDOFF` 与 patcher 的 `MARK` 同名，导致定义插入被跳过；定义插入改用函数名判断，并让 patcher 自己写入 `#define`。
4. U-Boot 的 `linux/compiler.h` 把 `noinline` 定义为属性宏，`__attribute__((noinline))` 二次展开报错；改用 `__attribute__((__noinline__))`。

审计器同时修正：反汇编从仅 `.text` 改为遍历 `PT_LOAD|PF_X` 并对非法字按 4 字节重同步；否则 48 KiB SPL 只会被看到 1 条分支，无法判断调用。

边界：这是**构建产物审计**，没有写卡、没有上电、没有执行 payload；`H700_MEMORY_LAYOUT_APPROVED`、`candidate_eligible`、`payload_execution_authorized` 均保持 false，DMA 仍禁用。候选资格不因本次通过而改变。


### 6.5 真实 direct-handoff SPL artifact 与尚未闭合的证明（2026-12-07）

> **历史快照（当前部分结论已作废，2026-12-07）：** 本节记录 run 47763807147 的早期 SPL build 与静态 scanner 状态。其 `found==13` / dtbo-dtb copy / “尚无 CFG” 等结论已被后续 patch 和 CFG commits 取代；当前 direct path 只消费 `u-boot` item，caller CFG 已从 entry 追踪到唯一 direct call。当前实际状态以 [最新直启审计与实施方案](h700-latest-audit-implementation-plan-20261207.md) 为准。本节只保留该次 artifact 作为历史构建证据。

H700 direct SPL build audit #27 / run 47763807147 @ 924a8134ac687a20f0d81322647c9da69d068b54 success。artifact h700-spl-direct-audit 347,935 B，包含 audit.json、evidence.txt、spl.bin、u-boot-spl、u-boot-spl.map。

- SPL raw 49,152 B，SHA-256 8ca027568c19d8f8e9095c8d0d1a2aeb7e622dd89af358eafd34231ca625f6f4。
- ELF 915,696 B，SHA-256 2997182cae796128c62aecee5ac79dd08e76163d5a4012d5387cf0ac009bbd71。
- map 258,978 B，SHA-256 007467d269a32fc81ffe397d2e5b8cbe127fa586b97adca9fa00e16b106e2f90。
- ELF entry 0x20060，allocated span 45,608 B；BSS 0x30000..0x306c0；38 条 indirect sites。

Source review 确认：

1. patch 只改 TOC vendor-handoff.c；native-boot.c 默认路径没有进入当前 direct build。
2. direct call 在 found==13（u-boot/dtbo/dtb 已加载、不含 monitor）后立即 ERET，早于原 vendor header params、FDT stamp 和末端 watchdog 操作。
3. audit-h700-spl-elf.py 没有从 _start 构建 CFG；handoff_call 仅表示全 executable segments 中找到 branch 到 handoff symbol，38 个 indirect sites 未解析且不令 verdict incomplete。
4. 当前 vendor source 使用 inline ERET；独立 h700_a32_entry.S / h700_a32_prologue.S 未被证明链接到最终 SPL 或载入 payload。最终 ELF checker 尚未验证 SCR/SPSR/ELR/VBAR/barrier/ERET。
5. entry 0x4a000000 与 VBAR 0x4a001000 为硬编码值，没有项目 Linkslot/LK payload、entry/vector linker symbols 和 SHA/generation binding。
6. stock #else 分支源码保留不是 direct 失败后的运行期 recovery 证明；watchdog reset、attempt state、vendor_resume 和 ack 仍需 host state machine 验证。

边界：本次只构建和审计 host artifact，无 boot0/capsule、无安装镜像、无设备操作；不改变任何内存 owner 或安全门。

### 6.6 P0：单一 stub 已链接并经机器码校验（2026-12-07）

> **部分执行细节已作废（2026-12-07）：** 本节的 stub 机器码结论仍有效；其中 `found==13` 的条件已由后续实现改为仅要求 `u-boot` item（`(found & 1) != 1`），direct 分支也只复制该 item。后续步骤与当前 build input 以 [最新直启审计与实施方案](h700-latest-audit-implementation-plan-20261207.md) 为准。

run `47769771465` @ `daf4b5ee`：build、audit、artifact 上传全部成功。

- `verdict=checked`、`handoff_call=True`、`baseos_direct_handoff=0x23c38`、`h700_el3_enter_a32=0x23c3c`；
- `adapter=True`（`baseos_direct_handoff` 直接分支到共享 stub），`stub_verified=True`；
- 分支普查 `b=385 / bl=574 / blr=24 / br=14`，间接点仍为 38 且只报告。

实现方式：

1. patcher 不再内联 ERET 函数，只在 `baseos_vendor_handoff()` 前插入 `extern void baseos_direct_handoff(...)`，并在 `found==13` 后调用；
2. 构建驱动把 `h700_spl_direct_handoff.c` 与 `h700_a32_entry.S` 真正复制进 U-Boot worktree，并把 `h700_direct_handoff.o h700_direct_entry.o` 追加到 `CONFIG_XPL_BUILD`；此前它们只存在于 synthetic patch tree，真实构建未链接；
3. `audit-h700-spl-elf.py` 现在要求 adapter 分支到 stub，并逐条比对 stub 的 9 条机器码：`msr vbar_el1,x1` → `mov x2,#0x31` → `msr scr_el3,x2` → `mov x2,#0x1d3` → `msr spsr_el3,x2` → `msr elr_el3,x0` → `dsb sy` → `isb` → `eret`；任何差异或缺失都判 incomplete。

执行顺序：direct 分支在 `found==13` 后先执行 `baseos_checkpoint(card, 34)` 和 `writel(0x14af, 0x030090b0)`，再进入 stub；不再写 vendor 的 `uboot+0x30..` 头部块，也不执行 monitor 写入与 RVBAR/RMR。FDT stamp 仍被跳过，留待 P2 的 payload/generation 绑定决定。A32 cache/MMU 下降仍由 payload prologue 负责，不在本 stub 内清 cache。

驱动新增 fail-closed：若 patched 源码没有 `if (found != 13)` 或 direct call，直接拒绝构建，避免静默退回 native default 路径。

边界：以上只证明最终 ELF 中存在唯一共享 stub 且机器码匹配、direct 调用可达（单条分支）；尚未从 `_start` 建 CFG，也未证明 payload 入口/向量与项目 LK 绑定。

### 6.7 P1：可达 CFG 与唯一 direct call（2026-12-07，incomplete 但有界）

> **初始 incomplete 已被收口（2026-12-07）：** 下文第一轮 run 47771775454 的 `blk_desc::block_read` unknown 已由直接 `mmc_bread()` 调用修复；该 section 后面的“收口”记录为当前 caller CFG 结论。注意 `mmc_bread()` 内部 host ops callback 仍未审计，不能把 caller CFG 通过扩大为整条 MMC stack 通过。

run `47771775454` @ `61b3cb4a`：构建成功；审计 `verdict=incomplete`，CI 以“精确已知缺口”门通过。

CFG 结果（从 ELF entry `0x20060` 出发）：

- 可达指令 7,063 条；`baseos_vendor_handoff` 从 entry 可达；
- 指向 `baseos_direct_handoff` 的可达直接调用恰好 1 处：`0x23dd4`；
- adapter `0x23c38` → stub `0x23c3c`，`stub_verified=True`；
- vendor handoff 内在 direct call 之前存在唯一一条未解析间接边：`0x23cf4 blr x4`。

该边的上下文为 `mov x0, x19 ; mov x3, #0x42e00000 ; mov x2, #0xa00 ; mov x1, #0x8020 ; blr x4`，参数与 `blk_dread(card, 32800, 0xa00, package)` 完全一致。U-Boot v2026.10 的 `blk_dread()` 是 `static inline`，所以该 `blr x4` 实际是 `struct blk_desc::block_read` 回调（SPL 中预期为 `mmc_bread`），不是 `blk_dread` 本身的直接调用。

结论：

- direct call 的**可达性与唯一性**已由 CFG 证据锁定；
- `block_read` 目标仍未知，属于 handoff 相关间接边，按 fail-closed 判 `incomplete`；不得把本次结果说成 CFG 全验证；
- CI 门现在只允许这一条 gap（前缀 `CFG: unresolved indirect branch before handoff:`）通过，出现任何其他 error/gap 仍失败；这是“预期 incomplete”，不是“通过”。

下一步收口：从 `blk_desc` 赋值点或 U-Boot legacy MMC 初始化路径证明 `block_read == mmc_bread`，或改用可静态限定的读路径；在此之前 P1 保持 incomplete。

**收口（2026-12-07）：** 采用第二条路径。direct 分支的 TOC 读取改为直接调用 `mmc_bread(card, 32800, 0xa00, package)`（非 direct 分支仍用 `blk_dread`），从源头消除 `block_read` 函数指针边。run `47772387779` @ `757e2e6f`：`verdict=checked`、`vendor_indirect=[]`、可达指令 7,252、直接调用唯一 `0x23dd0`、`stub_verified=True`。CI 已收紧为任何 incomplete/error 都失败，不再保留“已知缺口”豁免。

剩余边界：`mmc_bread` 自身内部路径未做 CFG（只验证 vendor handoff 到 direct call 的路径）；`mmc_bread` 仍是 U-Boot 实现选择，不是 payload 身份或硬件 owner 证明。
