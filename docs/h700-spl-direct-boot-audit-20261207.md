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

## 4. 可行性判断

- **路径存在且唯一：** 两个 RMR 入口点，没有直接跳转，替换点清晰。
- **主要风险不在 SPL 装载，而在 AArch32 入口契约**：EL3 → AArch32 的状态切换目前没有 host 模型。
- **下一步 host 工作：** 写一个最小 AArch32 入口 stub（设置 `SCR_EL3/SPSR/ELR/VBAR` 后 `ERET`），用 Unicorn 或静态检查验证寄存器序列，再决定是否需要实机验证。

在入口 stub 的寄存器契约定案前，不申请实机授权，也不把方案 B 标为“可启动”。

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

### 6.3 P2 前置条件核查（2026-12-07）

尝试开始 P2（pinned SPL 真实 ELF/map/CFG 审计）时发现前置条件不成立：

- `build/audit-work/baseos-src` 是指定 BaseOS 仓库，**不含 U-Boot 树**（无 `u-boot/`、无 `spl/` 构建目录）；
- 本机无 `aarch64-linux-gnu-gcc`（也无 `arm-none-eabi-gcc`）；
- WSL 已安装但**没有任何发行版**（`wsl -l -q` 为空），无法提供 Linux 构建环境。

因此 P2 的“可复现 SPL 构建 → 真实 ELF/map/objdump”尚不能执行；源码正则初筛结论保持 `via_monitor`，不得当作构建产物证明。需要的最小前置：U-Boot v2026.10 源码 + aarch64 交叉工具链 + Linux/POSIX 构建环境（WSL 发行版或容器）。在这些就绪前，不生成或声明任何 SPL ELF。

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
