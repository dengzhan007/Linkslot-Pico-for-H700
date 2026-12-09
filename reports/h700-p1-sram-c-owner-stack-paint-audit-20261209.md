# H700 SRAM-C ownership / alias / mux / stack-paint feasibility audit（2026-12-09）

**最终 verdict：`NO_SAFE_PAINT_RANGE_PROVEN`。**

只读审计：未修改源码、构建脚本、workflow 或主分支；未构建；未写卡、未访问 MMIO、未执行固件/payload、未操作设备。全部结论来自仓库文档、pinned 二进制、production ELF/map 的静态解析，以及独立的 32-bit/ADRP 地址引用扫描。

审计基线：

- `porting/linkslot-1.0.45-feasibility` @ `e91f075e8b7ed8ad16336c631a244e3f836df5ab`（含 `0fc1a543` 记录 H616 SRAM-C mux/alias 风险、`f70bc17c` journal caveat）。
- `reports` @ `e14a559f9aecd20796d987983c29d006065deb2b`。
- production SPL 产物（artifact `16245436707`，run `48220501916`）：raw `808c15da…0b53c999`（49,152 B）、ELF `bf36cf9e…d64436d1`（916,416 B）、map `c025fcf5…3b42c54f`（261,104 B）。
- 设备捕获（reports 分支）：`boot0-primary.bin` `bf886995745a0eb9…`（131,072 B）、`monitor.bin`（vendor BL31，107,216 B）`676bc0206e3c9a7f…`、`u-boot.bin`（vendor BL33，1 MiB）。
- 外部资料：H616 User Manual v1.0 §3.1/§3.5（仓库转述）、U-Boot v2026.10 `5508406582f6f7120dce0c4b3059819a41788db2` 的 `sun50i-h616.dtsi`、上游 Linux H616 SRAM 补丁系列（2026-03-24，仓库转述）。

---

## 0. 结论摘要

| 审计项 | 结论 |
|---|---|
| H700 与 H616 SRAM-C 映射的直接证据 | **不存在**。仓库仅有 H616 DTSI/UM 与 `MACH_SUN50I_H616` 软件复用；H700 专属 TRM/DTS SRAM 节点未入库 |
| SRAM-C mux 由哪个阶段切换 | **未知**。捕获链中没有任何阶段被观察到写 SRAM-C mux |
| mux 寄存器与位域 | **未知**。H700 文档缺失；H616 UM 的 SRAM-C 借用描述未给出仓库可定位的寄存器/位域 |
| 整个 SPL 期间持续可访问 | **未证明** |
| 潜在访问者 | BootROM（未知）、Boot0（trampoline/saved-state/stack）、SPL、vendor BL31（standby 镜像 + 栈）、VE/DE（别名）、DMA（未启动但归属未知）、secure world（未知） |
| 可批准 paint 的区间 | **无** |
| stack paint / canary 可行性 | **不可行**（5 项前提全部未闭合） |

---

## 1. H700 与 H616：证据差异

### 1.1 仓库内可用的映射证据（全部是 H616 或软件配置）

| 证据 | 内容 | 性质 |
|---|---|---|
| `scripts/audit-m1-spl-sram-layout.py` | `sram_start=0x28000, sram_bytes=0x30000`，来源是 `sun50i-h616.dtsi` 的 `sram_c: sram@28000 { reg = <0x00028000 0x30000>; }`；`init_ram 0x20000+0x8000` 恰与 SRAM-C 相接 | H616 参考几何 |
| U-Boot Kconfig | `default 0x20000 if SUN50I_GEN_H6`、`default 0x52a00 if MACH_SUN50I_H616` | 软件默认值 |
| defconfig | `CONFIG_DEFAULT_DEVICE_TREE="allwinner/sun50i-h700-anbernic-rg35xx-2024"`，但 `MACH_SUN50I_H616=y` | H700 板级以 H616 机器类型构建 |
| `docs/h700-spl-runtime-memory-20261208.md` §SRAM-C | 明确写“useful address geometry, not a verified H700 silicon ownership map”；“No adjacent SRAM-C bytes are approved for stack guard, canary, paint or scratch” | 仓库自身的限制声明 |
| `docs/h700-p1-spl-early-stack-bound-20261209.md` L263–265 | 同一限制的复述 | 同上 |

