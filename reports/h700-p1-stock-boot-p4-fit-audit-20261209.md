# H700 stock boot p4 / FIT 配置只读审计（2026-12-09）

**对象：** RG34XX stock boot 分区 `/dev/mmcblk0p4`
**范围：** 仅离线静态分析。未写入设备或分区，未执行任何 payload，无 MMIO、无 DMA、无 SRAM paint/canary，未修改启动配置或固件。
**结论速览：** p4 是 **Android boot image v2**，整块 64 MiB 内 **没有任何 FIT**（无 `/images`、无 `/configurations`）；因此“stock FIT 的 `fdt` 属性缺失导致 `0x2559c` fallback 被触发”这一链条 **不能由 p4 的内容成立**。运行时可达性仍为 CONDITIONAL/UNKNOWN，取决于 SPL2 实际读取的 FIT 来源。

---

## 1. 文件身份

| 项目 | 值 |
|---|---|
| 本地文件 | `rg34xx-boot-p4.bin` |
| 长度 | `67,108,864` bytes（64 MiB，0x4000000） |
| SHA-256 | `41cfaa8f9ade4a5e05a89188abb7db154243e38b8e19c53b730f0a45ff325516` |
| 来源 | 设备 `adb shell sha256sum /dev/mmcblk0p4` 只读读取后 base64 分块导出 |
| 与历史记录一致性 | SHA-256 与 `reports/rg34xx-boot-p4-metadata.json` 的 `partition.sha256` **完全相同** ⇒ 本次分析对象确为该 stock p4 |

**CONFIRMED**：导出文件与设备分区逐字节一致（导出后重新计算 SHA-256 匹配；设备侧独立 `sha256sum` 给出同值）。

分区在卡上的位置（由镜像 GPT 只读解析）：`p4 name="boot"`，`offset=155,189,248`（0x9400000），`bytes=67,108,864`。

---

## 2. FIT / FDT 扫描结果

全文按字节扫描 big-endian magic `0xd00dfeed`（非仅 4 字节对齐），共 **6 个**命中。逐个解析 header 与结构块，**没有任何一个包含 `/images` 或 `/configurations`**，因此 **不存在 FIT**。

| # | 偏移 | totalsize | version | 节点数 | 分类 | 依据 |
|---|---|---:|---:|---:|---|---|
| 1 | `0x006B2800` | 137,770 | 17 | 574 | 内核 DTB（镜像 #1 的 dtb） | `model=sun50iw9`，`compatible=allwinner,h616 / arm,sun50iw9p1` |
| 2 | `0x01324800` | 137,770 | 17 | 574 | 内核 DTB 副本 | 同上 |
| 3 | `0x013B8800` | 137,778 | 17 | 574 | 内核 DTB 副本（比 #1 多 8 字节） | 同上 |
| 4 | `0x0281A400` | 2,336 | 17 | 19 | **DTBO overlay** | 顶层 `fragment@1`、`fragment@2`、`__symbols__`、`__fixups__`、`__local_fixups__` |
| 5 | `0x0281AE00` | 139,822 | 17 | 574 | 内核 DTB（TOC1 item 内） | 同上 |
| 6 | `0x03805800` | 139,822 | 17 | 574 | 内核 DTB（镜像 #2 的 dtb） | 同上 |

对全部 6 个 FDT 的全节点名做穷举检查：

```text
0x6B2800   images=False  configurations=False
0x1324800  images=False  configurations=False
0x13B8800  images=False  configurations=False
0x281A400  images=False  configurations=False
0x281AE00  images=False  configurations=False
0x3805800  images=False  configurations=False
```

**CONFIRMED**：stock p4 内没有 FIT 结构、没有 configuration 节点、没有 `firmware`/`kernel`/`fdt`/`loadables`/`ramdisk` 属性可提取。

> 说明：字节串 `images\0` 在文件里出现过，但它位于内核 DTB 的属性数据中，**不是节点名**；上述结论基于结构块解析，不基于字符串搜索。

---

## 3. p4 实际结构映射

| 区间 | 长度 | 内容 |
|---|---:|---|
| `0x0000000 - 0x006D422A` | 7,160,362 | **Android boot image #1** |
| `0x006D422A - 0x013DA800` | 13,657,558 | 数据（含 gzip 流 `0x90D460`、`0xCDABD0`、`0x10A8000`） |
| `0x013DA800 - 0x02800000` | 21,125,120 | `0xFF` 填充 |
| `0x02800000 - 0x02846200` | 287,232 | **TOC1 残留**：`monitor` item 头 + DTBO + DTB |
| `0x02846200 - 0x03000000` | 8,101,376 | `0xFF` 填充 |
| `0x03000000 - 0x03829000` | 8,556,544 | **Android boot image #2**（kernel 首字节为 `BOL4`） |
| `0x03829000 - 0x04000000` | 8,220,672 | `0xFF` 填充 |

