# Upstream snapshot — linkSlot（GitCode 私有仓库同步）

这是一份**只读归档快照**，用于保存指定时间点的 linkSlot 源码树。它不是开发分支，不接受补丁，
也不代表任何维护承诺。

## 项目

| 项 | 值 |
| --- | --- |
| 项目名称 | linkSlot（Game Boy 系掌机前端，Anbernic H700 系列） |
| 项目版本 | `main` = `1.1.15`，`DEV` = `1.1.18`，`test` = `1.1.15`（各自 `Cargo.toml` 的 `[workspace.package].version`） |
| 版本佐证 | `CHANGELOG.md` 首条：`main` 与 `test/` 均为 `## v1.1.15（2026-11-30 构建）`，`DEV/` 为 `## v1.1.18（2026-11-30 构建）` |
| 许可证 | GPL-3.0-or-later（`LICENSE`、`NOTICE`、`Cargo.toml` 一致） |
| 版权 | Copyright (C) 2026 luguiyi691（见 `NOTICE`） |
| 上游派生自 | slot v1.6.0（2026-10-10 发布），https://github.com/slot-cfw/slot |

## 本次来源

| 项 | 值 |
| --- | --- |
| 来源平台 | GitCode（私有仓库） |
| 仓库 | `luguiyi691/linkslot`，分支 `main`、`DEV`、`test`（本次已核对全部远端分支，无新增分支） |
| 同步时间 | 2026-12-01 12:20（UTC+8） |
| 读取方式 | 使用账号访问令牌经 HTTPS `git clone --mirror`；令牌未写入本仓库、脚本或清单，克隆完成后镜像目录已删除 |

## 各分支快照位置

**根目录是 `main` 分支**，另外两个分支各自归档为子目录：

| 目录 | 源分支 | 原始 commit | 提交时间 | 版本 | 源码文件数 |
| --- | --- | --- | --- | --- | ---: |
| `./`（根目录） | `main` | `2ea155f915d184ce3877f9e7d6c81568495eb997` | 2026-11-30 09:32 +08 | 1.1.15 | 885 |
| `DEV/` | `DEV` | `0d084e5624ae349097b40f3e112e1051ea2eea6a` | 2026-12-01 00:30 +08 | 1.1.18 | 896 |
| `test/` | `test` | `4516b30b5efde34eec080517ce08eb3bbeca91ac` | 2026-11-30 09:30 +08 | 1.1.15 | 885 |

原始提交说明：`main` = `!5 merge test into main`；`DEV` = `feat: render the Windows host into a plain GDI window`；
`test` = `!4 merge DEV into test`。

## 相对上一版快照

上一版同步于 2026-11-27 20:47，`main` `b84f37f`、`DEV` `ebc6094`、`test` `b1342be`。

| 分支 | 上一版 | 本次 | 相对上一版 |
| --- | --- | --- | --- |
| `main` | `b84f37f`（1.0.49，851 文件） | `2ea155f`（1.1.15，885 文件） | 174 个文件变更，+47,376 / −21,217；上游源码 34 新增、138 修改、0 删除 |
| `DEV` | `ebc6094`（1.1.0，875 文件） | `0d084e5`（1.1.18，896 文件） | 156 个文件变更，+33,365 / −15,228；上游源码 21 新增、132 修改、1 删除 |
| `test` | `b1342be`（1.0.60，854 文件） | `4516b30`（1.1.15，885 文件） | 138 个文件变更，+40,507 / −17,685；上游源码 30 新增、106 修改、0 删除 |

上表的文件变更数包含每份快照各自重新生成的 `SHA256SUMS.txt`（旧清单计 1 删除、新清单计 1 新增），
根目录还包含本说明文件的重写；**"上游源码"一栏才是上游分支本身的增删**。

新增内容集中在两条线：