`MACH_SUN50I_H616`、H616 DTSI、`CONFIG_SPL_STACK=0x52a00` 都是**软件选择**，不能作为 H700 硅片映射或 mux 状态的证据。审计未发现任何 H700 专属 SRAM-C 节点、H700 TRM 页、或 H700 mux 位域定义。

### 1.2 唯一的 H700 实机侧证据（间接、范围有限）

- 设备 stock 启动链能够运行：vendor 系统在 RG34XX H700 上启动（P0 运行样本），说明 `boot0-primary.bin` 中的 Boot0 代码路径在该硬件上曾实际执行；其对 `0x50000`/`0x52000`/`0x57000` 的使用因此是“曾可访问”的经验证据，而非寄存器级证明。
- v2 诊断 SPL 在实机执行到 checkpoint31（`INDEX.md` 记录），证明 SPL 映像区与其实际触达的栈地址在 H700 上 CPU 可访问。该次运行的栈高水位未知，不能外推到 1,248 B 路径末端 `0x503e0`，更不能外推到 `[0x50044,0x503e0)`。
- 以上都不证明 mux 归属、别名方向、secure 归属或其他 master 不访问。

**判定：H700 SRAM-C 硬件映射无直接证据；不得据 H616 推断“硬件完全相同”。**

---

## 2. SRAM-C mux / clock / bus-gating 证据链

| 待证事项 | 现有证据 | 强度 |
|---|---|---|
| SRAM-C 区间 `[0x28000,0x58000)` | H616 DTSI 节点 + 仓库 checker；SPL 自身在该区间放置 rodata/BSS/栈（见 §3） | 地址几何成立；H700 归属未证 |
| SRAM-C 与 VE/DE 共享（别名） | H616 UM v1.0 §3.1/§3.5：SRAM C 从 VE 借用 128 KiB、从 DE 借用 64 KiB，仅在特殊场景切换给系统使用（仓库转述） | H616 参考；H700 未证 |
| CPU 访问可能无效 | 上游 Linux H616 SRAM 补丁（2026-03-24）：VE/DE 别名，CPU 访问被禁用时读写可能不生效（仓库转述） | H616 参考；H700 未证 |
| mux 寄存器与位域 | **未定位**。仓库无 H700 SRAMC mux 寄存器定义；H616 UM 的对应寄存器页未被引用到具体 offset/bit | 缺口 |
| 复位默认 mux 指向 CPU | 无直接证据。仅存在“U-Boot H616 把 SPL 栈默认放在 0x52a00”的设计假设 | 假设，非证据 |
| Boot0 是否设置 mux | 未发现。Boot0 内 SYS_CFG 相关引用只有 `0x03000024`（VER_REG 读）、`0x030090b4`（WDT）、`0x03000138`（GP0x 数据）；无 SRAMC mux 写 | 静态扫描（有假阴性可能） |
| SPL 是否设置 mux | 未发现。SPL 对 `[0x03000000,0x03100000)` 的 ADRP 引用为 **0**；唯一相关访问是 AArch32 RMR hook 读 `0x03000024`（SYS_CFG VER_REG，用于 SoC variant 选择），不是 SRAM-C mux | ADRP 扫描 + 既有解码 |
| BL31 是否改变 mux | 未发现 SRAMC mux 写。monitor 的三处 `0x03000000` 构造只写 SYS_CFG `+0/+4`；其安全写入是 SMC/SPC 与 `DMA_SEC=0x03002020`，不含 SRAM-C mux | 既有审计（`docs/h700-bl33-memory-ownership.md` L1318–1326） |
| 整个 SPL 执行期间持续可访问 | **未证明**。无 mux 状态快照、无 gating/clock 证据、无 secure 归属证据；VE/DE 是否 idle 未知 | 缺口 |

**结论：** “谁把 SRAM-C 切给 CPU/system”在捕获链中**没有任何寄存器级证据**。可能是 BootROM/复位默认，也可能是厂商固件在未捕获阶段完成；无论哪种，SPL 自身既未设置也未校验该状态。

---

## 3. 访问者清单（SRAM-C 及相关区间）

### 3.1 SPL（production ELF，静态解析）

