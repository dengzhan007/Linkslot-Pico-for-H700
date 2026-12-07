# P3b：stage 属性与 owner（2026-12-07）

**结论：** `config/h700-stage-map.json` 已为每个 stage 补齐 `owner / lifetime / cacheability / permissions`，并由校验器强制检查取值；无证据的字段保持 `unknown`，整体判定仍为 **incomplete**。

## 1. 变更

**stage map（schema v2）**，六个 stage 各增四项：

| stage | owner | lifetime | cacheability | permissions |
|---|---|---|---|---|
| boot0-code | unknown | boot | unknown | unknown |
| spl2 | spl | boot | unknown | unknown |
| spl | spl | boot | unknown | unknown |
| toc-package | spl | boot | unknown | unknown |
| bl33-slot | unknown | boot | unknown | unknown |
| second-stage | payload | payload | unknown | unknown |

`approved` 全部保持 `false`，`memory_layout_approved` 保持 `false`。

**校验器（`tools/check-h700-stage-map.py`）**新增：

- `REQUIRED` 增加上述四字段；
- 取值集合：`OWNERS={bl33-loader,payload,spl,unknown}`、`LIFETIMES={boot,payload,persistent}`、`CACHEABILITY={mmu-off,cached,device,unknown}`、`PERMISSIONS={rwx,rw,rx,r,unknown}`；
- 任一字段为 `unknown` → 判定保持 `incomplete`（与 confidence 同等对待）。

## 2. 为什么大多数仍是 unknown

- 两张 `cacheability`/`permissions` 没有任何页表或 MPU 配置证据（shim 全程 MMU 关闭），不能填 `mmu-off` 之外的确定值；
- `bl33-slot` 的 owner 尚未证明（P1 硬门），带 `bl33-loader` 会变成未经证实的声明；
- `boot0-code` 只有文件偏移，运行时区间仍为 `unknown`。

填 `unknown` 是**记录缺口**，不是省事：它让校验器输出 `incomplete`，阻止把地图当成布局批准。

## 3. 测试与 CI

- `scripts/test-h700-stage-map.py` 的"全观测"用例补填新字段后通过；
- 新增/保留的负向用例仍生效：approved、overlap、entry 越界、缺 source、confidence 非法、file stage 缺 offset。

```
run 47815454967 @ d501bd8f  H700 P3 boot contract  success
```

## 4. 剩余（P3b 未闭合部分）

- `boot0-code` 的运行时区间（需要更早阶段的证据）；
- second-stage / staging / descriptor 区域的 owner 与 cacheability；
- 上述两项闭合前，`H700_MEMORY_LAYOUT_APPROVED` 保持 `false`，不做 canary。
