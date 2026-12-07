# P2 绑定状态（2026-12-07）

**结论：** 项目 32 KiB shim 与 direct SPL build 已在**同一个 workflow、同一个 TOC 包**上完成端到端绑定，CI 通过。

## 1. 做了什么

`h700-spl-direct-build.yml` 新增五步，把原先分离的两条链合并：

1. `build-h700-second-stage.sh --out /work/p2` 构建 BL33 shim（最小变体）；
2. `h700-toc-replace-item.py` 把 stock `toc1-package.bin` 的 `u-boot` item 换成项目 shim → `toc-project.bin`；
3. `h700-payload-binding.py` 复核 item 字节 / SHA / entry / vector；
4. direct SPL 构建改为消费 `--package /work/toc-project.bin`（不再是 stock 包）；
5. 输出 `binding-manifest.json`，串联 shim / TOC / SPL 三段 SHA 与两个子 JSON。

## 2. 前置发现

`BASEOS_TOC_FNV` 不是固定常量，而是由 `attach-early-mmc` 阶段按包现算：

```
build-early-mmc.py:231  -DBASEOS_TOC_FNV=0x{fnv(package):08x}u
```

因此换包后 FNV 自动一致，不需要手改常量——这也是 P2 能成立的前提。

## 3. 尺寸问题与处理（选 C 方案）

`--bl33` 布局（部署槽）比 reproduction 路径更紧，加入性能观测后溢出：

```
33,336 / 32,768   超 568 B      首次尝试
33,008 / 32,768   超 240 B      门控 CPUX + SCTLR + CPU 标定三段
通过              门控失败分支 FAT 诊断组 + CCU 读回
```

做法是给 `--bl33` 变体加 `-DSHIM_MINIMAL_BL33=1`，把这些**只用于诊断**的观测编译排除；观测版仍可在其它变体构建。没有放宽断言、没有扩槽。

**副作用（正向）：** `H700 minimal LK link regression` 由长期失败转为 **success**（run @ `c670d41b`）。

## 4. CI 证据

```
run 47812951422  @ 9e4a275d  H700 direct SPL build audit  success
artifact  h700-spl-direct-audit  0.35 MB

shim_raw_sha256    = 09005266af05bd83dba083cafe72f58f53c289ac051c593dc3e1b644a1dbc5c1
toc_project_sha256 = bc2460467c809aeb67217e5b37936a19ee9af4b45339bb2ecd5c95328962bf93
spl_elf_sha256     = 81e0d710729c395dd9e1742c90c521c4139f5cd97ab83567b7b4d525e338586f
spl_config_sha256  = 18ae725b6aa2ff46466fec6cd55e594bb8052e6975ea802e28ed01440c43d855
payload_binding / toc_replace 两个子 JSON 均已生成
```

同一 workflow 内还运行了绑定变异测试（`scripts/test-h700-payload-binding.py`）。

## 5. 边界

- 只产 host audit artifact，**不产** Boot0/capsule/installable 镜像；
- 未写卡、未上机、未改安全门（`bootable / installable / hardware_qualified / H700_MEMORY_LAYOUT_APPROVED / payload_execution_authorized` 仍全为 false）；
- 最小变体排除的是**诊断输出**，不是校验逻辑：CRC、fail-closed 跳转判断、TOC 读取规则均未改动。

## 6. 剩余

- P1a 的两条（`sunxi_mmc_send_cmd_common` 内部寄存器逐项对照、输入 SHA/FNV 写入同一 manifest）仍未闭合；
- P3/P4/P5 按 2026-12-07 方案继续，全部 host-only。