- 映像：`.text [0x20060,0x2a248)`、`.rodata` 起 `0x2a248`、`.data` 至 `0x2b288`、`.bss [0x30000,0x306c0)`。其中 `[0x28000,0x2b288)` 与 `[0x30000,0x306c0)` 落在 SRAM-C 内。
- 初始 SP：`movz` 立即数 `0x52a00`（`0x23fc8` 字面量，crt0）；`board_init_f_alloc_reserve @ 0x250d8` 减 `0x2138` 并 16 B 对齐 → `0x508c0`。
- 栈/GD/malloc：栈自 `0x508c0` 向下；GD `[0x508c0,0x50a00)`；early malloc-f `[0x50a00,0x52a00)`。已知最高栈路径 1,248 B → 最低 SP `0x503e0`。
- 对 `[0x28000,0x58000)` 的 ADRP 引用：**170 处**，全部落在 `0x2a000/0x2b000/0x30000` 页（rodata、字符串、BSS、`fel_stash @ 0x2b110`）；**没有**任何指向 `0x5xxxx` 的引用（栈地址全部由立即数/算术生成）。
- 对 `[0x03000000,0x03100000)` 的 ADRP 引用：**0**（VER_REG 读由 AArch32 `movw/movt` 构造）。

### 3.2 Boot0（`boot0-primary.bin`，base `0x20000`）

| 地址/常量 | 证据 | 阶段 |
|---|---|---|
| `0x20490 = 0x00057000` | 对齐字面量；对应 “sets SP from literal 0x57000”（outer selector audit §2） | outer entry，Boot0 栈顶 |
| `0x20494 = 0x00050000` | 对齐字面量；`LDR pc,[pc,#4]` 转移目标 | outer selector 成功分支 |
| trampoline `[0x50000,0x50044)` | 0x44 B 从 `0x20840` 复制，执行后跳 `0x20000` | Boot0 写+执行，SPL 前消费 |
| saved-state `[0x52000,0x52048)` | 0x48 B 从 `0x20498` 复制 | Boot0 写；SPL early malloc 之后顺序复用 |
| `0x52a00` | 字面量位于 VA `0x35b40`（SPL2 组件内） | stock SPL2 初始栈顶 |
| SYS_CFG 访问 | `0x03000024`（VER_REG 读）、`0x030090b4`（WDT）、`0x03000138`（未定位，非 SRAMC mux） | 未见 SRAM-C mux 写 |
| `0x52000`/`0x508c0` | 无对齐字面量（由 `movw/movt`/算术构造） | — |

`boot0-secondary.bin`（独立 secondary Boot0，SHA `5F143679…`）中上述字面量均为 0，说明它与 primary outer 容器不是同一份映像；对 SRAM-C 的访问未在该文件内独立复现，属未知项。

### 3.3 vendor BL31（`monitor.bin`，107,216 B）

- standby 映像 `[0x4800c220,0x48015630)` 复制 0x9410 B 到 SRAM `0x20000` → `[0x20000,0x29410)`，其中 `[0x28000,0x29410)` 落在 SRAM-C。
- 重定位后引用：TWI lookup `0x28628`、context 指针 `0x28668`（源 `0x48014848/0x48014888`）。
- 栈顶字面量 `0x57ff0`（`0x48014098`、`0x480140b0`，重定位后约 `0x27e78/0x27e90`），即 standby helper 以 `0x57ff0` 为栈顶向下使用，**覆盖 `[0x52a00,0x57ff0)` 的一部分**。
- 安全写入：`DMA_SEC=0x03002020 = 0xfff`；SMC `0x03007000`、SPC `0x03008000` 为 Secure-only。未见 SRAM-C mux 写。
- 该路径属 vendor-BL31/standby profile；当前 direct-SPL 不启动 BL31，但它是 `[0x52a00,0x58000)` 的历史 owner。

### 3.4 其他访问者

| 访问者 | 范围/阶段 | 证据 | 未知 |
|---|---|---|---|
| BootROM | `[0x20000,…)` 加载 Boot0；自身栈/工作区未知 | 仅加载语义 | 是否使用 SRAM-C、是否配置 mux |
| inner Boot0 / SPL2 | 执行于 `0x20000+`，SPL2 初始 SP `0x52a00` | outer selector audit | 选中哪一支未观测 |
| vendor BL33（`u-boot.bin`，1 MiB） | 载入 `[0x4a000000,…)`；无 SRAM-C 引用证据 | 字面量扫描无有效引用 | 其 secure 侧/驱动是否访问 SRAM-C |
| VE | H616 UM：SRAM-C 借用 128 KiB 给 VE | H616 参考 | H700 是否相同、VE 是否 idle |
| DE | H616 UM：借用 64 KiB 给 DE | H616 参考 | 同上 |
| DMA | `DMA_SEC` 默认 0（全 Secure）；SPL 未启动 DMA | 既有审计 | 通道归属、是否有 outstanding transaction |
| secure world | 未知 | 无 TZASC/SPC 配置证据 | SRAM-C 是否被 secure 保留 |
| CPU1–CPU3 | 预期 held-reset | H616 默认 + 候选无释放路径 | H700 等价性、live 状态 |

