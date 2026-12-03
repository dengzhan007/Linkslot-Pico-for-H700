# 上游源码基线

本文记录可核验的上游来源、用户提供的源码快照和正式导入规则。**源码快照归档 commit 与原始上游 commit 必须分开记录**；归档分支中的文件树不是原始 Git 历史。

| 来源 | Ref / commit | 在本项目中的用途 |
|---|---|---|
| [linkSlot 三分支最新快照](https://github.com/dengzhan007/Linkslot-Pico-for-H700/tree/upstream/linkslot) | 当前归档分支 HEAD `608cb37e2cb0582296a06df35f706d39aba37233`；已验证 H700 overlay pin 仍为 `6122c8f2357ecae43295fdb1a158ff5ef7488325` | 最新只读来源；新版本只按 H700 的 GBA/GB/GBC 范围定向导入 |
| [luguiyi/linkslot 公共仓库](https://github.com/luguiyi/linkslot) | 查询记录：`main` @ `9275419ca99846fe6738027b2ade72e1804fdc08` | 仅作旁证。**公共仓库落后于本仓库归档分支**，任何比对基准以 `upstream/linkslot` 分支为准；1.0.49→1.1.15 的输入差异见 [1.1.15 输入审计](linkslot-1.1.15-input-delta-20261203.md) |
| [GammaOS LK](https://github.com/TheGammaSqueeze/lk-mt6785) | `lk-gba-emu-sd-card-kpa` @ `9bf1419a49e0af6dba8b05916df382c9c9c6d0a8` | 裸机运行时/Core ABI 参考；该分支当前是 AArch32 LK，不是 H700 AArch64 port |
| [armGBA-pico](https://github.com/TheGammaSqueeze/armGBA-pico) | `main` @ `75dbb3108b16d7fa72e60e523a0e4ec3b14af122` | GBA 核心候选；A32 固定地址 blob、Core ABI、过滤和 cheats 研究参考 |
| [gambatte-pico](https://github.com/TheGammaSqueeze/gambatte-pico) | GammaOS LK submodule @ `7d6a1d3def653b71f2ed03c02829277868511932` | GB/GBC 裸机集成参考；首选核心候选 |
| [gpsp-pico](https://github.com/TheGammaSqueeze/gpsp-pico) | GammaOS LK submodule @ `c3c909554a1b9a968c527b1f8153bba2fc57b0d1` | GBA 备选核心与 Pico Core ABI 适配参考 |

## Linkslot 三分支快照身份（2026-12-01）

快照说明：[UPSTREAM-SNAPSHOT.md](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/upstream/linkslot/UPSTREAM-SNAPSHOT.md)。来源为 GitCode 私有仓库 `luguiyi691/linkslot`，同步时间 **2026-12-01 12:20（UTC+8）**。远端分支为 `main`、`DEV`、`test`。本仓库只读归档提交为 `608cb37e2cb0582296a06df35f706d39aba37233`，其父提交为上一版归档 `6122c8f2357ecae43295fdb1a158ff5ef7488325`。

| 快照路径 | 来源分支 | 原始 GitCode commit | 来源提交时间（UTC+8） | Cargo 版本 | 文件数 |
|---|---|---|---|---:|---:|
| `upstream/linkslot/` 根目录 | main | `2ea155f915d184ce3877f9e7d6c81568495eb997` | 2026-11-30 09:32 | 1.1.15 | 885 |
| `upstream/linkslot/DEV/` | DEV | `0d084e5624ae349097b40f3e112e1051ea2eea6a` | 2026-12-01 00:30 | 1.1.18 | 896 |
| `upstream/linkslot/test/` | test | `4516b30b5efde34eec080517ce08eb3bbeca91ac` | 2026-11-30 09:30 | 1.1.15 | 885 |

原始来源 SHA 与本仓库归档 SHA 不同，不能互换。上一版归档 `6122c8f` 保存的是 main 1.0.49、DEV 1.1.0、test 1.0.60；当前 `integration/linkslot/upstream-snapshot.sha` 仍指向该已验证 1.0.49 基线。

### 相对上一版快照的变化

| 分支 | 上一版 | 当前 | 上游源码变化 |
|---|---|---|---|
| main | `b84f37f`（1.0.49，851 文件） | `2ea155f`（1.1.15，885 文件） | 34 新增、138 修改、0 删除 |
| DEV | `ebc6094`（1.1.0，875 文件） | `0d084e5`（1.1.18，896 文件） | 21 新增、132 修改、1 删除 |
| test | `b1342be`（1.0.60，854 文件） | `4516b30`（1.1.15，885 文件） | 30 新增、106 修改、0 删除 |

当前 main 与 test 源码树逐 blob 一致（tree `43eac279d6651f4a6ebb3cd4993fb36dab4c31d4`）；DEV 是不同的开发线。DEV 的本轮新增集中于 Windows GDI 宿主渲染、Room 联机面板和 link 状态。不要把 DEV 独有开发功能并入首期产品。

### 对 H700 仅 GB/GBC/GBA 的影响

本轮已按当前目标平台审查构建清单、机种/核心模型、扫描、输入、货架和 Libretro 变化。摘要与导入决策见 [Linkslot 1.1.15 target impact audit](linkslot-1.1.15-target-impact-20261201.md)。

- **模拟器构建配方不变：** `manifest/cores.toml`、`cores/mgba/build.sh`、`cores/gpsp/build.sh`、`cores/armgba/build.sh`、`packs/armgba/pack.json` 在 1.0.49 与 1.1.15 main 快照之间 blob SHA 相同。无需因本次前端快照更新而重做三核心构建配方。
- **机种注册必须加目标白名单：** 上游 main 1.1.15 的 `Platform::ALL` 已扩到 8 项，`BUILTIN` 仍包含 GBA/GB/GBC 之外的 FC/SFC/MD；Arcade/NeoGeo 另由平台包激活。该列表不能直接用于 H700 UI。
- **输入映射值得定向移植：** 1.1.3 的每机种 controls 配置、1.1.7/1.1.9 的组合键映射与“机种自定义映射只在游戏内生效”均覆盖 GBA/GB/GBC。迁移时保留旧的无分段 `controls.txt` 作为默认映射，并只为三平台显示编辑入口。
- **GB/GBC 货架布局值得移植：** 新增的货架下移/抬升 helper 明确解决 GB 等高卡带遮挡传输页标题的问题；应纳入共用卡带架适配。
- **无需移植的内容：** FBNeo、Arcade/NeoGeo、platform-pack、街机 DAT/投币/DIP/TATE、MD 六键设备策略及 DEV Windows GDI / Room 面板。它们不属于 H700 首期产品。
- **通用 UI / 云同步 / Web 管理：** 发生了大量重排，必须按功能与 H700 VFS/网络服务成熟度逐项挑选；不应直接搬整个 App diff。

### 当前基线与可复现构建

- **已验证 overlay 基线仍为 Linkslot main 1.0.49，pin = `6122c8f2357ecae43295fdb1a158ff5ef7488325`。** 新的 1.1.15/1.1.18 归档是审查候选，不代表移植已升级。
- 发现 H700 runtime workflow 曾检出移动的 `upstream/linkslot` 分支头，而 patchers 按 pin 文件拒绝非 `6122c8f` 的源码。当前提交已把 workflow 改为读取共享 pin 后 detached checkout 精确提交，避免新快照更新破坏旧基线验证。
- 在完成新版本 overlay dry-run、no_std crate 同步、输入/存档/核心选择与完整 Frontend CI 前，不得移动 `upstream-snapshot.sha` 或把 1.1.15 标为已移植。

## 历史快照

- Linkslot 1.0.36 旧快照曾归档于本仓库 `upstream/linkslot` @ `8590d6ff1b2caa26118051069c975106fbb14bd3`。
- Linkslot 1.0.45 旧快照 pin 为 `3b06d96adadd0375f071555ecb3cc20c3a5b53db`，相关适配记录保留在 [1.0.45 portability update](linkslot-1.0.45-portability-update.md)。两者均为历史对照，不再是最新导入目标。

## 正式基线锁定规则

1. 新快照分支 `upstream/linkslot` 继续只读；不得在其中写入 H700 补丁。
2. 先以 main 1.0.49 重新验证 H700 的 no_std 业务切片、renderer overlay、mGBA 静态 ABI、newlib/VFS 及 patcher 锚点。
3. 同时审查 DEV 1.1.18 的机种/核心模型和平台包数据契约，但不把 Arcade/NeoGeo 功能并入首期垂直切片。
4. 若取得原始 Git 历史，记录原始分支、tag、commit SHA 与时间；若只有源码快照，继续标记为 archive snapshot，不伪造 subtree 历史。
5. 在完成版本差异、许可、功能和数据格式审查前，不把整个 workspace 无差别并入 H700 根 workspace。

## 特别说明

- `lk-mt6785` 中的 MTK CONNSYS、PMIC、GPIO、显示、USB PHY、DMA 和电源寄存器配置不得直接用于 Allwinner H700。
- 当前 GammaOS LK 参考分支只有 AArch32 `arch/arm` 与 x86 架构目录；本项目已有 AArch64 freestanding 编译 scaffold，两者的入口/ABI选择必须先解决。
- `armGBA-pico` 的现成 blob 面向 32-bit ARM LK host，不能直接由 H700 AArch64 host 加载；要另行选择 AArch32 interworking、独立 AArch32 payload 或重新构建 AArch64 core ABI。
- armGBA-pico README 明确声明与 gpSP 共用 `/saves/gba` 的 128 KiB 电池存档缓冲区；没有明确声明与 Linkslot mGBA 字节兼容。
- 本表记录的是研究来源，不代表所有上游许可、子模块和构建产物已经完成发行审查。
