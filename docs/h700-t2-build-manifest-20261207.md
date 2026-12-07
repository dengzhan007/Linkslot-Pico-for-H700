# T2：统一构建 manifest 的可复现输入链（2026-12-07）

**结论：** direct SPL 的 `binding-manifest.json` 升级为 v2，所有输入哈希与 TOC FNV 都由同一步从**实际文件**计算；新增独立 checker 在构建完成后重算并交叉校验。产物不再需要手填任何哈希。

## 1. manifest v2 结构

```json
{
  "schema": "h700-spl-build-manifest/v2",
  "status": "reproducible-host",
  "produces_image": false,
  "installable": false,
  "same_package_for_both": true,
  "package_input": "/work/toc-project.bin",
  "files": { "<name>": {"path": ..., "sha256": ...} },
  "toc_project_fnv": <u32>,
  "u_boot_item": {"offset": 2048, "size": 32768, "entry": ..., "vector": ...},
  "pins": {"baseos_commit": ..., "u_boot_archive_sha256": ...}
}
```

登记的 11 个输入：`boot0_primary`、`boot0_after_dram`、`toc_stock`、`toc_project`、`shim_raw`、`shim_elf`、`spl_elf`、`spl_map`、`spl_raw`、`spl_config`、`toolchain`。

对比 v1 只登记了 9 个派生哈希、且缺失 Boot0 与 TOC item 位置——审计方案点名的缺口正是这些。

## 2. 新增校验器

`tools/check-h700-binding-manifest.py`：

| 退出码 | 含义 |
|---|---|
| 0 | 所有 SHA-256 与 FNV 重算一致，绑定关系自洽 |
| 2 | manifest 结构错误（缺字段、`produces_image`/`installable` 非 false、item 偏移互相矛盾） |
| 3 | 重算值与记录不同（打印 recorded/computed 两行） |
| 5 | 结构一致但 `status` 未达 `reproducible-host` |

重算内容：逐文件 SHA-256、`toc_project` 的 FNV-1a 32、`toc_replace.offset/new_size` 与 `u_boot_item` 一致、`payload_binding.toc.item_offset` 与同一偏移一致。

文件定位优先用记录的绝对路径，找不到再回落到 `--dir` 下的同名文件——这样同一份 manifest 在 CI 现场与下载后的 artifact 目录里都能验证。

## 3. 归档补齐

`h700-spl-direct-audit` 现在额外包含：

```
/work/toc-project.bin          ← 之前没有，导致 package 无法复核
/work/p2/toc-replace.json
/work/p2/binding.json
```

## 4. 变异测试

`scripts/test-h700-binding-manifest.py` 9 例：一致 → 0、缺字段 → 2、SHA 不符 → 3、FNV 不符 → 3、`installable=true` → 2、`produces_image=true` → 2、item 偏移矛盾 → 2、status 不完整 → 5、文件缺失不被静默跳过 → 3。

## 5. CI 证据

```
run 47822337377 @ 70f0f9f1  H700 direct SPL build audit  success
```

同一次运行内完成：变异测试 → 构建 → manifest 生成 → **重算校验**。

## 6. 仍未闭合（如实记录）

1. **构建时实际传入的 `BASEOS_TOC_FNV` 没有从 ELF 反查**。当前记录的 FNV 是对 `toc-project.bin` 计算的值；它与 builder 内部公式（FNV-1a 32，offset 2166136261 / prime 16777619）同源，但"SPl 二进制里真的是这个常量"尚未取证。
2. **builder 参数与工具链明细**只记了 `toolchain.txt` 的哈希，未把参数列表结构化。
3. **Boot0 原始片段未归档**，只记录了哈希。

这三项都不影响"同一 package 被同一 workflow 使用"的结论——那是靠 `package_input` + `files.toc_project.sha256` 与实际 `--package` 路径同源保证的。

## 7. 产物

- `.github/workflows/h700-spl-direct-build.yml`（v2 manifest + 重算步骤 + 归档）
- `tools/check-h700-binding-manifest.py`
- `scripts/test-h700-binding-manifest.py`