---

## 4. 地址区间 ownership 表

| 区间 | 大小 | 当前/历史 owner | 证据 | 状态 |
|---|---:|---|---|---|
| `[0x50000,0x50044)` | 68 B | Boot0 trampoline（写+执行），SPL 前消费 | outer selector audit；SPL 无 `0x5xxxx` 的 ADRP/字面量引用 | 顺序复用成立；**非并发空闲证明**；不批准 paint |
| `[0x50044,0x503e0)` | 924 B | 无已知写者 | SPL 最低 SP `0x503e0`，静态路径不触达；无其他阶段引用 | 候选 guard；**未证明可写** |
| `[0x503e0,0x508c0)` | 1,248 B | SPL 栈（最坏路径） | production ELF 路径和 | 活动；禁止 paint |
| `[0x508c0,0x50a00)` | 320 B | SPL early GD | `alloc_reserve/init_reserve` | 活动；禁止 paint |
| `[0x50a00,0x52a00)` | 8 KiB | SPL early malloc-f；含已消费的 Boot0 saved-state `[0x52000,0x52048)` | config/ELF；allocator `malloc_base` | 保留；禁止 paint |
| `[0x52a00,0x57000)` | 17.5 KiB（0x4600） | SPL 初始 SP 之上；Boot0 栈下方；BL31 standby 栈范围 | `0x52a00` 立即数；Boot0 SP `0x57000`；BL31 `0x57ff0` | 未知；禁止 paint |
| `[0x57000,0x58000)` | 4 KiB | Boot0 栈顶附近；BL31 栈顶 `0x57ff0` | 字面量 | 未知；禁止 paint |
| `[0x28000,0x2b288)` | 0x3288 B | SPL rodata/data（`fel_stash @ 0x2b110`） | map/ELF | 活动；禁止 paint |
| `[0x30000,0x306c0)` | 1.7 KiB | SPL BSS | map/ELF | 活动；禁止 paint |

**owner/lifetime 结论：** 只有 `[0x50000,0x50044)` 与 `[0x52000,0x52048)` 具备“前阶段已消费”的顺序复用证据；二者都不是“可写空闲区”的硬件证明，且都不在栈测量所需区间内。

---

## 5. stack paint / canary 可行性（5 项前提）

| 前提 | 现状 | 判定 |
|---|---|---|
| 1. H700 地址映射证明 | 仅 H616 参考 + 软件默认；无 H700 TRM/DTS | **未满足** |
| 2. SRAM-C 当前 mux 状态 | 无寄存器快照、无代码设置证据、位域未知 | **未满足** |
| 3. CPU 可访问性 | 仅对“实际执行过的地址”有经验证据；`[0x50044,0x503e0)` 从未触达 | **未满足（目标区间）** |
| 4. 其他 master 不并发覆盖 | VE/DE 别名、DMA、secure world、BootROM 均未知 | **未满足** |
| 5. 不覆盖 Boot0/SPL 活跃对象 | 静态上可选取 `[0x50044,0x503e0)`，但依赖 1–4 | 仅条件满足 |

若在 mux 未定、别名存在的情况下向 `[0x50044,0x503e0)` 写入 paint：

- 写可能被静默丢弃（CPU 访问被禁用）→ 测量结果“未被改写”会被误读为“栈未触达”；
- 写可能落到 VE/DE 的借用 SRAM → 污染显示/视频单元状态；
- 其他 master 的写入会被误判为“栈高水位”。

**因此：`NO_SAFE_PAINT_RANGE_PROVEN`。不批准任何 canary/paint 区间。**

---

## 6. 诊断方案（仅设计，不实现）

仅作为“若后续拿到 H700 证据”时的受控方案；当前**不授权实现、不授权构建**。

