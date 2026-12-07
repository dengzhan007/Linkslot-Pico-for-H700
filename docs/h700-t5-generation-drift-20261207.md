# T5：generation 漂移的解释链（2026-12-07）

**结论：** 漂移未完全定位，但已从"原因不明"收缩到**一类具体输入**：`image`、`boot0`、PIN 三者已用哈希排除，剩下的只能是 `policy` JSON 或 `inputs` 源字节。同时证明两次构建并非同环境（loader/firmware 不同），因此"同 pin 就该同 generation"这个前提本身不成立。

## 1. 计算规则（源码级）

`experiments/h700-boot-speed/native/build.py`：

```python
generation = hashlib.sha256(
    json.dumps(policy, sort_keys=True).encode()
    + bytes.fromhex(sha(image))
    + bytes.fromhex(PIN)
    + source_boot0
    + b"".join(path.read_bytes() for path in inputs)
).digest()
```

五类输入：`policy`、payload `image`、源码 PIN、`inventory/boot0.bin`、以及 `inputs` 列表中的全部源文件（含 `build.py` 自身）。

**这意味着：generation 是构建环境的函数，不是产品的跨环境稳定身份。** 只要 toolchain 改变导致派生字段变化，generation 就会变。

## 2. 逐项排除（哈希证据）

部署侧数据来自 `rg34xx-native-generation-provenance.md`（run 45301188593）；重建侧来自本次下载的 artifact `16030495236`（run 47751287753 / `8d1daf86`）。

| 输入 | 部署复现 | 重建 | 结论 |
|---|---|---|---|
| PIN | `cbe253a4…` | `cbe253a4…` | **相同** |
| `image` | `d71e5bd8…6fc3` (8,556,544 B) | `d71e5bd8…6fc3` | **完全相同** |
| `boot0` | `b6edbf39…049b` | `b6edbf39…049b` | **完全相同** |
| generation | `022f0d88…` | `4056a2de…` | 不同 |

同 pin、同 image、同 boot0，generation 仍不同 ⇒ 差异必在 `policy` 或 `inputs`。

## 3. 两次构建确实不同环境（旁证）

| 产物 | 部署复现 | 重建 |
|---|---|---|
| A32 loader | `48b2a837…8590` | `1067b58b…dc82` |
| native firmware | `dc9dc3ae…28e9` | `dfbfd9fa…130b` |

loader 与 firmware 不在 generation 公式里，但它们由同一份源码编译而来却字节不同，直接证明**编译器/链接器环境不同**。既然 `policy` 里含 `early_display_tables`、`kernel_dtb_sha256` 等派生字段，环境差异完全可能改变 `policy` 的序列化字节。

## 4. 能确认 / 不能确认

**能确认：**

- generation 的完整计算式与五类输入（源码行号可查）；
- `image`、`boot0`、PIN 三项不是漂移来源（哈希相同）；
- 两次构建的 loader/firmware 不同，说明构建环境不同；
- 因此"同一 pin 必然复现同一 generation"不成立。

**不能确认：**

- 具体是 `policy` 的哪一个字段，或 `inputs` 中哪一个文件发生了字节变化；
- 需要把两次构建的 `policy` JSON 与 `inputs` 清单逐项导出后做差分。这需要 pinned tree、prepared bundle 与两次构建的完整输入集，属 H1，本轮未做。

## 5. 对 P4 契约的影响

`config/h700-generation-provenance.json` 的 `drift_status` 从 `unexplained` 改为 `narrowed`，并附 `analysis` 说明已排除项。两个 generation 值**不改**，CI 仍断言"值不同"（exit 3），因此"把记录改成相等来消绿灯"这条路依旧走不通。

`deployment_approved` / `regeneration_approved` 保持 `false`。

## 6. 下一步（若要闭合 T5）

1. 在重建 workflow 中额外导出 `policy.json`（`json.dumps(policy, sort_keys=True)` 的字节）与 `inputs` 清单（路径 + sha256）；
2. 对部署复现执行同样导出；
3. 逐字段 diff，得到唯一差异字段；
4. 若差异来自 toolchain，则结论是"generation 必须把 toolchain 纳入 pin 才能跨环境复现"——这是契约层面的结论，不是构建瑕疵。

## 7. 边界

- 只读：下载 artifact、读文档与源码；未重生成、未部署、未上机；
- 未修改任何 generation 值。