上述七段之和为 67,108,864 字节，与文件长度一致。

### 3.1 Android boot image #1（@0x0）

| 字段 | 值 |
|---|---|
| magic | `ANDROID!` |
| header_version | 2 |
| page_size | 2048 |
| name | `sun50i_arm64` |
| cmdline | `loglevel=1 rcupdate.rcu_expedited=1 rcupdate.rcu_normal_after_boot=1` |
| id | `0e3ded7c58e65dc28a7dd784318f07c7e27b19a8000000000000000000000000` |
| kernel_size | 7,018,071 |
| ramdisk_size | 512 |
| second_size | 0 |
| dtb_size（@1648） | 137,770（0x21A2A） |

实测布局（与声明一致，全部按页对齐验证）：

```text
0x00000000  header            (1 page = 0x800)
0x00000800  kernel            7,018,071 B   首 4 字节 1f8b0800 → gzip，结束 0x006B1E57
0x006B2000  ramdisk          512 B         "070701..." newc cpio，含 TRAILER!!!，是空 stub
0x006B2200  second           0 B
0x006B2800  dtb              137,770 B     magic d00dfeed，结束 0x006D422A
```

**CONFIRMED**：镜像 #1 的 DTB 就是上表 FDT #1，长度与 `dtb_size` 精确相等；ramdisk 是 512 字节空 cpio，不是 payload 容器。

### 3.2 Android boot image #2（@0x3000000）

| 字段 | 值 |
|---|---|
| header_version | 2 / page 2048 |
| kernel_size | 8,406,862（首字节 `BOL4`，非 gzip） |
| ramdisk_size | 512（cpio stub） |
| dtb_size（@1648） | 144,384（0x23400） |

实测：`kernel @0x3000800`、`ramdisk @0x3805000`、`dtb @0x3805800`（FDT #6，totalsize 139,822），FDT 结束于 `0x3827A2E`，其后为对齐填充至 `0x3829000` 的 `0xFF` 段。

**CONDITIONAL**：`dtb_size` 声明 144,384，而实际 FDT totalsize 为 139,822，差 4,562 字节；差值落在对齐填充范围内（区域在下一个 `0xFF` 段之前结束），未发现第二个 header。不据此断言镜像 #2 损坏。

### 3.3 `0x2843949` 的第三个 `ANDROID!` 是误命中

该偏移 **非页对齐**；按 v2 解析得到的 `header_version=0x5F6F3A32`、`page_size=0x64000000` 等字段不合理，`dtb` 推算区间溢出文件尾。**CONFIRMED**：该处是数据中的巧合字节串，不是 boot image。

### 3.4 TOC1 残留（@0x2800000）

`0x2800000` 起始为 TOC1 样式的 item 头：

```text
02800000  3e 00 00 14 6d 6f 6e 69 74 6f 72 00 ...   | >...monitor..... |
0280001c  "CHKv1.0\0monitor\0"  + 0x48000000
02800030  "f30a720dba78a2c676c903e5bb6bbf68f348984"
```

- item 名 `monitor`，加载地址 `0x48000000`，commit `f30a720…`——与实机 UART 中 stock `NOTICE: BL3-1: v1.0(debug):f30a720` 完全对应。
- 紧随其后：DTBO @`0x281A400`（`0x920` = 2,336 B，与文档记录的 TOC1 DTBO size 一致）、DTB @`0x281AE00`。
- 仓库记录的 TOC1 偏移（monitor `0x100800`、DTBO `0x11AC00`、DTB `0x11B800`）若以 package base `0x26FF800` 计：
  - monitor item 头 `0x2800000` = base + `0x100800` —— **精确吻合**
  - DTBO `0x281A400` = base + `0x11AC00` —— **精确吻合**
  - DTB 实际在 `0x281AE00` = base + `0x11B600`，比记录的 `0x11B800` 早 `0x200`
  但 `0x26FF800-0x2800000` 在本文对象中全部是 `0xFF`，即 **package 头与 u-boot item 不在 p4**。

**CONFIRMED**：该区域是 TOC1（Allwinner `boot_package`）的 `monitor`/DTBO/DTB item 数据，**不是 FIT**。TOC1 是厂商自有容器，结构块中没有 `/images`/`/configurations`。

---

## 4. 与卡上副本的关系

用同一 GPT 偏移从已校验的整卡镜像取 p4：SHA-256 `7dd520406b93ebebe48b255f1941f84ea849eb6cd2efdc6ecc6f0fa465d01768`。与 stock p4 逐字节比对：

- 差异 **仅一处**：`0x0283E200 - 0x028461C3`，共 **19,648 字节**（位于 TOC1 DTB 结束后、下一个 `0xFF` 段之前）。
- **6 个 FDT 全部逐字节相同**，Android boot image #1 的全部结构区域相同。

