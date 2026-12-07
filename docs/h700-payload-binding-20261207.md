# H700 payload binding（2026-12-07）

**目的：** 把 direct-handoff 的 `0x4a000000` / `0x4a001000` 从硬编码地址变成可机械校验的项目 payload 契约，并给出 fail-closed 的 host fixture。

范围：source / host / CI。没有写卡、上电、payload 执行或内存批准。

## 1. 契约

`config/h700-payload-binding.json`：

| 字段 | 值 |
|---|---|
| payload kind | `h700-bl33-shim` |
| slot | `0x4a000000` + `0x8000` |
| entry | `0x4a000000`（`h700_shim_bl33_entry`） |
| VBAR | `0x4a001000`（`h700_shim_vectors`） |
| vector bytes | 32 |
| TOC item | `u-boot` |
| package bytes | `0x140000` |
| item offset alignment | 4 |
| second stage | `0x50000000` + `0x200000` |
| `memory_layout_approved` | `false` |

`0x4a000000` 处是 A32 入口分支，`+0x1000` 是 8 槽向量表；32 KiB 槽不得放宽。

## 2. 检查器

`tools/h700-payload-binding.py` 对 raw、ELF 和 TOC fixture 做以下检查：

- raw 必须恰好 32,768 B；记录 SHA-256；
- ELF32/AArch32 的 `entry` 必须是 `0x4a000000`；
- 符号 `h700_shim_bl33_entry` 必须等于 entry，`h700_shim_vectors` 必须等于 `0x4a001000`；
- `0x4a001000` 起 8 个 32-bit 槽必须是 B/BL 或 `ldr pc` 形式；
- package 必须是 `0x140000` B，item count 1..64，总长度字段一致；
- 恰好一个 `u-boot` item，offset 4 字节对齐、size 等于 raw 长度、offset+size 在包内；
- item 字节的 SHA-256 必须等于 raw SHA-256；item 之间不得重叠；
- second-stage base 必须不低于 `0x4a008000`；
- 输出 manifest 恒为 `memory_layout_approved=false`、`installable=false`、`produces_image=false`。

退出码：0 通过；4 raw/ELF/向量/slot 类错误；5 TOC/package/item 类错误。

`tools/h700-payload-package.py` 生成 host TOC fixture：`+0x20` count、`+0x24` 总长、`+0x40` 起 368 B/item，item 名称 64 B，`+0x40/+0x44` 为 offset/size。它不含 vendor 头、monitor item 或校验和，不是可启动 TOC1。

## 3. 变异测试

`scripts/test-h700-payload-binding.py` 覆盖：

- 合法绑定；
- raw 尺寸错误；
- 向量槽不是分支；
- item 缺失；
- item 重复；
- package 截断；
- item size 字段错误；
- item 字节与 raw SHA 不一致；
- second-stage 与 32 KiB 槽重叠。

全部用例在本地与 CI 通过。

## 4. CI 证据

run `47773650414` @ `f4d19c21`，workflow `h700-payload-binding`：

- job `mutations`：success；
- job `bind-real-payload`：success（clang 构建真实 `h700-shim` BL33，打包为 `u-boot` item，binding 检查通过）；
- artifact `h700-payload-binding`：`binding.json`、`shim.bin`、`shim.elf`、`toc-fixture.bin`。

## 5. 边界与未闭合

- 已经用 **stock TOC1 包** 做项目 payload 替换并通过 binding 检查（见 §6）；但这仍不生成可刷写 capsule。
- 替换后的包保留 stock vendor header/monitor item 布局，项目 payload 只占据 `u-boot` item；包级 FNV 由 direct build 在输入包上重新计算，不在本工具内声明兼容性。- 检查证明项目 payload 的 entry/vector/尺寸/SHA 与 item 绑定一致；不证明 DRAM owner、watchdog recovery 或硅片可执行。
- FDT stamp 是否在 direct 路径保留仍未定案，属于 P2 剩余决策。
- 硬件门保持：

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
payload_execution_authorized = false
DMA                          = disabled
```

## 6. Stock TOC1 替换（2026-12-07）

`tools/h700-toc-replace-item.py` 在 stock `toc1-package.bin` 中找到唯一的 `u-boot` item，保持其 offset，写入项目 `shim.bin` 并更新 size；写入前检查新 extent 不超出包且不与其他 item 重叠。输出 `replace.json` 记录旧/新包 SHA、offset、size。

run `47774957716` @ `d38ae483`（workflow `h700-payload-binding`）：

- `mutations` 与 `bind-real-payload` 均 success；artifact `h700-payload-binding` 698 KB；
- CI 从 reports 分支取 stock `toc1-package.bin`，替换 `u-boot` item 后再次运行 binding 检查通过；
- 产物包含 `toc-project.bin`、`replace.json`、`binding-stock.json`。

边界：这是 host 包重写，不写卡、不构建 capsule；stock monitor item 仍在包内，但 direct 路径不会复制它。

## 7. FDT stamp 决策

direct 路径**不执行** vendor 的 `baseos_stamp_fdt()`：该 FDT 位于 `0x4a200000`，属于 stock U-Boot/monitor 消费链；项目 32 KiB shim 当前不读取它，提前写入只会增加未验证的内存写。payload 身份/generation 由 binding manifest（raw SHA、item offset/size、pin）承担，而不是 vendor FDT tag。若 B 阶段 runtime 需要设备树，再以独立契约引入，并重新评估写入时机与 owner。
