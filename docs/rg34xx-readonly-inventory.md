# RG34XX 只读启动链信息采集

## 用途

这个采集器为 Anbernic RG34XX（非 SP）收集现场启动链证据，供后续核对 BaseOS 的准备固件和启动交接研究。它不改写启动区，不安装 loader，不改变 U-Boot 环境，也不重启设备。

默认输出放在设备的 /tmp，避免把采集文件写进用于启动的 FAT 分区。输出目录可以通过第二个参数指定；指定其他目录会在该文件系统创建普通报告文件。

## 采集内容

| 文件 | 内容 |
|---|---|
| boot0-primary.bin | 原始 SD LBA 16 起采集的 128 KiB Boot0 区域；解析器按头部声明的 64/128 KiB 镜像长度截取 |
| boot0-secondary.bin | 原始 SD LBA 512 起采集的 128 KiB Boot0 区域；解析器按头部声明的 64/128 KiB 镜像长度截取 |
| toc1-package.bin | 原始 SD LBA 32800 起的 0x140000 字节 TOC1 包 |
| env-partition.bin | 可选：通过 sysfs 的精确 GPT PARTNAME=env 动态发现后读取完整分区（最大 64 MiB），不假设固定分区号 |
| live-fdt.dtb | 内核提供 /sys/firmware/fdt 时保存的 live FDT |
| live-fdt.json / toc1-extracted/dtb-report.json | 自动解析 live FDT 与 TOC1 静态 DTB 的 RAM、reserved-memory、面板、PMIC、USB、bootargs、framebuffer；新增 CPU 节点的 `cpu-supply`、`operating-points-v2`、regulator、NVMEM cell 和 thermal-sensor phandle/provider 参数解析。结果是设备树静态声明，不等于实际电压/频率/温度读回或已批准 OPP |
| env-report.json | 解析 key=value 变量并扫描 CRC32 头偏移/sector-aligned 环境长度；报告 CRC 覆盖长度与实际 GPT 分区大小。CRC 有效证明该映像内部一致，但不单独证明 U-Boot 已选中它 |
| cmdline.txt / cpuinfo.txt / meminfo.txt | 运行时内核启动参数、CPU 与内存信息 |
| iomem.txt / interrupts.txt | 内存资源范围与中断状态 |
| page-size.txt / page-size-source.txt | 优先通过 getconf 读取 PAGE_SIZE；不可用时尝试从 /proc/self/smaps 的 KernelPageSize 获取，并记录来源，用于把 CMA PFN 换算为物理 byte range |
| debugfs-memory-reservations.txt | 若内核导出 debugfs CMA/memblock 节点，只读采集 CMA base_pfn/count/order_per_bit 与 memblock memory/reserved；不触碰 alloc/free 控制节点 |
| memory-map-report.json | 自动将 CMA PFN/count（存在 PAGE_SIZE 时）转成物理区间，并解析 memblock memory/reserved 的起止地址；支持普通空格格式与 RG34XX 的 `, size:NNNK` 格式，保留端点计算的精确字节长度；即使 PAGE_SIZE 缺失也会解析 memblock，并与 live FDT framebuffer、RAM 和 meminfo 交叉引用 |
| partitions.txt / mounts.txt | 块设备分区及挂载状态 |
| device-and-block-layout.txt | 设备树 model/compatible、块设备 sysfs 与分区标签 |
| gpt-sfdisk.txt 或 gpt-fdisk.txt | 系统提供 sfdisk 或 fdisk 时生成分区表文本 |
| dmesg-hardware-lines.txt | 与 DRAM、面板、PMIC、MMC、串口、保留内存相关的内核日志行 |
| kernel-driver-provenance.txt | 只读采集运行内核版本、build-id/notes、可导出的 config，以及平台设备/driver 绑定、模块名和筛选后的现有日志；现已包含 DMA、IOMMU、CPUCFG/CPUSCFG、PSCI 相关配置和 sysfs 绑定。不会映射或读取寄存器，不访问 `/dev/mem`，不调用 SMC/PSCI。该文件描述的是 Linux 启动后的运行状态，不代表 BL31→BL33 交接瞬间的 owner 状态 |
| kernel-build-id.json | Windows host parser `tools/inspect_linux_kernel_notes.py` 从 `kernel-driver-provenance.txt` 的 `/sys/kernel/notes` 原始 ELF note hex 中解码 `GNU NT_GNU_BUILD_ID`；即使旧内核未导出 `/sys/kernel/build_id`，只要 notes 可读仍可提取 build ID。它锁定运行中的链接内核构建，不等于 source revision，也不证明对应源码公开。既有 2026-11-28 RG34XX 报告解码值为 `a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68`。 |
| tee-ion-runtime.txt | 只读采集运行内核 identity/config（若导出）、ION/TEE 设备节点、ION debugfs heaps、ion-sunxi platform driver 绑定、/proc/modules 及 ION/TEE/DRM/CMA 相关 dmesg；不会调用 ION ioctl、SMC 或写 debugfs 控制节点 |
| cpu-power-runtime.txt | 只读采集 CPU online/present、cpufreq policy/当前频率、thermal zone/trip、regulator class/debugfs 电压状态、clk_summary，以及 NVMEM device name/size/of_node 元数据；仅当 provider 节点精确匹配 `sunxi-sid-ng@03006000` 时，额外读取 DTS 声明的 speed cell（offset 0、2 bytes）与 thermal calibration cell（offset 0x14、8 bytes）；不 dump 整个 NVMEM 区域，不改 governor、频率、电压、时钟或热 trip | 同时只读探测通用 `/sys/devices/soc0` 的 machine/family/soc_id/revision 属性，不收集 serial/chipid；如果节点未导出会明确标记。 对每类 sysfs 接口会区分节点不存在、节点存在但无可读属性和实际读到数据，避免将旧内核未导出接口误判成零值。
| sid-cell-report.json | 由 `tools/inspect_h700_sid_cells.py` 将 `cpu-power-runtime.txt` 内两个限长 cell 解码为结构化 JSON：speed cell 仅显示 little-endian 原始 u16、匹配 vendor 字面值的诊断标记；thermal cell 显示四个 u16 和传感器字段。始终输出 `opp_authorization=not_approved` / `calibration_status=not_certified`，不提供 OPP mask 或 DVFS 放行结论 | JSON 同时原样保留 generic SoC bus 的 machine/family/soc_id/revision 字段（若 sysfs 有导出），但这些值不用于推导 OPP 或代替 vendor revision 服务。 并增加 `mainline_reference_decode`：输出 upstream Linux reference candidate bin / revision ambiguous / unsupported 三种诊断状态；通用 `soc0/revision` 不会被当作 SMCCC revision，所有状态仍保持 OPP 未授权。 另附 `mainline_reference_decode`：只按固定 mainline Linux decoder 识别 direct reference bin、需 SMCCC revision 的歧义 raw values 或 unsupported values；仍永久保持 `opp_authorization=not_approved`。 对 `SMCCC_RET_NOT_SUPPORTED` 的上游默认 bin 2 行为，本项目明确不予沿用；只要真实 SMCCC revision 不可用，歧义值仍保持 `candidate_bin=null`。
| raw-sha256.txt | 原始启动区文件 SHA-256 与两份 Boot0 比较结果 |

