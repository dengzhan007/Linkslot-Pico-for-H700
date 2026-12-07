# T9：构建输入的实测绑定与 ELF 取证（2026-12-07）

**结论：** builder 现在把**实际消费的输入**落盘并与 manifest 交叉校验（package SHA、TOC FNV、ELF SHA 全部对齐），但 `BASEOS_TOC_FNV` 在成品 ELF 里**没有被取证到**——两种检索方法都返回 0 命中。CI 以显式 `UNPROVEN` 通过，而不是把"没找到"写成"已证明"。

## 1. 落盘的构建输入

`scripts/build-h700-spl-direct.py` 在构建结束后写 `build-inputs.json`：

```json
{
  "schema": "h700-spl-build-inputs/v1",
  "argv": [...],
  "package": {"path": ..., "bytes": 1310720, "sha256": ..., "fnv1a32": 2392202884},
  "boot0": {"path": ..., "bytes": ..., "sha256": ...},
  "fnv_note": "byte-wise fnv1a32; equals the C word-wise loop on little-endian when size % 4 == 0",
  "elf": {"path": ..., "sha256": ..., "constant_offsets": []}
}
```

本次实际值：TOC FNV `0x8e9b1e84`（2392202884），包 1,310,720 B。

## 2. 交叉校验（已生效）

`tools/check-h700-binding-manifest.py` 新增三项硬校验，任一不符即 exit 3：

1. `build_inputs.package.sha256 == files.toc_project.sha256`；
2. `build_inputs.package.fnv1a32 == manifest.toc_project_fnv`；
3. `build_inputs.elf.sha256 == files.spl_elf.sha256`。

这三条把"manifest 的哈希"与"builder 实际吃进去的文件"绑在一起，消除了 T2 遗留的"值可能是手填/另算"的空间。

## 3. FNV 算法的等价性（已核对）

C 侧实现：

```c
for (i = 0; i < size; i += 4) {
    u32 word = *(const u32 *)(bytes + i);
    for (shift = 0; shift < 32; shift += 8) hash = (hash ^ (word >> shift & 255)) * 16777619u;
}
```

按 4 字节取字、低字节优先，在 little-endian 上等价于逐字节 FNV-1a；包长 `0x140000` 是 4 的倍数，无尾部残字。所以 T2 记录的逐字节值有效。

## 4. ELF 取证：未成功（如实记录）

两种方法都试过：

| 方法 | 结果 |
|---|---|
| 在 ELF 中搜索 4 字节小端常量 | 0 命中 |
| 用 capstone（`skipdata=True`）重建 `movz/movk` 立即数 | 0 命中 |

即：**没有证据表明成品 SPL 里存在这个常量**。可能原因（尚未定位）：

- 编译器把比较改写成非常量形式（如拆成两次比较或走内存常量池之外的编码）；
- 补丁后的 direct 路径使该比较位于不可达分支，被优化掉；
- 本地（非 docker）执行路径未传入 `-D`，而宏由别处提供同值定义。

按纪律，这一项记为 **unproven**：checker 返回 5，workflow 打印 `::warning::` 并放行，而不是伪造一个"已证明"。

## 5. CI 证据

```
run 47837878088 @ 99910623  H700 direct SPL build audit  success
  build-inputs: package fnv 0x8e9b1e84, elf hits 0
  UNPROVEN: the built ELF does not expose the toc fnv constant
```

过程中的四次失败全部是我自己引入并逐个修掉的：YAML 块标量缩进被 `TrimStart()` 吃掉（0 job）、`pass` 与 `record = {` 被拼成一行（SyntaxError）、缺失常量被判为 2 而非 3（测试期望不符）、capstone 遇到非指令字节即停止（加 `skipdata`）。

## 6. 仍未闭合

1. FNV 常量为何不在 ELF 中——需要看编译中间产物（`.s`/`.o`）或 `make V=1` 的实际命令行；
2. `spl.config` 在本轮仍为 `spl.config.missing`（workflow 已能容忍，但配置本身未产出）；
3. builder 参数虽已结构化（argv + 输入哈希），但 `-D` 标志集合本身未逐项记录。

## 7. 边界

- 只记录与校验，未改构建产物语义；
- 未上机、未写卡、未启用 DMA；
- 安全门未变。
