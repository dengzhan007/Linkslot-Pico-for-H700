# Linkslot 1.1.15 / DEV 1.1.18 对 H700 三平台移植的影响审计

**审查日期：** 2026-12-01  
**目标设备：** RG34XX（非 SP）/ Allwinner H700 / 1 GiB DRAM  
**产品平台范围：** 仅 GBA、GB、GBC  
**最新源码归档：** `upstream/linkslot` @ `608cb37e2cb0582296a06df35f706d39aba37233`  
**当前已验证移植 pin：** `6122c8f2357ecae43295fdb1a158ff5ef7488325`（Linkslot main 1.0.49）

## 结论

本次上游更新对移植属于**中等影响、需要定向适配，不需要整体重做三核心构建**。

最新 main/test 为 1.1.15，DEV 为 1.1.18。新增和修改已经超出纯街机扩展：按机种输入映射、组合键、通用货架几何和主 App 结构都发生变化。三平台应吸收共用输入与货架改进；街机、NeoGeo、MD、Windows host 和平台包相关内容不进入 H700 产品。

特别重要：上游 main 的 `Platform::BUILTIN` 仍包含六个平台（GBA、GB、GBC、FC、SFC、MD），而 `Platform::ALL` 还包含 Arcade、NeoGeo。**不能直接用上游 ALL/BUILTIN 作为 H700 UI 列表。** 本次已在 H700 no_std slot-model 增加 `Platform::H700_VISIBLE`，以及产品专用的 `h700_machines()`、`h700_machine_by_dir()`、`h700_linkslot_cores_for()`：机种枚举只返回 GBA/GB/GBC；非目标目录查找返回 None；非目标平台的核心列表为空。对应 host 回归覆盖目录和核心过滤。 其中 `h700_linkslot_cores_for()` 仅过滤 Linkslot 1.0.49 的 CoreSpec 元数据（GB/GBC 在该上游表中只有 mGBA），**不能当作 H700 最终核心清单**。项目已经确定的核心策略仍是 GB/GBC 默认 Gambatte、mGBA 可选；GBA 默认 mGBA、gpSP 备选、armGBA 保留候选。实际 H700 Core ABI 核心目录与 UI 必须按 `emulator-save-compatibility.md` 单独组装。现有更宽的六项 enum/MACHINES 顺序暂时保留，以免改变历史 slot.state / 配置槽位索引。

H700 的三平台约束已经进入隔离的完整 Linkslot 1.0.49 App overlay，而不只是模型 helper：货架初始化和 ROM scanner 只枚举 `Platform::H700_VISIBLE`；网络跟随查找、合集导入解析和合集导出入口拒绝 FC/SFC/MD；Web ROM sidecar API 与浏览器运行 API 复用同一个 H700 合集平台解析器；Web 存档列表仅扫描 GBA/GB/GBC，存档路径 API 也拒绝其他平台目录。Quick Menu 的遮罩页只保留 GB/GBC；FC/SFC 的旧 `QuickRow` 枚举值仍保留但没有 UI page，且导航保持原地，以维持历史 discriminant/index。普通 Web 文件管理器仍是通用整卡文件浏览器，不作为游戏库或 ROM 启动入口。测试覆盖 shelf rows、peer lookup、scanner directory rejection、collection parser/export guard、Web ROM parser、Web save listing/path validation 和 mask menu。