LBA 16、512、32800 和 TOC1 长度 0x140000 来自 BaseOS-MultiFrontend 的 H700 启动链采集/装载代码。采集器只适用于与这些布局一致的 RG34XX/BaseOS SD 镜像；如果现场读取结果和固件清单不一致，应先解释布局差异，不要直接把镜像视为损坏。

需要特别区分两种已记录的 TOC1 指纹：

- RG34XX 原始厂商包：BaseOS 的兼容性调查记录 SHA-256 为 56371d984e29e74db63009ce27f829eb0a55ce9007ee5e40c52479b22418af3。这个值对应 BaseOS H700 native-handoff/compatibility 研究中的厂商 TOC1 输入。
- BaseOS RG34XX gzip 启动优化的输入 TOC1：manifest/kernel-gzip.json 中的 package_sha256 为 6c380adb6e4f16aa535da25f665706b0a6118b542947859aad5931f4baa9ac28。该值是 tools/kernel_gzip.py 在任何修改之前要求匹配的原始输入包 hash，不是脚本生成的 gzip-patched 输出包 hash。脚本随后会修改 U-Boot 的 Android 压缩选择指令、相关 checksum，以及 DTB 中的 debug_mode 和五个 USB controller status；生成的包必须与对应 boot image 配套安装。

