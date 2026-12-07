# H700 P3 启动契约：memory / handoff / watchdog（2026-12-07）

**范围：** host-only 契约与测试；不产生镜像、不写寄存器、不改变任何硬件门。  
**状态源：** 与 `h700-latest-audit-implementation-plan-20261207.md` §8 P3 对应。

## 1. 单一 memory manifest

`config/h700-boot-memory.json`（schema `h700-boot-memory/v2`）是直启交接涉及区域的唯一清单。每个区域必须声明：

`owner`、`lifetime`、`cacheability`、`permissions`、`source`、`approved`。

| 区域 | 地址来源 | owner | 说明 |
|---|---|---|---|
| `second-stage-window` | `0x50000000`（host loader 测试） | unknown | 容器；未获 DRAM 批准 |
| `bl33-slot` | `0x4a000000` + 32 KiB | bl33-loader | P1 固定 extent |
| `payload-image` | 链接符号 `h700_shim_image_start` | payload | image-relative |
| `payload-stack` | 链接符号 `h700_shim_stack_top` | payload | image-relative |
| `payload-vectors` | 链接符号 `h700_shim_vectors` | payload | image-relative |
| `payload-bss` | 链接符号 `__bss_start` | payload | image-relative |
| `staging` | `0x50200000` | unknown | 4 MiB loader 测试地址，未获批 |
| `descriptor` | `0x50300000` | unknown | IDMAC 描述符区，未获批 |

**校验器：** `tools/check-h700-boot-memory.py`

- 缺字段、`approved != false`、owner 不在白名单 → 拒绝（exit 3）；
- 兄弟区域重叠 → 拒绝（exit 3）；容器内的子区域允许包含关系，但必须落在容器内；
- `bl33-slot` 必须是 `0x4a000000` + `0x8000`；
- 存在 `unknown` owner 或 image-relative 区域 → 输出 `INCOMPLETE`（exit 5），`memory_layout_approved` 恒为 false。

当前结论：**INCOMPLETE**。这是正确结果，不是失败；它阻止把未批准的 DRAM 当作已拥有。

## 2. handoff 状态机

`platform/h700/boot/h700_boot_sequence.{h,c}`（纯 C，无 MMIO、无 cache 指令、无跳转）。

```
IDLE -> PRELOADED -> VERIFIED -> CACHE_READY -> HANDOFF_READY -> HANDED_OFF
             |            |
             |            +--> FALLBACK (hash/CRC)
             +--> FALLBACK (preload 参数/显式回退)
```

规则：

- `preload` 只接受非零字节且仅在 IDLE；其余一律 `H700_REASON_ORDER`，状态不变；
- `verify` 需要 hash 与 CRC 同时通过；任一失败直接进入 `FALLBACK`，不产生半交接；
- `cache_ready` 必须在 `VERIFIED` 之后；
- `handoff_ready` 校验 entry 4 B、VBAR 32 B 对齐；不满足只记录原因、停留在 `CACHE_READY`；
- `commit` 是唯一允许调用方跳转的转移；`can_jump` 仅在 `HANDED_OFF` 为真；
- `commit` 之后拒绝 `fallback`（`H700_REASON_POST_HANDOFF`，状态保持 `HANDED_OFF`），因为核心已归 payload。

测试：`platform/h700/boot/tests/h700_boot_sequence_test.c` 覆盖正常路径、乱序调用、空 preload、hash/CRC 失败回退、对齐失败、提交后拒绝回退。

## 3. watchdog 归属

`config/h700-watchdog-ownership.json`：

- 寄存器契约：`0x030090b0`，restart 值 `0x14af`（与 `h700_watchdog_p0.h` 一致）；
- 阶段：`spl-preload`（0–6000 ms）→ `spl-handoff`（6000–7000 ms）→ `payload`（7000–15000 ms），总预算 15000 ms < 16000 ms timeout；
- reload 周期必须 ≤ 阶段预算的一半；
- 恰好一次 `spl -> payload` 归属转移；fallback owner 为 `stock`，触发方式 `watchdog-reset`；
- `measured` 必须为 `false`：这些是策略预算，不是实机测量。

