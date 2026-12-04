# Linkslot 上游升级 playbook（2026-12-04）

固定清单，按类处理少量变更。目标不是“零成本升级”，而是“成本可预估、不重新摸索”。

## 触发条件

满足其一才启动：

1. 项目进入稳定开机（A 闭合 / `hardware_qualified`）；
2. 出现只有新版本才能满足的产品需求（例如某个模拟器核心依赖新 API）。

否则保持当前 pin，不启动升级。

## 前置条件

- 当前基线的全部 lane 为绿（runtime slices、arch-check、feasibility）；
- 候选快照已取到本地 git 检出（`git archive` 后 `git init/commit`）；
- 记录当前 pin 的 SHA，供回退。

## 固定清单

| # | 步骤 | 命令/产物 | 通过条件 |
|---|---|---|---|
| 1 | 取候选快照 | `git fetch origin upstream/linkslot` + `git archive` | 记录 SHA |
| 2 | 锚点检查 | `sh scripts/check-linkslot-overlay-anchors.sh <snap>` | 输出 drift 清单（退出码 3 也继续，记录） |
| 3 | 形状报告 | `apply-linkslot-platform-remap.py --report-shape` | 记录 `Platform::ALL` 计数等 |
| 4 | 基线回归 | 在当前 pin 上跑全部 lane | 全绿（证明起点干净） |
| 5 | 应用 overlay | platform-remap → frontend-core → app-router | 每步失败即停，记录首个错误 |
| 6 | 编译矩阵 | 候选树 `cargo check -p slot`；共享 crate 的 1.0.49 lane | 两者都过 |
| 7 | 差异归类 | 按下方三张表逐条登记 | 每条有归属与处理方式 |
| 8 | 处理变更 | 按类执行 | 每类规则见下 |
| 9 | 全量验收 | runtime + arch-check + feasibility + 尺寸 | 判据见“验收” |
| 10 | 翻转 pin | 改 `integration/linkslot/upstream-snapshot.sha` | 翻转后旧形状分支删除 |

## 差异分类与处理规则

### A 类：上游自身不一致（与我们的架构无关）

例：`[QuickValue; 40]` 里放 41 个值；模型删了 `Arcade/Neogeo`，其它 crate 还在引用。

处理：**按形状门控的归一化**（沿用 `normalize_platform_vocabulary`、长度按声明 +1 的做法）。规则必须从文件内容推导，不写死某个字面量；匹配不到时抛出并打印上下文。

### B 类：我们 crate 的 API 缺口

例：`QuickRow` 的 13 个成员、`CorePicker::tray_reveal`。

处理顺序（不可跳步）：

1. 先看上游同名实现，**移植真实现**；
2. 确认该特性在 H700 产品范围外（例如街机相关），才允许**明确排除**：给出空实现并在文档登记“该特性在 H700 不可用”，同时确保对应 UI 行不可见；
3. **禁止**为了方便静默返回默认值——那会让“编译通过”掩盖功能缺失。

词汇类差异（枚举成员）走**快照内 crate 副本**扩展（如 `extend_quick_row_vocabulary()`），不改两条 lane 共享的 crate：共享 crate 一改，旧版上游的穷尽匹配立刻失败。

### C 类：我们补丁的锚点漂移

例：`Session::feed` 尾部多了两行；`app.rs` 里函数结构变化。

处理：**双形状匹配 + fail-closed**。两种形状都匹配不到时，报错并打印实际文本片段（我们已按此修过 `feed_anchor_1115` 和块状匹配臂删除）。禁止“尽量模糊匹配”。

## 验收判据

全部满足才算迁移完成，才允许翻转 pin：

- 候选树 `cargo check -p slot` 通过；
- 1.0.49 lane 与候选 lane 同时绿；
- H700 三平台可见性（`H700_VISIBLE`）、输入映射、QuickRow 行数测试全部通过；
- 行为与基线一致（抽样对比：货架、搜索、核心选择、控件映射）；
- 镜像/载荷尺寸不超预算；
- 无新增“空实现未登记”项。

## 中止条件与时间盒

出现以下任一情况，**停止并保留基线**：

- 某类差异需要重新设计共享 crate 的边界（例如必须让上游 crate 变 no_std）；
- 单次迁移累计超过预定工作量（建议时间盒：两个工作日）；
- 差异条目超过 20 条且多数属于 B 类（说明是版本级移植，不是跟进）。

中止不是失败：记录结论，回到稳定基线，等触发条件再次成立。

## 记录格式（每次迁移一份）

- 起点/候选 pin、日期；
- 各步骤命令与退出码；
- A/B/C 三类条目清单与处理方式；
- 最终 lane 的 run id；
- 翻转或中止的决定与理由。
