# Linkslot 1.1.15 输入/映射/机种模型差异审计（2026-12-03）

**口径：** 以本仓库 `upstream/linkslot` 分支为事实源（HEAD `608cb37e`，根目录 main **1.1.15**），对照已验证的 pin `6122c8f`（main **1.0.49**）。公共仓库只作旁证，不作为比对基准。
**性质：** 静态 diff + 符号检索；没有编译上游代码，也没有运行任何 App。

## 1. 复现方法

```sh
git diff --shortstat 6122c8f 608cb37e
git diff --stat 6122c8f 608cb37e -- crates/slot/src/input crates/slot-model crates/slot-input
git grep -n -E 'fn feed_with|struct Controls|GameButton::of' 608cb37e -- crates
```

## 2. 输入/映射路径的改动规模

`git diff --shortstat 6122c8f 608cb37e -- crates/slot/src/input crates/slot/src/session.rs crates/slot-model crates/slot-input` → **6 files changed, 534 insertions, 38 deletions**。

| 文件 | 变化 |
|---|---:|
| `crates/slot/src/input/remap.rs` | +150 / −2 |
| `crates/slot/src/input/mask.rs` | +114 / −? |
| `crates/slot-model/src/machine.rs` | +79 |
| `crates/slot-model/src/core.rs` | +21 |
| `crates/slot/src/input/mod.rs` | +2 / −1 |

对照：`crates/slot-input` 与 `manifest/` 在此区间**0 文件变化**；`crates/slot` 整体 61 文件。

## 3. overlay 依赖的锚点是否还在

| 符号 | 1.1.15 位置 | 结论 |
|---|---|---|
| `feed_with` | `crates/slot/src/input/remap.rs:108` | 仍在 |
| `struct Controls` | `crates/slot-store/src/bindings.rs:462`（1.0.49 在 `:455`） | 位置未变，一直都在 `slot-store`（更正于 2026-12-03：先前写成"迁到 slot-store"，是错的） |
| `GameButton::of` | 9 处 | 仍在 |
| `Session::feed` | `crates/slot/src/session.rs` 存在 | 仍在 |
| `effective_h700` / `poll_into` | 0 处 | 本项目自有扩展，上游没有 |

`Platform::ALL` 在 1.1.15 是 **8 项**，`Platform::BUILTIN` 是 **6 项**（含 FC/SFC/MD），并新增 `ARCADE`、`NEOGEO` 与 `MACHINES` 常量。

## 4. 新增的输入 API

- `crates/slot/src/input/mask.rs`：新增 `PadLayout` 与 `Btn::buttons()`、`Action::apply_for(...)`，以及 `MD_BUTTONS`。这是"按手柄布局套用映射"的机制，我们的 overlay 目前没有对应实现。
- `machine.rs`：新增 `ARCADE`、`NEOGEO`、`MACHINES`（8 项）。

## 5. 对现有 overlay 的影响

1. **锚点仍可复用**：`feed_with`、`Session::feed`、`GameButton::of` 都还在，说明 1.0.49 的 patch 思路没有失效。
2. **必须重做的部分**：`controls_map()` 在 1.1.15 多了 `held: &[Btn]` 参数（`remap.rs:56`），`use slot_store::{...}` 多了 `Modifier`——`apply-linkslot-platform-remap.py` 的两处锚点都会失配；H700 可见平台白名单要针对 `BUILTIN` 6 项重新过滤（否则 FC/SFC/MD 会重新进入 UI）。
3. **可选吸收**：`PadLayout`/`apply_for` 属于上游新机制，是否采用要单独评估，不应与"升级"捆绑。

## 6. 不改 pin

`integration/linkslot/upstream-snapshot.sha` 仍为 `6122c8f…`。移动它之前必须先完成：overlay dry-run、no_std crate 同步、输入/存档/核心选择回归、完整 Frontend CI。本审计只是把差异讲清楚，不构成导入。

## 7. overlay 已按审计解耦（2026-12-03）

`scripts/apply-linkslot-platform-remap.py` 不再依赖上游的两处形状：

1. **import**：按符号列表解析 `use slot_store::{...}`，保留四个必需符号之外的额外项（1.1.15 的 `Modifier` 会被原样保留）。对 1.0.49 生成的行与之前逐字符相同。
2. **controls_map**：注入自己的 `h700_controls_map(controls, physical, buttons)`，并删除上游同名函数，因此上游是两参（1.0.49）还是三参（1.1.15，多了 `held`）都不再影响补丁。
3. **`--report-shape`**：只读模式，打印快照 SHA、是否 pin、import 符号与额外项、上游 `controls_map` 签名，以及缺失的锚点；不改文件，用于 1.1.15 的 dry-run。

**验证：** H700 Linkslot 1.0.49 runtime slices #203（run 47046721729）success——overlay 应用成功、完整 Frontend 编译通过；锚点检查器在本地对 1.0.49 报 PASS、对 1.1.15 报 DRIFT（见 §6）。

**仍未做：** 没有把 pin 移向 1.1.15；也没有把上游 `held` 的组合键语义实现进 overlay（当前行为与 1.0.49 一致，`held` 仅作为签名兼容被忽略）。导入前需要单独评审组合键移植。

## 8. 组合键（chord）语义：已按形状移植（2026-12-03 更新）

1.1.15 的 `controls_map` 在"自定义优先"之外新增了 chord 规则，顺序是 **chord → 自定义普通行 → 默认普通行**：

- `Modifier::Button(first)`：要求 `device_btn(first) != physical` 且 `held` 已包含该物理键；
- `Modifier::Select`：要求 `physical != Btn::Select` 且 `held` 已包含 `Btn::Select`；
- `Modifier::Menu`：恒为 false（未激活）。

