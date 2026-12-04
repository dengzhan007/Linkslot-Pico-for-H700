# P4 shim 载荷契约（host-only，2026-12-03）

**状态：** 进行中。核心加载/校验/跳转契约与 host 回归已实现；FAT 端到端、LK 内链接尺寸、实机运行均未开始。
**位置：** `platform/h700/boot/h700_shim_payload.{h,c}`、`platform/h700/boot/tests/h700_shim_payload_test.c`、`scripts/test-h700-shim-payload.sh`。
**为什么需要它：** 32 KiB BL33 loader extent `[0x4a000000,0x4a008000)` 装不下 B 阶段任何实质服务，P4 的结构出口就是让 BL33 退化为 shim：从 boot 分区 FAT 读第二级 payload 到固定 DRAM 窗口，校验通过再跳转。

## 1. 契约

payload 文件 = 64 B 头 + payload 本体。头为小端，字段固定：

| 偏移 | 字段 | 约束 |
|---:|---|---|
| 0 | `magic` | `0x31594150`（`"PAY1"`） |
| 4 | `header_size` | 必须为 64 |
| 8 | `api_version` | 必须为 1 |
| 12 | `arch` | 1 = ARMv7-A（A32） |
| 16 | `load_addr` | 必须等于调用方给出的窗口 `base` |
| 20 | `payload_size` | 非 0、4 字节对齐、不超过窗口尺寸 |
| 24 | `entry_addr` | 落在 `[base, base+payload_size)` 内且 4 字节对齐 |
| 28 | `header_crc32` | 覆盖 64 B 头，计算时本字段按 0 处理 |
| 32 | `payload_crc32` | 覆盖 payload 本体 |
| 36 | `flags` | 当前必须为 0（保留） |
| 40..63 | `reserved[6]` | 保留 |

`h700_shim_load_and_jump()` 的判定顺序固定：参数 → 窗口 → 文件尺寸 → 读头 → 魔数 → 头长度 → API 版本 → 架构 → 装载地址 → payload 尺寸 → 入口 → 头 CRC → 声明尺寸与文件实际尺寸 → 分块拷贝并计算 payload CRC → payload CRC → 跳转。任一失败返回独立错误码并**不调用** `jump`，`h700_shim_result_name()` 给出可直接打印的稳定名字。

## 2. 窗口为什么由调用方给

本模块不选、也不硬编码任何 DRAM 窗口。`load_addr` 必须与调用方窗口一致，窗口本身还要满足：4 字节对齐、`base+size` 不回绕、与 loader extent 完全不重叠。32 KiB 槽位与 DRAM 所有权的硅片证据仍未闭合（`H700_MEMORY_LAYOUT_APPROVED=false`），所以"哪个窗口可用"是板级 profile 的决定，不能由本模块替它猜。

## 3. host 证据（已执行）

`sh scripts/test-h700-shim-payload.sh` 在 CI 的 Ubuntu + `cc` 下运行；本轮同时在 Windows 上用 TCC 0.9.27 本地编译执行，11 个用例全通过：

| 用例 | 断言 |
|---|---|
| `crc32_known_vector` | `"123456789"` → `0xCBF43926`，且分块计算与一次计算相等 |
| `success` | 恰好跳转一次、入口正确、payload 逐字节正确、窗口尾部保护字节未被改写 |
| `argument_validation` | 空 target / 空 jump / 空 window / 空 source / 空 size 回调均拒绝 |
| `window_rejections` | 空目的指针、零尺寸、覆盖 loader extent、部分重叠、回绕、未对齐；且**在任何读之前**拒绝 |
| `short_source` | 文件短于头 |
| `header_field_rejections` | 魔数、头长度、API 版本、架构、装载地址、零/未对齐/超窗 payload、越界/未对齐入口共 10 组 |
| `header_crc_mismatch` | 头部单比特损坏 |
| `payload_crc_mismatch` | payload 单比特损坏，且不越界写 |
| `declared_size_beyond_file` | 头声明尺寸大于文件实际尺寸 |
| `read_failures` | 头读失败与 payload 读失败分别归因 |
| `result_names` | 诊断名稳定，未知值返回 `unknown` |

