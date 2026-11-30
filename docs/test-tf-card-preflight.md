# RG34XX 专用测试 TF 镜像：写卡前检查清单

**状态：** host-only 镜像组装器已提供；当前输出仍是 \`bootable=false\`、\`installable=false\` 的候选镜像。此清单不构成设备执行授权。

## 1. 输入要求

完整源镜像**无需用户提供**：已从 BaseOS-MultiFrontend 最新成功 RG34XX test-image run [#44694656416](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/44694656416) / artifact #14609459432 获取。build commit `d2003a0543ab9d5508bb2be890d7e4d1d8b9a745`；解包后的 1,498,415,104 B image SHA-256 `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`。此构建的 `boot` 分区、p4+40 MiB firmware 与 p4+48 MiB BOL4 均与当前 pinned native generation 精确匹配。不要使用 RG34XX SP 或不同 generation 的镜像。

另需同一代配套产物（来自 LK pairing artifact #15344845895）：

| 输入 | 预期 |
|---|---|
| LK raw | 6,252 B，SHA-256 `40c6ad62d8058a17ce975dd7f1a25754efd2a350b5dd1a0a20e2d6553b08a491` |
| native firmware | 287,232 B，SHA-256 `845b601993717c4e2c4b9602d4be1492f0f2d02280adda8ad73d3cbfbc257ded` |
| SPL | 49,152 B，SHA-256 `b9ffa2396b6b5153e3e37a38311dc3eb1cec953c98ef3c506b12296e42cf0c69` |
| capsule | 131,072 B，SHA-256 `55c62e4f469b578dcfb73937809dee51c620ba359e66d4028810940f26deb569` |
| generation | `7f27078b518cd6ec7853b6c3715fe9d8bf7e9d1ca8d5e3d4d59722b52b51c3d7` |

另需对应的 native、SPL、capsule 三份 manifest。所有输入必须绑定同一 generation。
## 2. 镜像组装器做什么

\`scripts/build-h700-test-tf-image.py\` 只创建一个新的普通文件，不接收 \`/dev/sdX\`、\`PhysicalDriveN\` 或其他块设备路径：

1. 校验整盘镜像的主/备 GPT header 和 partition-array CRC。
2. 校验 \`boot\` 分区几何：起始 LBA 303104，长度 131072 sectors（64 MiB）。
3. 校验源镜像 LBA16 的 primary Boot0：允许精确 pinned 64 KiB stock eGON，或 checksum-valid 的 128 KiB BaseOS eGON；并校验 LBA512 的 64 KiB secondary Boot0 exact stock hash，以及 capsule 内嵌原厂 Boot0/SPL。BaseOS CI image 当前使用 128 KiB primary eGON。
4. 校验源 p4+40 MiB 原生 firmware 与 p4+48 MiB BOL4 的 pinned SHA-256。
5. 校验 LK raw、native manifest、SPL manifest、capsule manifest、generation、firmware extent、eGON checksum 与配套关系。
6. 在**输出副本**中仅替换两个范围：LBA16 起的 128 KiB capsule，以及 p4+40 MiB 的 287,232 B firmware。
7. 读回验证两处新内容、LBA512 备份 Boot0 和 p4+48 MiB BOL4 未改变，并逐字节比较声明修改范围之外的全部数据。

## 3. 生成候选镜像

从 GitHub Actions 的 NON-INSTALLABLE RG34XX LK pairing artifact 解压配套文件，按参数传入原始整盘镜像和对应 manifest：

\`\`\`sh
python3 scripts/build-h700-test-tf-image.py \\
  --source-disk /path/to/baseos-rg34xx-1.5.3-multi-frontend-test.img \\
  --lk-raw /path/to/lk-bl33-overlay-layout.bin \\
  --capsule /path/to/capsule.egon.bin \\
  --firmware /path/to/firmware.bin \\
  --native-manifest /path/to/native/manifest.json \\
  --spl-manifest /path/to/spl/manifest.json \\
  --capsule-manifest /path/to/capsule/manifest.json \\
  --output-dir /path/to/new-output-directory
\`\`\`

成功后生成 \`rg34xx-h700-test-candidate.img\`、\`preflight.json\` 和 \`SHA256SUMS.txt\`。输出目录必须不存在；禁止覆盖先前的候选或原始备份。

## 4. 写卡前人工检查

- [ ] 确认设备是 RG34XX **非 SP**，不是 RG34XX SP / RG353PS。
- [ ] 源镜像来自已核验的 BaseOS-MultiFrontend CI artifact；build commit 与 SHA-256 记录在 `preflight.json`，不把用户原卡当构建输入。
- [ ] 原卡已物理拔出并妥善保存；后续只使用可牺牲、可替换的专用测试卡。
- [ ] 候选镜像 \`preflight.json\` 中所有 \`readback_checks\` 均为 \`true\`，且 \`source_unchanged=true\`。
- [ ] 候选镜像 SHA-256 与 \`SHA256SUMS.txt\` 一致。
- [ ] 目标测试卡容量不小于镜像文件大小，逻辑扇区大小为 512 B；确认系统识别出的整盘设备路径，不使用分区路径。
- [ ] 目标卡所有分区已卸载；确认不会误选电脑内置盘、原系统卡或其他外接盘。
- [ ] 写入前再次核对目标设备型号、容量、可移动属性和设备路径；写入后整盘读回并与候选镜像逐字节/哈希核对。
- [ ] 保留原卡不动；若测试失败，断电后移除测试卡，恢复原卡。

## 5. 当前禁止事项与剩余门槛

**当前不得据此镜像直接上机启动。** 组装器验证的是文件和布局，不等于实机 BootROM 执行证明。当前 capsule 位于 stock primary LBA16（8 KiB）；独立 H700-family ROM 分析报告支持 128 KiB image load，并在 primary checksum failure 时回退 LBA512。该报告涉及 RG34XX-SP 与 RG40XX V，但原始 ROM dumps 未公开，因此对本机 RG34XX 非 SP 仍属家族级佐证，不是直接硅片资格化。通用 Allwinner 文档中的 LBA256 位置不能覆盖这份 H700-specific LBA512 证据，也不是把候选移位的理由。真正未闭合的门仍包括 BL33 槽硅片侧 ownership、跨 RMR3 的物理 WDT 保持、UART0 板级接入与观测。

因此当前状态仍为：

\`\`\`text
bootable=false
installable=false
hardware_qualified=false
device_io_performed=false
payload_execution_authorized=false
H700_MEMORY_LAYOUT_APPROVED=false
\`\`\`

“原卡不碰、测试卡可换”接受的是测试介质可恢复性，不等于 DRAM ownership 批准，也不等于允许上机执行。真正首测前仍须完成独立 memory/observation/execution gates，并由现场操作者取得明确的该次启动授权。首测输出验收采用 **UART0 可读字符**，不再使用“亮灯/黑屏”作为替代验收。
