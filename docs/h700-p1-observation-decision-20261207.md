# P1 观测路径决策（2026-12-07）

**问题：** 32 KiB BL33 extent `[0x4a000000, 0x4a008000)` 的排他所有权（P1）无法闭合。本文只回答一件事：**现有或可获得的观测通道，能否覆盖 BL31 执行期间？** 不新增任何探测，不改变安全门。

## 1. 已确认的事实

| 事实 | 证据来源 |
|---|---|
| FEL 通道在 BL31 执行**之前** | FEL-time 寄存器基线（2026-12-06） |
| BL33 UART 通道在 BL31 执行**之后** | BL33 期 DMA/CPUCFG 读回（2026-12-06） |
| Linux 期只读采集在系统启动**之后** | `collect-rg34xx-readonly-inventory.sh` 说明 |
| PSCI 回调是 request-driven，无 BL33 handoff 执行证据 | GIC/CCU audit（2026-12-02） |
| CPU1–CPU3 状态 UNKNOWN | CURRENT-STATE 安全门段 |
| 无 RG34XX 的 EL3 SMC trace / descriptor live readback | journal 2026-11-27 |

## 2. 通道矩阵

| 通道 | 时间覆盖 | 能否观察 BL31 期间 32 KiB | 结论 |
|---|---|---|---|
| FEL / USB | BL31 之前 | 否 | 已完成，不能外推 |
| BL33 UART | BL31 之后 | 否 | 只能看结果 |
| Linux `/proc`、`/sys`、dmesg | 系统启动后 | 否 | 读取的是结果，不是执行期 |
| PSCI / SMC 探针 | 请求驱动 | 否 | 无执行期证据，禁止新增 |
| DMA / IOMMU 读回 | 运行期快照 | 否 | 只证明"当时映射"，不证明 BL31 期间 |
| CPU1–CPU3 | UNKNOWN | 未知 | 无证据；不能假设空闲 |
| 外部 trace / 调试口 | 若存在可覆盖 | **未知** | 未证实该机暴露可用调试通道 |

**结论：当前没有任何已证实通道能覆盖 BL31 执行期间。** 重复 FEL/MMIO 扫描不会产生新信息，只会增加风险。

## 3. 可选路线

| 路线 | 前提 | 代价 | 状态 |
|---|---|---|---|
| A. 硬件 trace / 调试通道 | 设备暴露可用 trace 或调试接口 | 可能不存在，需要硬件与工具 | 未验证，不作为当前工作 |
| B. BL31 静态控制流 / 数据流证明 | 匹配 monitor 与完整来源追踪 | 5 条运行期间接边最终依赖运行期数据 | B1/B2 已执行，结果 `incomplete`，停止同层次扫描 |
| C. 搬移 BL33 到另一个 DRAM 地址 | BL31 必须存在可配置参数/入口 | 当前反汇编显示固定地址 getter，缺少参数路径证据 | 当前不采用 |
| D. SPL 直接启动 payload、跳过 BL31 | TOC vendor-handoff direct build 已产出真实 ELF/map/raw；CFG/path、最终 stub、项目 payload identity、watchdog/reset recovery 与 DRAM owner 未闭合 | 失去 PSCI/SMC/secure timer，必须补全 CPU 初态、handoff 顺序和 recovery | **当前推荐的 host-only feasibility 路线，仍进行中** |
| E. 受控运行期采集 | 一次新授权与明确观测通道 | 只能观察一次运行，无法单独证明完整生命周期 | 暂不申请 |

## 4. 决定