**证据边界：** 数据源是内存数组，不是 FAT 卷、不是 SD 卡、不是任何设备；这些用例证明的是加载/校验/跳转状态机、边界与失败归因，不证明文件系统行为、不证明槽位所有权、不构成 P4 验收。

## 4. 与 FAT 的接法（端到端回归已闭合，更正于 2026-12-03）

`struct h700_shim_source` 只要求两个回调，接现有只读 FAT 读取器时就是：

```c
static uint32_t shim_fat_size(void *ctx)
{
    return ((fat_file *)ctx)->size;
}

static int shim_fat_read(void *ctx, uint32_t off, void *dst, uint32_t len)
{
    return fat_read((fat_file *)ctx, off, dst, len) == len ? 0 : -1;
}
```

`fat_read()` 的返回值语义（返回实际读到的字节数）已由既有 FAT 回归覆盖。整链现在由 `platform/h700/boot/tests/h700_shim_fat_integration_test.c` 覆盖：在内存里合成一个 FAT16 superfloppy（4200 扇区、1 扇区/簇、17 个 FAT 扇区、根目录一个 8.3 文件 `SHIMPAY.BIN`、300 B payload），走真实 `fat_mount` → `fat_open` → `fat_read` → `h700_shim_load_and_jump`。本地 TCC 执行结果：挂载成功、文件尺寸一致、payload 逐字节写入窗口、恰好跳转一次、窗口尾部保护字节不变；把数据区某一位翻转后重新打开，链路返回 `payload-crc-mismatch` 且**零跳转**。

## 6. 打包工具

`tools/make-h700-shim-payload.ps1` 把已经链接好的裸 payload 包成容器：

```powershell
pwsh -NoProfile -File tools/make-h700-shim-payload.ps1 `
    -InputPath lk-payload.bin -OutputPath shim-payload.bin `
    -LoadAddress 0x50000000 -EntryAddress 0x50000000
```

它会拒绝：空文件、长度非 4 字节对齐、装载/入口地址未对齐、入口落在窗口外、窗口与 `[0x4a000000,0x4a008000)` 重叠、窗口跨越 32 位地址空间、输出与输入同路径、输出已存在且未给 `-Force`。写入前完成全部校验，失败时**不产生输出文件**。CRC-32 由内联编译的 C# 实现（每字节一次查表等价运算），几 MB 的 payload 是毫秒级，不需要逐字节的 PowerShell 循环。

回归 `tools/test_make_h700_shim_payload.ps1`（CI 的 Windows 作业执行）用**独立的逐位 CRC-32** 和手写小端读取器复核产物：25 项断言覆盖头字段、保留域全零、两个 CRC、payload 逐字节一致、`-Force` 覆盖、以及全部拒绝路径（拒绝时断言既有文件不被改动）。本地 pwsh 7 执行结果 `PASS`。

**跨语言交叉验证：** 用工具生成 64 B payload 的容器（128 B；header CRC `0x9d59e324`，payload CRC `0xcbd9ecf0`），再把它喂给 `platform/h700/boot/h700_shim_payload.c` 的真实加载器（TCC 编译），得到 `result=0 (ok) jumps=1 entry=0x50000000 payload=64 crc=0xcbd9ecf0` —— 生产者与消费者对同一批字节的解释一致。

**边界：** 工具只接受裸二进制，不解析 ELF；ELF → 裸二进制的抽取仍由现有链接流程完成。
## 5. 仍未完成

1. ~~**FAT 端到端回归**~~（已闭合，2026-12-03）：见 §4 的合成 FAT16 集成测试。
2. ~~**LK 内链接尺寸**~~（口径已澄清，2026-12-03）：shim 是独立 BL33 镜像，不进 LK 构建；FAT32-only 栈 28,317 B、余 4,451 B，见 §7/§8。
3. ~~**payload 生成工具**~~（已闭合，2026-12-03）：见 §6。
4. **实机**：需要独立的 P4 授权；本轮不涉及任何写卡、上电或设备 I/O。

