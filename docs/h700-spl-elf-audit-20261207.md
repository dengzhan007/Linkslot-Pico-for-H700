# H700 SPL ELF 审计（P2，2026-12-07）

**状态：** 基线构建与审计已接入 CI 并通过；BaseOS overlay（直启 handoff）尚未接入，原因是缺少不随仓库分发的 generation 输入。

## 1. 已确认的前提

- 第一级由本项目/BaseOS 构建并在 RG34XX 非 SP 上被 BROM 接受：部署的 128 KiB Boot0-primary 是 BaseOS raw capsule，BROM 入口为 A32 outer，native 分支为 48 KiB AArch64 SPL（`rg34xx-boot-handoff-audit.md` §3）。
- U-Boot 归档 SHA-256 与 BaseOS pin 一致：`f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`（已实测下载校验）。
- 因此对“我们构建的 SPL”做 ELF/map 审计对准了真实上机对象，而不是旁证。

## 2. 构建（基线）

`scripts/build-h700-spl-baseline.sh`

- 下载 GitHub `u-boot/u-boot` tag `v2026.10` 归档并校验上述 SHA；
- `make anbernic_rg35xx_h700_defconfig`；
- `make CROSS_COMPILE=aarch64-linux-gnu- spl/u-boot-spl`，保留 ELF 与 map；
- 不生成 capsule、boot0 容器或任何可刷写镜像；`produces_image=false`、`installable=false`。

CI：`.github/workflows/h700-spl-elf-audit.yml`，产物仅 `audit.json`、map 与 SHA 清单。基线构建按 BaseOS 的 SPL 布局设置 `SPL_BSS_START_ADDR=0x30000`、`SPL_BSS_MAX_SIZE=0x4000` 并启用 `SPL_MMC_WRITE`，使尺寸门描述的是同一布局。

**CI 结果（2026-12-07）：** `h700-spl-elf-audit` run 47746620929 @ `4834f214`：构建与审计均 succeeded（audit exit 0，verdict=checked）。

## 3. 审计器

`tools/audit-h700-spl-elf.py`：

- ELF 身份：ELF64、little-endian、AArch64；
- 入口：`e_entry` 必须等于 `_start`；
- 尺寸门：allocated image ≤ `0x2c000`；只有当 `CONFIG_SPL_BSS_START_ADDR=0x30000`（BaseOS 布局）时才对 BSS 结束地址执行 `≤0x34000` 门，其它布局记为 `incomplete` 而不是误判；
- 反汇编统计 `bl/blr/br/b`，列出所有间接分支点；
- `--mode direct`：要求存在 `baseos_direct_handoff` 符号且有直接调用；任何间接边或符号缺失 → `incomplete`（exit 5），fail-closed。

## 4. 仍未接入：BaseOS overlay

BaseOS 的 `build-early-mmc.py` 需要以下**不在 git 中**的 generation 输入：

- `work/h700-loader/after-dram-boot0.bin`（64 KiB，真实 Boot0 备份）；
- TOC1/native package（`0x140000` 字节）；
- `native_loader` 目录：`manifest.json`、`loader.bin`、`image.bin`、`firmware.bin`、`native-generated.h`；
- 由 `src/native-attempt.h`、generation cookie 生成的 `raw-capsule-generated.h`。

这些必须来自已固定的 generation 重建流程或现场只读捕获，不能在 CI 里伪造。接入前，`direct` 模式不能声称验证了直启 SPL。

## 5. 出厂 SPL2 二进制审计

`tools/audit-h700-stock-spl2.py` 直接审计 Boot0 容器内嵌的 SPL2 组件（`boot0-primary.bin` +0x11000，0xC000 B，VMA 假定 0x50000）：

- 头部：`eGON.BT0`、tag `SPL\x02`、声明尺寸 `0xC000`、入口 ARM 分支目标 `+0x60`；
- 字面量：`0x4a000000`（payload）出现在 VMA `0x50168`、`0x5a7f0`；`0x48000000`（monitor）出现在 `0x5a7cc`；
- 未发现直接 `b/bl` 落入 monitor 窗口，也未识别出 `RMR_EL3` 的 `msr` 指令（可能经寄存器加载后间接执行）。

**常量使用追踪（同一工具）：** 对 `movz/movk`、`adrp/adr`、`ldr` literal 与 `add` 组成的寄存器值做了跟踪，未解析出 monitor/payload 字面量的 pc 相对消费者；`constant_sites`、`store_hits`、`indirect_hits` 均为空。因此当前只能停在“字面量存在”，不能声称已看到加载/跳转路径。

**装载表证据：** 在 VMA `0x5a7ac`–`0x5a80c` 的连续字中同时出现 `0x48000000`、`0x4a100000`、`0x4a200000`、`0x4a000000`，并夹有偏移/尺寸字 `0x1a2d0`、`0x1a400`、`0x920`、`0x1ae00`、`0x23400`、`0x3e200`、`0x8000`。这符合 boot-item 装载表的结构（monitor / DTBO / DTB / BL33），解释为何代码里没有地址立即数：表经间接基址消费。各字段的顺序与语义尚未指派，不能据此声称已证明装载顺序。

**EL3/EL2 初始化证据：** 同一段 AArch64 代码在 VMA `0x50228`–`0x502e0` 写 `scr_el3`、`cptr_el3`、`hcr_el2`、`cptr_el2`、`cpacr_el1`、`daifclr #4`、`cntfrq_el0`、`spsel #1`。这确认出厂 SPL2 在 **EL3** 运行并主动配置安全/虚拟化与计数器状态；但 `RMR_EL3` 写入未被识别，monitor 的启动方式仍需单独追踪。

结论：出厂 SPL2 **确实携带 monitor 与 payload 基址**，与“SPL2 装载并交接 monitor”的模型一致；但字面量存在不等于控制流已证明，仍需对加载/分支路径做进一步追踪。审计产物仅 JSON，`produces_image=false`、`installable=false`。

CI：`.github/workflows/h700-spl2-stock-audit.yml` 从 `reports` 分支读取归档捕获并运行该工具。

**入口上下文追踪（Boot0）：** 内嵌 Boot0 在 `0x21300` 为 ARM 代码（入口字 `0xea0004be` → `0x21300`），入口处仅加载内部函数指针 `0x2e1a8`/`0x2e810`，并用 `blx lr`（`0x214e0`、`0x215e8`）等间接方式转移；整个 Boot0 中没有出现 `0x50000`、`0x48000000`、`0x4a000000` 或 `0x5a7xx` 的立即数/位移引用。

这说明：Boot0 → SPL2、SPL2 → 装载表的地址都由数据结构或入口寄存器携带，而不是编码在指令流中。继续在同一层次堆叠常量扫描不会再产生新证据；下一步要么拿到入口寄存器/SRAM 数据结构捕获，要么用已知入口上下文做受控仿真。

## 6. 边界

- 基线构建只证明“该 pin + 该工具链”的 ELF 可复现，不证明 vendor 出货 SPL 或设备实际执行的字节；
- 不覆盖 ERET 后状态、内存 owner、DMA、secure world；
- 所有硬件门保持 false。

运行：

```
scripts/build-h700-spl-baseline.sh build/spl-elf-audit
python3 tools/audit-h700-spl-elf.py \
  --elf build/spl-elf-audit/u-boot-2026.10/spl/u-boot-spl \
  --map build/spl-elf-audit/u-boot-2026.10/spl/u-boot-spl.map \
  --config build/spl-elf-audit/u-boot-2026.10/.config \
  --mode baseline
```