校验器：`tools/check-h700-watchdog-ownership.py`；阶段间隙、越界 owner、过长 reload、虚假测量均拒绝。

## 4. 恢复与拒绝路径

状态机在 verify 失败时进入 `FALLBACK`，调用方据此走 stock resume/watchdog 复位；提交后不再接受回退，避免“payload 已在运行却由前级改写状态”。capsule generation、native attempt pair、ack 与 stock fallback 的正式流程仍沿用既有更新流测试，P3 不新增伪造 generation 或 RTC/GP/WDT 写操作。

## 5. 验收与边界

已达成（host）：

- 单一 manifest + 机械校验，未知 owner 明确标为 INCOMPLETE；
- 交接顺序、校验、cache 就绪、对齐、提交与回退均有可执行测试；
- watchdog 归属与预算有可机械检查的契约，且 `measured=false` 防止把策略当测量。

未达成（需硬件/后续阶段）：

- 真实 DRAM owner 批准（`memory_layout_approved` 仍 false）；
- 实机 cache maintenance、ERET 后状态、watchdog 实际复位窗口；
- 第二级 payload 的真实加载/执行。

运行：

```
cc -std=c11 -Wall -Wextra -Werror -Iplatform/h700/boot \
   platform/h700/boot/tests/h700_boot_sequence_test.c \
   platform/h700/boot/h700_boot_sequence.c -o /tmp/t && /tmp/t
python3 tools/check-h700-boot-memory.py --manifest config/h700-boot-memory.json   # exit 5 = INCOMPLETE
python3 tools/check-h700-watchdog-ownership.py --contract config/h700-watchdog-ownership.json
python3 scripts/test-h700-p3-contract.py
```

## 6. Watchdog reload 成为提交前置条件（2026-12-07）

`h700_boot_sequence` 新增：

- 状态结构记录 `watchdog_reloads`；
- `h700_boot_seq_watchdog_reload()` 只允许在 IDLE/FALLBACK/HANDED_OFF 之外调用；
- `h700_boot_seq_commit()` 要求至少一次 reload，否则以 `H700_REASON_ORDER` 拒绝且状态不变；
- handoff 之后不再允许 reload（payload 已接管）。

这与 direct SPL 的实际顺序一致：`checkpoint 34` → `writel(0x14af, 0x030090b0)` → stub → ERET。测试覆盖“无 reload 拒绝提交”和“handoff 后拒绝 reload”。

CI：`h700-p3-contract` run `47776061153` @ `04896944`，编译/状态机测试、memory manifest、watchdog 契约与变异测试全部 success。

边界：`measured` 仍为 false，预算仍是策略值；真实复位窗口需要授权采集。

## 7. Direct memory map 扩展（2026-12-07）

`config/h700-boot-memory.json` 新增 `direct_window`（`0x40000000 + 0x10000000`）和三个区域：

| 区域 | 范围 | owner | 来源 |
|---|---|---|---|
| `toc-package` | `0x42e00000 + 0x140000` | `spl` | `vendor-handoff.c:41` |

`dtbo-image`/`dtb-image` 曾被列出，但 direct 路径现已显式跳过这两次复制（只保留 `destination == 0x4a000000` 的 `u-boot` item），因此两个区域从 manifest 移除，不再声明为 direct 写入。

`tools/check-h700-boot-memory.py` 现在按 `container: direct-map` 校验 direct 区域边界；非 direct 区域仍按 second-stage window 校验。

结果：checker 仍返回 `INCOMPLETE`，因为 `dtbo-image`/`dtb-image` 的 owner 未证明，且 payload 区域仍是 image-relative；这是预期 fail-closed，不是批准。

CI：`h700-p3-contract` run `47776531364` @ `8ec13175`，状态机、memory manifest、watchdog 契约与变异测试全部 success。