`held` 是"当前已按住的物理键"列表；1.1.15 的 `feed_with` 调用点是 `controls_map(controls, key, &held)`。

**移植方式（shape-gated）：** 补丁检测上游 `controls_map` 是否带 `held` 参数；带则生成 chord 优先的三段链（chord → 自定义 → 默认），并从 `Remap::held` 的固定 14 槽构造"当前按住的物理键"切片传入；不带则保持原三参版本。因此 **1.0.49 的生成结果逐字符不变**。

**验证：**

- Linkslot 1.1.15 overlay check **#6**（run 47049124389）：overlay 应用 + `cargo check -p slot --locked` **success**，证明 chord 代码在 1.1.15 上可编译；
- H700 Linkslot 1.0.49 runtime slices **#207**（run 47049391850）：**success**，证明 pin 侧生成结果未被改变。

**仍未做：** 没有针对 chord 的**行为用例**（需要构造带 modifier 的 Binding 并断言按下顺序）；`upstream-snapshot.sha` 仍未移动。行为回归应在真正导入前补上。

## 9. 其余 overlay 的探测结果（2026-12-03）

1.1.15 通道（run 47051161212，#9）在跑完 remap overlay、`cargo check`、注入用例之后，增加了一步**非阻塞探测**：用 `H700_LINKSLOT_ALLOW_UNPINNED=1` 运行 `apply-linkslot-input-poll-into.py`。

| overlay | 对 1.1.15 的结果 |
|---|---|
| `apply-linkslot-platform-remap.py` | 应用成功、`cargo check -p slot` 通过、注入用例 4 passed（含 chord 用例） |
| `apply-linkslot-input-poll-into.py` | 探测应用成功（`Applied reusable InputSource batches ...`） |
| `apply-linkslot-app-router.py` / `apply-linkslot-render-core.py` / `apply-linkslot-h700-frontend-core.py` | **未探测**：它们还需要本仓库的持久 crate 目录（`--crate` / `--crate-root`），属于另一条链路 |

`input-poll-into` 的"应用成功"只说明两版文本锚点都在；它注入的 `poll_into` 是本项目在 1.0.49 侧的扩展，1.1.15 是否具备对应 API 尚未验证，因此这一步保持 informational，不计入通过判据。

**仍未做：** 三个需要持久 crate 目录的 overlay 的 1.1.15 探测；以及 1.1.15 的 H700 平台白名单与 Turbo 键确认。

## 10. 其余 overlay 的 1.1.15 探测（2026-12-03，run 47053706059）

| overlay | 1.1.15 结果 | 说明 |
|---|---|---|
| `apply-linkslot-platform-remap.py` | ✅ 应用 + `cargo check` + 4 用例通过 | 见 §7/§8 |
| `apply-linkslot-input-poll-into.py` | ✅ 应用成功 | 锚点全中 |
| `apply-linkslot-render-core.py` | ✅ 应用成功（放开两道版本门禁后） | 输出仍写 "1.0.49"，属提示文案 |
| `apply-linkslot-h700-frontend-core.py` | ❌ `incomplete upstream/persistent crate: …/slot-i18n` | 持久 crate 与 1.1.15 上游 `slot-i18n` 不一致，需要同步 |
| `apply-linkslot-app-router.py` | ❌ `Shelf phase exit: expected one patch anchor, found 0` | 1.1.15 重构了 phase 分派，属真实移植缺口 |

**证据：** `source tree is not the pinned snapshot (probe mode)` / `refusing…` 两道门禁放开后，render-core 打印 `Applied shared H700 render contract to temporary Linkslot 1.0.49 tree.`；frontend-core 与 app-router 的 traceback 分别指向持久 crate 同步与 shelf 锚点。

**结论：** 五个 overlay 里三个可应用到 1.1.15（platform-remap、input-poll、render-core），两个需要真实工作（frontend-core 的 crate 同步、app-router 的 phase 分派移植）。`upstream-snapshot.sha` 仍未移动。

## 11. app-router 已可用；frontend-core 推进到 ROM scanner 枚举（2026-12-03，run 47056696213）

**app-router：✅ 已可在 1.1.15 应用。** 1.1.15 在 `Shelf` 与 `Inserting` 之间插入了 `Arcade`/`Service` 臂；补丁改为按快照尝试两个已知后继（`Phase::Inserting … Eject` 与 `// 主界面…` 注释行）。入口、`Playing`、`QuickMenu` 锚点两版一致。CI：`Applied the phase-aware slot-app-router…`。

**frontend-core：本轮推进了三层，剩最后一处。**

1. **slot-i18n 生成**：runtime 工作流会先跑 `audit-slot-i18n-nostd.py`；通道已补这一步，并安装 `armv7a-none-eabi`、`aarch64-unknown-none` 两个 target。
2. **slot-ui re-export**：1.1.15 在 `QuickValue,` 与 `QUICK_CARD_H,` 之间换行；锚点缩短为两版共有的 `QuickMenuFaces, QuickRow, QuickValue,`，1.0.49 结果逐字符不变。
3. **当前阻塞：ROM scanner 平台枚举。** 1.1.15 的 `crates/slot-store/src/scan.rs` 已不再引用 `Platform::ALL`（补丁要求 4 处，实际 0 处），改为显式分支：

```
Platform::Gba => { … }
Platform::Gb | Platform::Gbc => { … }
Platform::Fc | Platform::Sfc | Platform::Md => {}
Platform::Arcade | Platform::Neogeo => {}
```

这正是"H700 可见平台白名单"要改的地方：补丁需要按新结构重写枚举与过滤，而不是简单替换 `Platform::ALL`。

**判定汇总：** platform-remap ✅、input-poll ✅、render-core ✅、app-router ✅、frontend-core ❌（scanner 枚举）。`upstream-snapshot.sha` 仍未移动。