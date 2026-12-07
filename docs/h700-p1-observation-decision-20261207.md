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
| A. 硬件 trace / 调试通道 | 设备暴露可用的 trace 或调试接口 | 需要硬件与工具，可能不存在 | **未验证** |
| B. 证明 BL31 不触碰该 extent | 可核对的 BL31 镜像/反汇编证据 | 需要精确 monitor 镜像与完整控制流证明 | 部分材料已有（monitor 107,216 B），未完成 |
| C. 改用 BL31 可证明不用的交接区域 | 重新设计槽位与加载协议 | 大改动，影响 A 里程碑定义 | 未评估 |
| D. 停止当前 32 KiB 槽位方案 | — | 产品路径变更 | 仅在 A/B 都不可行时 |

路线 B 最接近现有证据：已有匹配 monitor 的 SHA 与入口路径，但尚未完成"全部写入/读取地址均不落在 extent"的控制流证明。它是 host 工作，可继续；但必须逐条覆盖异常、PSCI、cache 维护与 DMA 路径，不能抽样。

## 4. 决定

1. **P1 保持打开**，不因本轮任何 host 通过而关闭。
2. **不再安排同类 FEL/MMIO/PSCI 探测**；没有新证据类的动作一律不做。
3. 优先推进路线 B（静态控制流证明），因为它不需要新硬件；若证明中发现 BL31 确实会触碰 extent，转入路线 C/D 评估。
4. 路线 A 仅在确认设备存在可用调试通道后才立项；未确认前不采购、不接线、不上电。
5. 在 P1 闭合前，不制作新的整合镜像、不申请新的写卡授权。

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

下一步（仍是 host）：解析这 5 条间接边的目标来源（分发表、函数指针加载、literals），
并确认 `0x4800342c` 的寄存器是否流入访存；每消掉一条边，可达集合与结论才前进一步。
在判定变为 `no_reference` 之前，P1 保持打开。