1. **构建形态**：独立诊断构建（专用 defconfig/Kconfig 符号 + 独立 image hash），绝不进入 production 镜像；诊断代码与生产 SPL 的 ELF 必须可区分。
2. **paint 阶段**：AArch64 crt0 完成 `board_init_f_alloc_reserve`、SP 落到 `0x508c0` 之后，`baseos_early_mmc` 入口之前。此时栈深最小，目标区间完全低于 SP。
3. **paint 区间**：`[0x50044,0x508c0)` 全段（不只是 924 B），以便同时观察 1,248 B 路径是否越界；写入前必须再次确认区间 1–4 已证明。
4. **scan 阶段**：最深路径末端，即 `baseos_vendor_handoff` 调用 `baseos_direct_handoff` 之前；以及在 WFI 之前各做一次，取最低被改写地址。
5. **不扩大栈深**：scan/paint 用独立汇编叶函数，无局部变量、无 `printf`、无 `bl`（UART 输出在结果落入 `.data` 后、栈恢复再执行）；固定寄存器集合，禁用编译器插桩。
6. **区分真实栈与其他写入**：每个 8 B 粒度交替写两种模式（如 `0xA5A5…`/`0x5A5A…`），scan 从 `0x508c0` 向下寻找第一个非模式粒度；要求改写区连续递减、边界值呈“部分覆盖”形态；非连续或随机值标记为 other-writer。多次不同模式运行交叉验证。
7. **证据边界**：paint 只能给出“该次运行、该构建、该 mux 状态下”的高水位；不能证明 mux 归属、不能证明其他 master 不存在、不能替代 silicon 高水位。

---

## 7. 可批准 / 不可批准区间

- **可批准用于 paint/canary：无。**
- 可确认“顺序复用”（不等于可写）：`[0x50000,0x50044)`、`[0x52000,0x52048)`。
- 明确禁止：`[0x503e0,0x508c0)`、`[0x508c0,0x50a00)`、`[0x50a00,0x52a00)`、`[0x28000,0x2b288)`、`[0x30000,0x306c0)`。
- 待证候选：`[0x50044,0x503e0)`（924 B）——在 mux/别名/其他 master 证据闭合前保持 **blocked**。

---

## 8. 最终 verdict

```
H700_SRAMC_MAP_PROVEN              = false
H700_SRAMC_MUX_STATE_PROVEN        = false
SRAMC_CONTINUOUS_CPU_ACCESS_PROVEN = false
SRAMC_EXCLUSIVE_OWNER_PROVEN       = false
OTHER_MASTER_QUIESCENCE_PROVEN     = false
SAFE_PAINT_RANGE_PROVEN            = false
STACK_PAINT_AUTHORIZED             = false
VERDICT                            = NO_SAFE_PAINT_RANGE_PROVEN
```

关闭该 verdict 所需的最小证据集（host-only，按序）：

1. H700 专属 TRM/寄存器手册中的 SRAM-C mux 寄存器、位域、复位值，或可信 H700 DTS/驱动中的等价描述；
2. 该 mux 在 BootROM→Boot0→SPL→BL31 各阶段的写入/保持证据（静态或可信捕获）；
3. VE/DE 在 SPL 执行窗口内的 reset/idle 状态，或“SRAM-C 不被 VE/DE 借用”的 H700 证据；
4. secure 归属（TZASC/SPC/SMC）与 DMA/其他 bus master 的 quiescence 证据；
5. 上述成立后，才可评审 §6 的诊断构建。

在 1–4 闭合前，`[0x50044,0x503e0)` 只能作为“未使用地址几何”，不得写入、不得 canary、不得作为 guard。

---

## 9. 引用

