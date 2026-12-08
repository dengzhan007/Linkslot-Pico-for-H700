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
- build-inputs.json 记录 comparison_mode、prime、modular inverse、preimage roundtrip 和 source proof；ELF 常量扫描同时检查原始值与 preimage。
- 单元测试验证 0x6cc4b53f 与 0x78a9522d 的模运算等价。

## 5. 当前状态与下一步

- Run #101 的 fail-closed 是 literal-only audit failure，不是已证明的 GCC miscompile，也不是设备启动失败证据。
- Semantic checker 和 regression tests 已更新；最新 direct SPL audit run #102 待验证。通过后继续检查 SPL 其余链接/manifest 约束，不把单一 compare 通过等同于硬件资格。
- 旧报告中“最终 SPL 会在 TOC 校验处必然返回 -1”的结论撤回。
- 未上机、未写卡、未执行 payload、未启用 DMA；所有硬件/内存安全门保持关闭。