最新 runtime run [#46586447713](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46586447713) success：no_std workspace tests、renderer/business overlay、upstream input/model regression、完整 Linkslot Frontend 编译、H700 App/Web visibility tests、scanner visibility tests，以及 C input ABI AArch32/AArch64 job 全部通过。App/Web 过滤用例 9/9、scanner 目录过滤 1/1。此前 QuickRow 导航测试暴露了通用测试对被隐藏兼容枚举的假设，现已修正为允许 FC/SFC 遮罩行保持空页而不改变 88 项枚举索引。

**验证边界：** 这是 Linkslot main 1.0.49 的隔离 host/App/Web overlay 与交叉编译验证，不是 1.1.15 已移植，也不是设备上运行的 UI 验证；完整 App 运行图仍未连接到可启动 LK。C 阶段接入后仍需验证最终设备构建与真实输入/显示路径。

## 来源与变化规模

归档说明记录的 GitCode 私有源为 `luguiyi691/linkslot`，同步时间 2026-12-01 12:20（UTC+8）。

| 来源线 | 当前版本 | 原始来源 commit | 相对前一快照的上游源码文件变化 |
|---|---:|---|---:|
| main | 1.1.15 | `2ea155f915d184ce3877f9e7d6c81568495eb997` | +34 / 138 修改 / 0 删除 |
| test | 1.1.15 | `4516b30b5efde34eec080517ce08eb3bbeca91ac` | +30 / 106 修改 / 0 删除 |
| DEV | 1.1.18 | `0d084e5624ae349097b40f3e112e1051ea2eea6a` | +21 / 132 修改 / 1 删除 |

main 与 test 当前逐 blob 相同；DEV 是独立开发线。本次 H700 适配以 main 为主，test 用作源码树交叉核对，DEV 只做功能差异参考。

## 对三平台有实际意义的改动

| 区域 | 上游变化 | 对 GBA/GB/GBC 的影响 | 移植决定 |
|---|---|---|---|
| 每机种按键映射 | controls 从单一全局表扩展为默认表 + 每平台覆盖；`controls.txt` 使用 `[GBA]` 等 section；旧无 section 格式仍作为默认表读入 | 三平台可独立配置按键；旧配置必须继续可读 | **应移植**；UI 只列 GBA/GB/GBC |
| 组合键与映射优先级 | 支持按住修饰键再按目标键；用户自定义映射优先；机种覆盖只在游戏中生效，外壳菜单使用默认映射 | 三平台都能受益；避免游戏映射污染菜单与系统按键 | **应移植**；保留 H700 固定容量/无堆分配约束 |
| 卡带架几何 | 新增 `drop_to_clear`、`selected_rect_lifted`、`draw_row_lifted`，传输界面可将货架下移 | GB/GBC 竖向卡带高于 GBA，传输面板头部需避免遮挡 | **应移植**；只作用于共享 shelf 几何 |
| UI / Quick Menu | 菜单页脚、图标、字号、提示、通知、同步展示多轮改造 | 可改善总体易用性，但 UI 改动分布广 | **分项挑选**；不整体覆盖 H700 的显示后端 |
| GBA armGBA 联机 | 上游已有 netpacket 联机、核心不一致时由副机跟随主机核心等行为 | 属于 GBA 功能，但取决于 H700 Core/VFS/network runtime 的实际接入 | 保留现有协议/核心元数据；运行时网络未完成前不宣称可用 |
| 云同步 / 卡带传输 / Web | 多批次改造同步状态、传输页面、Web 批量导入/导出等 | 逻辑与界面可参考；底层需要 H700 文件系统和网络服务 | **后续独立移植**；不随 UI 一次性搬入 |

### 明确不移植的上游内容

- Arcade、NeoGeo、FBNeo、街机 DAT、平台扩展包安装/卸载与额外平台目录。
- 街机 DIP、TATE/rotation、机柜、投币、检修门和街机专属 Web API。
- Mega Drive 六键手柄与 MD ROM header 修补。
- DEV 分支的 Windows GDI 宿主渲染、Room 面板及联机房间 UI。
- 为上述平台新增的 UI 入口、翻译、贴图、测试与构建目标。

这些功能即便保留在只读上游快照中，也不得被 H700 产品的扫描器、搜索、货架、核心选择器或设置页展示。

## 三核心构建配方是否变化

以下文件在旧 pin（main 1.0.49）和最新 main 1.1.15 之间逐 blob SHA 相同：

| 文件 | Git blob SHA | 结论 |
|---|---|---|
| `manifest/cores.toml` | `de484911dba33a3a40ca1dd35c5ad6b7fd1af836` | 未变化 |
| `cores/mgba/build.sh` | `0168b4c88f4a2fd5d07ac09a574f915700f18785` | 未变化 |
| `cores/gpsp/build.sh` | `9287f80e48b33cae80449016dfcf7074a717de46` | 未变化 |
| `cores/armgba/build.sh` | `46ff5bd9555cd8bd2bc20c5f30576f43f27b80f3` | 未变化 |
| `packs/armgba/pack.json` | `7ce74884314ace06a594d6ec3b3d6870bba186c4` | 未变化 |

因此这次变更**不要求更新 mGBA、gpSP、armGBA 的来源 pin 或构建配方**。这只是源码清单一致性结论，不等于新构建产物已重新编译或实机验证。

## 需要谨慎处理的共用层变化

1. `slot-model/src/machine.rs` 增加 Arcade / NeoGeo 机种，ALL/BUILTIN 语义随之变化。H700 已通过 `Platform::H700_VISIBLE` 锁定三平台；后续接入真实 UI/scan/search/core-picker 时必须只遍历它。
2. `slot-store/src/scan.rs` 改为通过 `available_platforms(root)` 遍历内置平台与已激活平台包。H700 不要复制这个动态扩展入口；必须由三平台 allowlist 决定可扫描目录。
3. `slot-store/src/bindings.rs` 增加 per-platform map，底层数组按 Platform 槽位索引。H700 保留既有索引顺序，读取旧配置作为 fallback；可见配置页只能列三平台。
4. `slot-retro/src/libretro.rs` 新增的 DIP/rotation callback 面向 FBNeo 街机；移除的 Mega Drive controller-port API 面向 MD 修复。GB/GBC/GBA 没有移植这些内容的必要。
5. `slot-store/src/slot_state.rs` 的 `tate_flip` 是竖屏街机设置，不进入 H700 三平台持久化模型。

## H700 现有 pin 与 CI 修正

- `integration/linkslot/upstream-snapshot.sha` 继续固定 `6122c8f...`；它对应已完成的 Linkslot 1.0.49 适配验证。
- 最新 archive branch 已移动到 `608cb37...`。之前 runtime workflow 检出可移动分支头，但 patchers 按共享 pin 拒绝非预期 SHA。现已增加一步：从共享 pin 文件读取 SHA，fetch 并 detached checkout 精确版本，避免新归档发布让旧基线 CI 无意中漂移。
- 本次没有移动 snapshot pin、没有把 1.1.15 overlay 标为通过，也没有把 upstream 业务代码整体合并到 H700 workspace。

## 本次具体改动

- H700 no_std slot-model 新增 `Platform::H700_VISIBLE = [Gba, Gb, Gbc]`、`is_h700_visible()`、`h700_machines()`、`h700_machine_by_dir()` 和仅过滤 Linkslot CoreSpec 的 `h700_linkslot_cores_for()`。
- H700 Quick Menu 遮罩页只显示 GB/GBC；FC/SFC 枚举保留原 discriminant，但对应页面为空，不参与导航，QuickRow::ALL 仍保持 88 项。
- H700 overlay patcher 修改隔离源码里的 shelf/peer lookup/scanner/collection gates：货架、网络跟随、ROM 扫描、合集导入解析和导出均只接纳 GBA/GB/GBC。
- 加入 App、scanner、collection、mask-menu host 回归；CI 改为执行所有 `h700_` App 测试和独立 scanner 过滤测试。
- runtime workflow 按集中 pin checkout 精确上游提交；本次未移动 1.0.49 pin。
- 更新上游来源表、Agent 索引、集成层接手说明与当日日志。

## 验证边界

H700 Linkslot runtime run [#46584427371](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46584427371) @ `dcc190f6892bf99639f93b9dcf94a19824c28b54` **success**。no_std workspace、H700 visibility overlay、input/model regression、完整 Frontend 编译、App/shelf/peer/collection 过滤测试、scanner 目录过滤测试和 C input ABI AArch32/AArch64 job 均通过。它验证的是 pinned Linkslot main 1.0.49 上的 H700 隔离 App overlay，不代表 Linkslot 1.1.15 已移植，也不代表已刷写、已在设备上启动 LK 或实机 UI 验证。