**CONFIRMED**：第 2 节的“p4 内无 FIT”结论同时适用于设备 stock p4 与镜像内的 p4 副本，不因这 19,648 字节改变。

---

## 5. FIT fallback 触发条件分析

### 5.1 仓库已确立的 SPL2 事实（引用，不重做）

| 事实 | 出处 |
|---|---|
| fallback 入口 `0x2559c`，判据为 `0x25598` 的 `tbz w0,#31,0x255d4`，即 `0x251e4` 返回**任意负值** | SPL2 FDT fallback trigger semantics |
| `0x251e4` 负返回含义涵盖：缺 `fdt` 属性、属性畸形、index 无字符串、**引用节点无法解析** | 同报告（对照 U-Boot v2026.10 `spl_fit.c`） |
| `x18+0x10` = `gd->fdt_blob`（`0x508d0`），SPL2 内**无直接 store**，由 `0x251a4` 原样 memcpy 到 `0x4fcffed0` | gd relocation / early gd init audit |
| FIT 源缓冲经 `0x25600` 在 arena `[0x4fd00000,0x4fe00000)` 分配；**源 LBA / offset / block size 未观测** | FIT source-buffer trace、MMC0 read-path trace |
| `0x25548` 先算候选 FDT 地址 `(load+size+7)&~7`，解析 config 的 `fdt` 属性，命中则经 `0x25304` 加载该 FDT image，否则从 `[x18,#0x10]` 复制 | FDT address producer/consumer trace |

### 5.2 触发链的必要条件

要把执行带到 `0x2559c`，必须依次满足：

1. SPL2 从某个介质位置成功读到 FIT 并 `spl_load_simple_fit` 解析成功（header magic、totalsize、结构块均有效）；
2. 选中一个 configuration；
3. 对该 configuration 执行 `fdt` 属性查找（`0x251e4`）；
4. 该查找返回负值。

### 5.3 用 p4 内容逐条判定

| 条件 | p4 能否满足 | 标注 |
|---|---|---|
| 1. 存在有效 FIT | **否**：6 个 FDT 全部无 `/images`、`/configurations`；p4 内无 FIT magic 之外的任何 FIT 结构 | **CONFIRMED（否定）** |
| 2. 存在可选中 configuration | **否**：p4 无 `configurations` 节点 | **CONFIRMED（否定）** |
| 3. 存在 `fdt` 属性可供查找失败 | **否**：p4 无 configuration，故无 `fdt` 属性 | **CONFIRMED（否定）** |
| 4. 由 p4 内容触发 fallback | **否** | **CONFIRMED（否定）** |

**结论（本轮最强可证命题）：**

> **CONFIRMED** — stock p4 不含 FIT，因此从 p4 解析出的 FIT 路径不可能到达 configuration 的 `fdt` 查找；`0x2559c` fallback **不能**由 p4 自身的内容触发。

### 5.4 什么仍然未知

- **STRONGLY SUPPORTED / HISTORICAL EXECUTION UNKNOWN** — SPL2 FIT source 的物理 media namespace。后续反汇编将候选输入缩小为 descriptor address space 内 sector 64/80。RG34XX 无 eMMC、从 TF1 启动；Linux 将 controller base `0x04020000` 映射为 SDHC `sdc0/mmcblk0`；SPL2 创建 controller 0 card-level descriptor，未见 partition descriptor 或 GPT start 加法。结合 upstream U-Boot v2026.10 的 card-level MMC read 语义，whole-TF1 user-area LBA 是强支持推断。若按此映射，sector 64/80 对应 primary Boot0 偏移 `0x6000/0x8000`，无 FDT/FIT magic。历史上是否选中 SPL2、实际是否完成该读仍 UNKNOWN；p4 无 FIT 的结论仍成立。
- **CONDITIONAL** — 若存在未识别的 boot-area/partition-relative descriptor namespace，且其中候选位置实际包含有效 FIT，则仍需解析其默认 configuration 的 `fdt` 属性。当前没有证据将 FIT source 指向 p2 或 `special`；不能因为 p4 无 FIT 就推定 FIT 在这些分区。即使 FIT 的 `fdt` 属性缺失，只有在 FIT header/config/image 解析成功后才会进入 `0x251e4` 的负返回分支。
- **UNKNOWN** — `gd->fdt_blob` 的继承值（SPL2 内无 store，来源在 SPL2 之前）。
- **UNKNOWN** — 运行期是否真的走到该分支。本报告**不**以“字符串或静态属性存在”宣称运行期可达（遵循审计纪律第 8 条）。

### 5.5 一个需要注意的反向证据