1. **P1 保持打开。** BL31 B2 的 5/5 间接边来源均未知，不能将 `incomplete` 改写为 `no_reference` 或 owner 已闭合。
2. **停止同类 BL31 静态扫描。** 只有出现新的可验证输入（例如完整初始化源、可信运行期状态或另一类证据）才重新打开该路线。
3. **当前优先路线改为 D：SPL direct handoff。** SCR=0x31、入口 ledger/prologue host 部分已建立；pinned SPL direct build 已产出真实 ELF/map/raw。当前 audit checked 不是 CFG 证明；下一步先统一最终 ERET stub、修正 patch 顺序，再完成 handoff CFG、payload/hash binding 与 recovery。此路线只消除 BL31 这一特定竞争源，不自动关闭其它内存 owner。
4. **不进行同类 FEL/MMIO/PSCI 探测。** 运行期采集只有在有明确证据价值、范围及恢复步骤后再单独申请授权。
5. 在入口契约、SPL 控制流、memory manifest 和恢复状态机均通过 host gates 前，不生成可刷写镜像，不申请新的 payload execution 授权。

## 5. 与其它任务的关系

- 任务 1（IDMAC）与任务 2/3/4/6 的 host 成果不受影响，但都不能替代 P1。
- 任务 7（载体 attempt 闩锁）独立推进；它决定"能否重复启动"，不决定"extent 归谁"。

## 6. 安全状态（不变）

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
payload_execution_authorized = false
DMA                          = disabled
```

## 7. 路线 B 首轮执行（2026-12-07）

工具：`scripts/audit-rg34xx-bl31-extent-cfg.py`。它只从 monitor 入口出发走可达控制流，
把落在 `[0x4a000000,0x4a008000)` 的内存访问、立即数物化和未解析的间接边分开报告；
没有未解析边、没有物化地址、没有访问，才返回 `no_reference`。

对象：reports 分支的匹配 monitor，107,216 B，SHA-256 `676bc020…`（与固定值一致）。

结果：

```
verdict      = incomplete
reachable    = 1849 instructions
findings     = 0        （没有任何可达指令对 extent 做内存访问）
materialized = 1        pc=0x4800342c  mov …, #0x4a000000
indirect     = 5        blr 0x480075d8, br 0x4800a790, br 0x48016018,
                        blr 0x48015cc4, blr 0x48007b24