## 7. 尺寸审计：当前 shim 栈装不进 32 KiB（2026-12-03，host）

`scripts/audit-h700-shim-size.sh` 把 shim 实际需要的代码（`h700_shim_payload.c` + `fat_ro.c` + `fat_exfat.c` + 一个把所有入口都调用到的审计 `main`）链接到 `0x4a000000`，测量口径与 LK 构建一致：`-O2 -ffunction-sections -fdata-sections` + `--gc-sections`，入口显式固定为审计函数（否则 lld 会回退到不存在的 `_start`，把整镜像回收成空）。

CI 实测（GitHub Actions 的 clang 18 + lld，`--target=arm-none-eabi`，arch-check「Report P4 shim stack footprint」步骤）：



拆掉 exFAT 之后（`h700_shim_noexfat_stubs.c` 的弱符号桩，boot 分区是 FAT32 时不需要它）：

| 变体 | 占用 | 相对 32 KiB |
|---|---:|---:|
| full（含 exFAT） | 34,785 B | 超 2,017 B |
| **fat32-only** | **28,317 B**（`_end=0x4a006e9d`） | **余 4,451 B** |

exFAT 移除共省 **6,468 B**。两个变体都已包含入口胶水 `h700_shim_boot.c`（§8）。P4 shim 采用 fat32-only 配置；审计步骤已从报告模式改为 `--gate`，超预算会直接失败。

参考：同一栈在 `-O0`、无 `--gc-sections` 下是 314,128 B（`fat_ro` 68,692 B、`fat_exfat` 86,103 B、`h700_shim_payload` 12,479 B、审计入口 2,644 B）。那个数字不代表 LK 构建口径，只用来说明"关掉优化会差一个数量级"。

本地 zig 0.13 复测为 33,633 B（含 weak `__aeabi_uldivmod` 兜底，见下），与 CI 同一数量级但**以 CI 的 34,785 B 为准**：CI 不链接 compiler-rt，除法和 memset 由 LK 的 libgcc 提供，口径更接近真实镜像。

**结论（2026-12-03 更新）：**完整含 exFAT 的栈装不进 32 KiB（超 2,017 B），但 FAT32-only 变体装得下且余量 4,451 B，因此 shim 固定采用 FAT32-only。 可选方向（均未实现、未验证）：

1. 去掉 exFAT 解析——boot 分区是 FAT32 时不需要，且它是单对象里最大的一块。
2. 裁掉 LFN/长文件名与 exFAT 分支，把 FAT 读限定在 8.3 + FAT32。
3. 改 `-Os` 再测（预计只能省几百字节，不足以覆盖保留 exFAT 时 2,017 B 的缺口）。
4. 把 FAT 解析整体移进二级 payload，让 shim 只保留"读固定扇区 → 校验 → 跳转"，这是最彻底但改动最大的一条。

审计脚本默认是**报告模式**（始终 exit 0），加 `--gate` 才在超预算时失败；CI 里以报告模式运行，避免用一个已知超限的检查把流水线长期挂红。

## 8. 入口胶水与"为什么不进 LK 构建"

`h700_shim_boot.c` 是 shim 唯一的"main"：调用 `h700_shim_load_and_jump()`，成功则由跳转回调接管（实机不回返），失败则通过 report 回调打印**一行**稳定文本 `H700_SHIM_LOAD <reason>` 并返回错误码，让调用方 halt——绝不落入未装载的镜像。它不读 MMIO、不分配内存，窗口/数据源/跳转/打印全部由调用方注入。

**关于把 shim 链进 LK：** 勘察后不做。GK overlay 的布局链接使用 `IMAGE_END = 0x4A0E0000`（896 KiB 研究区），而 32 KiB 约束绑定的是**部署的 BL33 raw**；把 shim 对象塞进 LK 构建会让两个不同的尺寸口径混在一起，既测不出真实约束，也会让 LK 的既有断言失焦。所以 shim 按独立镜像处理，用 §7 的链接审计回答"装不装得下"。