p4 中的 TOC1 残留（`monitor`/DTBO/DTB item）说明 stock 引导物料里确实存在 TOC1 形态的 boot_package 组成件；但：

- TOC1 **不是** FIT，不能喂给 `spl_load_simple_fit`；
- 该残留缺 package 头与 u-boot item（`0x26FF800-0x2800000` 为 `0xFF`）。

**CONFIRMED**：不能把 p4 的 TOC1 残留当作“stock FIT”，也不能据它推断 `fdt` 属性缺失。

---

## 6. 与现有 SPL2 静态审计的交叉验证

| 既有结论 | 本次 p4 侧检验 | 结果 |
|---|---|---|
| “No boot partition p4 image/FIT config is present in reports, so stock fallback reachability remains unverified”（CURRENT-STATE, 2026-12-09 fallback trigger correction） | 已取得 stock p4 并全量解析 | 已补上 p4 侧证据：**p4 无 FIT**；可达性仍未被证实，但已排除“p4 提供 FIT”这一分支 |
| SPL2 `0x25548` 解析 config `fdt` 属性，缺失则复制 `[x18,#0x10]` | p4 无 configuration，`fdt` 属性无从谈起 | 与该路径描述**不冲突**；只是把“属性来自哪里”进一步限缩到 p4 之外 |
| FIT 源 LBA/offset 未观测 | p4 若为源，则第 1 步即失败 | 强化了“源位置必须单独确立”的必要性 |
| `gd->fdt_blob`（`0x508d0`）在 SPL2 内无 store、继承而来 | 与 p4 无关（p4 不参与 SPL2 的 gd 初始化） | 无交叉；仍是独立未知项 |
| TOC1 item extents：u-boot `0x800/0x8000`、monitor `0x100800/0x1a2d0`、DTBO `0x11ac00/0x920`、DTB `0x11b800/0x23400` | p4 在 `0x800` 是 gzip kernel，不是 u-boot；DTBO `0x920` 与 p4 `0x281A400` 的 2,336 B 精确吻合 | **CONFIRMED**：TOC1 package 主体不在 p4；p4 只保留 monitor/DTBO/DTB 片段 |

---

## 7. 未能确认的事项与最小证据需求

| 未确认项 | 标注 | 最小下一步证据 |
|---|---|---|
| SPL2 的 FIT 读取源（物理介质 namespace） | **STRONGLY SUPPORTED / HISTORICAL EXECUTION UNKNOWN** | RG34XX 无 eMMC、TF1 启动；controller 0/base `0x04020000` 匹配 Linux SDHC `sdc0/mmcblk0`；SPL2 使用 card-level descriptor，未见 partition/GPT offset；upstream v2026.10 MMC 读路径将 card-level start 直接传给 `mmc_read_blocks`。因此 whole-TF1 user-area LBA 是强支持推断；候选 64/80 映射 primary Boot0，无 FIT。只有新证据指向 partition-relative source 时，才需采集对应分区（例如 p2）；单独 dump p2 不能证明 SPL2 从那里读 FIT。|
| stock FIT 是否存在、其 configuration 内容 | CONDITIONAL | 取得该 FIT 字节后解析：`default`、`firmware`、`kernel`、`fdt`、`loadables`、`ramdisk`；重点是 **有无 `fdt` 属性**及所引用的 image 节点是否可解析 |
| `0x251e4` 各负返回路径的具体返回值 | CONDITIONAL | 对 `0x251e4` 做反汇编，枚举 `-1`/`-2`/`ENOENT`/`FDT_ERR_NOTFOUND` 分支并确认 `tbz w0,#31` 判据 |
| `gd->fdt_blob` 的继承值 | UNKNOWN | SPL2 之前阶段的写入者或运行期读数；静态已排除正常 outer Boot0 handoff 写入 |
| TOC1 残留为何缺 u-boot item 与 package 头 | UNKNOWN | 对比 `p2`/`special` 的 boot_package 起始区；确认是否为厂商分区布局的常态 |

**纪律声明：** 以上为静态推断的可证边界。本报告不授权任何设备写入、payload 执行、MMIO、SRAM paint/canary、DMA 或启动配置修改；不因本次结论扩大任何硬件操作授权。

---

## 8. 复现方式（只读）

本次分析使用的只读脚本（未提交，仅本地）：

```text
build/gpt-list.py            镜像 GPT 分区枚举与区间哈希
build/dump-stock-p4.py       /dev/mmcblk0p4 只读 base64 分块导出（不写设备）
build/fit-audit.py           FDT/FIT 全量扫描与结构块解析
build/fdt-candidates.py      逐候选 header + 节点树检查
build/p4-map.py              magic/填充/字符串结构映射
build/p4-fdt-final.py        分类、boot image 布局与实际 dtb 位置核对
```

所有脚本以 `rb` 打开目标文件；无任何写路径。