gaps         = 0
```

**解读：** 已走的路径里没有 extent 访问，但**不能**据此关闭 P1——

1. 5 条间接边没有解析目标，其中任何一条都可能进入未扫描代码；
2. `0x4800342c` 把 extent 起始地址物化到寄存器，用途未确定（可能是范围比较，也可能是后续访问）。

按工具的判定规则，这种状态只能报 `incomplete`，不能报“未引用”。

> **已被后续结果取代（2026-12-07）：** 以上“继续解析 5 条 BL31 间接边”的建议已由 §7.2/§7.3 的 B2 追踪结果取代。5/5 仍为 unknown，结论维持 incomplete；当前工作已转向 SPL direct handoff，见 §7.4 和 [最新实施方案](h700-latest-audit-implementation-plan-20261207.md)。

### 7.1 逐条归类（2026-12-07 反汇编核对）

工具加入了间接边解析（MOV/ADRP+ADD、literal 池、常量基址表），但这 5 条边的目标都来自**运行期数据**：

| 站点 | 前序模式 | 目标来源 | 静态可解析？ |
|---|---|---|---|
| `0x480075d8` `blr x0` | `adrp x0,0x4803c000; ldr x0,[x0,#0x48]; cbz` | BSS 内函数指针（文件镜像不含 BSS） | 否 |
| `0x4800a790` `br x0` | `ldrh w0,[x20,w0]; adr x3; add x0,x3,w0,sxth #2` | 参数 `x20` 指向的跳转表 | 否 |
| `0x48016018` `br x14` | CCSIDR cache 维护循环 | 上下文/返回寄存器，块内无定义 | 否 |
| `0x48015cc4` `blr x2` | `ldr x2,[x0,#0x18]`，`x0` 为函数返回值 | 结构体成员指针 | 否 |
| `0x48007b24` `blr x0` | `ldr x0,[x1,#0x10]`，`x1` 为参数 | 结构体成员函数指针 | 否 |

物化地址 `0x4800342c` 的实际形态是叶子函数：

```
4800342c  mov x0, #0x4a000000
48003430  ret
```

它只是返回 BL33 基址的 getter，本身不访存；可达调用者里也没有对 extent 的访存被捕获。

### 7.2 静态路线的边界

控制流与常量解析阶段已到边界；B2 数据流追踪已按 §7.3 执行，5/5 间接边均为 unknown。继续扩大线性回扫、常量解析或相似扫描不会补上 BSS 初始化、参数 dispatch、函数返回结构体和运行期上下文的来源。

**本节早先提出的“继续 B2 深化”步骤已于 2026-12-07 被实际 B2 结果取代。** 当前处理是停止这类扫描并转到 SPL direct handoff host feasibility。B2 的 `incomplete` 不代表存在已知 extent 访问，也不代表 extent 已释放；两种推断都不成立。

### 7.3 B2 数据流追踪结果（2026-12-07）

工具：`scripts/audit-rg34xx-bl31-edge-provenance.py`。对每个未解析边重建同块定义与来源，并对 `global` 类目标在**整个镜像**中找写入者；任一未知即 `incomplete`。

| 站点 | 来源分类 | 证据 | 判定 |
|---|---|---|---|
| `0x480075d8` `blr x0` | global `0x4803c048` | 镜像内有写入者 `0x480075ec` `str x0,[x1,#0x48]`，写入值来自未知寄存器 | unknown |
| `0x4800a790` `br x0` | table base `0x4800a794` | 表基址来自 `adr`，索引来自未知的 `x20` | unknown |
| `0x48016018` `br x14` | table base `0x48016038` | `x14` 由寄存器偏移运算产生，索引/初值未知 | unknown |
| `0x48015cc4` `blr x2` | struct via `x0` | `ldr x2,[x0,#0x18]`，`x0` 是函数返回值 | unknown |
| `0x48007b24` `blr x0` | context | 定义在同块前驱路径上（条件分支），线性回扫不可达 | unknown |

整体：`verdict = incomplete`，5/5 边均无有界来源。

**关键发现：** `0x4803c048` 不是只读常量，BL31 自身在 `0x480075ec` 向它写入未知寄存器——即使把 BSS 当成零初值也不能关闭这条边。

**结论：** B2 在这一层无法静态闭合。按审计计划的要求：

- 停止堆叠相似扫描；记录 INCOMPLETE；
- 转做**替代 handoff 可行性分析**（新槽位/新交接协议），或取得受控运行期证据（需要新授权）；
- 不把任何静态结果当作 extent 已释放。

**当前结论（2026-12-07）：** B2 已执行但不闭合；首选下一步已从继续解析 BL31 间接边改为修正 AArch32 入口并审计真实 SPL direct handoff。详见 [最新启动链审计与实施方案](h700-latest-audit-implementation-plan-20261207.md)。
 

### 7.4 真实 SPL build 已通过，但尚不构成 handoff 证明（2026-12-07）

H700 direct SPL build audit #27 / run 47763807147 @ 924a8134ac687a20f0d81322647c9da69d068b54 success，产出 49,152 B SPL raw、ELF 和 map。当前 audit verdict=checked 不是 CFG：handoff_call 只是在全部 executable segments 中找到了一个指向 handoff symbol 的 branch，并未从 _start 证明调用可达；38 条 indirect sites 未解析且不令 verdict incomplete。

Direct call 只覆盖 TOC vendor-handoff 路径，在 found==13 后、原 vendor header/FDT/watchdog 末段之前执行；native default path 未纳入此次构建。最终 ERET machine code 没有由 SPL ELF checker 锁定，项目 LK payload 与 entry/VBAR 也未通过 hash 和 linker symbols 绑定。stock monitor 分支保留于源码，不等于 direct 失败后的 runtime recovery 已证明。

真实 SPL 可重复构建这项 host 工作已闭合；P1 direct handoff path、payload 和 DRAM owner 仍进行中。安全门不变。