`h700_shim_boot.c` 的 host 回归 `platform/h700/boot/tests/h700_shim_boot_test.c` 覆盖：干净载荷跳转且不打印、坏魔数/坏 CRC 各打印一次对应名字且不跳转、失败时窗口写入不越过 payload 长度、report 为 NULL 时不崩。

## 9. shim 镜像本体（2026-12-03，host/CI）

shim 现在是可构建的独立 BL33 镜像，不再是"只有模块"：

| 文件 | 作用 |
|---|---|
| `platform/h700/boot/shim/h700_shim_start.S` | 8 项异常向量（基址第一条是 `b reset`）+ CRT0：装栈、清 `.bss`、进入 C |
| `platform/h700/boot/shim/h700_shim_main.c` | 通过既有 inherited-state UART0 writer 输出 `H700_SHIM_ENTRY`，然后 `wfi` 停住 |
| `platform/h700/boot/shim/h700_shim_image.ld` | 向量固定在 `0x4a000000`、4 KiB `NOLOAD` 栈、丢弃 `.ARM.exidx`、`_end <= 0x4a008000` 断言 |
| `scripts/build-h700-shim-image.sh` | 编译/链接/objcopy，校验入口与预算并输出 JSON |

CI 实测（arch-check「Build the standalone P4 shim image」步骤，clang 18 + lld，已开启 `H700_UART0_DEBUG_ENABLE`）：入口 `0x4a000000`。接入装载路径后的 plain 镜像 `_end=0x4a001ae0`，占 **6,880 B / 32,768 B**，raw **2,784 B**；demo 变体 `_end=0x4a001d20`，**7,456 B**，raw **3,288 B**。（更正于 2026-12-03：4,520 B / 424 B 是装载路径接入之前、镜像里只有 UART 输出时的数值；4,464 B / 364 B 又更早，那时 UART writer 还是惰性的。）

三个必须注意的细节（都已踩过）：

1. **ELF 入口必须是向量基址**，不是 reset 标签——BL31 的 ERET 落在 `0x4a000000`，那里必须是分支指令（实测首字 `0xea000006`）。
2. **`.ARM.exidx` 会被 clang 生成并抢占基址**，把向量挤到 `+0x10`；链接脚本必须 `/DISCARD/` 掉它，编译侧再加 `-fno-unwind-tables`。
3. **栈要作为 `NOLOAD` 段**：它计入 `_end`（影响槽预算），但不进 raw。若写成 `. = . + 0x1000` 的纯位置推进，段表里看不到它，测量会偏小。

4. **`h700_uart0_putc_inherited()` 默认是空操作**：未定义 `H700_UART0_DEBUG_ENABLE` 时它直接返回 -2，镜像一个字节都不会打印。构建脚本必须显式打开该开关；这也是 4,464 B→4,520 B、raw 364 B→424 B 的来源。
**边界：** 这是入口证明，不是 P4 功能。镜像里还没有装载路径（`h700_shim_boot` 需要合格的块设备源，取决于 P3），也还没做 Unicorn 合成执行；安全门不变。

## 10. Unicorn 合成执行（2026-12-03，CI）

`scripts/test-h700-shim-entry-unicorn.py` 把 raw 载入 `0x4a000000`（映射整个 32 KiB 槽），把 UART0 页 `0x05000000` 映射成寄存器模型：`USR` 预置 `TFNF=1`，`THR` 写入被捕获成字节流，然后从向量基址开始执行。

CI 实测（arch-check「Execute the P4 shim image with a synthetic UART0」步骤）：输出 `PASS: shim entry emitted b'H700_SHIM_ENTRY\n' and parked`，且该步骤与前面的 gate、镜像构建、Unicorn 安装三步全部 success。

判定口径：marker 逐字节匹配、无模拟器异常、**没有除 THR 之外的 UART 寄存器写**。RAM 写不再算异常（栈和 `.bss` 本来就会写），但会在 JSON 的 `ram_writes` 里记录前 8 条以便诊断。

