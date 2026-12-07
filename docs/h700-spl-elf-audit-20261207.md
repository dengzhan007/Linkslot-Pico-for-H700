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

## 5. 边界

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
