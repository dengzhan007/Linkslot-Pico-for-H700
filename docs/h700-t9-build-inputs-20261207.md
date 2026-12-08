# T9：TOC FNV object compare semantics（2026-12-08）

**结论：** 之前把 object 中的 0x6cc4b53f 判成错误常量，是审计器的假阳性。GCC forwprop3 将比较从 32-bit 乘法之后合法地移到乘法之前，并把 expected FNV 常量变换成乘法逆元对应的 preimage。目标代码没有因此改变语义。

## 1. 真实输入和期望值

Direct SPL audit #93 / run 47972966730 的 package FNV：

- BASEOS_TOC_FNV = 0x78a9522d
- decimal 2024362541
- C 源码的 fnv() 返回 u32，每字节执行 (hash ^ byte) * 16777619u，算术按 (2^{32}) 截断。

## 2. GCC pass 证据

Direct SPL audit #101 / run 47975801444 artifact 16128939177 中包含完整 GCC tree pass dumps。

| Pass | GIMPLE compare | 含义 |
|---|---|---|
| 134t.dce3 | hash_73 = _72 * 16777619; if (hash_73 != 2024362541) | 乘法后比较原始 FNV |
| 135t.forwprop3 | hash_73 = _72 * 16777619; if (_72 != 1824830783) | 比较被前移到乘法前，常量同步变换 |

首次改变发生在 135t.forwprop3。它不是随机常量替换，而是对奇数乘数的模 (2^{32}) 逆元变换。

## 3. 数学等价性

FNV prime 为 16777619。它是奇数，因此在模 (2^{32}) 下存在乘法逆元：

~~~text
expected post-multiply FNV = 0x78a9522d
observed pre-multiply value = 0x6cc4b53f
(0x6cc4b53f * 16777619) mod 2^32 = 0x78a9522d
~~~

所以以下两个条件在 32-bit unsigned 运算下等价：

~~~text
(_72 * 16777619) != 0x78a9522d
_72 != 0x6cc4b53f
~~~

#93 的 -O0 assembly 和 original GIMPLE 保留原始 compare；-Os object 使用变换后的 compare，符合上述等价式。

## 4. 审计器修正

旧判据只接受 object compare literal 等于 package FNV，错误地拒绝了合法优化。现在：

- Object decoder 保留严格的 cmp w0, wN 形态，避免把任意 W-register compare 混入对象证据。
- O0 诊断 decoder 另行支持反向 cmp wN, w0，并有对应 fixture。
- fnv_preimage_constant() 计算 expected * inverse(16777619) mod 2^32。
- 只有 observed object compare 等于原始值，或等于该 preimage 且源文件确认 static u32 fnv、乘数 16777619u 和 package guard 时，才接受。
- build-inputs.json 记录 comparison_mode、prime、modular inverse、preimage roundtrip 和 source proof；builder 分别反汇编 object 与最终 SPL ELF，要求两者都包含等价比较。最终 ELF 的 compare 地址/寄存器/常量也写入 manifest，不再依赖可选 Capstone 对 ELF 原始字节扫描。
- `check-h700-binding-manifest.py` 独立复算模逆与 roundtrip，校验 object + final ELF compare；mutation tests 覆盖 direct compare、inverse compare、final ELF proof 缺失与错误常量。

## 5. 当前状态（2026-12-08：已闭合 host/ELF manifest gate）

- H700 direct SPL build audit #111 / run `47980006285` @ `f15b48e7` success；artifact `16131179175`。
- artifact 中 object compare 与最终 SPL ELF compare 均为 `0x6cc4b53f`，comparison mode 为 `pre-multiply-modular-inverse`；`preimage_roundtrip=2024362541` 与 package FNV 完全一致。
- binding manifest recompute、TOC1 binding、ELF audit、artifact hashes 均通过；manifest 为 `reproducible-host`，`installable=false`、`produces_image=false`。
- 旧报告中“最终 SPL 会在 TOC 校验处必然返回 -1”的结论已撤回；这是假阳性的 literal-only compare checker。
- T9 不再需要重复扫描。后续优先回到 T8：direct-SPL memory owner/lifetime、cacheability/permissions 与 2 MiB/4 MiB window blocker。
- 边界：这是 host/ELF 构建证据，不是硅片 handoff、可安装镜像、部署或 payload execution 证明；未上机、未写卡、未执行 payload。