开发中修掉两个判定缺陷：初版把**所有**guest 写都当成"意外 MMIO 写"（实际包含正常的 RAM 写），以及要求 park 循环至少运行 64 次——但 `wfi` 会让 Unicorn 直接结束模拟，永远达不到该计数。现在 park 只作为观测值记录，不作为通过条件。

**边界：** 这是合成模型下的执行证据，不是硅片执行：UART 是寄存器模型、没有时钟/中断/MMIO 副作用，也没有对 32 KiB 槽位所有权的任何证明。

## 11. 装载路径与 demo 变体（2026-12-03，CI）

`h700_shim_main` 现在按以下顺序工作：打印 `H700_SHIM_ENTRY` → 调用**弱符号** `h700_shim_platform_open()` 申请窗口与数据源 → 不存在后端时打印 `H700_SHIM_NO_SOURCE` 并停住；存在时走 `h700_shim_boot()` 的完整校验路径，失败打印 `H700_SHIM_LOAD <reason>`，成功则跳到 payload 入口。

弱符号是刻意的：真实后端（SDC0 + FAT）取决于 P3，尚未资格化；board/demo 变体用强符号覆盖它，镜像逻辑本身完全一致。

`--demo` 变体链接 `h700_shim_demo_source.c`：在 RAM 里合成一个 68 B 容器（64 B 头 + 4 B 的 `b .`），窗口取 `0x50000000`（在 32 KiB 槽之外），通过**同一条** `h700_shim_source` 契约提供读取。

CI 实测（arch-check 同一步骤，clang 18 + lld）：

| 变体 | `_end` | 槽占用 | raw | Unicorn 结果 |
|---|---|---|---:|---:|---|
| plain | `0x4a001ae0` | 6,880 B | 2,784 B | `PASS ... emitted b'H700_SHIM_ENTRY\nH700_SHIM_NO_SOURCE\n'` |
| demo | `0x4a001d20` | 7,456 B | 3,288 B | `PASS ... emitted b'H700_SHIM_ENTRY\n' and jumped to 0x50000000` |

判定口径：marker 逐字节匹配、无模拟器异常、除 THR 外无 UART 寄存器写；plain 模式要求**没有**跳转，demo 模式要求**必须**到达 `0x50000000`。

**边界：** demo 的"payload"只是 4 字节的无限循环，它证明的是读取、CRC 校验、拷入窗口、跳转这条链，不证明任何真实 second-stage 的行为；数据源是合成的，不是 FAT、不是卡；窗口地址 `0x50000000` 只是 Unicorn 映射，不代表 DRAM 所有权已批准。

## 12. B 阶段联调镜像（b-demo，2026-12-03）

`--b-demo` 变体把 Timer + GICv2 + 分发放进同一个 ARM 镜像，在 Unicorn 的合成外设上跑一轮"到期 → 服务 → EOI"：

1. 打印 `H700_B_ENTRY`
2. 用内存映射计数器（`0x05001000`/`0x05001004`）编程 1 ms 截止
3. 自驱计数器直到到期，打印 `H700_B_DUE`
4. 读 `GICC_IAR`（合成值 30，由 `h700_ppi_profile_rg34xx()` 的 `NON_SECURE_PHYSICAL` 派生）→ `dispatch_once` → handler 打印 `H700_B_TICK`、把 IAR 置 1023、重编程下一个截止
5. 再分派得到 spurious，打印 `H700_B_SPURIOUS` 与 `H700_B_DONE`

CI 实测（run 47062951563）：镜像 `_end=0x4a0021e8`、占 **8,680 B / 32,768**、raw **4,580 B**；Unicorn 三种模式（entry / demo / b-demo）全部 PASS，且 b-demo 额外断言 `EOIR == 30`。

> 2026-12-03 修正：本节原写 `_end=0x4a001f00`、7,936 B / raw 3,836 B、`EOIR == 14`。加入 PPI profile 与角色化取号后，镜像变大、IRQ 号改为 30，旧数字已不成立。