- 仓库文档：`docs/h700-spl-runtime-memory-20261208.md`（§SRAM-C reference limitation，L49–L51）；`docs/h700-p1-spl-early-stack-bound-20261209.md`（L263–265）；`docs/h700-p1-memory-owner-breakdown-20261208.md`（§2/§3 actor inventory）；`docs/rg34xx-primary-boot0-outer-selector-audit-20261129.md`（§2、§3）；`docs/h700-a53-single-core-startup-audit.md` L158–160（`0x03000024` = SYS_CFG VER_REG）；`docs/h700-bl33-memory-ownership.md` L1019–1040（standby 重定位到 0x20000/0x28668）与 L1318–1326（SYS_CFG +0/+4）；`docs/journal/2026-12-09.md`（H616 SRAM-C 风险条目）。
- 提交：`e91f075e`（审计任务）、`0fc1a543`、`f70bc17c`、`2309fe5d`；`reports` `e14a559f`。
- 产物：artifact `16245436707`（run `48220501916`）；`boot0-primary.bin` `bf886995745a0eb9…`；`monitor.bin` `676bc0206e3c9a7f…`。
- 外部：H616 User Manual v1.0 §3.1/§3.5（SRAM C 借用 VE 128 KiB / DE 64 KiB，特殊场景切系统）；U-Boot v2026.10 `5508406…` `dts/upstream/src/arm64/allwinner/sun50i-h616.dtsi`（`sram_c` `[0x28000,0x58000)`）；上游 Linux H616 SRAM 补丁系列（2026-03-24，别名/访问失效说明）。
- 方法：独立的 aligned-word 常量扫描与 AArch64 ADRP+ADD/LDR 解码扫描（脚本 `tools/scan-words.ps1`、`tools/scan-adrp.ps1`），仅用于定位候选引用；命中需指令上下文解释，不作为数据流证明。

## 10. 限制

- 二进制扫描是静态字面量/ADRP 启发式，覆盖不到通过表、计算地址或加载后重定位构造的访问；Boot0 为 ARM32，未做完整指令级 CFG。
- `u-boot.bin`（1 MiB vendor BL33）的字面量命中多为数据噪声，未作为访问证据。
- 未在 H700 上做任何寄存器读取；不存在 mux 状态快照。
- 本文不构成硬件所有权、cacheability、权限或安全属性结论。

---

## 2026-12-09 correction: matched BL31 SYS_CFG selector writes (supersedes one §2 row)

A later, instruction-level callgraph trace of the same pinned vendor BL31 found three SYS_CFG write sequences at `0x03000000` / `0x03000004`:

- Set: `0x03000000 <- 1`, `0x03000004 <- 0x01000000` at `0x480018b4–0x480018cc`, called from function `0x48002878`; its top-level consumer/lifecycle remains unresolved.
- Clear: both words set to zero at `0x480018e4–0x480018ec`, called from function `0x480026c4`; its top-level consumer/lifecycle remains unresolved.
- Second set: same set values at `0x48001c20–0x48001c30`, reached through registered `arm_svc` SMC FID `0x8000ff14`. The matched BL33 client is in the normal post-relocation initcall path, but invocation is conditional on mutable U-Boot globals, initcall success and BL31 status checks; no runtime invocation or MMIO readback was observed.

This **supersedes the §2 row stating “BL31 是否改变 mux：未发现 SRAMC mux 写”**. The corrected statement is: BL31 does write SYS_CFG `+0/+4`; under the H616/A64 reference mapping those values are consistent with selecting CPU ownership (bit0=1 and bit24=1), but H700-specific register semantics are not established. The first set/clear pair's lifecycle is unknown; the second set is a conditional normal-cold-boot candidate, not an observed write.

The correction does not change the verdict. Direct-SPL bypasses the BL31 path; it must treat selector state as unknown. Even if the H616 reference polarity applies, no evidence establishes H700 equivalence, that the relevant path executes on every cold boot, DE/VE bus-gate/clock state, secure attribution, other-master quiescence, or exclusive owner/lifetime. `H700_SRAMC_MUX_STATE_PROVEN=false`, `SRAMC_EXCLUSIVE_OWNER_PROVEN=false`, `SAFE_PAINT_RANGE_PROVEN=false`, `STACK_PAINT_AUTHORIZED=false`, and `NO_SAFE_PAINT_RANGE_PROVEN` remain unchanged.

Source: [matched BL31 SYS_CFG selector callgraph](h700-p1-bl31-syscfg-selector-callgraph-20261209.md); [stock BL33 SYS_CFG / CCMU trace](h700-p1-stock-uboot-sram-c-register-trace-20261209.md); [upstream Linux sunxi_sram.c](https://github.com/torvalds/linux/blob/master/drivers/soc/sunxi/sunxi_sram.c) and [H616 SRAM patch](https://patchwork.armbian.eu/project/patchwork/patch/20260324164357.1607247-7-wens%40kernel.org/) for reference semantics only. Host-only static correction; no hardware I/O or writes.