# H700 native loader 产物重建（GitHub Actions，2026-12-07）

## 1. 目的

在没有本地 Linux/Docker 的情况下，用 GitHub Actions 重跑 BaseOS fork 的 native loader 构建，产出供审计的：

`loader.bin`、`image.bin`、`firmware.bin`、`manifest.json`、`native-generated.h`。

产物仅作审计，不写卡、不执行 payload、不改变任何硬件门。

## 2. 输入来源

| 输入 | 来源 | 校验 |
|---|---|---|
| `boot-prefix.img` | 官方 prepared bundle `baseos-prepared-20260914.tar.zst` | SHA-256 `86a0186b…719f`（BaseOS 固定） |
| U-Boot v2026.10 归档 | GitHub `u-boot/u-boot` tag | SHA-256 `f943a883…c739`（BaseOS pin） |
| boot-package / boot.img | 由 `tools/kernel_gzip.py prepare` 从 `boot-prefix.img` 生成 | 由 BaseOS 自身断言 |
| BaseOS 源码 | fork `dengzhan007/BaseOS-MultiFrontend` pin `cbe253a4` | `git fetch` 指定 commit |

## 3. 工作流

`.github/workflows/h700-native-artifacts-rebuild.yml`：

1. 安装 clang、lld，并把 `/usr/bin/ld.lld` 映射到 BaseOS 期望的 rustup 路径；
2. 浅克隆 BaseOS 到 pin；
3. 下载并校验 U-Boot 归档，放入 `work/h700-loader/mainline/`；
4. 下载并校验 prepared bundle，只抽取 `rg34xx/boot-prefix.img`；
5. 运行 `scripts/rebuild-h700-native-artifacts.py`：
   - 以 BaseOS 根为 cwd（其工具要求），把 `tools/` 加入 `sys.path`；
   - `kernel_gzip.prepare` 生成 `boot-gzip/{boot.img,boot-package.bin,manifest}`；
   - `verify-fleet.prepared_inputs` 生成 inventory（`boot0.bin`、`env.bin` 等）；
   - `native/build.py` 构建 loader/image/firmware 与生成头；
6. 上传 `native/` 与 `inventory.json`。

## 4. 结果

**run 47751287753 @ `8d1daf86`：job `rebuild` succeeded**，产物 artifact 名 `h700-native-artifacts`。

调试过程中修掉的真实缺口（均已固化到脚本/工作流）：

- BaseOS 工具必须在仓库根目录运行；
- `tools/fdt_edit.py` 需要加入 `sys.path`；
- native 构建需要 pinned U-Boot 归档在 `work/h700-loader/mainline/`；
- `native/build.py` 依赖 rustup 布局的 `ld.lld`，CI 用符号链接满足；
- 依赖 `zstandard` 与 `unicorn`；
- 切 cwd 前必须把输入路径解析为绝对路径。

## 5. 边界

- 这是**重建产物**，不是设备上已部署的 native generation；字节是否与现场一致需与现场 `baseos,*`/generation marker 对照；
- 未做硬件验证、未写卡、未执行；
- `H700_MEMORY_LAYOUT_APPROVED`、`payload_execution_authorized`、DMA 等保持原值（false/disabled）。