- `main/` 与 `test/`：FBNeo / 街机管线（`cores/fbneo/`、`build/fbneo_dat.py`、
  `crates/slot-store/src/arcade_dat.rs`、`platform_packs.rs`、`crates/slot-ui/src/cabinet.rs`、
  `packs/arcade-neogeo/`、`licenses/fbneo-license.txt`），以及 `crates/slot-gfx/tests/rotate.rs`、
  `small-draw-calls.txt`；`main/` 另新增简化中文字体 `SlotSimplifiedChinese.ttf`。
- `DEV/`：Windows 宿主 GDI 渲染（`build/dist-windows.ps1`）、房间面板与联机状态
  （`crates/slot-ui/src/room_panel.rs`、`link_status.rs`、`crates/slot/src/room.rs`），并删除了
  `crates/slot-ui/src/paper.rs`。

需要注意的三点：

1. **`main` 与 `test` 本次的源码树逐 blob 相同**（tree `43eac279d6651f4a6ebb3cd4993fb36dab4c31d4`），
   两者同为 1.1.15；差异只在分支头的 commit 说明（`!5 merge test into main` / `!4 merge DEV into test`）。
   因此根目录 `SHA256SUMS.txt` 与 `test/SHA256SUMS.txt` 逐字节相同，可作为哈希方法的一致性校验。
2. `DEV` 是三条里唯一继续前移的版本线：1.1.18，head 提交时间为 2026-12-01 00:30，晚于 `main`/`test` 一天。
3. 上一版记录的"`main` 落后于 `test`""`main` 与 `test` 源码树不同"这两条**已失效**：本版两者已收敛为同一棵树（更正于 2026-12-01，原值见上一版说明）。

三个分支之间仍然**没有做合并、挑选或补丁**：各自按其 commit 的树原样归档，`DEV`/`test` 目录内容与
各自分支 tip 逐 blob 相同。

## 纳入范围与检查

- 完整复制各 commit 的 `git ls-tree -r` 列表：根目录 **885** 个、`DEV/` **896** 个、`test/` **885** 个文件，
  逐字节未修改、未重命名、未"顺手清理"。
- 未包含来源仓库的 `.git` 目录，也未包含任何构建产物、本机配置或临时文件。
- 每份快照各带一份 `SHA256SUMS.txt`，覆盖该目录全部源码文件（路径相对各自目录）；清单自身与
  本说明文件不计入。清单里的哈希取自 **git blob 字节**（不是本机工作区字节），与仓库实际存储的内容一致。
- 文件权限位逐条取自上游 `ls-tree`，未做统一化：`build/*.sh` 为 `100644`；本版共 **3 个** `100755`
  条目（`cores/armgba/build.sh`、`DEV/cores/armgba/build.sh`、`test/cores/armgba/build.sh`），与上游一致，
  前后对比无权限位变化。
- 只读安全检查（对三个分支分别执行）：`git ls-files` 中无 `.gitmodules`；`.gitattributes` 无 Git LFS
  filter；最大单文件 **7.14 MiB**（`*/crates/slot-ui/assets/SlotSimplifiedChinese.ttf`），
  无超过 20 MiB 的文件；对全部源码内容扫描私钥块与常见平台令牌，**0 命中**。
- 许可证文本、NOTICE 与第三方 `licenses/` 目录均随源码原样保留。

## 复现与校验

在根目录校验 `main`：

```sh
sha256sum -c SHA256SUMS.txt
```

在子目录校验其他分支：

```sh
(cd DEV && sha256sum -c SHA256SUMS.txt)
(cd test && sha256sum -c SHA256SUMS.txt)
```

校验前请确认工作区字节与 blob 一致。`*.sh` 由 `.gitattributes` 的 `text eol=lf` 固定为 LF；在
`core.autocrlf=true` 的 Windows 上，其余文本文件检出后会被转成 CRLF，此时应改用

```sh
git -c core.autocrlf=false checkout -- .
sha256sum -c SHA256SUMS.txt
```

或直接在 CI / Linux 上校验。

本快照仅作为归档与来源对照；不包含可刷写固件、设备侧测试结果或硬件验证结论。
