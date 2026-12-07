# 替代 handoff 可行性分析（2026-12-07）

**背景：** P1 的静态路线（B1 控制流、B2 数据流）已到边界：匹配 BL31 的 1,849 条可达指令没有 extent 访存，但 5 条运行期间接边无法有界，其中 `0x4803c048` 还有镜像内写入者。按审计计划，下一步不是继续堆扫描，而是评估替代交接。

本文只做 host 侧可行性判断，不写卡、不上电、不启用 DMA。

## 1. 现有启动链事实

| 事实 | 来源 |
|---|---|
| Boot0 → capsule 接受的 native SPL | BaseOS native 设计 |
| SPL 负责 SD、PMIC、DRAM 训练、preload 与 monitor 入口 | `experiments_h700-boot-speed_DESIGN.md` |
| 固定目的地：monitor `0x48000000`、BL33 `0x4a000000`、DTBO `0x4a100000`、DTB `0x4a200000`、record `0x4a300000` | 同上 |
| BL31 为未修改 vendor 镜像，返回 A32 BL33 | 同上 |
| BL31 内置叶子函数 `mov x0,#0x4a000000; ret` | B1 反汇编（`0x4800342c`） |
| 当前 native firmware 的 loader extent 为 32 KiB @ `0x4a000000` | BL33 打包文档 / firmware manifest |

结论：BL33 的目的地是**布局常量**，不是运行期协商值；BL31 自身也把它当常量使用。

## 2. 候选方案

### A. 把 BL33 搬到别的 DRAM 区域

**前提：** BL31 的 BL33 入口可配置（BL31 params / DT / record）。

**证据：** 反汇编显示 BL31 直接以常量 `0x4a000000` 返回，未读取 record 或 DTB；BaseOS 设计也把 BL33 写作固定目的地。搬移需要让 BL31 使用新地址，而 BL31 是 vendor 二进制，没有已证实的入口参数路径。

**判定：不可行（除非获得 BL31 参数路径的新证据）。**

### B. SPL 直接启动我们的 payload，完全跳过 BL31

**思路：** native SPL 已经完成 SD、DRAM、镜像 preload，并把 BL33 字节放到 `0x4a000000`。把最后一步"进入 monitor"改为"直接跳到已装载的 payload"，BL31 从未执行，extent 不存在竞争。

**前提与影响：**

| 项 | 影响 |
|---|---|
| SPL 修改 | 需要 SPL 侧一个受控跳转点；属 BaseOS native 代码，host 可审计 |
| DRAM/SD | 复用现有 SPL 能力，无需新驱动 |
| PSCI / CPU_ON | **失去**（无 BL31）；单核启动需自管 |
| 安全世界 | 不存在；对裸机 Linkslot 无影响 |
| watchdog | SPL 已 armed，跳转前需按现有契约处理 |
| 恢复 | 保留 SPL 的 stock 回退路径 |
| 信任链 | Boot0 仍验证 SPL；payload 由 SPL 装载，需自行校验 |

**判定：host 可评估，架构上最直接。** 它把"证明 BL31 不碰 extent"换成"BL31 不运行"，不需要任何运行期证据。

### C. 修改或替换 vendor BL31

**判定：不可行。** BL31 为签名/不透明镜像，没有可复现的重建路径；修改会破坏启动信任。

### D. 受控运行期采集

**判定：可行但需要新授权。** 它只能提供证据，不改变产品路径；且只能覆盖被观测的一次启动。

### E. 继续静态证明（B2 深化）

**判定：已到边界。** 5 条边的目标来自 BSS 写入、参数表、返回结构体与上下文；继续需要完整内存模型，仍可能不可判定。

## 3. 方案比较

| 方案 | 是否消除竞争 | 需要实机 | host 可验证性 | 主要代价 |
|---|---|---|---|---|
| A 搬移 BL33 | 是（若 BL31 可配） | 是 | 低（缺参数路径证据） | 依赖未证实能力 |
| **B SPL 直启** | **是（BL31 不运行）** | 最终需要 | **高（SPL 源码与布局可审计）** | 失去 PSCI/secure world |
| C 改 BL31 | 是 | 是 | 无 | 破坏信任链 |
| D 运行期采集 | 否（只取证） | 是 | 不适用 | 不改变产品 |
| E 静态深化 | 未知 | 否 | 中 | 可能不可判定 |

## 4. 建议路线：B（SPL 直启）

### 4.1 host 侧下一步

1. **确认 SPL 跳转点。** 在 BaseOS native SPL 源码中定位"preload 完成 → 进入 monitor"的唯一调用点，确认它只依赖已装载的 BL33 字节与固定地址。
2. **建立 host 模型。** 用现有 SPL 构建产物做静态检查：monitor 入口调用是否只有一处、跳转前是否已 flush/关 cache、watchdog 状态是否明确。
3. **服务缺口清单。** 列出失去 BL31 后不可用的能力（PSCI CPU_ON、SMC、secure timer 代理），确认 Milestone A/B 是否依赖；A 的最小 LK 不需要 PSCI。
4. **恢复路径。** 复用 native SPL 的 stock 回退；明确"payload 校验失败 → 回 stock"的状态机。
5. **尺寸门。** SPL code < `0x2c000`、BSS < `0x34000` 的现有门保持不变。

### 4.2 仍需实机验证的部分

- SPL 直跳后 CPU 状态（MMU/cache/异常级别）与 LK 入口假设是否一致；
- watchdog 是否在跳转前被正确移交；
- 失去 PSCI 后多核是否需要（当前目标是单核启动）。

这些需要一次受控实机验证，但**不再依赖 32 KiB extent 的 owner 证明**，因为 BL31 不执行。

### 4.3 风险

| 风险 | 处理 |
|---|---|
| Boot0 对 SPL 的信任/校验 | 沿用现有 capsule 路径，不改验证逻辑 |
| SPL 直跳被视为非标准链 | 记录为产品决策，不伪装成 vendor 行为 |
| 失去 PSCI | 明确 Milestone A/B 不依赖；C 阶段如需要再评估 |
| 回退路径不完整 | 复用 stock fallback，先做状态机 host 测试 |

## 5. 结论

- **A/C 不可行；E 已到边界；D 只取证。**
- **B 是唯一既消除竞争又能在 host 上大量验证的路线。**
- 建议把 B 作为 P1 的替代 handoff 方案推进：先做 SPL 跳转点审计与 host 模型，再决定是否申请一次受控实机验证。

状态不变：

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
payload_execution_authorized = false
DMA                          = disabled
```