因此，现场 hash 应先与设备当前安装的 BaseOS 启动方案比对。仅仅不匹配其中一个值不能判定损坏；更高版本或其他启动方案可能有独立指纹。2026-11-22 首轮 RG34XX 实机采集结果和组件级解释见 [现场只读 Inventory 报告](rg34xx-live-inventory-2026-11-22.md)。具体修改边界见 BaseOS 的 tools/kernel_gzip.py。

## Windows 一键采集

在项目仓库根目录打开 PowerShell，连接 RG34XX 的 ADB 数据线后执行：

    powershell -ExecutionPolicy Bypass -File .\scripts\run-rg34xx-inventory.ps1

脚本会确认只连接了一台已授权的 ADB 设备、确认 ADB shell 为 root、读取 /proc/cmdline 并校验整盘设备与 root 分区一致，然后自动 push 采集器、运行只读采集、pull 报告、解析两份 Boot0、解包 TOC1，并用 FDT 检查器分别输出 live-fdt.json 与 TOC1 内 dtb-report.json。采集器会优先通过 sysfs 中的精确 PARTNAME=env 查找环境分区并读取完整分区（限制 64 MiB），不硬编码 p3；若找不到且存在 by-partlabel/env 链接，才使用该链接作为兼容回退。Windows runner 会自动运行 env 解析器并输出 env-report.json；只要 debugfs 快照存在就运行 memory map parser 输出 memory-map-report.json。PAGE_SIZE 可用时将 CMA PFN/count 换算为 byte range；PAGE_SIZE 缺失时仍解析 memblock（其地址本身是 byte address），CMA 仅保留原始 PFN/count。`kernel-driver-provenance.txt` 现额外收集 DMA/IOMMU/CPUCFG 相关 kernel config、platform device/driver 绑定、模块和已有 dmesg 线索；仅走 `/proc`、`/sys` 与 `dmesg` 只读接口，不执行寄存器读取、PSCI/SMC 或驱动加载。缺少 config、设备或绑定时会明确保留 NOT_PRESENT/空结果，不把它解释为硬件未启用。 新增的 tee-ion-runtime.txt 会检查运行内核 config 导出、ION/TEE 设备节点、ION heaps debugfs 与 ion-sunxi driver 绑定，并筛选 vendor DRM/TEE SMC 日志；该步骤只读文件/节点，不触发 ION ioctl 或任何 SMC。 The generic SoC bus attributes are only captured when exported; the collector deliberately avoids vendor `sunxi_info/sys_info` and `/dev/sunxi_soc_info`. In the pinned `sun50iw9` SID driver, `sunxi_get_soc_ver()` uses `sid_rd_soc_ver_from_ce()` (not the pure-SID branch), which temporarily enables/restores CE CCU clock/reset fields; the sys_info output also includes serial/chipid. Do not call that path in the read-only collector. 新增的 `cpu-power-runtime.txt` 只读采集 Linux CPUFreq、thermal、regulator 和 clock readback；NVMEM provider 只会在 live sysfs `of_node` 精确指向 `sunxi-sid-ng@03006000` 时读取两个 DTS cell，不会读取整个 NVMEM。 Windows runner 随后执行 SID cell 离线解析器生成 `sid-cell-report.json`。speed cell 解析只输出原始 u16，不将 vendor cpufreq switch 转成有效 OPP mask：固定 vendor `sun50i-cpufreq-nvmem.c` 存在 2-byte cell / `u32 *` dereference 长度不匹配风险，详见 CPU DVFS 专项文档。固定来源是 [sun50iw9p1.dtsi](https://github.com/qiaoweibiao/T507_Kernel/blob/98fcc7d3f112e51b0edfb71536da89cb2115106f/arch/arm64/boot/dts/sunxi/sun50iw9p1.dtsi) 的 `speed@00 { reg = <0 2>; }` 和 `calib@14 { reg = <0x14 8>; }`；同一固定内核的 [sun50i_sid.c](https://github.com/qiaoweibiao/T507_Kernel/blob/98fcc7d3f112e51b0edfb71536da89cb2115106f/drivers/nvmem/sun50i_sid.c) 将 NVMEM view 映射到 SID 硬件窗口偏移 `0x200`。因此采集器读取 NVMEM provider view 的 byte offset 0/length 2 与 offset 0x14/length 8，而不是把硬件 MMIO offset 直接当 NVMEM file offset。live-FDT 解析器会将 CPU 的 regulator/OPP/NVMEM/thermal phandle 与 provider cell arguments 关联，但这些 DT 静态声明不等于当前硬件读回。若目标 Linux 4.9 内核未导出某类 cpufreq/thermal/regulator/NVMEM sysfs 节点，报告会写入 `NOT_PRESENT`；若目录存在但属性不可读，会写入 `NO_READABLE_...`，两者都不应被解释为电压/温度/频率为零。SID cell 若没有可读 NVMEM binary attribute，也会明确报告未读取，不会回退为 guessed MMIO access。默认结果保存在 build/rg34xx-inventory-时间戳/。多个 ADB 设备同时连接时用 -DeviceSerial 指定；root 参数不是 /dev 块设备时，在确认真实启动 SD 整盘后用 -BlockDevice 显式指定。

该快捷脚本要求 Windows PowerShell 5.1 或 PowerShell 7、Android platform-tools 和 Python 3。ADB shell 必须为 root；若设备 ADB 不是 root，请按下方方法在 root SSH shell 执行采集器。

## 在设备上运行

优先使用 ADB 把脚本临时传入 /tmp：

    adb push scripts/collect-rg34xx-readonly-inventory.sh /tmp/rg34xx-inventory.sh

设备 ADB shell 具有 root 权限时：

    adb shell "sh /tmp/rg34xx-inventory.sh /dev/mmcblk0 /tmp/rg34xx-readonly-inventory"

然后把整个输出目录拉回电脑：

    adb pull /tmp/rg34xx-readonly-inventory ./rg34xx-readonly-inventory

也可以从 root SSH shell 运行同一脚本：

    sh /tmp/rg34xx-inventory.sh /dev/mmcblk0 /tmp/rg34xx-readonly-inventory

如果不提供第一个参数，脚本会尝试从 /proc/cmdline 的 root=/dev/... 推导整盘设备；若系统使用 PARTUUID 等 root 形式，必须显式传入整盘设备，且先人工确认它确实是当前 RG34XX 启动 SD 卡。

## 在电脑上解析 Boot0 与 TOC1

分别检查两份 Boot0 副本：

    python3 tools/inspect_h700_boot0.py ./rg34xx-readonly-inventory/boot0-primary.bin -o ./rg34xx-readonly-inventory/boot0-primary.json
    python3 tools/inspect_h700_boot0.py ./rg34xx-readonly-inventory/boot0-secondary.bin -o ./rg34xx-readonly-inventory/boot0-secondary.json

工具会验证 eGON.BT0 标记、头部声明的镜像长度及 Allwinner checksum。采集器固定读取 128 KiB；解析器按头部声明长度截取并计算 checksum，当前测试覆盖 64 KiB 和 128 KiB 两种镜像。随后输出 0x38、0x9f4、0xa74 三组 32-word DRAM 参数候选。0x38 主候选位于 Boot0 第一扇区，可能在 DRAM training 时变化，因此同时报告整段 SHA-256、第一扇区 SHA-256 和第一扇区之后的主体 SHA-256。0x9f4 和 0xa74 位于第一扇区之后；若它们在两份副本间不同，不能仅凭“首扇区会变化”解释，必须结合两份 JSON 的主体 SHA-256 与原始参数 words 单独审查。工具不会仅凭参数内容断言实际训练成功，也不会据此自动生成 DRAM 设置。


在项目仓库根目录执行：

    python3 tools/parse_h700_toc1.py ./rg34xx-readonly-inventory/toc1-package.bin -o ./rg34xx-readonly-inventory/toc1-extracted

程序会验证 TOC1 item 数量、表格边界、名称、偏移、长度、重叠与整体 SHA-256，并在 items/ 下提取各组件。manifest.json 会记录整个包与每个组件的 SHA-256。当前解析器验证 Allwinner 包头 magic、包长度、checksum stamp、MIE; 表标记、四个组件名、每项 368 字节、名称 64 字节、offset/size/encryption/type 字段和 IIE; 项尾标记；并验证 payload 不越界、不重叠。

它不验证厂商签名、不解析 Boot0 DRAM training 的语义，也不证明 payload handoff ABI。提取成功只表示容器布局通过边界检查。

## 对比与解释规则

1. TOC1 整包及内部 u-boot、monitor、dtb、dtbo 的 SHA-256 与 BaseOS 准备固件清单比对。
2. Boot0 的 primary/secondary 副本不要简单要求整段逐字节相同。BaseOS 研究记录指出 Boot0 会在启动时改写训练相关头部字段和 checksum；需要按 Boot0 的已知可变区域解释差异，同时核对可执行主体。
3. env 采集按 GPT PARTNAME=env 动态定位并读取完整分区（最多 64 MiB）；解析器只在标准 CRC32 与候选头偏移/sector-aligned 环境长度匹配时标记 CRC valid。注意 GPT env 分区大小不必等于 CRC 有效环境映像长度；本机实测为 16 MiB p3 内含 128 KiB CRC 有效映像。CRC 有效也不单独证明 U-Boot 已选中它。
4. live FDT、/proc/iomem、/proc/meminfo、boot_fb0/display reserve 和设备树保留区共同用于判断安全 RAM 区域。解析器会比较 boot_fb0 的 base/stride/height 计算范围与 disp_reserve=size,base 参数；不得把 framebuffer 当作 payload 可用内存，也不得只凭某个 Linux 入口地址推定空闲内存。
5. 当前 prepared hashes 是仓库准备输入指纹，不是本次测试机 live readback。只有采集报告与这些指纹完成差异解释后，才能更新目标机启动链基线。

## 安全边界

采集报告中的 /proc/cmdline、live FDT bootargs 和 env-partition.bin 可能包含设备序列号、MAC 地址、私有启动变量或其他设备专属信息。默认只保存在本机 build/ 目录；不要将原始 env/FDT/命令行文件直接提交到公开仓库或公开 Issue。需要公开分享时先检查并脱敏，原始数据仅在可信的私有渠道传递。

- 对启动 SD 的原始块设备只使用 dd if=... of=报告文件；不会向块设备发起写命令。
- 不执行 fw_setenv、flashcp、nand、sunxi-fel、reboot、poweroff 或任何 Boot0/TOC1/U-Boot 写入。
- 不尝试进入 Boot ROM 下载模式，也不改变设备环境变量。
- 脚本会在报告输出目录创建文件。默认 /tmp；不要把输出目录指定到 boot 分区或其他只读/重要分区。
- 若任何原始区间短读或输出路径已存在，脚本会报错退出，不会自动猜测替代偏移。

## 验证

主机 CI 对采集脚本运行 sh -n，Windows runner 进行 PowerShell 语法检查；静态检查所有 dd 输出都指向报告目录，并用纯合成数据测试 Boot0 checksum/DRAM 候选解析、TOC1 容器边界与 checksum、FDT 的内存/reserved-memory/initrd/firmware OP-TEE 节点/ION heap/面板/PMIC/USB/bootargs/CPU supply/OPP/NVMEM/thermal phandle 解析，U-Boot env 的 key=value 提取、CRC 覆盖范围识别和损坏 CRC 拒绝，以及 CMA/memblock PFN/物理区间解析、缺失接口处理、CPU power sysfs/debugfs 只读边界和禁止读取 NVMEM 原始字节的静态安全检查。它不需要真实设备固件，也不会向硬件写入。