边界：direct 路径只复制 `u-boot` item，不再写 `0x4a100000`/`0x4a200000`；TOC 中的 dtbo/dtb item 仍可存在，但不被消费。运行 `47777852684` @ `da44e7ea` 的 direct audit 仍为 `verdict=checked`、`vendor_indirect=[]`，`h700-p3-contract` run `47776991854` @ `6c2cb01c` 通过。

## 8. Reset 语义（2026-12-07）

`h700_boot_seq_reset()` 显式模拟一次 power-on reset：

- 无论提交前后，状态都回到 `IDLE`，`entry`/`vbar`/`preload_bytes`/`watchdog_reloads` 清零；
- `resets` 计数保留，用于 host 侧 attempt 观察；
- reset 后不会自动恢复 handoff，也不能直接 `commit`；必须重新 preload/verify/cache/reload。

测试覆盖：提交前 reset、提交后 reset、reset 后重新 preload、reset 后 commit 拒绝。

CI：`h700-p3-contract` run `47779063220` @ `9f839318` success。

边界：这是状态机语义，不是 RTC/GP/WDT 写操作；真实复位后的 stock fallback/attempt pair 仍需结合 update-flow 与硬件采集。

## 9. 静态 stage map（2026-12-07）

`config/h700-stage-map.json` 汇总：

| stage | 范围/偏移 | confidence | 来源 |
|---|---|---|---|
| `boot0-code` | file offset `0x21300` | `unknown` | static trace boundary `90398d86` |
| `spl2` | `0x50000 + 0xc000`，entry `0x50060` | `observed-static` | `tools/audit-h700-stock-spl2.py` |
| `spl` | `0x20060 + 0xb228`，BSS `0x30000 + 0x6c0` | `observed-static` | direct SPL audit baseline `924a8134` |
| `toc-package` | `0x42e00000 + 0x140000` | `observed-source` | `vendor-handoff.c:41` |
| `bl33-slot` | `0x4a000000 + 0x8000` | `observed-static` | `h700-payload-binding.json` |
| `second-stage` | `0x50000000 + 0x200000` | `observed-host-fixture` | second-stage manifest |

`tools/check-h700-stage-map.py` 校验：stage 字段齐全、`approved=false`、load 区域不重叠、entry 4 字节对齐且在 stage 内、file stage 必须有 `file_offset`；任一 `unknown` confidence 使 verdict 为 `incomplete`。

当前结果：`boot0-code` 的运行时地址/范围仍 unknown，因此 checker 返回 `INCOMPLETE`；这是预期 fail-closed。

CI：`h700-p3-contract` run `47780391422` @ `0ebc5fbf`，stage map 检查与变异测试均 success。

## 10. Direct 恢复策略（2026-12-07）

`h700_recovery_policy` 是纯 host 决策模块：

- 初始化时给定 attempt 预算（direct 路径使用 2）；
- `PRE_COMMIT_FAIL` 消耗一次attempt：剩余 >0 → `retry-direct`，耗尽 → `boot-stock`；
- `POST_COMMIT_RESET`：已提交 → `boot-stock`；未提交 → `refuse`；
- `GENERATION_MISMATCH` / `BUDGET_EXHAUSTED` → `boot-stock`；
- `VENDOR_RESUME` 始终 `refuse`：direct 路径没有装载 vendor monitor，RMR resume 不可用；stock fallback 必须是冷启动/复位；
- 提交后任何 `PRE_COMMIT_FAIL` 都被 `refuse`，不允许回滚重试。

测试覆盖 attempt 预算、提交后复位、generation mismatch、预算耗尽、vendor_resume 拒绝、未知事件与空状态。

CI：`h700-p3-contract` run `47780948319` @ `c9b5ce41` 与 run `47781442874` @ `71046451` success。

边界：这是策略模型，不执行复位、不写 capsule attempt 状态；stock fallback 的真实触发仍未被本模块证明。