**一个真实的 ABI 坑：** 第一版 `__aeabi_uldivmod` 用 C 结构体返回，AAPCS 会传隐藏结果指针，而 RTABI 的该函数用 `r0-r3` 返回——运行时把除数低字当成了指针，写到了 `0x3e8`。现改为 AArch32 汇编桩（`r0-r3` 归零），并给 `us_to_ticks` 加了"频率是 1 MHz 整数倍"的无除法快路径（24 MHz 走这条），使镜像实际不会调用该桩。

**边界：** 合成外设、无真实 IRQ 异常、无硅片证据；它证明的是软件路径在一个真实 ARM 镜像里能组合运行。

## 13. 一条命令完成 ELF → 容器 → 加载校验（2026-12-03）

`scripts/build-h700-shim-package.sh` 把三步串起来：

```sh
sh scripts/build-h700-shim-package.sh \
  --elf build/shim-demo/shim.elf \
  --load 0x50000000 --entry 0x50000000 \
  --out build/shim-package
```

1. `objcopy -O binary` 取裸 payload；
2. `tools/make-h700-shim-payload.ps1` 生成 64 B 头 + 双 CRC32 的容器；
3. 编译并运行 `platform/h700/boot/tests/h700_shim_container_check.c`——它用**真实 loader** 加载容器，跳转回调只记录入口、不执行 payload，因此"包打出来但装不进去"会在构建期失败，而不是在卡上失败。

CI 实测（run 47060556752）：`container=build/shim-package/package.bin result=ok jumped=1 entry=0x50000000 payload=3288 size=3352`。容器 3,352 B = 64 B 头 + 3,288 B demo payload，落在 4 KiB 窗口内。

**边界：**校验器只证明容器结构与 CRC 自洽、窗口放得下、入口可跳，不证明 payload 语义、不证明 FAT 路径、也不证明任何槽位所有权。

### FAT source adapter (2026-12-04)

The loader already took a `size` / `read_at` pair, but the only FAT adapter lived inside the host test. `h700_shim_fat_source.{h,c}` now owns that glue: `h700_shim_fat_volume_mount()` (probe MBR/VBR) or `h700_shim_fat_volume_mount_partition()` (explicit range), then `h700_shim_fat_source_open()` for one path. Nothing allocates; the volume and file objects stay caller-owned, and the block reader is the platform callback (SDC0 PIO today).

`tests/h700_shim_fat_integration_test.c` now consumes this module instead of its own adapter, so the host end-to-end (synthetic FAT16 → header/CRC → jump, plus the corrupted-payload rejection) exercises the same code the target would use. Added module-level assertions: explicit partition mount parses the same volume, an empty path is rejected, and the populated interface reports the file size.

**Boundary:** still a host test on a synthesized volume. The real card path waits on P3; no controller, MMIO or DMA is touched here, and the jump target remains a caller-picked window behind the ownership gate.

### Payload manifest (2026-12-04)

`tools/make-h700-shim-payload.ps1 -ManifestPath` now writes `h700-shim-payload-manifest-v1` next to the container: file names, byte counts, SHA-256 for both the container and the payload, both CRC-32 values, API/arch, load/entry, and three `limits` fixed to false. The container itself is unchanged — the header remains the only thing the loader reads.

The packer test recomputes the header fields from the produced bytes and compares them with the manifest, so a manifest can never describe a container it did not come from. This is a packaging/QA identity, not a second verification path inside the loader.
### 2 MiB payload through the real FAT layer (2026-12-04)

`tests/h700_shim_large_payload_test.c` writes a 2 MiB container into a synthetic
4 MiB FAT16 volume with `fat_wr_put`, reopens it, and runs the real
`h700_shim_load_and_jump` over the FAT-backed source. It checks the jump, the
reported size, sampled payload bytes across the whole 2 MiB (sector chaining and
the CRC loop at scale) and that a 16-byte guard after the window stays untouched.

**Boundary:** host only; the 32 KiB extent and the card are untouched.
