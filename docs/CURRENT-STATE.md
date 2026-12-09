# 当前状态（唯一事实源）

## 2026-12-09 production SPL stack-path update

CI #170 / run `48211193150` exact production artifact has been rechecked. The early console chain is resolved through `printf → _vprintf → putc_normal → putc → serial_putc → _serial_putc → ns16550_putc`; LF reaches `schedule`, whose only early cyclic registration is `mmc_cyclic_cd_poll → mmc_getcd`. The exact MMC profile has `board_mmc_getcd=-1` and `sunxi_mmc_ops.getcd=NULL`, so the callback takes the constant-present path; scheduler re-entry is stopped before a second frame is allocated.

New exact production frame sums: the normal post-registration `printf` LF→schedule→MMC cyclic path is 528 B; DRAM `udelay→schedule→cyclic` 544 B; DRAM `mctl_calc_size→printf→schedule→cyclic` 640 B; DRAM panic-format 672 B; PMIC/TWI wait→schedule→cyclic 704 B. Pre-registration `mmc_init` error-print paths are 768 B because the sole `cyclic_register` call is on a separate success-return branch and `schedule` returns before its prologue when the cyclic list is empty. The conditional `mmc_set_mod_clk` error-print path is 864 B; the independent report's 1,040 B proposal incorrectly included schedule/callback frames not active on that branch. The checkpoint write timeout path is 960 B without scheduler warning. A conditional nested warning path is 1,216 B at warning entry / 1,248 B high-water if the MMC cyclic callback exceeds 5 ms while the outer timeout `printf` remains active; the callback itself is a 64 B no-loop/no-MMIO path, but no hard no-preemption/timer-stall bound is established. The SD/MMC initialization timeout-recovery path is 1,024 B. These are static path sums, not a global maximum, safe capacity or runtime high-water.

The conditional vendor-handoff path is also bounded: `board_init_f → baseos_early_mmc → baseos_vendor_handoff → baseos_checkpoint → mmc_bwrite → mmc_poll_for_busy → printf → schedule → cyclic` is 960 B on the checkpoint timeout/error branch without the scheduler's >5 ms warning print. If that callback exceeds 5 ms, the nested warning `printf` adds a further 256 B net (the callback frames have returned), producing a conditional 1,216 B warning-entry snapshot / 1,248 B character-emission high-water. The exact `sunxi_mmc_ops` object has NULL card-detect and busy-poll callback slots; no unresolved callback is silently assumed absent. The 1,024 B SD/MMC init timeout path remains the largest non-warning recovery path. The local-Agent report's 1,040 B `mmc_set_mod_clk` path is corrected to 864 B because its branch bypasses the only `cyclic_register` call at `0x28a0c`; `schedule` therefore returns before allocating its 80 B frame. At direct ERET, the three caller frames remain live (32 + 64 + 112 = 208 B); from early SP top `0x508c0`, the conditional handoff SP is `0x507f0`. The handoff stub itself allocates no stack. This is a live-frame boundary, not permission to reuse the abandoned stack. The 1,024 B unconditional path reaches SP `0x504c0`; the 1,248 B conditional high-water reaches `0x503e0`, 924 B above consumed trampoline end `0x50044` and 128,832 B above the next mapped live SPL BSS end `0x306c0`. These are geometry checks, not a configured stack limit or guard. A `board_init_f` disassembly traversal covers 141 function symbols and 26 indirect sites; the active serial/MMC/I2C/block/cyclic callback targets are now resolved. The six dynamic-stack `.su` functions are not in this over-approximate set. The PMIC/TWI read→wait→udelay→schedule→cyclic path is 704 B; the linked `twsi2` adapter fixes bus ID 2, excluding the invalid-bus printf branch. Production #170 control-flow audit also proves `baseos_early_mmc` has no `ret`: it enters WFI or vendor handoff followed by WFI. Therefore current direct-SPL never returns from `board_init_f` to `board_init_r`, and does not execute `spl_relocate_stack_gd`; relocated GD, simple-malloc and stack-top are now marked `standard-spl-board-init-r` / `active_in_direct_spl=false` in the stage map. Only the SRAM early stack is active in this candidate. Direct SPL audit #171 / run `48220501916` completed successfully and reproduced #170 raw SPL, ELF and map hashes with the same 111 SPL `.su` files / 1,047 records. P3 boot-contract #55 / run `48220544119` passed the relocated-profile checker and mutation tests. The production config has `CONFIG_IRQ=n` and `CONFIG_ARMV8_SPL_EXCEPTION_VECTORS=n`; no standard SPL IRQ stack is configured, but asynchronous EL3/SError/abort behavior is not thereby proven impossible. Alternate stdio/MMC configurations, stack guard and hardware high-water remain open. See [production SPL stack-bound audit](h700-p1-spl-early-stack-bound-20261209.md). No device I/O or image operation.


## 2026-12-09 SRAM-C ownership audit: no paint range proven

The independent local-Agent audit `reports/h700-p1-sram-c-owner-stack-paint-audit-20261209.md` was reviewed against the production SPL ELF/map, captured primary Boot0, matched vendor BL31, and the current stage map. Verdict remains `NO_SAFE_PAINT_RANGE_PROVEN`; no stack paint/canary is authorized. The H700-specific SRAM-C physical map, mux bit semantics/current state, clock/bus-gating state, secure attribution, and VE/DE/DMA/other-master quiescence are not proven. H616 SRAM-C geometry and `0x03000004[24]` CPU/DE2 mux semantics remain reference-only and must not be treated as H700 facts.

The audit adds stage-specific historical users: primary outer Boot0 SP anchor `0x57000`, its consumed trampoline `[0x50000,0x50044)` and saved-state helper `[0x52000,0x52048)`; conditional inner Boot0 SP anchor `0x58000` and BSS `[0x2e1a8,0x2e810)`; direct-SPL active early stack/GD/malloc/BSS; and matched vendor BL31 SYSTEM_SUSPEND standby copy `[0x20000,0x29410)` with relocated helper stack top `0x57ff0`. These are distinct stages/lifetimes, not simultaneous owners. The BL31 path is conditional standby behavior, not evidence it runs during SPL. Boot0/BL31 stack low-water and the full SRAM-C mux/alias lifetime remain unknown.

H700 downstream evidence adds a DE33 SRAM-C consumer declaration (`allwinner,sram = <&sram_c 1>`) in the Batocera H700 display patch, but this is Linux board integration, not proof of DE activity during SPL or of H700 silicon mux state. The H616/Linux reference polarity is corrected: SYS_CFG `0x03000004[24]` is CPU=0 / DE2=1; a `sun50iw9p1` BSP's CPU-mode setup clears this bit and disables VE/DE gate/reset bits, but its declared SRAM-C base differs from the H616 reference and is not an RG34XX live-state observation. BaseOS's `sram_c_untouched_after_release` and register assertions are Unicorn-emulator checks, not hardware readback. The direct-SPL candidate's statically reconstructed conditional high-water reaches SP `0x503e0`; `[0x50044,0x503e0)` (924 B) remains only an address-geometry candidate, not a proven writable guard. The v2 device run proves CPU access only for the actually exercised BSS and stack subranges, not exclusive ownership or adjacent SRAM-C. Keep all SRAM-C paint/canary proposals blocked. Next host-only work is to disassemble the exact captured RG34XX stock TOC1 U-Boot item (`reports/rg34xx-inventory-20261128-2356-bootfmt/toc1-extracted/items/u-boot.bin`, 1 MiB, SHA-256 `4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127`) and trace any `SYS_CFG+0x4[24]`, `SYS_CFG+0x0[0]`, VE/DE BGR gate/reset writes before kernel/standby handoff. This is the exact RG34XX captured BL33 binary and is more probative than generic `sun50iw9p1` BSP source. Keep the gate closed if the disassembly cannot establish the control flow. No MMIO, image build/write, or device test is authorized.

## 2026-12-09 exact stock BL33 SRAM-C trace reviewed

The independent report `reports/h700-p1-stock-uboot-sram-c-register-trace-20261209.md` was reviewed against the pinned 1 MiB RG34XX TOC1 U-Boot item (SHA-256 `4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127`) and matched vendor BL31. Verdict: `BL33_DOES_NOT_PROGRAM_SRAM_C`. BL33 has no code reference to SYS_CFG `0x03000000/0x03000004`; no direct stores to CCMU DE/VE BGR `0x0300160c/0x0300169c` were located. Its clock descriptor tables contain DE/VE offsets, so indirect table-driven DE clock gating remains possible but unproven. BL33 does not establish SRAM-C state before Linux.

The same report identifies vendor-BL31 instruction-level stores: `0x03000000 <- 1` and `0x03000004 <- 0x01000000` at `0x480018c4/0x480018cc`, with a clearing sequence at `0x480018e8/0x480018ec`, and a second set sequence at `0x48001c2c/0x48001c30`. Under the H616/Linux reference mapping only, bit0=1 selects VE SRAM and bit24=1 selects DE2 for SRAM-C; these are **not CPU-owned mappings** under that reference. H700 silicon semantics remain unqualified. Static code presence/reachability does not establish which set/clear path executes on this board's cold boot, nor the live mux/gate state. Direct-SPL bypasses BL31 and cannot inherit its SYS_CFG setup; treat SRAM-C and VE SRAM as unconfigured/unknown, never assume CPU ownership.

This result does not reopen any SRAM-C paint/canary interval. `NO_SAFE_PAINT_RANGE_PROVEN` remains in force. The report does not resolve DE/VE BGR writes: BL33 has descriptor-table entries, but no direct store; BL31 SYS_CFG writes are distinct from CCMU BGR writes. Next host-only task: resolve the exact BL31 function boundaries, all callers, conditions, and control-flow ordering around the three SYS_CFG write sequences (`0x480018b4`, `0x480018e4`, `0x48001c20`) to determine whether set/clear operations are cold-boot, suspend/resume, or alternate/recovery paths. Static presence alone does not establish cold-boot execution. No MMIO, image build/write, or device test.

## 路线状态澄清（2026-12-08）

最小镜像/启动链路线没有被推翻。P0 bounded watchdog 验证及此前最小 LK 镜像构建/启动工作仍是有效的阶段性证据；`bootable=false` / `hardware_qualified=false` 表示当前候选尚未完成完整硬件资格化，不代表此前测试失败。继续按“最小可诊断 LK → 完整运行时 → Linkslot 集成”推进。当前暂停的是扩大 payload/allocator/DMA 使用范围，直到 P1 内存所有权与 cache/MMU 属性安全门关闭。另：T113/H6 配置对 `dram_region_mbytes` 的注释/单位存在命名歧义，不能仅凭字段名把 0x50 换算成 80 MiB carveout；详见 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md)。匹配 RG34XX 的 BL31 二进制现已静态追踪到 secure-memory descriptor parser：它通过 runtime SMC FID `0x80000095`/`0xC0000095` 注册 callback，枚举 SMC descriptor 并构建软件 range table；这不是 H700 parser 源码、不是本机 runtime invocation，也不是已应用的 DRAM attribution。A733/sun60iw2 日志只能作为格式旁证，不可借用其地址或运行时结论。

## direct-SPL 路线范围修正（2026-12-08）

stage map v7 与最终 SPL ELF 确认当前 direct-SPL 只复制 TOC 的 u-boot item；monitor/DTBO/DTB 均为 vendor-handoff-only，不在 direct-SPL 活动路径。因此 Knulli DTB 的 dram_region_mbytes=0x50 和 BL31 SEC mem parser/log 是 stock/vendor 路径证据，不是当前 direct-SPL 首要阻断；stock memblock 的 16 MiB BL31 reservation 也不自动适用于 direct-SPL，更不因此变成可分配内存。P1 五部分静态审计已完成；DRAM owner、security attribution 与 cache/PoC 仍未闭合。CPU1–CPU3 根据 H616 manual 默认 reset 状态及候选 ELF no-release path 预期 held-reset，但 H700-specific equivalence/live status 尚未确认。详见 P1 breakdown 与 T8 ownership。

## 2026-12-09 H616 reference manual cross-check（H700 equivalence pending）

- [Allwinner H616 User Manual Rev.1.0](https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf) 是当前 H700 build（`CONFIG_MACH_SUN50I_H616=y`）的最近公开参考；RG34XX boot-package [DTS](https://github.com/knulli-cfw/knulli-linux/blob/knulli-main/package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts) 也声明 `compatible = "allwinner,h616", "arm,sun50iw9p1"`，支持 H616-family 匹配，但仍不代替 H700 专用 TRM。
- CPU reset：手册默认 CPU0 reset deasserted、CPU[3:1] reset asserted；候选 ELF #167 只设置 CPU0 RVBAR，`smp_kick_all_cpus` 是 `ret`，未发现 C0_RST_CTRL / RVBAR1–3 写入。因此 CPU1–CPU3 **预期 held-reset**，但 H700 等价性与 live reset 状态仍未确认。
- Cache/reset：手册 C0_CTRL_REG0 默认值表示 L1/L2 在 reset 时自动 invalidate，但 SYSBAR 与 cache-maintenance/shareability broadcast 默认关闭；候选 ELF 未修改 C0_CTRL_REG0。A64 RMR reset entry 的 M/C/I 预期关闭；Boot0/FEL RMR 前缓存状态与 dirty-line 可见性仍未实测。
- Security：手册定义 SMC（`0x03007000`）与 SPC（`0x03008000`）为 Secure-only controller；SPC 控制外设安全属性，SMC 控制 DRAM/master 安全属性。DMA_SEC_REG（`0x03002020`）默认所有通道 Secure。候选 ELF 未发现这些控制器的初始化；SPC 手册没有给出 UART0 的默认安全属性/bit mapping。
- 候选 SPL 只见 UART clock/reset 初始化；`gtbus_init` / `clock_init_sec` 为空、无 `tzpc_init`，未见 SPC/TZASC 设置。已对部署链匹配的 vendor BL31（107,216 B，SHA-256 `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`）完成主入口可达静态审计：`0x48002c78` 例程写 14 个 SPC decode-port SET registers、CCU security switch=`0x7`、R_PRCM security switch=`0x7`、DMA_SEC_REG=`0xfff`（按 H616 参考寄存器语义，bit 0–11=Non-secure、bit 12–15=Secure；非 H700 live readback），并写 `0x030080e0=1`（语义未分类）。这些是静态可达写入，不是 live readback；TF-A 源码警告 SPC 写入可能受 fuse erratum 影响，UART0 port/bit mapping 仍未确认；主入口安全例程未见已知 SMC master/region attribution 写入；full-image scanner 另有 SMC aperture `0x030070a0/a4/a8` 访问：`+0xa0/+0xa4` 已映射到 PSCI suspend/resume state save/restore；PC `0x480073d4` 属于 helper `0x480072e8` secure-memory descriptor enumeration。该 helper 的 parser callback table 经 runtime SMC FID `0x80000095`/`0xC0000095` 注册，descriptor table 又被 `0x480063dc` interval-overlap consumer 使用。它不是 BL31 primary cold-boot security setup，也不是已证明的 DRAM/master attribution 写入；目标机是否实际调用该 runtime service 未知。另，candidate ELF 的 A32 hook 会写入 `fel_stash`，但精确 ELF 的 `boot_media=0` 映射到 `BOOT_DEVICE_MMC1`；`return_to_fel` 唯一调用者是注册为 `BOOT_DEVICE_BOARD` 的 `spl_board_load_image`，因此 stash 消费者不在正常 MMC1 loader 路径，只属于 FEL return fallback。它不是当前正常 MMC1 启动的独立 A-blocker；若要保留 FEL return 兼容性，仍需确认 A32 入口 cache-off/非缓存属性，或证明 stash store 在 RMR warm reset 前可见。hook 只有 DSB/ISB，没有显式 D-cache clean/invalidate；stock SPL2 的 `DC CISW` 路径不适用于此 hook。详见 [direct-SPL state-transfer timeline](h700-p1-direct-spl-state-transfer-20261209.md)。**当前 direct-SPL 绕过 BL31**，且候选 SPL 自身无等价设置，不能继承部署链 BL31 的安全配置。v2 UART 输出发生在 Secure EL3，不是 P4 shim 的 Non-secure EL1 实测。故 UART0 NS permission、DRAM attribution、DMA NS policy 仍 blocked；详见 [NS security setup gap](h700-p1-ns-security-setup-gap-20261209.md) 与 reports 分支 matched-BL31 audit #586。
- 详细证据与边界见 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md)；无新实机操作。


## 2026-12-08 snapshot-halt v1 实机测试授权已取得（已消费）

- 用户已明确授权：将本节精确 SHA 的诊断镜像写入**独立、可替换 test TF**，进行首次 RG34XX snapshot-halt 观测。授权仅覆盖这一次受限诊断；原系统卡不得写入、修改或用作测试卡。
- 镜像 SHA-256：`5faee4af48e3273df32a2b56d67c110892385592d6c3117652b55184e1dbf46b`；压缩镜像 SHA-256：`76aeec598872725a739f816637a0ad76977ede5b6bfe97ebd5e6246fe9aaaa8a`。文件大小 1,498,415,104 bytes；仅 primary eGON LBA 16–271（128 KiB）与 pinned source image 不同。
- 授权不包含：写入原系统卡、扩大 SPL/payload、TOC read、BL33 copy、启动 Linkslot、固件升级、MMIO/security-register 写入、allocator/DMA 启用或宣称 P1 资格通过。
- 首测目标仅为采集 pre-TOC CPU0 snapshot（SCTLR/TTBCR/TTBR0/TTBR1/DACR 等已定义字段）并验证诊断 SPL 在 TOC package read 前停止。该镜像有效 primary 可能挂起且**不保证自动 fallback**；用户必须确认有独立测试卡、原卡已取出并妥善保存，且能手动断电后恢复原卡。
- Host CI run `48058668981` 成功；artifact `16166441613` 已下载并在当前工作环境重新校验压缩镜像 SHA。preflight `device_io_performed=false`、`original_card_modified=false`、`payload_execution_authorized=false`、`hardware_qualified=false`。授权后仍需用户实际写卡并提供 UART/屏幕现象；本次对话没有对物理设备写卡。
- 首测执行边界：写入前核对下载文件 SHA；只向独立 test TF 写入完整 raw image；确认写盘工具目标盘容量/盘符无误；首次上电捕获 UART 115200 日志和现象，等待约 30 秒即可结束观察；若无输出/挂起，手动断电，取出测试卡，恢复原系统卡。不要反复重启或尝试其他镜像。
- 观察结果回传后只分析快照字段和 halt 位置；P1 memory owner/cacheability/permissions、secondary cores、TrustZone、IOMMU 与其他 bus master 仍需独立证据。

## 2026-12-08 snapshot-halt v1 首次实机观测：未取得寄存器快照（已由 v2 取代）

- 用户确认独立 test TF 已成功写入并完成校验；首次启动 UART 采集共收到 107 bytes，包含两次 SPL banner。不是串口静默，但未出现 `EL1ENTRY`，没有 SCTLR/TTBR0/TTBR1/TCR/MAIR 值。
- 结果定性：`SPL_OUTPUT_PRESENT_SNAPSHOT_NOT_OBSERVED`。只能证明启动早期串口曾输出，不能证明 snapshot logger 已执行，不能推断 CPU0 的 MMU/cache/page-table 状态，也不能将 P1 标为通过。
- 静态复核 patcher 与 pinned BaseOS `native-boot.c`：当前 halt 变体将 logger 放在 `baseos_vendor_handoff()` 的 `sunxi_board_init()` 和 checkpoint 31 之后；启动 banner 则由更早的 `preloader_console_init()` 输出。现有 host audit 验证 logger 符号、MRS 顺序、printf 路径和 ELF 控制流，但不能证明执行到该位置时 UART 仍然可用，也不能由两条 banner 区分具体停止点。
- 因此“`sunxi_board_init()` 后 UART 状态变化/输出路径失效”仅是待检查假设，不是根因结论。下一步先做 host-side 源码/最终 ELF 控制流与 console 生命周期审计，核实 checkpoint 31 前后所有可能早退路径及 UART clock/pin/console 是否被改动；不要立即重刷或反复上电。
- 当前测试卡保持原样，原系统 TF 未动。已有授权只覆盖 SHA `5faee4af...` 的这次观察；任何修改 logger 位置或重构后的新镜像都必须重新给出 SHA、preflight 和风险边界，再请求单独实机授权。P1 gate、payload/allocator/DMA 安全限制不变。

## 2026-12-08 snapshot-halt v1 test-TF image 已完成 host-side packaging（历史产物）

- H700 snapshot-halt test image workflow #12 / run `48058668981` @ `0d05dc68` **success**；artifact `16166441613`（`h700-snapshot-halt-test-image`，约 107.3 MB zip）。
- Packager unit tests、pinned BaseOS source artifact SHA、两个 SPL artifact 下载、源镜像结构验证、诊断 SPL 输入绑定、镜像生成、LBA16-only byte comparison、输出 GPT/secondary Boot0/p4 firmware/BOL4 完整性检查、压缩与 SHA256SUMS 生成均通过。
- pinned source image SHA-256：`6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`。输出 image：1,498,415,104 bytes，SHA-256 `5faee4af48e3273df32a2b56d67c110892385592d6c3117652b55184e1dbf46b`；压缩 image SHA-256 `76aeec598872725a739f816637a0ad76977ede5b6bfe97ebd5e6246fe9aaaa8a`；primary LBA16 128 KiB SHA-256 `3041586eeff4e2f05458d99600f8c401ebea2c354e1f2c9cff82d0648af03878`。
- preflight 明确确认：仅 LBA16 起 256 sectors / 131,072 bytes 改变；其余镜像字节完全一致；secondary Boot0、p4 firmware、BOL4 与源镜像匹配；输出 primary eGON length/checksum 有效。
- **资格边界不变：** `device_io_performed=false`、`original_card_modified=false`、`payload_execution_authorized=false`、`hardware_qualified=false`、`bootability=not-tested-on-silicon`。该镜像不是安装包或发布镜像；有效 primary 若在硅片上挂起，不保证自动 fallback，可能需要手动断电/取出测试卡。
- 下一步进入一次明确的硬件观测授权门：向用户提供精确 image SHA 与 preflight 摘要，请用户确认使用**独立、可替换 test TF**；原系统卡保持原样。首次测试只观察 pre-TOC snapshot/halt 行为，不执行 TOC package read、BL33 copy 或 payload；不以本次 host CI 通过宣称 P1 memory/cache/MMU gate 已关闭。

## 2026-12-08 snapshot-halt v1 image packaging 实施进度（历史记录）

- 已新增 host-only packager `scripts/build-h700-snapshot-halt-test-image.py` 与单元测试 `scripts/test-h700-snapshot-halt-test-image.py`。设计约束：只替换 pinned source image 的 primary eGON 区域 LBA 16 起 256 sectors（128 KiB）；将 48 KiB diagnostic SPL 补零并重封 eGON length/checksum；验证 ELF/map/raw/audit/build-inputs 的 SHA 绑定、Boot0 内嵌参数匹配、production 与 diagnostic package SHA 一致、production TOC FNV 通过且 diagnostic 在 TOC read 前停止；构建后逐字节比较 LBA16 以外的整张镜像，并复核 GPT、secondary Boot0、p4 firmware、BOL4 均未变化。
- 已新增 workflow `.github/workflows/h700-snapshot-halt-test-image.yml`，从已通过的 direct-SPL run `48053836340` 与 BaseOS artifact `14609459432` 取固定输入，输出 zip、preflight、source/output reports 和 SHA256SUMS。该 workflow 不含块设备访问或写卡步骤。
- 首次 workflow run `48055715159` 因 job-level runner context 配置失败；修正后 run `48058047614` 确认 packager 单元测试通过，BaseOS source artifact 下载成功，SHA-256 精确匹配 pinned `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`。同仓库 SPL artifact 下载曾因 `gh run download` 失败，改用 artifact API 后两个 ZIP 均已成功下载；检查 ZIP 内容发现 snapshot 文件位于根目录、production build-inputs 位于 `spl-direct/` 子目录，workflow 路径已修正。
- run `48058304680` 随后暴露 audit schema 绑定错误（实际字段为 `diagnostic_raw_sha256` / `diagnostic_elf_sha256`，并无预期的通用 `raw_sha256` / `elf_sha256` / `map_sha256`）；packager 已按真实 artifact schema 修正，并移除不存在的 map-hash 绑定。run `48058387168` 又暴露单元测试 fixture 的过期参数，已修正调用签名。最新 retrigger commit `0d05dc687e2d4f9a4bdec91043310820e2ea2cb3` 尚未返回 workflow run 记录。故 packaging CI **仍未通过**，不能发布镜像或安排实机测试。
- 下一步：先确认修正后的 workflow 确实触发并取得 job logs；再逐项修复测试/跨仓库 artifact 下载问题。只有 packager tests、源镜像验证、LBA16-only diff 和输出镜像完整性全部通过后，才请求用户对精确 SHA 的独立 test-TF 进行一次性实机诊断授权。原系统卡保持不动；P1 memory/cache/MMU gate 不因 snapshot-halt 成功而关闭。

## 2026-12-08 safe snapshot-halt 诊断变体已通过 host CI

- H700 direct SPL build audit #166 / run `48053836340` success；boot audit tools #2741 / run `48053836279` success。诊断 artifact `16163179915`：raw SHA-256 `3441213f60ea920cb6d3897ade78bbd00bcc4cbfbfde97a8f06f66ec1d2d73e7`，ELF SHA-256 `d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326`，48 KiB raw，logical end `0x2b140` / offset `0xb140`，tail 3,776 B。
- halt 点在 `sunxi_board_init()` 与 checkpoint31 后、TOC package read / u-boot item copy 前。最终 ELF 在 logger PC `0x23cc8` 后只有 `nop; b .`，无 direct handoff / ERET / payload。审计字段：`verdict=checked`、`direct_handoff_called=false`、`toc_package_read_before_halt=false`、`bl33_copy_before_halt=false`、`parks_in_el3_after_snapshot=true`。
- 生产 baseline raw SHA 精确匹配 `808c15da...53c999`；生产与诊断构建使用同一 package SHA `d1f720cf...5286e0f`。生产构建 FNV audit 通过；halt 变体在 TOC read 前停止，其 FNV audit 明确为 not-applicable。
- 已知 early-stack diagnostic logger path 528 B；SP `0x508c0` 到已消费 trampoline end `0x50044` 的 2,172 B 是阶段复用边界，不是栈限制；下一段已知 live SPL BSS `[0x30000,0x306c0)` 距 SP 131,584 B。`spl-bss` 已加入 stage map 并由 checker 与 ELF BSS metadata 对照；global early-stack maximum / silicon high-water 仍未证明。fixed-window tail 3,776 B 仍为独立 image-capacity 数据。该候选未写卡、未启动、不可安装，P1 gate 不变。
- 任务 1 当前 direct-SPL 的 active early-stack 调用链、console/cyclic、DRAM/panic、PMIC/I2C 和 vendor-handoff 路径已完成一轮静态组合；最大非告警恢复路径 1,024 B，另有依赖 cyclic callback >5 ms 的 1,248 B conditional warning high-water（入口 1,216 B）。标准 `board_init_r` relocated stack/GD/simple-malloc 已证明在当前 non-returning `baseos_early_mmc` 路径不可达。剩余是 early stack extent/guard、callback 5 ms timing/exception contract、所有错误/备用 profile 的全局最大值和 silicon high-water；无需新的实机测试。
## stock Linux TEE / memblock 证据更新（2026-12-08）

已复核 reports 分支 2026-11-27 RG34XX 只读采集：FDT 有 OP-TEE SMC 节点，但内核报 `api uid mismatch`，无 `/dev/tee0`/`teepriv0`；secure ION heap base/size 为 0 且无分配。故 stock Linux 本次没有可用 OP-TEE device/secure ION 分配证据，不代表 EL3/TrustZone 未运行。stock/live FDT 无 `/reserved-memory` node；post-boot memblock 的 `0x48000000–0x49000000` 16 MiB 与 sun50iw9p1 DTS 的 BL31 reservation 相符；另有 `0x7ec00000–0x7fc00000` 16 MiB reservation 无名称，owner/purpose UNKNOWN。Knulli/MustardOS H700 DTS 重复使用 `dram_region_mbytes=<0x50>`，MiB 是高置信度配置意图，但 H700 parser、base/limit、direct-SPL 下是否生效仍未知。详见 [P1 breakdown](h700-p1-memory-owner-breakdown-20261208.md)。

## P1 新增高优先级线索（2026-12-08）

Knulli RG34XX boot-package 的 monitor.bin 与 reports 分支实机采集 monitor.bin 完全一致（107,216 bytes）。Knulli DTS 明确声明 `iommu@030f0000` provider/phandle 0x28，并被 DTC 编译、打包；stock TOC1 DTB 缺 provider 是两个 DTB 内容差异。DTS 的 `dram_region_mbytes=0x50` 同样沿用在 H6/H616 等其他 Allwinner BSP 配置，不能证明 H700 实际 secure carveout 的 base/limit；secure ION heap base/size 也为 0。stock DTB 与 live FDT 的 memory 分别为 512 MiB / 1 GiB；RG34XX Boot0/U-Boot 二进制字符串与 Allwinner vendor source lineage 表明，Boot0 实测 DRAM size 可经 handoff 由 U-Boot FDT fixup 更新 /memory，公开同版 BL31 sibling log 也报告 1 GiB。该差异已有高置信度解释，但精确调用链仍待确认。parser、secure-region 运行时设置与 FDT 修正仍未闭合。另找到同版 BL31 的 RG35XX H UART 日志：TSP entry 为空且 tspd_fast 初始化失败，未打印 secure-memory 地址；仅作同版旁证，不替代 RG34XX 读数。不猜地址、不探测 MMIO。详见 [P1 memory-owner breakdown 第 6 部分](h700-p1-memory-owner-breakdown-20261208.md)。TOC1 package 没有 OP-TEE/BL32 item，Boot0 的 secureos_exist 标志仅反映 OP-TEE 是否加载；它不代表 BL31/TrustZone/secure DRAM 关闭。所有 gate 继续 blocked。

## 2026-12-08 P1 memory-owner 五部分静态审计结论

**2026-12-09 latest stage-map validation：** 新增 `spl-bss` runtime range `[0x30000,0x306c0)`，checker 要求其与 `spl.bss_base/bss_bytes` 一致；mutation tests 覆盖缺失/错配 BSS。H700 P3 boot contract #52 / run `48207701253` success（四项 BSS/stack anchor tests 均 PASS）；P3 #51 / run `48207667292`、boot audit tools #2745 / run `48207667236` success；direct SPL build audit #168 / run `48207589943` 与 payload binding #44 / run `48207589874` success。23-stage 两两范围审计得到 9 组相交，全部由不同 phase/reuse evidence 解释，无未声明 overlap；两个 stack anchors 无 extent，仍不在 byte-range checker 的排他证明内。23/23 cacheability/permissions 仍 unknown，checker `errors=[]`、verdict `incomplete`；这些是 host CI，不是设备资格验证。

五部分交叉审计已完成，P1 **仍未关闭**。stage-map v7 有 23 个 stage；本轮将 post-DRAM relocated GD/malloc/stack-top 归类为 `standard-spl-board-init-r` 备用 profile、`active_in_direct_spl=false`，因为 production #170 中 `baseos_early_mmc` 无 `ret`，当前候选不会进入 `board_init_r`。当前 direct-SPL 的 early stack 仍只有 top anchor，没有固定 extent/guard。任务 1 已取得生产 `.su` 与 exact ELF/map，并逐项量化当前 active MMC、console/cyclic、DRAM/panic、PMIC/I2C、vendor-handoff 路径；最大 unconditional path 1,024 B，conditional scheduler-warning high-water 1,248 B（入口 1,216 B，尚未排除 >5 ms callback timing）。这不是全局最大或硅片 high-water。当前还需闭合 TOC/BL33/second-stage 的 cache/PoC、物理 owner、TrustZone 和其他 master 缺口。无新的实机测试需求；不猜 MMIO、不开放 allocator、不启用 DMA。所有硬件 gate 保持 false。详见 [P1 SPL early stack bound audit](h700-p1-spl-early-stack-bound-20261209.md) 与 [P1 五部分审计与 gate 决议](h700-p1-memory-owner-breakdown-20261208.md)。

## 2026-12-08 P1 memory-owner 第 4 部分最新结论

副核/secure-world/DMA/其他 bus master 静态审计已完成，详见 [P1 memory-owner breakdown 第 4 部分](h700-p1-memory-owner-breakdown-20261208.md)。direct-SPL 不启动 CPU1–CPU3；H616 reference + candidate no-release path 预期 held-reset，但 H700 等价性/live status 未确认；目标态为 Non-secure AArch32 EL1，但 direct-SPL 的 DRAM TrustZone attribution 未证明；当前 MMC 仅允许 PIO，DMA 保持 disabled；IOMMU、display/VE/其他 master 的 idle/outstanding transaction 状态 UNKNOWN。实机 `/dev/sunxi_soc_info` ioctl 0x00 返回 `SUNXI_SECURE_ATTR=0`（errno=0），仅表示驱动报告未启用 Secure Boot，不证明 SPC/CCU/R_PRCM、DRAM attribution 或其他 master 权限。**不批准 DRAM owner，不开放单核 allocator，不改变任何硬件安全门。** P1 第 5 部分冲突审计与第 6 部分 boot-package / stock DTB 来源交叉取证已完成；P1 仍 blocked。当前转向 safe snapshot-halt test-TF image packaging 与 preflight，不再重复 monitor/DTB 通用扫描。

**更新：** 2026-12-08
**工作分支：** `porting/linkslot-1.0.45-feasibility`（历史名称）
**最新功能代码基线：** `9cd4b0502f71a24750a4f9e96f58c838412c36be`（snapshot-halt 在 TOC read / BL33 copy 前停止；不改变 production SPL）
**已完成定向 CI：** H700 P3 boot contract #44 / run `47989330254` @ `68fa64b0` success（stage-map v7 + runtime-range overlap/phase-reuse mutations）；H700 direct SPL build audit #122 / run `47989330259` @ `68fa64b0` success；H700 payload binding #33 / run `47989330272` @ `68fa64b0` success。 新增 H700 direct SPL build audit [#125 / run `47990149265`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47990149265) @ `65252e93` success，CPU startup ELF checker `verdict=checked`、`errors=[]`，artifact `16136422188`；H700 boot audit tools [#2721 / run `47989956368`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47989956368) @ `f8002bae` success，RVBAR selector classifier 的 256 值用例在 Linux/Windows 均通过。 本轮源码提交 `c6c4e8fe` 触发的 AArch32/AArch64 compile check [#1049 / run `47991602743`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47991602743)、minimal LK link regression [#224 / run `47991602737`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47991602737)、payload binding [#34 / run `47991602685`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47991602685)、second-stage build split [#22 / run `47991602815`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47991602815) 与 P0 watchdog reproduction [#226 / run `47991602575`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47991602575) 均 success；Linkslot LK Rust feasibility [#1534 / run `47991602616`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47991602616) 的 `cross-compile` job 后续完成并 success。 新增 H700 pre-BL33 entry snapshot ABI [#1 / run `47993544725`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47993544725) @ `de7b63ce` success，artifact `16137779453`；19 条指令完全匹配 ABI contract，未发现数据内存或 MMIO 访问。 H700 pre-BL33 entry snapshot ABI [#4 / run `47994511431`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994511431) @ `3ad36973` success，`%016lx` SPL printf helper 为 32 B text、73 B rodata、0 B 自身 stack。Direct SPL build audit [#127 / run `47994893298`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47994893298) @ `c06614b3` success，artifact `16138389234` 的 `entry-console-audit.json` 为 `checked`，确认 console init precedes direct handoff，current 48 KiB raw image tail capacity 3,360 B。 H700 direct SPL build audit [#141 / run `47997933090`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47997933090) @ `54e6a154` success，artifact `16140186366`；独立 `--entry-snapshot-diagnostic` SPL 的 ELF/raw/map/`.su` 审计均 `checked`，诊断 raw SHA `3889d5b63187b519c06fec1bc0f1426fb039cb6e4edd3ff1325a2656602bb242`，默认生产 raw SHA 仍匹配 pinned `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`。诊断 image end file offset `0xb350`，48 KiB tail `3,248 B`；快照调用 `0x23dc4` 先于 direct handoff `0x23df4`；已知 nested frame sum `608 B` / 静态地址间隔 `2,172 B`，global early-stack maximum 与 silicon high-water 仍未证明。 去重后的 H700 direct SPL build audit [#142 / run `47998522012`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47998522012) @ `69156ad` 再次 success，diagnostic artifact `16139693547` 与 #141 的 ELF/raw/hash/stack 结果一致。H700 direct SPL build audit [#140 / run `47997856746`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47997856746) @ `71d35377` success，logger-linked console scope note 已正确。P4 production-LTO stack analyzer 已在 #120 / run `47986510065` success；#118/#119 曾因把 LTO 内联的 `fat_mount_partition` / `try_vbr` 当独立符号而 fail，#120 修正并加入 PIO recovery path 后通过。T9 direct SPL build audit #111 / run `47980006285` @ `f15b48e7` success。
**T8 P4 shim stack 静态路径已建立（非硅片高水位）：** #120 artifact `16135526398` 的 production LTO ELF enumerates 最大路径 3,140 B（root FAT open/directory read 与 PIO error recovery），对 8,960 B（`0x2300`）stack reserve 余 5,820 B；payload header/partial-sector path 2,116 B。另有 119 条 no-LTO per-function `.su` 记录，最大单函数 1,104 B。该工具明确 `global_max_proven=false`、`silicon_high_water_proven=false`；不缩小 stack。详见 [P4 shim stack usage](h700-p4-shim-stack-usage-20261208.md)。
**T8 补充收敛：** direct SPL build audit #167 / run `48177444100` 的 production ELF 将 TOC package 的 SPL-side 最后软件读取定位在 direct ERET 前：整包 FNV、TOC header/4 descriptors 解析，仅 u-boot item 复制到 BL33；最后 descriptor 名称比较后进入 checkpoint34 与 ERET。ERET 后当前 SPL 不再引用 buffer，但无 clear/free/reallocation/owner-transfer 证据；物理 owner/其他访问者仍 unknown。direct-SPL CPU startup audit 在所审 config/ELF 范围内未发现 multi-entry、spin-table、PSCI server 或 SMP kick 启动路径，RMR hook 只写一个选定的 primary RVBAR；CPU1–CPU3 live reset/power/parking 状态仍 unknown，未做设备寄存器读取。详见 [T8 memory audit](h700-t8-memory-ownership-20261207.md) 与 [CPU startup audit](h700-direct-spl-cpu-startup-audit-20261208.md)。
**T9 已闭合（host/ELF 范围）：** `0x6cc4b53f` 不是错误常量，而是 `0x78a9522d` 经 FNV prime `16777619` 的模 2^32 乘法逆元变换所得 preimage。GCC `forwprop3` 将 `(x * prime) != FNV` 等价变换为 `x != preimage`；run `47980006285` 的 object 与最终 SPL ELF 均比较该 preimage，回乘结果精确还原 package FNV。Builder 与 manifest checker 已同时验证 object、最终 ELF、源算法和 modular roundtrip；manifest recompute success。该结论不授予设备启动/部署资格。
**已验证移植基线：** Linkslot main 1.0.49，快照 pin `6122c8f2357ecae43295fdb1a158ff5ef7488325`  
**最新审查候选：** `upstream/linkslot` @ `608cb37e2cb0582296a06df35f706d39aba37233`（main/test 1.1.15、DEV 1.1.18；尚未导入）

## 0. 当前快照（2026-12-08）

**已闭合的 host / ELF / CI 子项**

- **P0/P0a：** ERET stub 与 direct caller CFG 的 host/ELF 子项已核验；patcher / workflow consistency 已修复。不是 silicon handoff 资格化。
- **P1 MMC read path：** T1 静态审计覆盖 `sunxi_mmc_send_cmd_common()` 的 22 个 MMIO 点与 6 个出口，没有 IDMAC 访问；FIFO 水位、timeout tick 和故障注入硬件语义仍未实测。
- **P2 manifest：** T2 manifest v2 对归档文件可独立复算；TOC1 replacement 已重算 Allwinner checksum 并通过 parser。direct-SPL builder 参数、package FNV、编译宏、object compare 与最终 SPL ELF compare 均已结构化记录；`0x6cc4b53f` 经 FNV modular-inverse proof 与 package FNV 等价，T9 host/ELF manifest gate 已闭合。
- **P3 window：** T3 checker 已将 2 MiB window / 4 MiB payload mismatch 判为 blocked；未批准扩大窗口。
- **P3 recovery：** T4 对正式 recovery policy 执行 1,560 条 host 序列故障注入；不证明真实持久化、掉电一致性或 watchdog 实测。
- **P4 generation：** T10 已确认 deployed `raw_capsule=True`、Linkslot rebuild `raw_capsule=False` 的模式差异；policy 多 2 个键、输入多 13 个源文件。Generation marker 保持不同，无重生成/部署。
- **P5 MMC source：** 已确认 candidate `lineage-on-allwinner/android_kernel_allwinner_4.9` commit `c326b869` 的 `sunxi-mmc.h:45` 有逐字匹配版本串；GitHub Build ID 搜索 0 hits，且相同字符串出现在其他 Allwinner 设备日志。仍是 `candidate`，未与设备 Build ID 匹配；DMA disabled。
- **P6 CI：** P3 boot contract #44 / run `47989330254`、direct SPL build audit #122 / run `47989330259`、payload binding #33 / run `47989330272` 均在 stage-map v7 commit `68fa64b0` success；#122 的 SPL config/ELF 固定了 runtime stack/malloc 地址。 H700 pre-BL33 snapshot ABI #1 / run `47993544725` @ `de7b63ce` success；该独立 host-only workflow 只编译采样 ABI 样例，不触碰生产 SPL/P4 镜像。direct SPL build audit #125 / run `47990149265` @ `65252e93` success，CPU startup ELF checker verdict `checked`、errors empty；boot audit tools #2721 / run `47989956368` @ `f8002bae` success，RVBAR low8 classifier 256 cases 在 Linux/Windows 通过。P4 stack-path analyzer #120 / run `47986510065` 与 boot audit tools #2718 / run `47988861669` success；T9 direct SPL build audit #111 / run `47980006285` @ `f15b48e7` success。active P4 shim `_end`、BSS、stack 与 120 B headroom 已由 map + ELF 记录并纳入 checker；生产 LTO ELF 已枚举 3,140 B 最大已知路径、保留 5,820 B 静态 reserve margin，但全局最大调用链与硅片 stack high-water 仍 unknown，物理 owner 仍 unknown。

**仍未闭合的 A-blockers / A-risk**

- **A-blocker：** T8 已确定 outer Boot0 `[0x20000,0x40000)`、trampoline `[0x50000,0x50044)`、saved-state `[0x52000,0x52048)` 与 inner Boot0/SPL2 阶段复用；旧 minimal-LK reference 的 `_end=0x4a003efc` 落在 32 KiB slot 内（不是当前 active shim）；checksum-valid TOC1 与 stage-map binder 已确认 monitor `0x1a2d0`、DTBO `0x920`、DTB `0x23400` 的包内 offset/size/目的地址。当前 direct-SPL P4 shim 的 hash-pinned ELF/map 已精确闭合 BL33 32 KiB 内部布局：`_end=0x4a007f88`，只余 120 B；shim 的 BSS `[0x4a0054fc,0x4a005c88)` 与 stack `[0x4a005c88,0x4a007f88)` 在 slot 内；`h700_shim_load_and_jump` 在 shim 仍执行、使用该 BSS/stack 时写入独立 second-stage `[0x50000000,0x50200000)`，CRC 成功后经 `bx` 跳转，不能将 BL33 slot 视为 loader-write 阶段已释放；同一 direct SPL audit #167 build log 的 second-stage demo raw 为 3,912 B，load end `0x50000f48`，BSS 64 B，独立 stack 4 KiB，`_end=0x50001f88`（总 footprint 8,072 B；2 MiB 是 loader window 上限而非该 demo 实际使用量）；production-LTO 已枚举 3,140 B 最大已知 stack path / 8,960 B reserve（余 5,820 B），但全局最大路径与本版本实机高水位仍未证明。此前 `_end=0x4a003efc` / 0x4104 headroom 是独立 minimal-LK host reference，不是当前活动 shim。post-boot Linux memblock snapshot 中 TOC package / BL33 slot / second-stage 三个范围均无 reserved overlap，CMA `[0x77c00000,0x7bc00000)` 亦不重叠；这只是 Linux 接管后的 reservation view，不是 pre-BL33/secure-world ownership 证明。仍未闭合：BL33 slot 与 2 MiB second-stage window 的物理排他 owner、完整硬件 lifetime、其他 CPU/secure-world/DMA/bus-master 访问及 cacheability/permissions。第 2 部分 source audit 确认 UART `H700_CMD_MEM_READ` 只链接到 second-stage `--payload` diagnostic/demo variant；当前 32 KiB P4 `--bl33` shim 不链接该 service。若选择该 demo payload，它可按命令对 `[0x03000000,0x50200000)` 做条件式 32-bit read，覆盖 TOC package、BL33 slot、second-stage，以及标准 `board_init_r` 备用 profile 的 relocated GD/malloc 地址（当前 direct-SPL 不初始化后者）；长度现限制为 4–32 B 且为 4 的倍数，上界检查已改为无溢出的减法形式并通过 host 回归。它不构成 DRAM writer 或后台扫描，但 aperture 包含 MMIO，部分读取可能有硬件副作用。TOC package `[0x42e00000,0x42f40000)` 的 SPL-side 最后软件读取由 #167 production ELF 精确定位在 descriptor loop 的最后一次名称比较之后、checkpoint34 与 direct ERET 之前；只有 u-boot item 被复制到 BL33。ERET 后 SPL 不再引用该 buffer，但未清零/释放/重分配，不能推导物理 owner 已转移或可复用；P4 shim 区间不重叠且无 TOC reader，demo MEM_READ 仅为条件式 reader。2026-12-03 的 P2 SCTLR/cache 诊断属于旧 vendor-BL31 入口，不继承为当前 direct-SPL 通过。direct handoff 不写 SCTLR/TTBR/TCR/MAIR；active P4 shim 在首笔 UART0 访问后才清 SCTLR.M/C，且无 cache clean/invalidate，因此 ERET 入口和第一笔 MMIO 的继承态、I-cache/脏行与属性/权限仍未知。 精确 ELF 证据见 [direct-SPL entry cache audit](h700-direct-spl-entry-cache-state-audit-20261208.md)。stage map 已把 second-stage 分成 BL33 loader 写入与 payload 执行两个顺序阶段；`config/h700-memory-ranges.json` 的 staging/descriptor 是测试 fixture，`h700-boot-memory.json` 是未来 4 MiB 目标契约，不属于当前活动区间。monitor/DTBO/DTB 是 vendor-handoff-only，direct-SPL profile 会跳过，除非保留 vendor fallback，否则不作为 direct path 活动区间。
- **A-blocker：** 2 MiB staging window 无法满足 4 MiB payload 目标；连续窗口或安全分块方案未设计。
- **A-blocker：** 真实启动链恢复、重复冷启动与 stock fallback 没有新的硅片证据；不得把 host recovery 序列测试当成持久化证明。
- **A-risk：** MMC FIFO 水位、timeout tick 单位和错误清理硬件语义未实测；仅在明确停止条件下处理。
- **A-risk（2026-12-09 refined）：** H616 manual 默认 CPU[3:1] reset asserted；candidate ELF 只写 CPU0 RVBAR，`smp_kick_all_cpus` 为 `ret`，未发现 secondary release path，因此 CPU1–CPU3 预期 held-reset。H700 与 H616 reset default 等价性及 live CPUCFG status 尚未确认；若匹配 H700 TRM 可证明，则不要求额外设备读取。
- **A-risk：** pre-BL33 快照诊断已编入独立 host-only SPL variant（默认生产构建不启用）：EL3 MRS 读取 `SCTLR_EL1`、`TTBR0/1_EL1`、`TCR_EL1`、`MAIR_EL1`，经既有 SPL console `%016lx` 输出。H700 direct SPL build audit #146 / run `48002576832` 的诊断 ELF/raw/map/`.su` 审计为 `checked`，artifact `16141554968`；诊断 raw `49,152 B`、SHA `6777146ea550196529a2e3897541805c4b070987876863df3c8f2404a44e2ec3`，ELF SHA `1eeeff0c19f01bdabbccccb5679afab3de3e779b6b0ad71067af504668db7c7d`，logical end offset `0xb350`、tail `3,248 B`；快照调用 PC `0x23dc4` 在 direct handoff PC `0x23df4` 之前。默认生产 raw SHA 仍精确匹配 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`。真实 ELF 证明 SPL `CYCLIC` 已启用，`baseos_early_mmc → mmc_init → cyclic_register` 将 `mmc_cyclic_cd_poll` 注册；NS16550 `putc` 在字节 `0x0a` 时才调用 `schedule()`。此前 CRLF logger 会触发该路径；已修正为 **CR-only（无 LF）**，audit 确认 `snapshot_output_contains_lf=false`、`ns16550_schedule_is_lf_gated=true`、`cyclic_callback_avoided_by_snapshot_logger=true`、`snapshot_logger_console_path_fully_accounted=true`。 最终 path-filter 复核 H700 direct SPL build audit #147 / run `48002595162` success，artifact `16141612370` 的诊断 JSON 再次复现相同 hashes 与所有 no-LF/cyclic flags。旧 #147 的 608 B frame sum 由 direct SPL audit #167 / run `48177444100` 的配套 diagnostic artifact `16224223616` 更新：logger 本身的 CR-only 串口回调路径已闭合，`snapshot_output_contains_lf=false`、`cyclic_callback_avoided_by_snapshot_logger=true`；当前 named frames 为 `board_init_f=32`、`baseos_early_mmc=64`、`baseos_vendor_handoff=32`、logger `=0`、`printf=176`、`_vprintf=144`、`putc=0`、`serial_putc=32`、`get_current=16`、`_serial_putc=32`、`ns16550_putc=0`，合计 `528 B`。与 consumed Boot0 trampoline end `0x50044` 的 early stack SP `0x508c0` 几何间隔为 `2,172 B`，该 trampoline 已在 SPL stack 使用前消费，可顺序复用；下一段已知 live SPL BSS `[0x30000,0x306c0)` 距 SP `131,584 B`。这只是地址几何，不是可用 stack budget；全局 early-stack 最大路径、其它潜在回调路径和 silicon high-water 仍未证明。诊断 ELF 没有刷卡、启动或执行；没有读取设备寄存器，入口真实值仍 unknown。#145 / run `48002486863` 与 #146 / run `48002576832` 均复现 no-LF 路径检查；#144 因 workflow 尚未传 `--config` 而失败，修正后通过。
- **A-risk：** generation identity 两值仍不同，但根因已解释为 raw/non-raw mode mismatch；MMC source 仍是 candidate，设备 Build ID 归属未证明。

**安全门（不变）**

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                          = disabled
```

**最近可核对证据：** T1 `47821641452` @ `1c3e0de9`；T2 `47822337377` @ `70f0f9f1`；T3 `47823346990` @ `cb1a7244`；T4 `47824669578` @ `637997b3`；T5 `47826297546` @ `0ed5720`；T6 `47827054740` @ `98a78e6f`；T7 五个 workflow 均在 `00436b7f` success。CI success 只表示各自检查通过，预期 incomplete/blocked 仍保持门关闭；当前没有可安装镜像。


## 1. 项目目标与架构

目标设备为 Anbernic RG34XX（非 SP）/ Allwinner H700 / 1 GiB DRAM。产品目标是独立裸机启动并直接进入 Linkslot，首期 GB / GBC / GBA；不依赖 Linux suspend，不设计 eMMC 回退。

长期架构固定为：
- C + ARM 汇编：LK/BL33、启动链、异常、H700 BSP/HAL 和硬件资源所有权。
- Rust `no_std`：Linkslot 前端与业务逻辑。
- C/C++：静态模拟器核心，通过窄版本化 Core ABI 接入。
- Python / Shell 仅用于 host 工具与 CI。

GammaOS Pico 是裸机架构参考，不是完整 UI 移植目标。产品行为约束见 [decisions.md](decisions.md)，详细分层见 [architecture.md](architecture.md)。

**平台范围硬约束：** H700 产品只呈现并运行 GBA、GB、GBC。FC/SFC/MD 即使保留为兼容性元数据也不得进入扫描、搜索、货架或核心选择 UI；Arcade/NeoGeo/FBNeo 与动态平台包不在产品范围。H700 no_std slot-model 现在提供 `Platform::H700_VISIBLE`、`h700_machines()`、`h700_machine_by_dir()` 与 `h700_linkslot_cores_for()` 作为设备侧准入接口；最后一个仅过滤 Linkslot 上游 CoreSpec 元数据，不代表最终 H700 核心清单。最终核心选择需遵循 [模拟器选择与存档兼容性](emulator-save-compatibility.md)：GB/GBC 默认 Gambatte、mGBA 可选；GBA 默认 mGBA、gpSP 备选，armGBA 为候选。隔离的 Linkslot 1.0.49 H700 App overlay 现已把货架初始化、网络跟随平台查找、ROM scanner、合集导入/导出、Web ROM 元数据解析、浏览器运行 ROM、Web 存档列表与存档路径校验统一限制为 GBA/GB/GBC；Quick Menu 仅显示 GB/GBC 遮罩。最新 host/App/Web 回归通过 run [#46586447713](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46586447713)：完整 Frontend 编译成功，App/Web 过滤测试 9/9、scanner 测试 1/1，C input ABI AArch32/AArch64 均通过。普通 Web 文件管理器仍是整卡通用文件浏览器，不等于游戏库入口。完整 Linkslot App 运行图尚未接入可启动 LK，也没有设备端 UI 验证；这不代表 1.1.15 已移植。

## 2. 里程碑

| 里程碑 | 内容 | 状态 |
|---|---|---|
| **A** | 最小、可诊断的 LK 入口与可重复交接 | **进行中**：P0/P0a 与 T1–T7 各自 host/static 范围有证据；T8 已纠正 Boot0/SPL2 runtime address map，但 memory owner/属性、T3 4 MiB window、durable recovery 与重复启动仍未闭合 |
| **B** | H700 平台运行时：timer/GIC、heap/newlib、console、SD/VFS、输入/显示/音频/RTC | **未开始**；等待 A 的重复启动证据 |
| **C** | Linkslot 产品、GB/GBC/GBA 核心、存档/同步、MOD、LAN 管理与发行 | **未开始** |

旧编号 M0/M1/M2/M3、M1-T*、M1-S* 均为历史口径；新任务只用 A/B/C。历史路线的说明保留在 journal 与相关专项文档，不再作为当前里程碑。

## 3. Milestone A：当前候选与证据

**当前候选目标：** pinned H700 SPL 的 TOC vendor-handoff direct ERET 路径，跳过 vendor BL31。P0/P0a 的共享 stub 与 caller CFG 有真实 SPL ELF/host 证据；T1 将 MMC TOC read path 静态追踪到 22 个 MMIO 点、6 个出口，无 IDMAC 访问。T1 不证明 FIFO/timeout 硅片行为。

**统一构建链：** P2 shim→TOC replacement→direct SPL 已在同一 workflow 合流。T2 manifest v2 可从归档文件独立复算，`toc-project.bin` 已归档；builder 结构化记录全部 `-DBASEOS_TOC_FNV` 值、object compare 与最终 SPL ELF compare。GCC 对 FNV 乘法比较采用模逆等价形式，checker 独立验证 preimage、prime、roundtrip 与 object/ELF 双侧 compare；H700 direct SPL build audit #111 / run `47980006285` success。

**Recovery / payload window：** T4 对 recovery policy 做 1,560 条 host 序列故障注入；真实持久化与掉电行为未验证。T3 已将 2 MiB staging window 对 4 MiB payload 目标的矛盾强制标为 blocked；窗口策略尚未设计。

**Generation / MMC source：** T5 已把 generation drift 缩小到 policy serialization 或 input bytes；T6 找到公开版本串精确匹配的 MMC source candidate，但尚未与设备 Build ID 建立归属关系。DMA disabled。

**当前阶段边界：** Milestone A 进行中，B/C 未开始。P1 memory-owner 五部分静态审计及冲突决议已完成，但 P1 blocker 未关闭；stage-map v7 的 23 个 stage 均未获 owner approval，cacheability/permissions 仍 unknown。实机 secure-status ioctl 报告 0（未启用 Secure Boot），不证明 SPC/DRAM attribution 或 CPU1–CPU3 状态。第 6 部分继续限定在 boot-package / stock DTB 的来源交叉取证；H700 官方 brief 仅证明模块存在，不提供寄存器级契约。详见 [P1 memory-owner breakdown](h700-p1-memory-owner-breakdown-20261208.md)。不得把 host CI 写成硅片验证，也不得因 secure-status=0 或静态审计完整而打开硬件门。

## 4. 未闭合阻断项

### 原 BL31 handoff 路线的硬阻断：BL33 槽硅片侧内存所有权与生命周期

> **路线边界（2026-12-07）：** 以下 owner 审计仍然阻断“继续让 vendor BL31 参与并使用该 32 KiB extent”的旧路线。当前优先评估 SPL 直启以跳过 BL31；这只消除 BL31 这一特定 owner，不能自动批准其它 CPU、DMA/IOMMU、secure-world 或第二级窗口。

- 候选使用 `[0x4a000000,0x4a008000)` 的 32 KiB loader extent；该范围不是通用 RAM 分配区。
- 匹配 BL31 的静态 / 合成 trace 在 first ERET 前记录 47,799 次 CPU DRAM data accesses，均位于 `[0x48000000,0x49000000)`，候选槽为 0 read / 0 write。
- 该结果不覆盖 DMA、其他 bus master、secure-world、cache alias、secondary CPU、动态地址或 silicon 差异；**不能批准槽位使用**。
- **BL31 / DMA 边界补充（2026-12-02）：** 匹配 monitor（107,216 B；SHA-256 `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`）的主入口路径存在一条可达写入：PC `0x48002cc0` → DMA_SEC `0x03002020`，值 `0x00000fff`。这只表示 DMA 通道安全归属配置，不表示通道已启用、取得 descriptor 或发生 DRAM transfer。全镜像启发式扫描在 DMA channel register 区间 `[0x03002100,0x03002500)` 未解码到候选，但其寄存器跟踪不是完整 CFG，不能排除间接访问、其他 master 或 secure-world 活动。详细证据见 [reports/minimal-bl33-bl31-memory-audit-20261130/README.md](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/minimal-bl33-bl31-memory-audit-20261130/README.md) 与 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。


- **DMA / IOMMU map 纠偏（2026-12-02）：** H700-family `sun50iw9p1.dtsi` 声明 `allwinner,sun50i-dma` 的 aperture 为 `0x03002000..0x03002fff`，但没有声明 DMA channel 数量；同一设备树还有 IOMMU `0x030f0000`，且 VE 节点引用它。新 inventory 已确认 Linux 阶段启用并绑定 DMA/IOMMU 驱动，但 family driver 仍未与内核 Build ID 精确匹配。既有 `[0x03002100,0x03002500)` 静态扫描只是有界候选范围，不能等价为“全部 DMA channel / IOMMU master 已排除”。剩余静态审计应集中在匹配 BL31/SPL 对 enable、descriptor、IOMMU context 和提交路径的可证写入；详见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。
- **P0 v3 的 P1 相关新增证据（2026-12-02）：** 实机运行时捕获 `DIAG_SP=0x4a003edc`，位于活动槽内；CPU0 BL33 连续输出 47 条心跳，覆盖 **159.674 s**，无 stock 回退标记。这证明该次运行中活动 CPU0 代码/栈路径持续可用，但不是总线访问跟踪，不证明槽位排他所有权或最大栈深。具体证据见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md) 与 reports 分支 `reports/p0-wdt-heartbeat-v3-20261202/`。
- **P1 owner 状态仍未闭合：** CPU1–CPU3 的交接/运行状态未知；DMA_SEC 的配置写入不等于 DMA 已启动，也不排除其他 DMA；secure-world 与异步访问仍未观察。P0 的 159.674 s 运行样本不改变这些 UNKNOWN。
- **Direct-SPL CPU startup（2026-12-08，host-only）：** 对 H700 direct SPL build audit #120 artifact `16135526398` 的 final ELF / `.config` 进行有界检查：AArch32 RMR hook 只通过一个选定的 primary RVBAR pointer 写入 `0x20060`；`MULTIENTRY`、`SPIN_TABLE`、`ARMV8_PSCI`、`SET_SMPEN` 关闭，弱 `smp_kick_all_cpus` 为 `ret`，无 SMC/HVC 指令。结论仅为在已检查的 U-Boot multi-entry/spin-table/PSCI-server 配置门、weak SMP hook 与直接分支引用范围内未发现副核启动路径，**不证明整个 SPL/前序 Boot0 的所有间接路径，也不证明 CPU1–CPU3 在 BL33 入口的 reset/power/parking 状态**；Boot0 前序状态、secure-world 与 bus master 仍未排除。见 [direct-SPL CPU startup audit](h700-direct-spl-cpu-startup-audit-20261208.md)。审计已接入 direct-SPL workflow；H700 direct SPL build audit #125 / run `47990149265` 已 success，artifact `16136422188` 内的 JSON 为 `verdict=checked`、`errors=[]`。
- **CPUCFG / PSCI whole-image cross-check（2026-12-02，CI #591/#614）：** matched BL31 首次入口 CPUCFG 路径是 CPU0 mode selection（依据 VER_REG 选择 `0x09010010` 或 `0x08100020`）；副核启动存在 request-driven `affinst_on` / CPU_ON callback `0x4800254c → 0x48002d78`。另一个非入口可达路径已对到标准 `PSCI_AFFINITY_INFO` SMC64 FID `0xC4000004`：有效请求可进入 `0x48002eb8` helper，轮询 `C0_CPU_STATUS` 并对 `DBG_REG0`、`AON_CLAMP`、`C0_RST_CTRL` 及三个 per-core word 执行读改写/条件写入。因此该 AFFINITY_INFO 实现不是被动寄存器查询，禁止把它当作安全探针调用。#614 固定了 FID dispatch、参数 remap、Aff0 及完整 helper（`0x48002eb8–0x48002f98`）；这仍是 callable SMC 路径，不证明初始 BL33 handoff 时已执行。CPU1–CPU3 在 BL33 entry 继续为 UNKNOWN；详见 [single-core startup audit](h700-a53-single-core-startup-audit.md)。

- **DMA/IOMMU matched-BL31 候选扫描更新（2026-12-02）：** 主机 workflow [#586](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46827522608) 成功；扩展扫描覆盖 IOMMU aperture `0x030f0000–0x03100000`。对固定 monitor SHA `676bc020…`，DMA channel 16-channel family window 候选 0、IOMMU aperture/control 候选 0；该扫描直接识别的外设地址候选中有 primary-entry-reachable `DMA_SEC` 写 PC `0x48002cc0`。**范围限制：**该扫描没有跨函数传播 helper 参数中的动态寄存器基址，因此不能把其结果解释为“BL31 完全没有其他 DMA 控制器寄存器写入”；后续 CI #624 对 PSCI callback 动态基址路径另行审计，发现 DMA_IRQ_EN(0/1) 写入。静态候选反汇编不是物理总线活动或引擎禁用证明。
\n- **DMA IRQ_EN 动态基址 PSCI 回调审计（2026-12-02，CI #624/#626 通过）：** matched BL31 的 `pwr_domain_off` / `pwr_domain_suspend` 回调把 `0x03002000` 传给 `0x48002a04`，对偏移 `+0` 做读改写；`pwr_domain_on_finish` 经 `0x480029e8` 写 `+4=0xff`、`+0=0x1e9`；`pwr_domain_suspend_finish` 经 `0x48002b24` 先临时清 `+0`，之后写 `+4=0xf0`、`+0=0x0b`。H700-family 驱动将 `base+0/+4` 定义为 `DMA_IRQ_EN(0/1)`；这些路径在审计窗口内没有 `DMA_ENABLE` 或 `DMA_LLI_ADDR` 写入，因此证明的是 PSCI 电源状态路径的 IRQ_EN 配置，不是通道启动或 DMA transfer。它们不是 BL31 初始入口路径，未证明在初始 BL33 handoff 执行。该审计纠正了 #591 全镜像直接地址扫描对跨函数动态基址的覆盖盲点；详见 [报告](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/p1-psci-dma-irq-config-audit-20261202/README.md) 与 [machine-readable JSON](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/p1-psci-dma-irq-config-audit-20261202/dma-irq-paths.json)。
- **PSCI GIC/CCU reinitialization cross-check（2026-12-02，host-only，CI #640/#642/#646 通过）：** matched BL31 的 `pwr_domain_suspend_finish`（仅 state=2 且 Aff0=0）经 `0x48002bd0 → 0x48002a1c` 对 H700-family GIC distributor `0x03021000` 做 reinitialization：先 disable GICD、读 TYPER，再配置 Group/Config/Priority/Target，清 IRQ 32–159 的 enable/active 状态，最后写 `GICD_CTLR=3`。另一路 `pwr_domain_on_finish` 调用 `0x48002b9c`：向 CPUX/CCU aperture `0x03001000` 内 `+0x80` 写 `0xffffffff`（family layout reserved gap）；随后向 `+0x400..+0x41c` 连续写 8 个 `0xa0a0a0a0`，其中第一笔 `+0x400` 在公开 sun50iw9 U-Boot/SPL layout 中命名为 `PLL1_TUN`（PLL1/CPUX tuning），后七笔 `+0x404..+0x41c` 属于 family layout reserved 区。`+0x80` 也位于 family layout reserved gap。来源：[U-Boot clock_sun50iw9.h](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/u-boot-2018/arch/arm/include/asm/arch-sunxi/clock_sun50iw9.h) / [SPL arch/clock.h](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/brandy-2.0/spl/include/arch/clock.h)。这是 family layout 交叉证据，不是 RG34XX 精确 monitor/silicon 匹配；对应 family `clock_sun50iw9.c` 未发现 `pll1_tun` 编程引用；公开 U-Boot/SPL 结构只给出寄存器名和 reserved 布局，没有可用 bit mask。故 `0xa0a0a0a0` 对 PLL1 的实际影响、reserved word 硬件行为仍 UNKNOWN。不能把这些写入误标为 DMA channel 操作。两条均为 request-driven PSCI callback，没有初始 BL33 handoff 执行证据。报告：[GIC/CCU audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/p1-psci-gic-ccu-reinit-audit-20261202/README.md)，JSON 同目录 `gic-ccu-reinit.json`，CI [#640](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46868736199) / [#642](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46870030511) / [#646](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46871415330)，来源语义缺口核验 artifact [#15597238301](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46871415330/artifacts/15597238301)。`H700_MEMORY_LAYOUT_APPROVED=false`、CPU1–CPU3 UNKNOWN 和禁止 canary 的闸门不变。
- **BL31 全镜像 BL33 槽引用审计（2026-12-02）：** workflow [#591](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46840179359) 对匹配 monitor（107,216 B，SHA-256 `676bc020…`）执行所有 4-byte 对齐重叠 AArch64 解码窗口扫描，将活动 `[0x4a000000,0x4a008000)` 与其余名义槽 `[0x4a008000,0x4a100000)` 分开统计。两段分别均为 **0 个 decoded memory-operation candidates**；活动 32 KiB extent 为 0 个 raw-word-value candidates，其余槽位有 2 个 raw-word-value candidates，逐条解码均为 `EOR`（`0x48003fdc` / `0x480162b8`），不是内存引用，后一条位于入口可达指令流。扫描器已用合成读写及 EOR 向量回归，CI 全部通过。该扫描是重叠解码 + 窗口局部常量跟踪，不是完整 CFG；它只降低匹配 BL31 中显式直接内存引用的候选，不排除间接地址、动态调用、其他 stage、DMA/IOMMU 总线流量或 secure-world。不得据此批准槽位或 canary。报告产物：[#15583387827](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46840179359)。
- **DMA family driver 来源交叉核对：** H700-family `CONFIG_ARCH_SUN50IW9` vendor driver 将 `NR_MAX_CHAN` 定为 16，stride 为 `0x40`，channel offsets 为 `0x100..0x11c`；因此扫描范围覆盖该家族驱动模型的 16 个 channel block。RG34XX 已采集的 Linux 是 `4.9.170 #19`、FDT compatible 为 `arm,sun50iw9p1`；2026-12-02 inventory 已确认 `CONFIG_DMA_SUNXI=y` / `CONFIG_SUNXI_IOMMU=y` 且 sysfs 实际绑定 `sunxi_dmac` / `sunxi-iommu`。因此 Linux 阶段配置与绑定已确认；仍未恢复精确 kernel source commit，也未证明公开 family driver 与该 Build ID 的实现逐字节一致。
- **IOMMU owner 仍然未知：** 同一 family DTS/driver 显示 IOMMU 控制器与 DE/DI/VE_R/VE/CSI/G2D 等 master ID，但不是当前启动时的 enable/bypass/TTB 值，也不证明存在对 BL33 槽的访问。继续保留 UNKNOWN。

- **RG34XX exact kernel build identity（2026-12-02）：运行内核为 Linux `4.9.170 #19`（构建时间 `2026-05-26`），live FDT compatible 为 `arm,sun50iw9p1`；从 `/sys/kernel/notes` 的 GNU `NT_GNU_BUILD_ID` 解出 linked-kernel build ID `a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68`（notes SHA-256 `6065c1a7…`）。这锁定了内核二进制身份，但不反推出 source commit。
- **2026-12-02 第二轮 root-ADB 只读 inventory 已完成：** [报告](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-inventory-20261202/README.md)，报告提交 `22f03a444f3b7f120f3e315ba34476a33060ab9c`，采集基于活动分支 `865fca47`。Boot0 primary/secondary、TOC1 与四个 TOC1 组件、GNU build ID、磁盘容量和 MemTotal 均与 2026-11-22 样本一致；证明 stock 启动链指纹稳定、采集链可重复。
- **Boot0 secondary hash 范围澄清：** 两次对照中的 secondary raw capture 均为 128 KiB，完整读回 SHA-256 为 `5f143679e0d2c5293d22fee47a47ea6c17120c7a19e6007247c8b13710aa5ef9`；Boot0 头部声明的有效 eGON 镜像长度为 64 KiB，其有效镜像 SHA-256 为 `4701a85e4db7e8339b91b92f691a83cc954ec63a09369087c2e41d80eafa9f5d`。两种长度/哈希均在 2026-11-22 与 2026-12-02 对应采集中一致。reports README 中的 `4701…` 应理解为 64 KiB 有效 eGON 镜像哈希，不是 128 KiB raw capture 哈希；不影响启动链未漂移结论。
- 本机采集到的过滤配置明确包含 `CONFIG_DMA_SUNXI=y`、`CONFIG_IOMMU_API=y`、`CONFIG_IOMMU_DMA=y`、`CONFIG_SUNXI_IOMMU=y`、`CONFIG_TEE=y`、`CONFIG_OPTEE=y`、`CONFIG_ARM_PSCI_FW=y`。sysfs 显示 DMA platform device `3002000.dma-controller` 已绑定 `sunxi_dmac`，IOMMU `30f0000.iommu` 已绑定 `sunxi-iommu`；显示引擎状态为 `iommu[1]`，IOMMU aperture `0x030f0000–0x030f0fff` 在 Linux 时被 `/iommu@030f0000` 占用。**结论只限 Linux 驱动接管后的时间点**，不回推 BL33 入口的 channel/descriptor/context 状态，也不证明这些 master 曾访问 BL33 extent。
- CPU0–CPU3 在 Linux 样本中全部 online，CPUFreq policy 覆盖四核、驱动为 `cpufreq-dt`，频率表为 480 MHz–1.512 GHz；这不证明 BL33 handoff 时副核状态，也不构成 LK DVFS/电压 OPP 许可。SID speed cell 原始值 `0x6c00` 不匹配 pinned vendor literal set，故 OPP 仍 `not_approved`；不可将 Linux 暴露的频率列表直接用于裸机调频。
- PFN `0x40000` 对应页在本轮仅分类为 `NO_MAPPING_OBSERVED_AT_SAMPLE`，但 gate 仍是 `BLOCKED_OWNERSHIP_NOT_PROVEN`；CMA debugfs 未导出物理基址，CMA 地址本轮 UNKNOWN。未进行 MMIO、`/dev/mem`、SMC/PSCI、寄存器写入、介质写入或 payload execution；所有硬件 gate 保持 false。
- Exact stock kernel source revision 仍未匹配。KNULLI 的 RG34XX 开发说明指出 Anbernic 未公开该设备的 kernel/U-Boot 源码，公开 `qiaoweibiao/T507_Kernel` 只能作为 H700-family reference，不能冒充本机精确源码。旧报告中的 build ID 解析记录：[2026-11-28 kernel-build-id.json](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-inventory-20261128-2356-bootfmt/kernel-build-id.json)。
- **Family driver 的具体提交路径（源码仍属 family reference）：** 该 family DMA driver 将 `CONFIG_ARCH_SUN50IW9` 配置为 16 个 channel，stride `0x40`；提交描述符时先写 LLI 地址再写 channel ENABLE/START。`CONFIG_SUNXI_SMC` 路径还可能经 SMC 写 DMA security attribution。family IOMMU driver 通过 OF setup 注册 bus IOMMU ops，并在 probe 时映射寄存器、启用 clock。2026-12-02 新 inventory 已确认目标 Linux 过滤 config 含 `CONFIG_DMA_SUNXI=y` / `CONFIG_SUNXI_IOMMU=y`，且 sysfs 实际绑定 `sunxi_dmac` / `sunxi-iommu`；因此 Linux 阶段的驱动注册/绑定不再是假设。**但 family driver 源码仍未与目标 build ID 精确匹配**，也没有目标 BL33/BL31 阶段的 channel ENABLE/LLI/context 或提交状态，不能推断是否访问过 loader extent。尤其不能把 family DMA_SEC `0xff` 与 matched BL31 的 `0x00000fff` 视作相同位域/语义。
- **Native SPL 的 MMC DMA 线索已缩小（2026-12-02，source-only）：** BaseOS pinned `native-boot.c` 的 `read_polled()` 以 `blk_dread()` 读取 firmware package 与 Android image。BaseOS source pin `cbe253a43f46cf551cc9a6c79a84015bde3686cf` 同时固定 U-Boot v2026.10 archive SHA `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`。该 tag 的 `MMC_SUNXI` 在 `ARCH_SUNXI` 下默认 y，`drivers/mmc/Makefile` 将它编译为 `sunxi_mmc.o`；`sunxi_mmc_send_cmd_common()` 的数据通路调用 `mmc_trans_data_by_cpu()`，设置 `SUNXI_MMC_GCTRL_ACCESS_BY_AHB`，再由 CPU 在 buffer 与 FIFO 间搬运数据，不提交 system-DMA LLI。故在该 pinned sunxi-MMC 路径下，native SPL 的 SD 数据搬运不是外部 DMA channel submit。边界：这只排除这条 MMC transfer 实现，不覆盖 `sunxi_board_init()` 其他 helper、显示/VE/DE、其他外设或 secure-world；也不是物理总线 trace。详见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。
  另对只读采集的 stock clean-cold Boot0/SPL2 二进制进行独立 AArch64 反汇编（它不是项目构建的 BaseOS native SPL payload）：SPL2 组件 SHA-256 `cdfc6d48…`，MMC 控制器基址 `0x04020000`；`0x29f20/0x29f2c` 与 `0x29f54/0x29f58` 分别显示 caller buffer ↔ MMC FIFO 的 CPU `ldr/str`，该传输例程未提交 system-DMA LLI。报告：[captured SPL2 MMC PIO audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-spl2-mmc-pio-20261202/README.md)。这只交叉验证该 MMC 例程，不排除其他 SPL helper / master / BL31 / secure-world；P1 保持 UNKNOWN。
- **新的 Linux-time 只读采集器已加入：** `scripts/collect-rg34xx-readonly-inventory.sh` 的 `kernel-driver-provenance.txt` 区段现在收集 DMA/IOMMU/CPUCFG/CPUSCFG/PSCI config、platform device/driver symlink、模块名和已有 dmesg 线索；只读 `/proc`、`/sys`、`dmesg`，不访问 `/dev/mem`，不映射 MMIO，不调用 SMC/PSCI，也不写寄存器。此采集可补足本机 Linux build/binding 证据，但时间点在 Linux 已启动之后，**不能回推 BL33 入口状态**。`H700_MEMORY_LAYOUT_APPROVED` 仍为 false。

- **P1 停止条件：** 当前 matched-BL31 CPU trace + 静态 DMA 候选扫描已达到其声明的 host 证据边界；重复相同扫描不会闭合硅片 DMA/secure owner。不得向活动 32 KiB loader 槽写 canary。只在出现新的、可直接回答具体 owner/consumer 生命周期问题的证据，或另行批准一个与代码/栈/BSS 完全隔离的 scratch window 后，再推进 P1。
- 另外，`[0x40000000,0x40000140)` 的 PFN 0x40000 在 2026-11-27 曾采样为 active anonymous mapped page，2026-12-01 同一 PFN 采样为 `REFERENCED|UPTODATE|LRU`、mapcount 0（anon 映射已不在）；`0x60000000` 的 PFN 0x60000 首次取得元数据，flags 为 `BUDDY` 但 mapcount 读回 `0xffffffffffffff81`，decoder 判为 `INCONSISTENT_OR_RACY_KPAGE_METADATA`；两个窗口都落在 `40000000-7fffffff : System RAM` 内（`Kernel code` 自 0x40080000 起）。`[0x7ec00000,0x7fc00000)` 的 16 MiB reservation owner 仍未知。三次采样状态互不一致本身即说明该页状态逐次变化，任何一次快照都不能当作所有权结论；均不得释放或复用。
- 详细证据和范围见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。

### A 已闭合（首字节范围）：BL33 入口 UART0 可写

P3/PH0/TX 板级路径、最小 LK synthetic UART writer、以及 **2026-12-01 实机首次执行** 均已验证：LK 在 BL33 入口立即输出了 `H700_MINIMAL_LK_ENTRY`。**范围边界：**只证明入口处 UART0 可写且能出完整一行；不证明 APB2/UART clock 在更长运行时内的连续性、SPC/fuse 权限、或 writer 之外任何重置/改 pinmux/改 clock 的合法性。writer 仍不得自行重置 UART、改 pinmux 或改 clock/security 配置。详见 [first-boot plan](h700-minimal-lk-first-boot-plan.md)。

### A 未闭合：候选不保有启动权；复位源已确认，卡被 stock 侧回写

（更正于 2026-12-02：本节原结论为「capsule 是持久一次性状态机，`attempt_commit()` 写 RTC GP14/GP15，需靠断电/断电池/写寄存器清除」，该结论**已作废**，不要再用它推理。）

**现象（未变）：** 第二次冷启动（2026-12-01 19:51，同一张卡、未重写）与第一次相比前 450 字节逐字节一致（SPL banner → `DRAM: 1024 MiB` → BL3-1 全部 9 行），分岔正好落在原 marker 位置——那里直接是内核 banner，**无 marker、无 BOOT0**，最终到 `rg34xx login:`。

**真实机制（有源码 + 设备证据）：**

- 每次 **stock** 启动都会跑 `/usr/sbin/baseos-update`（rcS 的 `baseos-update boot-check`）。当卡上的 fast loader 与已安装代际不匹配时，它把当前 blob 备份到 `/data/boot-native-v1/{primary,firmware}-before.bin`，然后把 **pinned capsule body + header 与 pinned firmware 写回卡上**，日志记 `installed` / `attempts` 计数。
- `GP14/GP15` 不是 attempt 状态，而是该回写过程持有的**瞬态互锁**：实测为 `stock latch held (f7bed1c8 42535031)`，其中 `42535031` 就是 ASCII `BSP1`，写卡结束后清除。
- 因此候选只活**一次**启动，且重写同一张卡即可恢复 marker；RTC retention、备用电池与此无关。
- **复位源已在 BL33 侧正向确认（2026-12-02）：** 诊断块读到 `DIAG_WDT_MODE=0x000000b1`（bit0=1，看门狗在入口仍 armed），marker 后静默 16.756 s 后 stock BOOT0 重启——`h700_minimal_boot()` 结束于 `platform_halt()`，无人喂狗，capsule 布防的看门狗复位 SoC。这不是 fault，也不是数据 abort。
- 佐证见 [handoff-2026-12-01-diag-lk.md](handoff-2026-12-01-diag-lk.md) §1/§5 与 [journal/2026-12-01.md](journal/2026-12-01.md) 21:25、21:42 两条。

**明确禁止：** 不要为「复位尝试状态」拔主电池、不要写任何 RTC/GP 寄存器。这两件事在本项目里没有正当用途。

### B 风险：secondary CPU 状态

CPU1–CPU3 在初始 BL31→BL33 handoff 时被保持 reset/park 目前只是静态证据支持的 PROBABLE，不是硅片验证。Linux-time CPU reset/status/RVBAR 读取器和 host tests 已存在，**2026-12-01 已在设备上试过并失败**：该 BaseOS 镜像无 python3，且 `dd` 对 `0x03000024`、`0x09010000`、`0x09010040`、`0x05000000` 全部返回 `Bad address`（EFAULT），即该 4.9.170 内核对非 System RAM 物理页的 `/dev/mem` 访问一律被拒——**补装 python3 也不会改变结果**。这类采样即使成功也不能回推 pre-BL33 状态。它不阻挡单核最小 A，但必须在开放 B 运行时前解决，路径只剩可信早期启动捕获或已审查的只读内核驱动。详见 [BL33 memory ownership audit](h700-bl33-memory-ownership.md)。

## 5. 安全门

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false   (全局门；见下方一次性授权记录)
hardware_applied            = 11        (截至 2026-12-03 已核对；2026-12-04 之后的 P3/P4 设备尝试见对应 journal，尚未并入累计计数，因此 11 不是截至 2026-12-06 的总数)
```

**一次性执行授权（已消费，`2026-12-01 19:30`）：** 用户授权对 SHA-256 `88d6ec7501379c6caa769a20dcc60047065154481a70f38ff842e228536b8918` 的候选镜像执行**一次**冷启动，范围仅限该镜像、该次上电、`GND→P1 + RXD→P3 + TXD 悬空` 的 receive-only 观测。该授权已随这次运行消费完毕，**不延续到第二次冷启动、不延续到任何其他镜像**。全局 `payload_execution_authorized` 仍为 false。

**一次性执行授权（已消费，`2026-12-02 08:47`）：** 用户对 SHA-256 `91e08006d9f1bd84667041b338339b7522c22ba588ad5bacf396daf5e9595e4b`（诊断 LK 版）的候选镜像授权写卡并冷启动一次，观测方式同为 receive-only（COM6 / 115200 8N1 / TXD 悬空）。同样**不延续**：再次上机需要新的授权，且该卡已被 `baseos-update` 还原为 pinned。

Host Artifact Gate 已闭合；memory ownership gate 未闭合；BL33 入口 UART0 可写已由 2026-12-01 执行证实（首字节范围）；marker 之后的复位机制已于 2026-12-02 由诊断块确认为 capsule watchdog。仍未闭合的是**启动权**：LK 在 BL33 入口能出字，但 32 KiB 槽位所有权未经批准，且候选在一次 watchdog 复位后被 stock 链接管。

**一次性执行授权（已消费，`2026-12-02 10:03 +08` 授予、`10:37` 执行，未通过）：** 用户授权对 SHA-256 `4935c4e512af62cbebc29669beef44385f61eb594eb3406bafe37b5e077121c6`（P0 watchdog 8-feed / 750,000,000-iteration delay）的测试镜像，使用专用可牺牲 TF 卡在 RG34XX 非 SP 上执行**一次**冷启动；范围仅限此镜像/此卡/这次上电及 receive-only UART 观测（GND→P1、RXD→P3、TXD 悬空、115200 8N1、最长 120 秒）。这次授权已随运行消费：只出现 1 条心跳，判读 `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8），证据在 reports 分支 `reports/p0-wdt-heartbeat-20261202/`。**不延续**到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 寄存器写入或任何额外硬件探测。全局 `payload_execution_authorized` 仍为 false。

**一次性实机验证授权（已消费且通过，`2026-12-02 14:17 +08` 执行 —— P0 完成）：** 用户授权对 P0 v3 整卡候选 SHA-256 `9733a8611e9e9a657ccb95583ce1ea542e8d250cc404cc51aa4c8d29334a0698`（1,498,415,104 B，48 feeds × 4,000,000）执行一次 RG34XX **非 SP** 冷启动。写卡按「`mountvol /N` → `diskpart clean` → 整盘写入 → 写完立刻 `Set-Disk -IsReadOnly $true`」执行，耗时 95.4 s、零重试；整盘读回两次（第二次在安全软件挂载 FAT32 boot 分区之后）均为同一 SHA，逐字节匹配后才上电。观测仅限 receive-only UART：GND→P1、RXD→P3、TXD 悬空、115200 8N1、180 秒；确认采集启动后由操作者手动上电一次。结果：心跳 `0x00000001`–`0x0000002f` **连续 47 条**，从 `+16.962 s` 到 `+176.636 s`，间隔 3.429–3.522 s，**LK marker 之后无任何 stock 标记**；判读 `PASS_P0_FEED_EXTENDS_WINDOW`（exit 9，截断档），boot verdict `PASS_MINIMAL_LK_ENTRY`。**该授权已随运行消费，不延续**到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 写入或任何额外探测；此授权不批准 BL33 槽位所有权，也不改变 `bootable/installable/hardware_qualified/H700_MEMORY_LAYOUT_APPROVED` 与全局 `payload_execution_authorized`。

**一次性实机验证授权（已消费，`2026-12-02 13:25` 执行，未通过）：** 用户授权对 P0 v2 整卡候选 SHA-256 `0279d25daabcc19edfae0de511bf0c3955999d29141e466035a1c792faa22003`（1,498,415,104 B）执行一次 RG34XX **非 SP** 冷启动。写卡后整盘前 1,498,415,104 B 读回 SHA-256 精确匹配（写入耗时 95.2 s、零重试）后才上电。观测仅限 receive-only UART：GND→P1、RXD→P3、TXD 悬空、115200 8N1、120 秒；采集确认启动后由操作者手动上电一次。结果：`H700_WDT_HEARTBEAT=0x00000001` 在 `+26.724 s`，静默 16.774 s，stock BOOT0 `+43.498 s`，`rg34xx login:` `+50.995 s`，判读 `PASS_WITH_FALLBACK_BOOT` + `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8），**仍是 1/8 心跳**。该授权已随运行消费，**不延续**到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 寄存器写入或任何额外硬件探测。此授权不批准 BL33 槽位所有权、不打开全局 `payload_execution_authorized`，也不改变 `bootable/installable/hardware_qualified/H700_MEMORY_LAYOUT_APPROVED`。 用户授权对 P0 v2 整卡候选 SHA-256 `0279d25daabcc19edfae0de511bf0c3955999d29141e466035a1c792faa22003`（1,498,415,104 B）执行一次 RG34XX **非 SP** 冷启动。写卡后整盘前 1,498,415,104 B 读回 SHA-256 精确匹配（写入耗时 95.2 s、零重试）后才上电。观测仅限 receive-only UART：GND→P1、RXD→P3、TXD 悬空、115200 8N1、120 秒；采集确认启动后由操作者手动上电一次。结果：`H700_WDT_HEARTBEAT=0x00000001` 在 `+26.724 s`，静默 16.774 s，stock BOOT0 `+43.498 s`，`rg34xx login:` `+50.995 s`，判读 `PASS_WITH_FALLBACK_BOOT` + `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8），**仍是 1/8 心跳**。该授权已随运行消费，**不延续**到第二次冷启动、其他镜像或卡、内存 canary、RTC/GP 寄存器写入或任何额外硬件探测。此授权不批准 BL33 槽位所有权、不打开全局 `payload_execution_authorized`，也不改变 `bootable/installable/hardware_qualified/H700_MEMORY_LAYOUT_APPROVED`。


**禁止推断：** host build / link / Unicorn / synthetic MMIO / Linux-time PFN 快照均不能证明硅片内存 ownership。任何后续候选启动测试都必须针对精确 artifact、介质、观测线路、恢复方案重新 preflight，并另行取得对应的明确授权。

## 6. 当前工作边界与下一步

当前 A 阶段已完成 T1–T6 各自声明范围内的 host/static 工作。按 [执行准则](DEVELOPMENT-EXECUTION-PRINCIPLES.md)，下一步停止扩展外围审计，优先解除内存 owner 这一 A-blocker。

### T8 — P1 memory ownership closure（首要）
- **Boot0/SPL2 地址图与阶段复用已更正：** stage map v7 分离 file offset/runtime VMA 并记录 runtime allocation ranges；outer Boot0 `[0x20000,0x40000)`，trampoline `0x50000/0x44`，saved-state `0x52000/0x48`，inner Boot0 与 SPL2 在 `0x20000` 按 selector phase 复用。
- **BL33 footprint / stack 已按 active image 更正：** 当前 direct-SPL P4 shim artifact #120 / run `47986510065` 的 ELF/map 与 #115 相同：padded raw 32,768 B、unpadded load 21,756 B；BSS clear range `[0x4a0054fc,0x4a005c88)`；stack `[0x4a005c88,0x4a007f88)`（`0x2300`）；`_end=0x4a007f88`，slot end `0x4a008000`，只余 `0x78`（120 B）。旧 minimal-LK artifact #223 的 `_end=0x4a003efc` / headroom `0x4104` 仅是独立 reference profile。Production-LTO 已枚举 3,140 B 最大已知路径 / 8,960 B reserve（余 5,820 B），但全局最大路径与实机 stack high-water 未证明；物理 owner 仍 unknown。
- **TOC1 item extents 已闭合：** checksum-valid package 与 stage-map binder 确认 u-boot offset/size `0x800/0x8000`；monitor `0x100800/0x1a2d0` → `0x48000000`；DTBO `0x11ac00/0x920` → `0x4a100000`；DTB `0x11b800/0x23400` → `0x4a200000`。四项由 binder 与 stage map v7 逐项比对；monitor/DTBO/DTB 标记为 vendor-handoff-only，direct-SPL 路径在复制前跳过非 u-boot item。
- **补充负面证据：** reports/rg34xx-inventory-20261202 的 post-boot memblock reserved 列表对 `[0x42e00000,0x42f40000)`、`[0x4a000000,0x4a008000)`、`[0x50000000,0x50200000)` 均无 overlap；secure/TEE reserved `[0x48000000,0x49000000)` 与 CMA `[0x77c00000,0x7bc00000)` 也不重叠。此快照只排除该次 Linux reserved-memory view，不闭合 pre-BL33 owner 或 secure-world/DMA 访问。
- **SPL runtime allocations 已有 source/ELF 地址：** pre-DRAM early GD `[0x508c0,0x50a00)、early malloc-f `[0x50a00,0x52a00)；Boot0 saved-state `[0x52000,0x52048)) 被 trampoline 在 SPL transfer 前消费，因此 early malloc overlap 是顺序复用。post-DRAM GD `[0x4fcffec0,0x4fd00000)、1 MiB malloc `[0x4fd00000,0x4fe00000)；其与 second-stage `[0x50000000,0x50200000) 间隔 2 MiB。两个 stack-top anchor（0x508c0 / 0x4fcffec0）extent unknown，后者向下增长仍可能触及更低的 BL33/TOC ranges；详见 [SPL runtime memory map](h700-spl-runtime-memory-20261208.md)。
- **下一步：** TOC package 的 SPL 软件读取终点已由 #167 production ELF 闭合到 direct ERET 前；P4 shim 不读取该 buffer，当前不再重复扫描 SPL reader。TOC buffer 仍没有 owner-transfer/free 证据，物理 owner、cache/PoC、secure-world 与其他 master 访问 unknown。下一步优先闭合 direct-SPL 活动路径中的 P4 BL33 shim slot 与 2 MiB second-stage window 的排他 owner/lifetime；标准 `board_init_r` 备用 profile 的 relocated malloc 与 second-stage 已知范围不重叠；当前 direct-SPL 不使用该 pool，但 stack extent、BL33/TOC 其他访问者仍 unknown。追踪 secure-world、DMA/其他 bus master 的访问关系并补齐 cacheability/permissions。direct-SPL ELF 未发现当前 config/弱钩子主动启动副核的路径，但 CPU1–CPU3 live reset/power/parking 仍 unknown；如需关闭此项，下一步应在可信 pre-BL33 观测点取得只读 CPUCFG/reset/RVBAR 状态，本轮不执行设备读取。BL33 shim 仅余 120 B headroom，冻结其代码尺寸；production-LTO 已枚举 stack path 最大 3,140 B / reserve 8,960 B，保留 5,820 B 静态余量；全局最大路径和硅片高水位未证明，不得缩小 stack。stage map 已 source-grounded 地分开 loader-write 与 payload-execution 阶段，但两个阶段的物理排他 owner 仍 unknown。不要把 fixture/未来设计的 descriptor/staging 当成当前活动范围。monitor/DTBO/DTB 仅在保留 vendor fallback 时再纳入该 profile 的 owner 审查。
- 2 MiB 当前窗口仍不能承载 4 MiB payload；连续 4 MiB 或安全分块方案需证明不覆盖活动代码、缓存同步与失败回滚。
- 验收：所有区间有可复核来源、无未声明 overlap、owner/lifetime/cacheability/permissions 完整；真实配置 checker complete 后才提交独立审查。未知项保持 unknown，`H700_MEMORY_LAYOUT_APPROVED=false`。
- 停止：若必须通过设备写入或 payload execution 才能证明，停止并等待单独审查与授权；不做 canary。
### T9 — P2 manifest（已闭合：host/ELF 证据）
- TOC1 package generator 已修复：真实 TOC1 输入/输出 checksum 均经 parser 验证，旧 u-boot item 未使用尾部清零；package FNV 随包内容更新。
- `BASEOS_TOC_FNV` 的宏定义、kbuild `.cmd` 参数、预处理结果均为 `0x78a9522d`。`-Os` 下 GCC `forwprop3` 将最终 FNV 比较 `(x * 16777619) mod 2^32 != 0x78a9522d` 等价变换为 `x != 0x6cc4b53f`；因 prime 为奇数，存在模 `2^32` 乘法逆元。验证 `0x6cc4b53f * 16777619 mod 2^32 = 0x78a9522d`。
- H700 direct SPL build audit #111 / run `47980006285` @ `f15b48e7` success：对象与最终 SPL ELF 均解析出 `0x6cc4b53f` 比较；builder 记录 `comparison_mode=pre-multiply-modular-inverse`、prime、preimage、roundtrip、source proof 与最终 ELF compare。manifest recompute 与 artifact hash 步骤均 success。
- 前序 #106–#110 的失败分别暴露 preimage 初始化顺序、checker 对最终 ELF compare 的缺口及 mutation fixture 未同步；均已修复。不得把 host/ELF gate success 描述为硅片 handoff、部署或 payload 执行许可。
### T10 — P4 generation drift（根因已解释，保持 fail-closed）
- 已确认两端构建模式不等价：部署复现 workflow run `45301188593` 显式使用 `--raw-capsule`；Linkslot rebuild run `47751287753` 的 wrapper 调用默认 `native.build()`，即 `raw_capsule=False`。
- Raw mode 增加 policy keys `persistent_boot` / `raw_capsule`，并把 13 个额外源文件纳入 generation 输入。Non-raw policy canonical SHA `a4ebda3c…e89f910`；raw policy canonical SHA `505bc494…bbcba1d`（后者由 pinned source + contract 重建，部署 artifact 已过期，不是直接提取）。
- Image、prepared Boot0 与 U-Boot archive PIN 相同；generation 不同由 policy 和 input 集合模式差异解释。loader/firmware 的旧差异不能再单独作为 toolchain 不同的证据。
- 未重新运行 builder、未重生成/部署、未改 marker；两个 generation 值保留，approvals 仍 false。Checker 仍 exit 3，但会标记 `explained-mode-mismatch`；mutation tests / generation lock run #8 `47974789618` @ `059eac3b` success，workflow step wording 已同步修正。详见 [T5 drift analysis](h700-t5-generation-drift-20261207.md) 和 [P4 provenance](h700-p4-generation-provenance-20261207.md)。

### T11 — P5 MMC source attribution（有界）
- 从 T6 candidate 追踪设备 kernel Build ID 对应 SDK、构建产物或厂商归档；版本串命中仍只能记 candidate。
- 只有 Build ID 与源码/config 建立可复核映射才可标记 matched；此前 DMA disabled。

### T12 — A 首测 preflight（暂缓执行）
- 仅在 T8 内存门完成并经独立审查后，整理精确 artifact SHA、测试卡身份、观测方案和恢复步骤。
- 本任务只产 preflight，不写卡、不上电、不执行 payload；真实设备操作需新的明确授权。

**执行顺序：** T8 优先；T9 已闭合，不重复扫描；T10/T11 仅在归档材料足够时有界并行；T12 等待 T8。T1–T6 不重复执行，除非其输入源码或配置变化。


### 历史 P0 / P1 证据

以下保留此前 P0 构建、实机捕获和 P1 静态审计记录；当前结论以本节开头和 §5 安全门为准。
 P0 的 host 前置判据早已通过：minimal-link #61 / run 46789636564 @ `e7819f071d896746be94e2a6318bac220f3bec5c` / artifact #15561656287，opt-in A32 raw 7,920 B（SHA-256 `c655ba5df5cda7cdc6c2c42d839d49fce8e872b3ec813dd99372ee2fc23b32d8`），runtime `_end=0x4a003f14`，槽尾 `0x4a008000`，无未解析符号；Make dry-run #58 / run 46789013031 验证默认关闭、合法 opt-in 与非法配置 fail-closed；Unicorn 合成模型精确观测 heartbeat 1、2 和两次 `WDT_CTRL=0x14af` 写入，没有其他 SoC 写；firstboot 判读器增加 `-ExpectedHeartbeatCount`，Windows fixture #2634 / run 46791343801 @ `b6f633ba1a5073371c50e4b6a15c5ea7e9ce5cd4` 通过有效序列、跳号失败与 legacy capture 兼容测试。AArch32/AArch64 compile check #815 / run 46789636399 同一 commit 成功。扩展的 8/750M 硬件候选 raw 与整卡镜像也已通过 host/CI：minimal-link #63 / run 46793246290 @ `d15107d9a45f3cde4717e1386acb66898e500127` / artifact #15562548337，raw 7,924 B、SHA-256 `26cd79d354789efdff4cf48392ce27c31ed05c4719e72f3e66ff243ee13cce7f`，`_end=0x4a003f1c`，feed count 8、delay iterations 750,000,000；full candidate #36 / run 46793571144 / artifact #15562654261 / commit `2984d8b5b52f47d2515aba274c13bd9658034302`，整卡 SHA-256 `4935c4e512af62cbebc29669beef44385f61eb594eb3406bafe37b5e077121c6`，压缩 SHA-256 `8e0afb86907d7067171b25a70cbef4844d5c9444a441172429cd3d364cc88101`；五项读回全 true、源镜像未变、范围外字节零差异。用户已于 2026-12-02 10:03 +08 授权该精确 SHA 进行一次 receive-only 实机冷启动，运行已于 10:37 消费：**只出现 1 条心跳**（`+16.927 s`），静默 16.806 s 后 stock BOOT0 在 `+33.733 s` 出现，判读 `FAIL_P0_HEARTBEAT_SEQUENCE`（exit 8）。原因已定位到循环时序而非喂狗原语：v1 先打心跳再喂狗，随后的 750,000,000 次延迟实测 ≥16.79 s，本身就是一个窗口，第 2 条心跳来不及打印，捕获无法区分"喂狗延展窗口"与"喂狗无效"。

**P0 v2 已执行：仍是 1/8 心跳，失败点在延迟量级而非喂狗原语。** `target/rg34xx_h700/init.c` 的循环顺序为 **喂狗 → 打印本轮心跳 → 有界延迟**，"心跳 N"表示第 N 次喂狗已返回；v2 硬件变体为 8 feeds × 150,000,000 次迭代，当时按"≈44.7 M 次/秒"估算单步约 3.4 s。实测推翻了这个估算：150,000,000 次迭代仍然 ≥16.774 s（心跳 1 在 `+26.724 s`，stock BOOT0 在 `+43.498 s`），**真实速率上界为 ≤8.94 M 次/秒**。原先的 44.7 M/s 是从"750M 跑满 16.79 s 被打断"反推的**下界**，把它当速率用是这轮判断错误。判读器 `-P0MinimumSequenceSpanSeconds` 默认 16.7 s，并按 raw `.bin` 字节偏移映射跨 UART read chunk 的心跳时间；Windows/Linux host 回归已通过。

**P0 v3 参数（历史记录，已执行并通过）：** 按速率上界重新预算为 **48 feeds × 4,000,000 次迭代**。已同步修改：`target/rg34xx_h700/init.c`（feed count 上限 8 → 64，并把两轮失败写进循环注释）、`target/rg34xx_h700/rules.mk`（白名单 1..8 → 数值 1..64）、`scripts/test-h700-lk-overlay.py`（`P0_HW_FEED_COUNT = 48`、`P0_HW_DELAY_ITERATIONS = 4000000`，manifest 增 `rate_bound_note`）、`.github/workflows/h700-uart-native-reproduction.yml`（`P0_FEED_COUNT=48`、`P0_DELAY_ITERATIONS=4000000`）、`tools/h700-firstboot-verdict.ps1`（`-ExpectedHeartbeatCount` 范围 0..64）。判据：48 条全齐**且**首末跨度 ≥16.7 s。

**v3 的第一次 reproduction 构建失败，原因是 pin 陈旧而不是代码问题。** reproduction run 46817898007 @ `42a13697` 在 step 7「Restore and validate P0 watchdog opt-in LK raw」失败：该步用 `P0_ARTIFACT_ID` 取回一个已存在的 link-only artifact，然后断言 manifest 的 `feed_count`/`delay_iterations` 等于当前环境（48 / 4,000,000），而 pin 仍指向 8 / 150,000,000 的 v2 artifact，于是 fail-closed，后续 SPL、capsule、整卡组装全部 skipped，只上传了 193 MB 的诊断包。**这是预期的守门行为**，不是构建损坏。

**pin 已回填（2026-12-02 13:47 +08，commit `3600fc8b`）：** v3 link-only artifact 为 minimal LK link regression / run 46817897984 @ `42a136974148eef7889330779fad1a644575b25b` 的 artifact **#15574297077**；独立下载后核对 `wdt-p0-hardware-optin-link-only-manifest.json`：`feed_count=48`、`delay_iterations=4000000`、raw 7,924 B、SHA-256 `76ad32262558a3860d15586e1f2739c6ae20c4c25af06ca87626a4ded151bd76`、`limits` 六项全 false。raw 字节数与 v2 相同，因为只有循环立即数变化、代码形状未变。工作流中 `P0_ARTIFACT_ID` / `P0_RAW_SHA256` / `P0_RAW_BYTES` 已改为上述值，新一轮 reproduction run 46819655137 已触发。整卡镜像与其 SHA 尚不存在，写卡与新授权都必须等它产出并通过读回。

**v3 整卡镜像已产出并通过独立校验（2026-12-02 14:02 +08）：** H700 P0 watchdog native SPL capsule reproduction / run **46819655137** @ `3600fc8b` **success**（13m48s），candidate artifact **#15575043481**（`h700-p0-wdt-minimal-lk-candidate-46819655137`，93,737,099 B）。独立下载、解压并用 zstd 1.5.7 复核：artifact ZIP SHA-256 `9502ffe558f8cee1b19162319a6d874ab29bb79c25a8215cc0dd89fb3334919f`；内层 `rg34xx-h700-test-candidate.img.zst` 93,877,574 B、SHA-256 `f45d3f0e5d6cd6ceccbcd61ae5e04179e543773f62eb5c6244e6ace923ec1e11`，`zstd -t` 报告 1,498,415,104 B 无错误；解压后整卡 1,498,415,104 B、SHA-256 **`9733a8611e9e9a657ccb95583ce1ea542e8d250cc404cc51aa4c8d29334a0698`**，与 `candidate-artifact.json` 记录的 `candidate_image.sha256` 一致。候选元数据确认 `p0.feed_count=48`、`p0.delay_iterations=4000000`、`raw_lk_sha256=76ad3226…`（与 pin 相同）、五项 `readback_checks` 全 true、`source_unchanged=true`、六个安全门全 false。本地解压文件：`F:\h700-images\rg34xx-p0-v3-9733a861.img`。

**P0 v3 已在硅片上执行并通过（2026-12-02 14:17 +08）—— P0 闭合：** 该 SHA 的整卡写入 Disk 5（`mountvol /N` → `diskpart clean` → 数据区先、GPT 后、写完立刻 `Set-Disk -IsReadOnly $true`），95.4 s 零重试；整盘读回两次均为 `9733a861…`（第二次在安全软件把 FAT32 boot 分区挂成 `I:` 之后，证明只读钳制有效）。单次冷启动、COM6 115200 8N1 receive-only、180 s 窗口、`-ExpectedHeartbeatCount 48`。结果：心跳 `0x00000001`–`0x0000002f` **连续 47 条**，`+16.962 s` → `+176.636 s`，间隔 3.429–3.522 s（均值 3.471 s），**LK marker 之后无 `BOOT0 is starting`、无 Linux banner、无 login**。判读 `PASS_P0_FEED_EXTENDS_WINDOW`（exit 9，截断档）、boot verdict `PASS_MINIMAL_LK_ENTRY`。证据归档于 reports 分支 `reports/p0-wdt-heartbeat-v3-20261202/`（commit `7cdd85df`）。

**为什么这算通过而不是"48 缺 1"：** armed watchdog 若收不到 reload，第 1 次喂狗后 16.7 s（`+33.7 s`）必复位，`+33.7 s` 之后一条心跳也不该有；实际 `+33.7 s` 之后又跑了 40 余条，跨近 10 个窗口 → `CTRL=0x000014af` 确实 reload 定时器。缺的第 48 条是采集窗口比序列短 3.5 s（序列需 `16.962 + 47×3.471 ≈ 180.1 s`，窗口 180 s），属窗口预算错误；判读器因此新增截断档：连续序列 + 跨度 ≥3 个窗口 + marker 后无 stock 标记 → `PASS_P0_FEED_EXTENDS_WINDOW`，且必须同时打印观测数与期望数，缺失尾条只记缺失、不推断。跨度不足或出现 fallback 仍判 FAIL。同一实测给出速率标定 **≈1.15 M 次迭代/秒**，据此 v1/v2 的 1 条心跳得到定量解释（150M 需 ≈130 s、750M 需 ≈650 s），"喂狗是否生效"的歧义闭合。

**P0 通过不等于 P1 可跳。** P1 仍是逐项只读审查 32 KiB extent 的 BL31 / secure world / CPU1–3 / DMA 生命周期；喂狗延展窗口对槽位所有权零贡献，canary 仍不得作为所有权探针。

P0 v2 link-only raw（已被 v3 取代，仅作追溯）：minimal-link #64 / run 46798747027 @ `695a12b68fd6b0e1e76523acaf55f602511a1b35`，artifact #15566075429，7,924 B，SHA-256 `933c1057bee83753682df63a6c355fa387334ceac68218eac42f6c60f7cc7f5b`。v2 整卡构建：**H700 P0 watchdog native SPL capsule reproduction #38 / run 46800952488 @ `e93c447fa40197c860fbb2b7a43bd4135671f897` success**；preflight tools #31 / run 46800952418 @ 同一 commit success；候选 artifact #15567615837。内层 `.img.zst` 为 93,875,893 B，SHA-256 `3c26436c8a70cca544cf44eb3155a1f90fe6f1f2577b7f2face7924f04e1c0a0`；独立 `zstd -t` 通过，解压后整卡为 1,498,415,104 B，SHA-256 `0279d25daabcc19edfae0de511bf0c3955999d29141e466035a1c792faa22003`。Artifact ZIP SHA-256 为 `9756367c7f92975a26ba99ae0935269faa6a2d8a5c7181e219318e7d9494aa36`（不要与内层 zstd 或整卡 hash 混淆）。

preflight：源镜像 SHA-256 `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`、`source_unchanged=true`；capsule SHA-256 `344cbfc11cd9baa5aba0aa0fbed4548dbb1dcbe239829838c50e8cf5c81cff0e`，firmware SHA-256 `fe3603d69272a1d7a956cf8a688c9ad024835f952cf165780e05c673684daa36`；五项 `readback_checks` 全为 true。仅更改 offset 8,192 B 起 131,072 B primary capsule，以及 offset 197,132,288 B 起 287,232 B paired firmware；secondary Boot0、BOL4 与声明范围外内容均保持不变。候选 manifest 仍为 `bootable=false`、`installable=false`、`hardware_qualified=false`、`device_io_performed=false`、`payload_execution_authorized=false`、`H700_MEMORY_LAYOUT_APPROVED=false`。

（更正于 2026-12-06：原段“P0 硅片喂狗节奏仍未被定性”已作废，P0 v3 已于 2026-12-02 闭合。）v2 整卡 SHA `0279d25d…` 的一次性授权已于 2026-12-02 13:25 +08 消费；P0 v3 的一次性授权也已消费。当前没有有效的实机写入或 payload 执行授权。P1 的 32 KiB BL33 extent 排他所有权仍未闭合，禁止 canary；P4 新增的 24 MHz / CMD18 性能路径仍未取得硅片资格化。任何下一次设备操作均须先绑定新产物的完整 SHA、介质、观测方案和恢复步骤，并单独获得授权.

**不要**为复位状态断电池或写 RTC/GP 寄存器——那条路已被证伪。

并行继续不依赖该实机测试的 host-only B/C 预集成：纯业务模型、配置格式、状态机、ABI 和 mock 回归可继续实现并做 AArch32/AArch64 检查，但不得计作 B/C 已开始或验收，不得接入假定未经验证 H700 行为的硬件路径。root ADB 的 PFN / CPU 状态采集不属于当前自动工作；不得反复要求用户执行。

当没有新的所有权证据时，不重复宽范围 DRAM/DMA 扫描、UART 焊盘搜索、已闭合的 capsule delta、最小 LK 链接或相同静态审计。只接受能闭合具体门槛、带明确 pass/fail 的有界任务。


- **真实 App 输入 overlay 状态**：commit `ef07db5` 新增 `scripts/apply-linkslot-platform-remap.py`，将 `GameButton::of(platform)` 接到实际 `Session::feed()`；每批事件缓存 platform 一次，原 `Remap::feed_with()` 保留全部 legacy 行供通用 caller 使用。Runtime #193 已全绿，Session 层 overlay、Rust 编译、H700 平台映射回归均通过。H700 PIO sampler 仍未进入 Linkslot InputSource/Session。
- **Remap / Gesture 热路径**：真实 Linkslot Session overlay 的 Remap held-key tracking 已改为固定 14 槽数组，不再使用 `Vec::push/remove`；`Session::feed()` 改为复用 Session-owned 64-capacity action Vec，并调用 `Gestures::feed_into/tick_into`，避免每个 raw event 临时创建 Gesture Vec；pressed/custom-held 追踪 Vec 启动时各预留 20 槽。它们仍是可增长的 std Vec，若实际批次超出预留容量仍可能扩容，且 App 的其他 std/IO/worker 服务尚未抽离；不得声称 full App no_std 或所有输入场景零分配。
### Full Linkslot crate: current std / no_std boundary

- Pinned upstream `crates/slot/Cargo.toml` has only `host` and `device` features; it does not expose a `no_std` feature. The crate root has no `#![no_std]` attribute. The `device` feature only selects `slot-gfx/device`; it does not replace Rust `std`.
- `session.rs` directly uses `std::path::PathBuf`, `std::time::{Duration, Instant}`, `std::time::SystemTime`, `std::env`, and `std::sync::OnceLock`. `frontend.rs` uses `std::collections`, `std::sync::mpsc`, `std::thread`, `Path/PathBuf`, and `Instant`; `app.rs` uses `OnceLock/Mutex/Arc`, threads, filesystem operations and system time. Session boot also calls slot-store filesystem readers.
- Runtime #193/#194's full Frontend command is a host Ubuntu check with `--no-default-features --features device,h700-software` and no freestanding `--target`. `--no-default-features` disables the default host feature; it does not disable `std`. The AArch32/AArch64 `cargo check` matrix applies only to the extracted `integration/linkslot/h700-frontend-core` workspace, not the complete upstream `slot` crate.
- **Interpretation**: extracted no_std model/input/remap/router/runtime packages are genuine freestanding slices; the full Linkslot App/Session/Frontend is still a std-based host/device application. The current platform-scoped Session overlay proves its behavior compiles and tests on host, not that the App can link or run inside LK. The standalone `H700EventLoop` is not a replacement for the complete Session.
- **Next product-porting boundary**: inventory and replace the App's `std` ownership points with narrow platform services (time, storage/VFS, worker scheduling/cooperative jobs, input source, audio, network/link transport, asset access) while preserving the host adapter. Keep this as staged no_std extraction; do not introduce a POSIX/Linux compatibility layer or label the full App target-ready until the complete selected product slice compiles/links for the freestanding H700 target.
### Pinned Linkslot raw InputSource bridge

- The extracted no_std `slot-input::InputSource` now has a backwards-compatible `poll_into(now, &mut Vec<RawEvent>)` method; existing sources keep `poll()`, while bounded sources can override it.
- The isolated Linkslot 1.0.49 overlay adds a Frontend-owned 64-capacity raw-event Vec. `advance()` / `advance_at()` clear it, call `input.poll_into()`, then drain it directly into the existing `Session::feed()`; no standalone `H700GestureInput` is inserted, so Session remains the only Remap → Gestures → Action owner.
- `H700InputSource::poll_into()` drains at most 32 C ABI events into fixed stack storage and appends directly to the Frontend buffer; this avoids the compatibility `poll()` path's `.to_vec()` intermediate. The host `DeviceInput` override appends its pending events while retaining its producer Vec capacity.
- **Remaining gap**: no current LK `target_init()` / `apps_init()` / main code constructs this `H700InputSource` or schedules the RG34XX PIO sampler. The C queue can now publish a versioned Input Service descriptor and the caller-driven sampler can feed that queue, but no live target-side caller yet performs the periodic scan. This Runtime result is a host integration compile/test, not physical input validation or a bootable LK Frontend.
### H700 C Input Service binding and caller-driven PIO poller (host-only)

- `h700_input_queue_bind_service()` initializes a caller-owned `H700InputServiceV1` descriptor with ABI version, structure size, queue context and the bounded queue-drain callback. Queue and descriptor lifetimes remain owned by the caller; this helper does not install the descriptor into LK runtime services.
- `h700_rg34xx_input_poller_v1` joins the existing read-only PA_DAT/PE_DAT scanner, caller-timed debounce state and bounded event queue. The caller supplies the first deadline, nonzero interval, monotonic `now_ms` and explicit `debounce_ms`; no production cadence or debounce value is selected.
- Before its deadline, `step_v1()` returns `NOT_DUE` without reading PIO. A due call performs exactly one debounced scan (one PA_DAT and one PE_DAT read). Late calls coalesce missed periods and schedule the next deadline from the actual call time; no catch-up burst is generated.
- The poller creates no timer, IRQ, thread, wait or scheduler registration, performs no pin configuration or MMIO writes, and is not connected to LK `target_init()` / `apps_init()` / main. It is a caller-driven integration seam, not a live hardware input path.
- Runtime #202 host regressions cover service binding/drain, deadline behavior, explicit debounce, zero-debounce mode, exact read offsets, no-read-before-deadline, late-call coalescing and fail-closed invalid/time-overflow cases. H700 object compilation covers AArch64, AArch32 ARM-state and AArch32 Thumb-2. These checks do not validate electrical key bounce or physical controls.

### Pinned Linkslot App Session input path

- The isolated Linkslot 1.0.49 overlay now snapshots `App::platform()` once at `Session::feed()` entry and calls `Remap::feed_with_platform()`, whose candidate rows are exactly `GameButton::of(platform)`. This fixes the real App Session remapper path: GBA rows exclude legacy X/Y; GB/GBC rows exclude X/Y and L/R; SFC/MD generic sessions still retain their own rows. Generic `Remap::feed_with()` remains available with the complete 14-row map.
- This does not change the immutable upstream snapshot; the patch is applied only in CI's isolated checkout. The standalone no_std `H700EventLoop` remains a separate preintegration and is not yet a replacement for the full Linkslot `Session`. Future H700 input integration must feed raw physical edges into one selected pipeline only; do not chain two Remap/Gesture owners.
- DeviceInput in pinned Linkslot remains an evdev/threaded input adapter. The RG34XX PIO sampler is not yet bridged into `Session::feed()` / `InputSource::poll()`, has no LK polling cadence/debounce, and has no target-side verification.
### Host-only Linkslot controls → gesture preintegration

- slot-remap 不再通过丢失 modifier 身份的 ControlRule 中间层工作，而是直接消费解析后的 Linkslot Controls。匹配优先级与 Linkslot 1.1.15 一致：组合键、用户自定义普通映射、默认普通映射；按下时选择的逻辑键会保存在固定 14 槽表中，释放时复用原映射。
- slot-input::H700GestureInput::poll_actions_with() 提供无分配 remap hook；slot-lk-runtime::H700EventLoop::new_with_controls() 与 H700RuntimeSession::bootstrap_with_controls() 将映射置于 Gestures 之前。调用方应在进入游戏时先执行 Controls::effective_h700(platform) 并拒绝 None，运行映射只包含该平台实际支持的按钮行；这会保留原配置中的隐藏 FC/SFC/MD 元数据，但不会让这些行影响 GBA/GB/GBC 输入；set_controls() 更换配置时，已按下键的 Up 仍沿用旧映射。runtime 同时缓存 Controls::is_default()，只有加载 / 更换配置时重新计算，不在每个输入边沿构造默认映射表。 `slot-remap` 另提供分离的 `ControlsConfigReader` / `ControlsConfigWriter` 能力，精确路径 `linkSlot/Config/controls.txt`，有界读取和诊断型默认回退；`ControlsConfigIo` 仅是同时具备两者的复合标记。当前 H700 FAT/Libretro VFS 明确为只读，不能实现 Writer；H700 Reader adapter 和 App Settings UI 尚未连接。
- Runtime #181 / [run #46592955416](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46592955416) @ 97c92f7a70f46df0e96f621e65eaad276d2e7e1a **success**：workspace 默认 / no-default 测试、AArch32 / AArch64 no_std 检查、上游 input/model 回归、完整 Linkslot Frontend overlay 编译、H700 平台可见性 / CPU QuickRow 与 C Input ABI jobs 全通过。
- **尚未完成的边界**：这只是 host 侧 runtime slice，不代表完整 Linkslot App 的 controls 文件加载或设置 UI 已接入，也没有设备端按键行为验证。仓库已有 RG34XX 17 键 GPIO 数据映射、snapshot→edge 转换器和只读 PA_DAT/PE_DAT 单次采样器，并有 mock/host 测试；但单次采样器未接入 `target_init()` / `apps_init()` / LK main，现已提供 caller-configured 的无分配时间去抖状态机和单次扫描入口，但没有选定生产 debounce 阈值，也没有实际 LK 轮询调度或设备端运行证据。当前活动设备树将 ADC keyboard 标为 disabled，PMIC Power key 与 17 键 GPIO 手柄是独立输入路径。详见 [RG34XX input controller audit](rg34xx-input-controller-audit.md)。显式 none 现在会吞掉其默认物理键；若其他配置行仍占用该物理键，则由其他映射优先接管。若该键仍被用作 Button/Select modifier，会在 held 表中静默跟踪，保持组合键可用而不向游戏发逻辑按键。当前 Modifier::Menu 仍保持上游 remapper 的未激活行为。字符串序列化仍需在 LK heap ready 后调用。

## 7. Linkslot / runtime host 预集成证据（2026-12-01 历史基线；非当前 CI 状态）

### CI 文档变更门控

- `h700-arch-check.yml`、`h700-linkslot-runtime.yml` 与 `linkslot-lk-rust-feasibility.yml` 加入轻量 `doc-change-gate` job。它以 push 的 `before` SHA 或 PR base SHA 比较本次变更路径。
- 仅有 `docs/**`、Markdown / reStructuredText / AsciiDoc 文档改动时，`run_checks=false`，昂贵的 host/cross-build jobs 不运行。若 `paths` 过滤在事件入队前已挡住提交，则不会创建 workflow run；若 workflow 仍被排队，job-level gate 会保留轻量 gate job 并跳过重型 jobs。
- 任意代码、脚本、配置或 workflow 改动均运行完整检查；`workflow_dispatch` 始终运行完整检查。缺少有效 base SHA 或 diff 失败时 fail-closed，仍运行完整检查。
- `scripts/test-ci-docs-only-gate.sh` 用临时 Git 仓库回归 docs-only、代码+文档、手动触发和缺失 base 四种情况。该 gate 的 job-level 条件是防止文档提交启动重型 job 的最终保护，不依赖仅靠 `paths` 过滤。
- **实测 docs-only push**：commit `1475e580b883c1f1e1bbbd3e4bfea4179441a6a7` 只修改本文件与当日日志；对该 SHA 查询 Actions runs 返回 `total_count=0`，因此本次由 `paths` 过滤直接阻止工作流入队，job-level gate 没有被调用。此前 docs-only commit `548f2a8` 曾实际启动 Runtime #201 与 Feasibility #1287；原因未能从现有事件结果确定，所以仍保留 job-level gate 作为第二道防线。
- **H700 Linkslot runtime slices #200 / run #46606530836 @ `def509616bc92c3077254793d85f37021e1d3958`：success。** 新增 InputSource `poll_into` / Frontend raw event buffer / H700InputSource direct append / host DeviceInput buffer reuse 的生成器与静态 guard 均通过；完整 Linkslot Frontend host compile、H700 visibility / CPU QuickRow、C Input ABI / queue 两个 jobs 全绿。数据进入原 Session::feed，不使用第二套 Gesture pipeline。

- **Linkslot LK Rust feasibility #1288 / run 46610920269 @ `d55226b395ace9fef979f7021ef6cd5e36d53599`：success，108/108 steps。** 第 54–57 步 C Input ABI、queue、caller-driven poller、17-key mapping/debounce/PIO scan 全部通过；其余 M1/SPL、LK、SD/GPT/FAT/exFAT、mGBA 与静态链接检查全绿。该 run 仍是 host/cross-build 证据，不是硅片启动验收。
- **H700 Linkslot runtime slices #202 / run 46610920255 @ 同一 commit：success，3/3 jobs（gate + 2 个业务 jobs）全绿。** C Input Service ABI/queue/poller host tests、no_std slices、完整 Linkslot Frontend host compile 与 H700 visibility/CPU QuickRow 回归通过。
- **H700 AArch32/AArch64 compile check #806 / run 46610920297 @ 同一 commit：success，3/3 jobs（gate + host regression + freestanding objects）全绿。** 新增 `h700_rg34xx_input_poller.o` 在 AArch64、AArch32 ARM-state、AArch32 Thumb-2 均通过 freestanding 编译。
- **H700 newlib adapter ABI #351 / run 46610920189 @ 同一 commit：success。** Host behavior 与 AArch32 adapter/LK binding compile 通过。

- **H700 Linkslot runtime slices #199 / run #46605018261 @ `d7d6879cb4af3fbd2e54ffb8d090d4b726552d58`：success。** 两个 jobs 全绿。完整 Linkslot 1.0.49 overlay 编译通过；H700 platform visibility / CPU QuickRow、固定 14 槽 Remap（全键按下/释放配对）和 Session action-buffer / `Gestures::feed_into/tick_into` overlay guard 均通过；C Input ABI / queue job success。
- **H700 Linkslot runtime slices #198 / run #46604945826 @ `e0443c11fa66fb5c99f840e2cc3f3c6a14b1f4e3`：success。** 覆盖 fixed 14-slot Remap 的结构及 Session 重用 action-buffer 生成器与静态 guard。
- **H700 Linkslot runtime slices #197 / run #46604925177 @ `03c421896f08195f45647f874bde0cadc27d894d`：success。** Session action-buffer / Gesture `feed_into/tick_into` 的生成器 patch、workspace tests 与完整 Frontend overlay 均通过。
- **H700 Linkslot runtime slices #196 / run #46604198501 @ `ad13b0c74b1077a6c7acdf3a0df21369b610e0df`：success。** 固定 14 槽 Remap 与全部 14 个 Device keys 的 pairing 测试通过。
- **Runtime #195 / run #46604095730 @ `c774b478977120f9ea6b639474516d14a3dd5f94`：failure（测试编译导入遗漏）。** 生成的 test module 只导入 `Remap`，漏了 `MAX_TRACKED_BUTTONS`；错误只发生在第 12 步 H700 测试编译。`ad13b0c` 已补 `use super::{Remap, MAX_TRACKED_BUTTONS};`，#196 随后全绿。C ABI job 在 #195 已成功。
- **Linkslot LK Rust feasibility #1283 / run #46602792435 @ `61847b5651fc07516b1bb5a269c8390b27607634`：success，106/106 步通过。** 第 56 步实际执行 RG34XX 17 键映射、caller-timed debounce 和只读 PIO scanner host tests 并通过；mGBA AArch32 static archive build/link、VFS/storage regressions 和综合交叉编译均通过。
- **Linkslot LK Rust feasibility #1286 / run #46606530870 @ `def509616bc92c3077254793d85f37021e1d3958`：cancelled。** 被新提交触发的 #1288 接替；不是测试失败。
- **Linkslot LK Rust feasibility #1285 / run #46605018271 @ `d7d6879cb4af3fbd2e54ffb8d090d4b726552d58`：success。** 该提交的历史综合流水线已完成。
- **Feasibility #1284 / run #46604095732：cancelled。** 被较新分支提交触发的 #1285 接替；不记为构建失败。
- **H700 AArch32/AArch64 compile check #805 / run #46602687898 @ `a61f91fc36ad6342b8a43b74aba96d46368d094e`：success。** `h700_rg34xx_input_map.o` 与 `h700_rg34xx_input_scan.o` 分别通过 AArch64、AArch32 ARM-state、AArch32 Thumb-2 freestanding object 编译；storage host regression 通过。
- **H700 Linkslot runtime slices #194 / run #46602792350 @ `61847b5651fc07516b1bb5a269c8390b27607634`：success。** 真实 Linkslot 1.0.49 Session 平台映射 overlay、完整 Frontend host compile、C Input ABI / queue 两个 jobs 全绿。
- **H700 Linkslot runtime slices #193 / run #46601789067 @ `48958aab61f84fe575c296c26d5310130b2c1f0e`：success。** 首次验证真实 `Session::feed()` 使用 `GameButton::of(platform)`，防止 legacy SFC/MD X/Y 行影响 GBA/GB/GBC。
- **Feasibility #1281 / run #46599723811 @ `ef07db520f17b7b196fd4aa009465a0a53ff8553`：success，106/106 步通过。**
- **Feasibility #1273 / run #46594428540 @ `a2b28874cf4c7ece51eb91456f6677eb9d6c47d1`：success，106/106 步通过。**
- Runtime #191/#192 是 platform-remap 静态 guard 对源码空白/正则转义的误报，#193 已修复并通过；#195 是生成 test module 漏导入 capacity 常量，#196 已修复并通过。历史失败保留，不以最新绿灯覆盖。
- 以上均为 host/mock/cross-compile 证据；不能证明 BL33 已在 RG34XX 硅片启动、完整 Linkslot App 已 no_std、或 B/C 里程碑已验收。
## 8. 快速导航

- 首测步骤：[h700-minimal-lk-first-boot-plan.md](h700-minimal-lk-first-boot-plan.md)
- 内存所有权与待采集脚本：[h700-bl33-memory-ownership.md](h700-bl33-memory-ownership.md)
- 镜像格式与 loader extent：[h700-bl33-image-format.md](h700-bl33-image-format.md)、[h700-boot-image-packaging.md](h700-boot-image-packaging.md)
- 启动交接：[rg34xx-boot-handoff-audit.md](rg34xx-boot-handoff-audit.md)
- 只读 TF 预检：[test-tf-card-preflight.md](test-tf-card-preflight.md)
- 上游 Linkslot 来源：[upstream-baselines.md](upstream-baselines.md)
- 逐日历史：[journal/](journal/)

- **P1 跨函数实参传播（2026-12-02，host-only，CI [run 46876370848](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46876370848) @ `5860905c` 通过）：** 新增 `scripts/audit-rg34xx-bl31-caller-arg-propagation.py`，把 #624 手工发现的"PSCI 回调把 `0x03002000` 传入 helper"变成机械检查，并内置 DMA/IOMMU 两个正向对照，避免"检测器从不触发"与"确实为零"混淆。对同一 monitor 的独立本地只读解码：2,520 条 `MOVZ` 无一条构造 `[0x030f0000,0x03100000)` 内地址，镜像中无 `0x030f0000` 对齐字面量，`0x03000000` 仅 3 处构造且只写 SYS_CFG `+0/+4`。因此 #591 的 IOMMU 0 候选不是窗口局部跟踪造成的假阴性，而是该镜像根本不存在 IOMMU 基址常量。边界：单镜像静态分析，不覆盖总线活动、secure-world、SPL 或表驱动路径；闸门与禁用 canary 不变。
- **P1 硅片读数（2026-12-02 20:58，镜像 `9630d926…`，第六次实机冷启动）：** 48/48 心跳连续、跨度 163.145 s，末条心跳后 16.789 s 出现 stock `BOOT0`，判定 `PASS_WITH_FALLBACK_BOOT`。新增只读探针首次取得：`CPUCFG0=0x13000100`、`CPUCFG40=0x00000000`、`CPUCFG60=0x00000107`、`CPUCFG64/68/6C=0x00000106`、`GICD_CTLR=0x00000001`、`GICD_TYPER=0x0000fc65`，随后 `DIAG_SYSCFG=0x00003b02` 正常返回，证明 CPUCFG/GICD 两个窗口从 BL33 可读且不挂总线。per-core 字出现 CPU0 (`0x107`) 与 CPU1–3 (`0x106`) 的结构化差异，但**位语义仍 UNKNOWN**，不得据此宣称副核被 park。写卡 95.5 s、整盘读回 SHA 精确匹配后才上电。
- **P1 隔离 scratch 首轮结果（2026-12-02 21:30，镜像 `f27f0b2a…`，第七次实机冷启动）：** 在 `0x7f000000` 写入 4 KiB 地址派生模式，`SCRATCH_WRITE_BAD=0`；48/48 心跳跨 166.776 s 后，`SCRATCH_RECHECK_BAD=0`（写入后约 170.3 s），零不一致，序列未被干扰。狼判 `PASS_WITH_FALLBACK_BOOT`（循环结束后 halt → 看门狗复位 → stock，符合设计）。CPUCFG/GICD 读数与 20:58 那次逐值相同，构成跨镜像一致性数据。**边界：**仅一次该镜像冷启动，未证明排他所有权；P1 补充判据要求两次冷启动一致，故仍需重刷同镜像再跑一次。写卡 95.9 s、读回 SHA 精确匹配。
- **P1 scratch 重复性成立（2026-12-02 21:41，同镜像 `f27f0b2a…` 第二次冷启动）：** 48/48 心跳、跨度 166.839 s、`SCRATCH_WRITE_BAD=0`、`SCRATCH_RECHECK_BAD=0`，CPUCFG/GICD/SYSCFG 全部与首轮逐值相同。两次独立冷启动（各 96 s 整盘重写 + 读回校验）一致 → roadmap P1 的补充判据（独立 scratch ≥60 s 零不一致 + 两次冷启动一致）**已满足**。**仍不成立：**32 KiB extent 排他所有权、启动权、canary 许可；`H700_MEMORY_LAYOUT_APPROVED` 保持 false。证据：`F:\uart\uart-COM3-115200-20261202-214158.log/.bin`。
- **P2 第一步已就绪（2026-12-02，待硅片读数）：** 硬件变体新增三条只读 CP15 读取 `DIAG_SCTLR` / `DIAG_CTR` / `DIAG_CNTFRQ`（MRC，无写入、无 cache 维护、无内存访问），raw 9,212 B / `527cfcee…`，minimal-link CI run 46897210270 通过。整卡镜像已构建完成：[run 46898850578](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46898850578) @ `e53a446c`，产物 `h700-p0-wdt-minimal-lk-candidate-46898850578`（未经本地下载校验）；**本轮不刷写**，故 P2 尚无硅片证据。
## 历史任务单（已作废，2026-12-07）

> 本节之后旧版 P3/P4 TODO 与 2026-12-04 计划清单已整体移除，避免它们继续覆盖当前路线。最新状态、阻断项和唯一下一步见本文件 §6；完整审计与实施验收见 [H700 最新启动链审计与实施方案](h700-latest-audit-implementation-plan-20261207.md)。旧过程保留在 `docs/journal/`，不得从旧任务单派生工作。


## 2026-12-08 direct-SPL peripheral security finding

Latest direct-SPL ELF (`357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`) calls `clock_init_sec()` and `gtbus_init()`, but both are single `ret` stubs; it has no SPC/CCU/R_PRCM/DMA security setup. Its EL3 handoff sets `SCR_EL3=0x31` and ERETs to Non-secure AArch32 EL1. The exact vendor monitor attempts 14 SPC DEC_PORT_SET writes plus CCU, R_PRCM and DMA security writes before BL33. The exact-device read-only `/dev/sunxi_soc_info` ioctl 0x00 has returned `SUNXI_SECURE_ATTR=0` with errno 0; per the audited H700-family driver this means the device reports not Secure Boot. This does not identify SPC decode-port state, CCU/R_PRCM attribution, DRAM security attribution, DMA/IOMMU permissions, or earlier Boot0 configuration. Do not copy the vendor's broad writes. See [direct-SPL peripheral security audit](h700-direct-spl-peripheral-security-audit-20261208.md).


## 2026-12-08 correction — SID NVMEM result does not identify secure-boot status

The prior NVMEM instruction was incorrect: file offset 0xA0 maps to SID data-window offset 0x2A0 because `value_offset=0x200`; the returned `00000000` is unrelated to secure-status. The historical statement that secure-status remained UNKNOWN is superseded by the exact-device ioctl result below. Do not infer fuse state from the NVMEM bytes or read SID MMIO directly from NS EL1. See [direct-SPL peripheral security audit](h700-direct-spl-peripheral-security-audit-20261208.md).


## 2026-12-08 source-only follow-up: narrow secure-status ioctl identified

The matching Allwinner Linux source includes `CHECK_SOC_SECURE_ATTR=0x00` on misc device `/dev/sunxi_soc_info`; that ioctl calls `sunxi_soc_is_secure()` and returns only its integer status. On ARM64 the function reaches SID+0xA0 via the read-only `ARM_SVC_READ_SEC_REG` SMC (`0xC000FF05`), avoiding the NVMEM window-offset mismatch and aggregate sys_info output. This is only source-validated; presence in the exact stock RG34XX kernel is unconfirmed. Before asking for a device read, confirm `/dev/sunxi_soc_info` exists and the interface is present. No other ioctl, sys_info, raw SMC, or devmem is approved. Secure status remains UNKNOWN.


历史 preflight 阶段无法从 2026-11-27 inventory 确认 `CONFIG_SUNXI_SYS_INFO` 或 `/dev/sunxi_soc_info`；这一可用性未知已由下方 exact-device 结果解决。ioctl 0x00 只返回 `sunxi_soc_is_secure()`，不读取聚合 sys_info 或芯片标识数据。


## 2026-12-08 exact-device secure-status ioctl result

The user executed the bounded `/dev/sunxi_soc_info` ioctl probe successfully: `SUNXI_SECURE_ATTR=0`, `SUNXI_SECURE_ATTR_ERRNO=0`, `SUNXI_SECURE_ATTR_ERRSTR=Success`, `exit=0`. The node and ioctl are present. Per the audited H700-family driver convention, this means the device reports **normal / not Secure Boot**. The earlier “secure status UNKNOWN” statements above are superseded for this one field only.

This does not establish SPC/CCU/R_PRCM peripheral attribution, DMA/IOMMU permissions, DRAM security attribution, or secondary-core state. Direct-SPL peripheral access and P1 memory ownership/cacheability remain unqualified; no broad security writes or payload expansion are authorized by this observation. See [direct-SPL peripheral security audit](h700-direct-spl-peripheral-security-audit-20261208.md).


## 2026-12-08 snapshot-halt 首测根因与 v2 镜像

- 首测镜像 `5faee4af...` 只替换 LBA16，却漏掉 pinned `early-mmc.c` 必需的 p4+24 MiB 引导数据：LBA `0x56000` 的 BOSP 初始记录和 LBA `0x56001` 的 64 KiB stock Boot0。两处在首测镜像中均为全 `0xFF`。最终 ELF 在读取/校验 BOSP 后失败即进入永久 WFI，因此没有机会执行 DRAM 初始化、checkpoint 30/31 或 EL1 快照；这不是 DRAM 训练失败的证据。两条 SPL banner 间隔约 16.7 s 与 early watchdog + WFI 失败循环导致重复启动相符，但 reset cause 未直接采集。
- 已修复 snapshot-halt packager：构造与上游 `verify-early-mmc.py` 相同的 BOSP v1/mode2/stage10 one-shot restore-primary 记录；从源镜像嵌入区域提取并验证 Boot0 SHA/FNV；写入范围明确为 LBA16、LBA `0x56000`、LBA `0x56001`，其余字节必须保持一致。运行时会在测试卡 LBA `0x56000` 写入 checkpoint，并在进入 vendor handoff 前将原厂 Boot0 恢复到 LBA16、逐扇区读回。这是有条件的一次性恢复路径，不是无写入诊断。
- v2 CI [run 48075457659](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48075457659) 成功，artifact `16173912370`。镜像 SHA-256：`97b8c37baa8482a33ff2ed9ddf2b18161640df0cbc98e0805770d651c1cbcdeb`；压缩包 SHA-256：`2f745878e98b82263b00e9af2d09c2b695895527929fb3447ca59780fbf957c5`。已独立解包核对镜像哈希、BOSP 字段/FNV、Boot0 内容及三个写入区域。
- v2 尚未写卡、未上电、未做硅片资格化。它是新镜像，必须单独授权后才能用于独立可替换 test TF；不要重启旧镜像。原系统 TF 保持 untouched。P1 内存/cache/MMU/CPU/secure-world/DMA 闸门继续关闭。详见 [snapshot-halt bootstrap root-cause report](journal/2026-12-08-snapshot-halt-bootstrap-root-cause.md)。


## 2026-12-08 v2 snapshot-halt 首次实机结果（后续更正）

本节 supersedes 本文件中此前“v2 尚未写卡、未上电”的历史状态描述；历史记录保留，不回写抹除。

- 用户报告已上传至 reports 分支：`reports/h700-v2-first-boot-uart-20261208-230108.md`。原始 UTF-16 capture 与 base64 raw capture 分别在 commits `fb0aa7462555b2725a2169209ef8c9408d380788`、`e43666f4a0a206bb7ff0f65bee85693dd17c1a4f)。
- 独立 test TF：Disk 3；镜像长度 1,498,415,104 bytes；镜像 SHA-256 与同长度范围物理回读 SHA-256 均为 `97b8c37baa8482a33ff2ed9ddf2b18161640df0cbc98e0805770d651c1cbcdeb`。卡容量更大，故这是镜像覆盖范围校验，不是整盘哈希。报告称写入后立即设只读，未重现 Windows FAT32 元数据漂移；automount disabled、Disk 3 read-only。
- 2026-12-08 23:01 起，COM3 115200 8N1 采集 120 秒。出现 `DRAM: 1024 MiB` 和完整 `EL1ENTRY`：`SCTLR=0x00c50838 TTBR0=0xce7c620741105278 TTBR1=0xe564038165a4c270 TCR=0 MAIR=0x44e048e000098aa4`。
- 按 SCTLR_EL1 位定义，M(bit0)=0、C(bit2)=0、I(bit12)=0；该快照时 EL1 stage-1 MMU、D-cache、I-cache enable 位均为 clear。TCR=0；TTBR0/1 虽有原始数值，但在 M=0 时不能作为 active translation roots。MAIR 原始值不证明有活动映射使用它。
- 后续日志出现 vendor BOOT0、DRAM DST training success / Memtest Pass、LPDDR4 1 GiB / 672 MHz、MMC、boot-package、BL3-1，最后出现 `Booting Linux on physical CPU 0x0`。这是进入 Linux kernel boot path 的证据，不代表 Linux userspace 完成启动。BL3-1 的 TSP fast runtime service 两条 ERROR 原样记录，不能仅凭本次采集归因。
- snapshot line 后出现 stock BOOT0，顺序与 diagnostic WFI 后由 early watchdog reset、再由已恢复的 stock Boot0 fallback 相容；但 UART 没有 reset-cause 读数，因此 watchdog reset 仍是待验证解释，不能宣称已直接证明。Snapshot 执行与后续 stock boot 输出均已观察到。
- 详细记录：[v2 first-boot journal](journal/2026-12-08-snapshot-halt-v2-first-boot.md)；用户原始报告与日志见 reports 分支链接。
- **下一步仅做 host-only**：从 v2 成功构建 artifact 中检查最终 SPL ELF/source，确认 snapshot logger 的终止指令、WFI 与 watchdog 行为，并核实 BOOT0 是否为预期 fallback。无需为了可由 ELF 回答的问题要求用户再次上机。
- **P1 仍未关闭**：本次只采 CPU0 的 EL1 控制/translation registers；不证明物理 DRAM ownership、cache coherency 的整体安全、CPU1–CPU3、TrustZone/SPC、IOMMU、DMA 或其他 bus masters。保持 allocator、DMA、payload、BL33 执行及安全寄存器写入闸门关闭。


### v2 snapshot-halt terminal-path audit follow-up

- 已独立下载并检查 direct-SPL audit run `48053836340` / artifact `16163179915`。其 `entry-snapshot-diagnostic.json` 的 ELF SHA `d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326` 与 v2 preflight 一致，raw SPL SHA 亦与 v2 preflight 一致。
- 静态审计明确：`halt_after_snapshot=true`、`parks_in_el3_after_snapshot=true`、`toc_package_read_before_halt=false`、`bl33_copy_before_halt=false`、`direct_handoff_called=false`；snapshot logger call PC `0x23cc8`。
- 因此，UART 中 EL1ENTRY 后出现 stock BOOT0 与“诊断 SPL 在 EL3 park 后发生 reset，再由已恢复的 stock Boot0 fallback”高度相容；watchdog reset 是当前领先解释，但没有 reset-cause 读数，仍不标为已直接证明。诊断 SPL 不会直接调用 vendor handoff、读取 TOC package 或复制 BL33。
- 无需再次上机。下一步继续 host-only 审计 watchdog 配置/超时和 WFI terminal path；P1 owner/cache/MMU/CPU/security/DMA gates 不变。


### Snapshot terminal-loop detail

The diagnostic patcher source `scripts/patch-h700-spl-direct.py` defines the halt block as logger call followed by an infinite `for (;;){ __asm__ volatile ("nop"); }` loop. It is **not WFI**. The static audit correctly classifies this as parking in EL3. The later stock BOOT0 banner therefore implies a reset/restart or independent start after the park; early-watchdog reset is the leading explanation, but the UART report has no reset-cause evidence. The linked config has `CONFIG_WATCHDOG_TIMEOUT_MSECS=16000`, `CONFIG_SYSRESET_WATCHDOG_AUTO=y`, `CONFIG_WDT_SUNXI=y`, while `CONFIG_SPL_WATCHDOG` is disabled; these settings alone do not identify which stage armed the active watchdog or prove the reset cause. Source-level audit of inherited early watchdog state is the remaining host-only task.


### Early-watchdog fallback path source correlation

- 已检查诊断工作流固定的 BaseOS 源码 `dengzhan007/BaseOS-MultiFrontend@cbe253a43f46cf551cc9a6c79a84015bde3686cf`。其 `experiments/h700-boot-speed/spl/build-early-mmc.py` 在普通诊断路径的 `board_init_f()` 开始处、BSS clear / SPL init / serial init 之前注入三条早期控制写入（`0x030090b4=1`、`0x030090b8=0xb1`、`0x030090b0=0x14af`），并在构建报告标记 `early_watchdog=true`。
- 同一启动路径先恢复 stock Boot0 到 LBA16，再执行 DRAM init/checkpoint31。snapshot-halt patch 随后打印寄存器并进入 EL3 NOP 无限循环，不服务 watchdog。因而本次 snapshot 后的 stock BOOT0 / BL3-1 / Linux kernel 输出与预期 watchdog fallback 高度吻合；不是 diagnostic logger 返回或直接 BL33 handoff 的证据。
- 实际 reset-cause / watchdog 当前计数未读取；不把 Kconfig 的 16,000 ms timeout 当作硬件实测 timeout。保留“reset cause not directly sampled”限定。
- 本次授权目标（采集 pre-TOC snapshot 并确认 park/fallback）已由一次实机测试达到；无需为同一问题再次写卡/启动。转入 P1 证据解释与后续 host-only 工作，所有 P1 内存所有权、cache/MMU 安全、CPU1–CPU3、TrustZone/SPC、IOMMU、DMA 与 payload gates 继续关闭。


## 2026-12-08 P1：direct-SPL EL3→AArch32 cache/MMU contract 审计

- 专项审计：[EL3→AArch32 cache/MMU contract](h700-p1-el3-a32-cache-contract-20261208.md)；2026-12-09 补充的完整状态时序：[direct-SPL state-transfer timeline](h700-p1-direct-spl-state-transfer-20261209.md)。
- 部署链与候选链必须分开：设备 provenance 证明正常冷启动由 outer capsule 选择 VMA `0x20000` 的 SPL2/native SPL，执行 BaseOS `native-boot.c` → vendor BL31 → AArch32 loader；64 KiB inner stock Boot0 是 resume/recovery fallback。Linkslot direct-SPL 是另一条候选替换路径，CI 从 pinned BaseOS `vendor-handoff.c` 构建并 patch，目标是绕过 vendor BL31 直接 ERET 到 P4 shim；它不是当前设备已部署的 `native-boot.c` 链。SPL2 VMA 修正针对正常冷启动所选 SPL2 的 host 审计地址，不是 fallback 修正。
- 候选 direct-SPL ERET stub 只设置 VBAR_EL1、SCR_EL3=0x31、SPSR_EL3=0x1d3、ELR_EL3，然后 DSB/ISB/ERET；不设置 SCTLR_EL1、TTBR0/1、TCR、MAIR，不安装 EL1 页表，也不执行 cache/TLB maintenance。该结论不描述已部署的 `native-boot.c` / vendor-BL31 路径。
- 候选 P4 shim 首个 UART0 MMIO 在设置 SP、读取/清除 SCTLR.M/C 之前发生；但 v2 checkpoint31 已测 `SCTLR_EL1.M/C/I=0`、`TCR_EL1=0`，候选 A64 path/ERET stub 到该访问前无相应写入，因此 first UART 的 EL1 translation/cache 预期关闭。该访问仍依赖未证明的 Non-secure UART0 permission / SPC/CCU attribution；候选 ELF #167 有 `clock_init_uart` 时钟/复位写入，但 `gtbus_init` / `clock_init_sec` 均为 `ret`、无 `tzpc_init`，未见 SPC/TZASC 配置。v2 诊断串口输出发生在 Secure EL3，不是 P4 shim 的 Non-secure AArch32 EL1 首笔 UART 实测。之后 shim 只清 M/C，不显式清 I、不做 cache maintenance，也不建立权限策略。
- v2 诊断 SPL 属于候选 `vendor-handoff.c` direct-SPL 路径，不是设备当前部署的 `native-boot.c` 路径。它在 DRAM init 后的 checkpoint31、TOC package read 前采样：`SCTLR_EL1=0x00c50838`（M/C/I=0）、`TCR_EL1=0`。候选 direct-SPL 生产 ELF #125 的 primary A64 CPU0 path 在 checkpoint31 后至 ERET 未发现 SCTLR/TTBR/TCR/MAIR 写入或 DC/IC/TLBI/CP15 c7 maintenance 指令；stub 也不改 EL1 控制寄存器。故该快照可作为**候选 direct-SPL** checkpoint31 的高置信同路径基线，**不能用于推断部署链 `native-boot.c` 的寄存器状态**，且不是 ERET 边界或第一条 A32 指令处的直接硅片采样。
- 部署链与候选链的 cache 差异：[pinned `native-boot.c`](https://github.com/dengzhan007/BaseOS-MultiFrontend/blob/cbe253a43f46cf551cc9a6c79a84015bde3686cf/experiments/h700-boot-speed/spl/native-boot.c) 在 DRAM 后调用 `baseos_native_cache_on()` 建立 EL3 页表并开启 SCTLR_EL3.M/C/I；RMR 前调用 `baseos_native_cache_off()` 清理数据缓存、关闭 SCTLR_EL3.M/C/I、执行 TLBI/IC IALLU。候选镜像的 A32 SoC Boot0/FEL hook 将 A32 context（含 CP15 SCTLR/VBAR）保存到低地址 SRAM/low-memory `.data` 对象 `fel_stash`（`0x2b110`，不属于活动 DRAM 区间），按 SoC variant 设置 RVBAR 指向 A64 entry `0x20060`，再写 `RMR_EL3=3` 请求 reset into AArch64；`return_to_fel` 后续消费该 stash 并通过 `RMR_EL3=2` 返回 A32 FEL。v2 实测已执行到 A64 诊断路径。A64 primary path没有读写 `SCTLR_EL3`；U-Boot `start.S` 假设 A64 reset entry 的 MMU/I/D cache disabled，因此候选 M/C/I **按 reset contract 预期关闭**，但没有 live `SCTLR_EL3` 采样。A32 Boot0/FEL entry 的缓存状态与 RMR 前的 dirty-line/PoC 可见性仍继承自 BootROM，候选路径没有显式 cache clean/disable；该可见性、DRAM ownership 仍未闭合，部署链的处理不能替候选链背书。
- 结论：EL3_A32_CACHE_MMU_CONTRACT=INCOMPLETE。first UART 安全、cache coherence/dirty-line、DRAM ownership、CPU1–CPU3、secure attribution、IOMMU/DMA 仍为独立未闭合项。
- Secure-status ioctl=0 仅表示驱动报告未启用 Secure Boot；不改变 SPC/CCU/R_PRCM、DMA、DRAM attribution 或 cache/MMU 闸门。所有 owner/allocator/payload/DMA gate 维持 blocked。
- 下一步：审计 A32 Boot0/FEL context 在 RMR reset-to-A64 前的 cache 状态与 `fel_stash` 可见性/dirty-line 语义，再审计候选 peripheral security / bus-master 和活动 DRAM actor 生命周期；部署链 `native-boot.c` 的 cache/安全状态单独维护证据链。`SCTLR_EL3.M/C/I` 已有 reset-entry source expectation，不为重复采样而刷卡；只有出现无法由源码/TRM解决的具体问题时才另行设计实机观察。不做猜测性安全寄存器写入。

### SPL2 absolute-VM audit tool correction

- 回查发现 legacy `tools/audit-h700-stock-spl2.py` 仍把 `COMPONENT_VMA` 设为 `0x50000`，与已确认的 outer-selector trampoline / selected SPL2 load base 区分相冲突。已修正为 `0x20000`，并增加 `tools/test_audit_h700_stock_spl2_vma.py` 防回归。
- H700 stock SPL2 audit workflow run [48091529248](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48091529248) 在修正后的 VMA 代码上通过。完整 H700 boot audit tools run [48091604556](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48091604556) 正在执行，需等待最终结论。

- 最终 CI 结果：H700 boot audit tools [run 48091604556](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48091604556) **success**（Linux host-tools 与 Windows PowerShell jobs 均通过）；SPL2 VMA 专项 [run 48091529248](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48091529248) **success**。修正只影响 host audit 工具的绝对地址注释，不改任何镜像、启动代码或设备状态。


## 2026-12-09 P1 follow-up: SPC special register / SMC aperture

- Exact matched vendor BL31 extra write `0x030080e0=1` remains semantically unresolved. A separate TF-A A133 source names `0x030080e0` as `A133_SPC_SPECIAL0_REG` (and `0x030080e4` as SPECIAL1), but A133 is not the H700/H616 target; this is only a cross-family naming clue. The H616 TF-A header defines the 14 decode-port registers but not SPECIAL0/1. Do not infer that the H700 write configures UART0 or any specific permission.
- H616 manual identifies `0x03007000–0x03007fff` as SMC and describes its function (secure DRAM regions/master properties), but no usable field definitions were found for offsets `+0xa0/+0xa4/+0xa8`. Later full-binary disassembly classifies `+0xa0/+0xa4` as PSCI suspend/resume state preservation and `+0xa8` as secure-memory descriptor enumeration reached through a runtime SMC FID 0x95 callback path; neither proves cold-boot SMC attribution writes or target runtime invocation.
- UART0 is mapped at `0x05000000`; H616 SPC has 14 decode-port SET registers, but no source found maps UART0 to a particular port. The TF-A SPC fuse erratum remains unresolved; `SUNXI_SECURE_ATTR=0` reports non-Secure-Boot status only and does not identify that fuse.
- Updated [NS security setup gap](h700-p1-ns-security-setup-gap-20261209.md). Direct-SPL bypasses vendor BL31 and has no equivalent security setup. NS UART0 permission, SMC DRAM/master attribution, owner/cache/MMU, CPU1–CPU3 and DMA remain blocked. Host-only; no hardware I/O or register writes.


## 2026-12-09 matched-BL31 SMC callback refinement

- Re-inspected exact matched BL31 artifact #15577419190. The `0x030070a0/+0xa4` references are not just isolated decode hits: callback-oriented disassembly contains coherent loops that select an index via SMC +`0xa0`, read/write +`0xa4`, and copy data to/from a table at `0x48180000`. One path is conditioned on bit 0 of SID +`0xa0`; the meaning of that bit remains unknown. A separate sequence reads SMC +`0xa8`, writes zero to +`0xa0`, then reads +`0xa4`.
- This supports classifying the indexed accesses as callback-oriented SMC state handling; later PSCI table mapping identifies them as suspend-save/resume-restore. The separate +0xa8 code is a secure-memory descriptor parser callback installed through runtime SMC FID 0x95, not primary cold-boot setup. Exact register fields and actual client invocation remain unproven; no effective DRAM/master attribution is established. No P1 gate changes.
- Details in [NS security setup gap](h700-p1-ns-security-setup-gap-20261209.md). Host-only artifact inspection; no hardware I/O, MMIO, writes, payload, DMA, or allocator.


## 2026-12-09 matched BL31 SMC callback classification

- Reconciled the SMC `+0xa0/+0xa4` sequences against the exact legacy PSCI table/dispatcher. Slot 3 is `affinst_suspend`; its conditional SID `0x030060a0` bit-0 path saves indexed SMC values (`+0xa0` index / `+0xa4` data) into buffer `0x48180000`. Slot 5 is `affinst_suspend_finish`; its matching conditional path reads the buffer and restores values through SMC `+0xa0`, then calls restore helpers including `0x48002c78` (security setup) and `0x480018d8`.
- Therefore these SMC indexed accesses are now classified as **conditional PSCI suspend-state save / resume-state restore**, not generic cold-boot security setup. SID bit-0 meaning, SMC register field semantics, active SoC branch, and actual target suspend invocation remain unverified. The separate `+0xa8` sequence is now classified as secure-memory descriptor enumeration within the runtime SMC FID 0x95 parser callback path; actual client invocation remains unobserved.
- This does not establish cold-boot SMC DRAM/master attribution or allow direct-SPL to inherit BL31 state. Direct-SPL bypasses BL31. NS UART0, SMC DRAM/master attribution, owner/cache/MMU, CPU1–CPU3 and DMA gates remain BLOCKED. Details: [P1 NS security setup gap](h700-p1-ns-security-setup-gap-20261209.md). Host-only artifact inspection; no hardware I/O or writes.


## 2026-12-09 SID branch correlation

- Further source cross-check identifies SID word `0x030060a0` bit 0 as strongly correlated with Allwinner `SID_SECURE_MODE` / secure-boot status (FEL/vendor Boot0 references; a 2026 Linux mailing-list report identifies the same word on A733; TF-A's current platform docs list H700 under `sun50i_h616`). H616 manual itself does not document this SID field, so retain this as strong family-level correlation rather than a H700 raw-register proof.
- In matched BL31 suspend/resume callbacks, bit 0 selects between indexed SMC `+0xa0/+0xa4` and an alternate SMC window beginning at absolute `0x03007100` (`SMC +0x100`). The earlier `SUNXI_SECURE_ATTR=0` is consistent with bit clear, but its exact ioctl source is not in the current artifact; it is not a verified raw SID read.
- Do not conflate SID secure-mode bit with the separate SPC fuse condition mentioned by TF-A's SPC erratum warning. SPC erratum applicability remains unresolved. No device read was done. P1 gates remain BLOCKED.


## 2026-12-09 SMC alternate-window offset/layout correction

- 原始 matched-BL31 callback disassembly 已复核：SID bit 0=1 使用 indexed SMC `+0xa0/+0xa4`；SID bit 0=0 使用绝对地址窗口 `0x03007100–0x030071ff`，即 SMC base `0x03007000 + 0x100`。此前专题报告中的 “SMC +0x7100” 是偏移写法错误，已更正为绝对地址 / `+0x100`。
- bit-0-clear 的 slot-3 save loop 以 `0x10` stride 读取每组四个 32-bit words，覆盖 256-byte window 并保存到 buffer；slot-5 restore path 将保存表中的选定值写回同一窗口。两种 SID 分支均用于 PSCI suspend/resume 状态保存/恢复，但不能证明两套寄存器语义或效果完全等价。
- `+0xa8` 独立序列已由完整匹配 BL31 二进制细化：位于 helper `0x480072e8`，构建 `0x4803cc38` secure-memory range descriptor 表并打印 `NOTICE: sec mem ...`；SID bit0=1 分支通过 +0xa8/+0xa0/+0xa4 查询额外范围。parser callback table `0x4801a258` 经 SMC FID `0x80000095`/`0xC0000095` 注册到 global `0x4803cbf8`，callback `0x480065d4` 到 dispatcher `0x480060a8` 再到 helper。下游 `0x480063dc` 对 15 个 descriptor 做 interval-overlap check。该链是 runtime SMC service/parser，不是 BL31 primary cold-boot setup；实际 client invocation 和 buffer 高层语义未知。Host-only，无硬件 I/O.


## 2026-12-09 refinement: EL1 cache/MMU state at first P4 UART access

- Recompared the paired artifacts from direct SPL build audit #167 / run `48177444100`: production and diagnostic variants share the pinned BaseOS commit, U-Boot archive, Boot0 and TOC package. The diagnostic logger samples EL1 registers immediately after checkpoint31; its halt variant does not continue to the handoff.
- Production `baseos_vendor_handoff()` follows the same pre-checkpoint31 path, then reads/verifies/copies the TOC item. Full production ELF has no writes to `SCTLR_EL1/TCR_EL1/TTBR0_EL1/TTBR1_EL1/MAIR_EL1`; the direct ERET stub writes only `VBAR_EL1/SCR_EL3/SPSR_EL3/ELR_EL3`. The P4 shim's first UART accesses precede its own SCTLR.M/C clear.
- Thus the v2 observed `SCTLR_EL1=0x00c50838` (M/C/I=0) and `TCR_EL1=0` are now a **high-confidence inferred inherited state** at ERET / first P4 UART, not a direct sample at those exact instructions. TTBR/MAIR remain inactive while M=0. This supersedes the earlier blanket statement that these values must not be transferred to the direct-SPL path; the transfer is now supported by matching pinned build inputs and the no-write interval.
- This does not establish `SCTLR_EL3`, PoC/dirty-line state, cache-maintenance correctness, DRAM ownership, or Non-secure UART0 permission. P1 remains blocked; no hardware operation or register write was performed. Details: [EL3→AArch32 cache/MMU contract audit](h700-p1-el3-a32-cache-contract-20261208.md).


## 2026-12-09 P1: captured stock SPL2 EL3 cache lifecycle

- Re-downloaded exact Boot0 read-only source capture artifact `15578122281` from run `46827522608`: outer 128 KiB SHA `bf886995...`; inner Boot0 SHA `b6edbf39...`; embedded 48 KiB SPL2 at VMA `0x20000` SHA `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- SPL2's statically decoded vendor-BL31 handoff path calls `0x24834` to build EL3 page tables and enable SCTLR_EL3 M/C/I (OR `0x1005`), then calls `0x24918` before programming RVBAR/RMR. The teardown helper runs set/way `DC CISW` clean+invalidate over data/unified cache levels, clears SCTLR_EL3 M/C/I, then TLBI ALLE3 / IC IALLU / DSB / ISB before `RMR_EL3=3`.
- This proves a **static stock SPL2 cache clean/disable sequence** before its vendor-BL31 warm-reset handoff; it does not prove the outer selector chose this path on the recorded boot or that the code executed on silicon.
- Critical separation: this is the deployed stock SPL2/native chain, not the Linkslot direct-SPL candidate. The candidate's A64 path has no equivalent clean/disable helper, and its A32 FEL RMR hook has no explicit cache clean. Do not transfer the stock SPL2 guarantee to the candidate.
- Arm architecture documents RMR warm-reset semantics and SCTLR_EL3 M/C/I reset values, but cache-array state at reset is implementation-defined and may require an implementation-specific initialization sequence. Thus RMR + disabled M/C/I controls do not prove PoC visibility or absence of dirty/stale cache lines. See [SPL2 EL3 cache lifecycle audit](h700-p1-spl2-el3-cache-lifecycle-20261209.md).
- Candidate PoC/dirty-line visibility, memory ownership, SPC/UART0 permission, DRAM/master attribution, secondary-core hold-off and IOMMU/DMA gates remain BLOCKED. Host-only; no hardware I/O or register writes.


## 2026-12-09 P1: BL31 secure-memory descriptor downstream consumer

- Full matched-BL31 disassembly identifies a direct consumer at PC `0x480063dc`: it builds a candidate interval from parsed base/size fields and scans 15 `(base,size)` secure-memory descriptors beginning at `0x4803cc38` (size qwords at `0x4803cc40 + n*0x10), ending before `0x4803cd30`.
- The consumer checks interval overlap. The overlap branch `0x48006434` calls `0x4800aa30` to zero-fill a per-record buffer using the parsed size, then continues record-state handling. The exact meaning of that buffer and its later consumer are not identified.
- This proves the +0xa8 secure-memory enumeration table is used by a downstream interval-overlap check in the matched BL31. It does not prove runtime parser invocation, final FDT/reserved-memory behavior, descriptor values, or hardware SMC DRAM/master attribution.
- Details: [SPL2 EL3 cache lifecycle and SMC descriptor audit](h700-p1-spl2-el3-cache-lifecycle-20261209.md) and [NS security setup gap](h700-p1-ns-security-setup-gap-20261209.md). Host-only; no hardware I/O.


### SPL2 cache-maintenance visibility qualification

- The stock SPL2 `DC CISW` loop is a set/way clean+invalidate over CLIDR-visible data/unified cache levels. Under the AArch64 cache-maintenance model, set/way clean is defined to the next cache level; the code and current artifact do not establish that this reaches PoC if an outer/system cache exists. DSB completion does not extend the maintenance point.
- Thus the stock path provides stronger CPU-cache cleanup than the candidate direct-SPL path, but it is not a proven PoC flush. Candidate PoC/dirty-line visibility remains BLOCKED.


## 2026-12-09 P1: secure-memory parser callback is registered through runtime SMC FID 0x95

- Full BL31 xref tracing maps callback table base `0x4801a258`; entry `0x4801a280` points to parser callback `0x480065d4`. Registration function `0x4800461c` stores the table pointer at global `0x4803cbf8`.
- Registration is reached from SMC dispatcher `0x480035d0`: both `0x80000095` (SMC32 fast-call encoding) and `0xC0000095` (SMC64 fast-call encoding) route to `0x48003c54`, which calls `0x480024e0` and registers the callback table.
- Parser callback `0x480065d4` reaches dispatcher `0x480060a8`, which calls secure-memory helper `0x480072e8`; the helper's table is consumed by interval-overlap code `0x480063dc`.
- This classifies the +0xa8 path as a **runtime SMC service/parser path**, not the BL31 primary cold-boot security setup. The actual SMC client invocation and parser event execution on the target remain unobserved. It does not prove SMC DRAM/master attribution writes or active hardware policy.
- Details: [SPL2 EL3 cache lifecycle and SMC descriptor audit](h700-p1-spl2-el3-cache-lifecycle-20261209.md), [NS security setup gap](h700-p1-ns-security-setup-gap-20261209.md). Host-only; no hardware I/O.


**当前任务 1 下一步（host-only）：** 独立闭合 H700 SRAM-C / early-stack 物理 owner 与 alias/mux/gating。仓库 checker 和 H616 DTSI/手册给出同系列参考 `[0x28000,0x58000)`，但 H616 文档称 SRAM C 借用 VE/DE 存储并需切换到 system；不能据此批准 H700 的 `[0x50044,0x503e0)` canary/paint guard 或 `[0x503e0,0x508c0)` stack measurement 区间。先完成 Boot0/ROM/SPL/BL31 对 SRAM-C 的读写、寄存器切换、其他 master 访问者与 lifetime 证据，再决定是否存在可批准的诊断区间。当前不实现、不构建、不写卡、不做 MMIO；P1 所有硬件 gate 保持 false。


**SRAM-C audit progress (2026-12-09):** Exact RG34XX Boot0 capture proves outer selector SP `0x57000`, inner-Boot0 conditional SP `0x58000`, and inner-Boot0 BSS `[0x2e1a8,0x2e810)`. The conditional normal-cold SPL2 candidate has SP top `0x52a00` and BSS `[0x30000,0x304f0)`. Matched BL31 standby code later stages `[0x20000,0x29410)` and uses stack top `0x57ff0`. The v2 diagnostic SPL's exact ELF/raw pair and UART capture directly prove CPU access to its used BSS `[0x30000,0x306c0)` and the statically reconstructed 528 B diagnostic stack span `[0x506b0,0x508c0)` during checkpoint31. Mainline H616/Linux SRAM-C descriptor maps `SYS_CFG+0x4 bit24` as CPU=0 / DE2=1; H700-specific silicon equivalence, current readback and module gates are not proven. This reduces uncertainty about CPU accessibility of the exact tested SPL subranges, but does not prove exclusive ownership or approve `[0x50044,0x503e0)` for paint/canary. Verdict remains `NO_SAFE_PAINT_RANGE_PROVEN`.


## 2026-12-09 matched BL31 DE/VE BGR targeted scan

A targeted instruction-word scan of the exact matched vendor BL31 (`monitor.bin`, 107,216 B, SHA-256 `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`) found no direct construction of DE BGR `0x0300160c` or VE BGR `0x0300169c`, no ADD-immediate or unsigned-immediate LDR/STR using offsets `0x60c/0x69c`, and no exact target address literal. The apparent `0x69c` immediates at `0x4800d96c` and `0x4800db24` are paired with `MOVK #0x480,LSL#16` to form image-RAM pointers, not MMIO. This is a targeted negative scan only: table-driven, register-offset, pointer-argument and other indirect accesses remain unclosed. It does **not** prove BL31 never programs DE/VE gates. Do not infer gate state from the independent SYS_CFG SRAM selector stores. P1 remains BLOCKED and no SRAM-C paint/canary is approved. See [targeted BL31 BGR address scan](../reports/h700-p1-bl31-de-ve-bgr-address-scan-20261209.md) on the reports branch.


## 2026-12-09 matched BL31 SYS_CFG selector callgraph trace

The exact vendor BL31 callgraph follow-up is recorded in [reports/h700-p1-bl31-syscfg-selector-callgraph-20261209.md](../reports/h700-p1-bl31-syscfg-selector-callgraph-20261209.md).

- Selector set at `0x480018b4–0x480018cc` is directly called from `0x48002878` (`BL 0x48001790` at `0x48002998`). Function `0x48002878` appears as a pointer in a data block at `0x48016610`; nearby strings mention Sunxi System Reset, but the table consumer/dispatcher is not closed. Do not label it a cold-boot or PSCI path yet.
- Selector clear at `0x480018e4–0x480018ec` is called from `0x480026c4` (`BL 0x480018d8` at `0x48002858`). That function also appears in the same pointer block at `0x48016620`. Its lifecycle remains unknown; suspend/resume is not proven.
- Second selector set at `0x48001c20–0x48001c30` is reached through registered `arm_svc` handler `0x480035d0`: SMC FID `0x8000ff14` dispatches at `0x48003844` to wrapper `0x48002438`, then to `0x48001b74`. BL33 traces a client in its normal post-relocation initcall sequence. The SMC call is gated by U-Boot global `0x4a0000e0` (image-initialized zero; a `0x13` setter exists but reachability is unresolved). Its SMC arg1 comes from mutable global `0x4a09d05c`, which initcall entry `0x4a00f22c` populates from `[r9,#0x5c]`; runtime value is unknown. BL31 `0x48001b74` has additional status checks before the selector stores. This is a normal cold-boot candidate path, conditional and not hardware-observed.
- The function-pointer block at `0x480165f8` is not yet proven to be a reset/PM operation table because its consumer is unknown. Adjacent reset-related strings are context, not a call edge.

A conditional normal cold-boot path for the second selector-set sequence is now statically identified: BL33 post-relocation initcall → SMC FID `0x8000ff14` → BL31 helper `0x48001b74`. The U-Boot global gate and BL31 status checks mean actual SMC issuance/selector writes are not proven. The first set/clear functions remain lifecycle-unclassified because their pointer-block consumer is unresolved. Direct-SPL must treat selector/ownership state as unknown; no direct-SPL SYS_CFG initialization is authorized. P1 remains BLOCKED; no SRAM-C paint/canary, DMA, allocator or payload execution.


**Evidence refinement:** the pointer cluster at `0x480165f8` contains values equal to code addresses `0x48002878` and `0x480026c4`, but a full-image exact-value scan found no pointer to the cluster base and no other exact references to those callback addresses; targeted ADRP/ADD scans also found no code reference to the cluster. It is therefore **not a proven dispatch table** and may be unconsumed metadata. Nearby reset strings are not a call edge. This further limits lifecycle classification; keep both paths unknown.


## 2026-12-09 BL33-side SMC FID 0x8000ff14 caller trace

The matched stock U-Boot BL33 contains a real SMC stub for FID `0x8000ff14`: Thumb stub `0x4a03a820` loads the FID and tail-branches through a veneer to A32 `SMC #0` at `0x4a000b5c`. Function `0x4a00f1bc` calls that stub through `0x4a006c48 -> 0x4a006c3c`; it is an entry in the 33-function pointer array at `0x4a09e5e4`. Wrapper `0x4a00f2fc` passes that array to generic initcall runner `0x4a064064`. The wrapper is reached from the normal post-relocation startup continuation: `0x4a000f40` sets LR to relocated `0x4a000f8c`, branches to copy/relocation helper `0x4a00136c`, then resumes at that continuation, which tail-calls `0x4a00f2fc`. Thus this is a normal U-Boot cold-boot initcall path. The individual SMC call is gated by global `0x4a0000e0`: the image-initialized value is zero, and the stub skips the SMC if the runtime value is nonzero. An identified setter writes `0x13`, but its caller reachability is not established. The SMC arg1 is loaded from mutable global `0x4a09d05c` (image-initialized zero); initcall entry `0x4a00f22c` copies `[r9,#0x5c]` into it, and additional setter/store sites exist, so the runtime argument is unknown. Earlier initcalls may also abort the sequence. Therefore the SMC is a statically reachable cold-boot candidate, but actual SMC issuance and the subsequent BL31 selector writes remain conditional and were not observed on hardware. Full report: [BL33 SMC FID 0x8000ff14 initcall trace](../reports/h700-p1-bl33-smc-ff14-initcall-trace-20261209.md).


## 2026-12-09 SRAM-C selector polarity cross-check (H616 reference only)

- Rechecked the interpretation of the matched BL31 writes against upstream Linux `drivers/soc/sunxi/sunxi_sram.c` and the H616 SRAM patch. The driver distinguishes the requested owner (`.val`) from the hardware field value (`.reg_val`): for the A64-compatible SRAM-C selector at SYS_CFG +0x4 bit 24, the CPU mapping requests owner `cpu` and writes field value `1`; the DE2 mapping writes `0`. For H616 VE SRAM at SYS_CFG +0x0 bit 0, CPU maps to field value `1`, VE maps to `0`. The H616 patch states SRAM-C mux behavior matches A64/H6 and that the SRAM-C window aliases 128 KiB VE + 64 KiB DE memory; disabling CPU access causes reads to return zero and writes to be ignored.
- Therefore the BL31 instruction sequences `0x03000000 <- 1` and `0x03000004 <- 0x01000000` are **consistent with selecting CPU ownership under the H616/A64 reference mapping**. This resolves the polarity ambiguity in the reference model; it does **not** establish that H700 implements identical selector semantics, that the write path executes on the target's normal boot, or that VE/DE bus clocks/gates and other masters are quiescent.
- Sources: upstream Linux [sunxi_sram.c](https://github.com/torvalds/linux/blob/master/drivers/soc/sunxi/sunxi_sram.c) (A64 SRAM-C mapping and H616 VE mapping); [H616 SRAM patch](https://patchwork.armbian.eu/project/patchwork/patch/20260324164357.1607247-7-wens%40kernel.org/) (SRAM-C alias and CPU-access behavior); matched vendor evidence [BL31 SYS_CFG selector callgraph](../reports/h700-p1-bl31-syscfg-selector-callgraph-20261209.md) and [stock BL33 SRAM-C register trace](../reports/h700-p1-stock-uboot-sram-c-register-trace-20261209.md).
- Direct-SPL policy unchanged: do not reproduce these writes until H700-specific semantics, call-path timing, required module gating, secure attribution and owner/lifetime evidence are independently established. `H700_MEMORY_LAYOUT_APPROVED=false`; `NO_SAFE_PAINT_RANGE_PROVEN`; no paint/canary, DMA, allocator or payload execution.


## 2026-12-09 P1 SRAM-C report reconciliation

- The earlier `reports/h700-p1-sram-c-owner-stack-paint-audit-20261209.md` §2 row saying BL31 had no SRAM-C selector writes is superseded. A later instruction-level trace established three BL31 SYS_CFG `+0/+4` write sequences; see `reports/h700-p1-bl31-syscfg-selector-callgraph-20261209.md` and the correction appended to the ownership report on reports commit `5d10cb3ec305ff251aa6907197939cf1ad40af4e`.
- Correct interpretation: selector writes exist in BL31; H616/A64 reference semantics make the set values consistent with CPU selection, but H700 bitfield equivalence, runtime execution, DE/VE gate/reset state, secure attribution and exclusive owner/lifetime remain unproven. The direct-SPL candidate bypasses BL31 and must treat selector state as unknown.
- No gate changes: `H700_MEMORY_LAYOUT_APPROVED=false`; `NO_SAFE_PAINT_RANGE_PROVEN`; no SRAM-C paint/canary, DMA, allocator expansion or payload execution.
- Next host-only P1 work remains T8 ownership closure: trace any table-driven/indirect DE/VE gate access and all active-range readers/writers, while keeping H700-specific semantics separate from H616 references. No device action is required for this step.

## 2026-12-09 DE/VE BGR clock-consumer reconciliation

- New reports-branch audit `reports/h700-p1-bl33-de-ve-clock-consumer-20261209.md` pins the stock TOC1 BL33 `u-boot.bin` (1 MiB, SHA-256 `4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127`) and corrects two likely false positives. Table T1's `0x60c` entry is instruction-level proven to feed an `irq_mute_source` helper with mask `0xff`; it is not a DE clock/BGR operation.
- Table T2 is a 110 × 0x48-byte descriptor array. DE record #27 (`0x4a0a1294`) contains offsets `0x600/0x60c/0x400`; VE record #109 (`0x4a0a29a4`) contains `0x690/0x69c/0x300`. The clock core at `0x4a015c7c` consumes a different descriptor schema; the T2 fields do not match it. Whole-image literal/ADR/MOVW+MOVT searches found no code reference to T2 record bases or its `{pointer,0x17}` reference table. No T2 consumer, cold-boot path, or DE/VE BGR write is established.
- The existing BL31 CCU save/restore helpers (`0x48001790` / `0x480018d8`) are separate non-primary-entry power-management paths and do not establish DE/VE BGR state. The targeted BL31 scan also found no direct immediate-form references to `0x0300160c` / `0x0300169c`, within its stated coverage limits. SPL/BL31/BL33 BGR state therefore remains unknown.
- Do not infer BGR enable/reset state from descriptor bytes, from H616 register offsets, or from CPU-selector writes. No H700-specific register semantics or live readback is available; no MMIO, writes, paint/canary, DMA, allocator expansion or payload execution is authorized.
- Next host-only T8 action: recover the stock BL33 linker-list/section boundaries and generic clock-consumer path that could reference T2 indirectly; prove whether T2 is registered/iterated and whether a DE/VE consumer is reachable on cold boot. Separately inspect the current direct-SPL production ELF for any inherited/early CCU BGR references; do not equate stock BL33's 2018.05 image with the project's U-Boot v2026.10 direct-SPL build.

## 2026-12-09 direct-SPL production ELF CCU/BGR audit

- Reviewed current production direct-SPL artifact from audit #171 / run `48220501916` (build commit `8248b8aa877d015b69ec1ac9f05b9f5e83230da9`). Final SPL ELF SHA-256: `bf36cf9e4b1ee06a71ef48666ce861062358d2b87fcf3a7b8774c164d64436d1`.
- The final ELF proves `board_init_f` calls `clock_init` before `baseos_early_mmc`; `clock_init` calls `clock_init_safe`, `gtbus_init`, `clock_init_uart`, `clock_init_sec`. In this build `sunxi_sram_init`, `gtbus_init`, and `clock_init_sec` are RET stubs. `CONFIG_SPL_CLK_CCF` and `CONFIG_CLK_CCF` are unset; this is not the stock AArch32 BL33 clock-descriptor framework.
- The active early clock functions write/read CCU/PRCM addresses including `0x03001500`, `0x03001510`, `0x0300151c`, `0x03001520`, `0x03001540`, `0x03001524`, and `0x0300190c`; no target DE/VE BGR write was found. Whole-ELF immediate-form scan found no direct `0x60c/0x69c/0x160c/0x169c` address construction, and no absolute literal for `0x0300160c` or `0x0300169c`.
- This is bounded negative static evidence, not proof against register-offset/dynamic-base/data-driven accesses or earlier Boot0 state. The detailed artifact-pinned report is `reports/h700-p1-direct-spl-ccu-bgr-audit-20261209.md` on the reports branch.
- Combined with the stock BL33 T2 descriptor consumer gap and the matched BL31 direct-address scan, DE/VE BGR state at the direct-SPL handoff remains UNKNOWN. No H700 semantics, readback, quiescence or exclusive SRAM-C owner is established; all memory/write gates remain closed.

## 2026-12-09 Boot0 / SPL2 pre-SPL BGR scan

- Extended the DE/VE BGR targeted scan to the archived outer Boot0 capture, its inner Boot0 recovery candidate, and embedded clean-cold SPL2. Capture hashes and stage VMAs are pinned in `reports/h700-p1-boot0-spl2-bgr-scan-20261209.md` (reports branch).
- No exact absolute literal for `0x0300160c` or `0x0300169c`, and no direct immediate-form `0x60c/0x69c/0x160c/0x169c` operand, was found in the scanned images. SPL2 early clock init is statically called at `0x20490 -> 0x2095c`; its identified helpers access `0x03001500`/`0x030015xx` and PRCM, not the two BGR targets.
- Outer Boot0 selection remains conditional: clean-cold can select SPL2, while resume/recovery can select inner Boot0. The historic capture's actual selector values were not observed. The scan is bounded negative evidence and does not exclude indirect/dynamic accesses or prove live gate/reset state.
- Together with the production direct-SPL ELF and stock BL33/BL31 audits, no reviewed path currently proves DE/VE BGR configuration. Keep BGR state, SRAM-C exclusivity, and all memory-application gates UNKNOWN/BLOCKED.

## 2026-12-09 BL33 T2 pointer-table classification correction

The 4,096-byte region `[0x4a0fa2c0,0x4a0fb2c0)` is not a clock registry. It contains 512 ELF32 `Elf32_Rel`-shaped records `{r_offset,r_info}`, all with `r_info=0x17`; Arm ELF ABI defines relocation type 23 as `R_ARM_RELATIVE`. All 512 relocation offsets are unique, aligned, in-image and ascending, and the word at each target is an in-image pointer. All 110 T2 descriptor bases are among these relocation targets because each descriptor's first word is the same pointer `0x4a0ed29c`. This explains pointer relocation only; it does not establish a T2 clock consumer or any DE/VE BGR write. The previous pointer/tag-registry hypothesis is withdrawn. Detailed correction: [BL33 DE/VE clock-consumer report](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-bl33-de-ve-clock-consumer-20261209.md). No device/MMIO action; P1 gates remain closed.


## 2026-12-09 direct-SPL DMA/IOMMU linkage audit

The pinned production direct-SPL ELF #171 (`bf36cf9e…`, raw `808c15da…`) has `CONFIG_DMA` and `CONFIG_IOMMU` unset; only `CONFIG_DMA_ADDR_T_64BIT=y` remains, which is a type-width option, not DMA enablement. The final ELF has no linked DMA/IOMMU/TZPC/SPC/SMC setup symbols, and its full disassembly contains no direct accesses/constructions for the reviewed DMA `0x03002000/0x03002020`, IOMMU `0x030f0000`, SPC `0x03008000`, or SMC `0x03007000` apertures. `sunxi_sram_init`, `gtbus_init`, and `clock_init_sec` remain RET stubs. Debug strings naming `tzpc_init`, `UCLASS_DMA`, `UCLASS_IOMMU`, and `dmac` are not linked executable implementations. This is bounded negative evidence for this exact ELF only; Boot0/BROM, inherited state, other masters and dynamic/undocumented accesses remain outside proof. Detailed artifact-pinned report: [direct-SPL DMA/IOMMU linkage audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-direct-spl-dma-iommu-linkage-audit-20261209.md). No gate change, no device/MMIO action.


## 2026-12-09 SPL2 `0x4a000000` arena candidate

A new read-only pass over the hash-pinned captured SPL2 (49,152 B, SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`, VMA base `0x20000`) found an offset allocator path that converts offsets to addresses rooted at `0x4a000000` (`0x24e94`), and a separate descriptor constructor (`0x24ea0`) that labels a region `U-Boot`, records base `0x4a000000`, and sets length `0xc0000` (768 KiB). The allocator at `0x26018` advances an aligned cursor in the SPL2 context (`x18` offsets `+0x110/+0x118/+0x11c`); helper `0x25600` allocates `count*size`, rounds to 64 bytes, and does not zero-fill; separate helper `0x26098` performs allocation followed by zero-fill. This introduces a pre-BL33 SPL2 actor/candidate extent overlapping the current P4 shim base. It is **not yet proven** that the 768 KiB descriptor is the allocator's active bound, that the descriptor registration path is reachable on clean-cold, or that allocator objects remain live at BL33 handoff. Do not expand stage-map active ranges or infer an actual overwrite yet. Next: resolve x18 initialization, descriptor registration, FIT loader and allocation lifetime before allowing sequential reuse. Detailed evidence: [SPL2 0x4a000000 arena audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-4a000000-arena-audit-20261209.md). No device/MMIO action; P1 gates unchanged.


## 2026-12-09 correction: SPL2 allocator vs 0x4a000000 fallback

The first interpretation of the SPL2 `0x4a000000` helper as the normal heap was incorrect and is superseded. The SPL2 main continuation at `0x24ad8` sets `x18` to its context and directly calls `0x251a4`; that helper sets the normal allocator base to `0x4fd00000` and limit to `0x100000`. The allocator at `0x26018` uses `[x18,#0x110]` base, `[x18,#0x118]` limit, `[x18,#0x11c]` cursor; `0x25600` allocates through it without zero-filling; separate helper `0x26098` allocates and then zero-fills. Thus the stock SPL2 phase uses `[0x4fd00000,0x4fe00000)` (1 MiB), separate from the project direct-SPL board_init_r profile which is correctly `active_in_direct_spl=false`.

`0x4a000000` is instead a failure fallback in `0x25600` and a base used to inspect a header at `0x49ffffc0` in the image-processing path. If header magic `0xedfe0dd0` mismatches, helper `0x24f00` checks `0x56190527`; on a second mismatch it constructs a `U-Boot` descriptor at `0x4a000000` with length `0xc0000`. Descriptor semantics/registration and runtime header values remain unknown. Do not mark the 768 KiB as active or infer overwrite. The report was corrected accordingly: [SPL2 allocator and U-Boot fallback audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-4a000000-arena-audit-20261209.md). No stage-map or safety-gate change.


## 2026-12-09 SPL2 `0x4a000000` image-metadata correction

The `0x4a000000` helper/768 KiB descriptor is now classified more precisely: `0x24ea0` constructs U-Boot `struct spl_image_info` metadata (`name="U-Boot"`, `os=0x11=IH_OS_U_BOOT`, `load_addr=entry_point=0x4a000000`, `size=0xc0000`). The field layout matches pinned U-Boot v2026.10 commit `5508406582f6f7120dce0c4b3059819a41788db2` `include/spl.h`; `IH_OS_U_BOOT` and legacy magic `IH_MAGIC=0x27051956` match `include/image.h`. The header at `0x49ffffc0` is first tested for FDT magic (`0xedfe0dd0`, little-endian form of `0xd00dfeed`); on mismatch, it is tested for legacy image magic (`0x56190527`, little-endian form of `0x27051956`). Only when both mismatch is the fallback U-Boot `spl_image_info` constructed. Therefore 768 KiB is a declared fallback image size, not a reservation or proven write extent. The normal SPL2 allocator remains separately at `[0x4fd00000,0x4fe00000)`. Detailed correction: [SPL2 allocator and U-Boot image fallback audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-4a000000-arena-audit-20261209.md).


## 2026-12-09 stage-map update and CI result

Added `spl2-malloc-simple` to `config/h700-stage-map.json`: base `0x4fd00000`, size `0x100000`, profile `stock-spl2-clean-cold`, `active_in_direct_spl=false`, with source evidence tied to the pinned SPL2 disassembly. The existing project `spl-relocated-malloc-simple` record now declares a separate mutually exclusive profile/phase in the same physical range; both records carry a reuse group and evidence rather than treating the overlap as simultaneous ownership. Updated `tools/check-h700-stage-map.py` to enforce the new profile and `scripts/test-h700-stage-map.py` to test the declared alternative and reject missing reuse evidence. CI run `48263245616` (H700 P3 boot contract) completed **successfully**; its `contract` job passed the static stage-map check and mutation tests. Main branch code/test commit: `1fa52c73e752af3285cc4941c405cecc341b67ee`; subsequent metadata correction is documented separately. The map remains incomplete and `memory_layout_approved=false`.


## 2026-12-09 SPL2 loader callback / handoff boundary

Historical callback-discovery note, superseded by the later corrected adapter and MMC0 controller trace: `spl_load_info.read` is the fixed local function `0x25948`, paired with the block descriptor as `priv`; descriptor `+0x20` is the block-length field, not the callback. The adapter invokes `priv+0x88=>0x28470`. The registered block-device ID 0 maps to controller host record `0x30000368`, base `0x04020000`; operation dispatch `0x27f34` reaches `0x29d1c`, a CPU/FIFO PIO transfer routine. This closes the immediate read implementation but not runtime loader selection, actual FIT/raw branch, successful transfer extent, physical-media namespace, or FIT allocation lifetime. Raw fallback metadata remains `load_addr=entry_point=0x4a000000`, `size=0xc0000`, with zero-initialized `offset=0`; the range remains conditional on branch selection and full read success. No stage-map range is approved for reuse. Detailed reports: [MMC0 controller read-path trace](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-mmc0-controller-read-trace-20261209.md) and [image-info handoff/raw extent](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-image-handoff-and-raw-extent-20261209.md). No device/MMIO action; all P1 memory ownership gates remain closed.


## 2026-12-09 SPL2 block-read callback correction

Correction and subsequent closure: the `spl_load_info`-compatible pair is `{read=0x25948, priv=descriptor}`; `0x25948` converts byte offset/count into block units and calls `priv+0x88`, initialized to `0x28470`. The later controller-registration/operation-table trace resolves registered device ID 0, host record `0x30000368`, controller base `0x04020000`, and PIO transfer routine `0x29d1c` via `0x27f34`. This closes the immediate lower controller path; physical connector/media namespace, selected historical header branch, actual transfer success/extent, final consumer behavior after entry return, and FIT allocation pointer lifetime remain unresolved. See [corrected callback report](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-read-callback-chain-correction-20261209.md) and [MMC0 controller report](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-mmc0-controller-read-trace-20261209.md). No stage-map change or hardware action; all memory ownership gates remain closed.


## 2026-12-09 SPL2 MMC0 controller read-path closure

A read-only trace of the pinned captured SPL2 (`cdfc6d48…`, 49,152 B, VMA `0x20000`) now closes the immediate lower-level read path: `0x24c9c` calls the host constructor with index 0; the registered block-device object resolves as ID 0; its host record uses controller MMIO base `0x04020000`; operation dispatch `0x27f34` reaches `0x29d1c`, which performs CPU/FIFO PIO transfers through the controller data FIFO at base+`0x200`. This is not DMA submission. The controller address matches Linux inventory node `sdc0`, but physical connector/media identity remains intentionally unlabelled: an older inventory interpretation called it eMMC based on `removable=0`, while the project hardware baseline says RG34XX has no eMMC. Do not infer eMMC or TF-slot identity from the controller address alone.

The raw fallback still constructs `spl_image_info` with load/entry `0x4a000000` and size `0xc0000`. With `offset=0` and 512-byte blocks this is a 1,536-block request to nominal range `[0x4a000000,0x4a0c0000)`; however runtime header selection, source LBA, `offset`, block-size value, and successful transfer are not observed. The 768 KiB is still a conditional requested extent, not a proven write range. Detailed evidence and limits: [SPL2 MMC0 controller read-path trace](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-mmc0-controller-read-trace-20261209.md). No stage-map or safety-gate change; no device/MMIO action.


## 2026-12-09 SPL2 raw-fallback destination and image handoff

The generic SPL2 loader zeroes an 80-byte `spl_image_info` at `sp+0x90` before passing it to the loader callback. The raw fallback constructor then sets `load_addr=entry_point=0x4a000000`, `size=0xc0000`, and leaves the zero-initialized `offset=0`. Therefore, if that branch is selected and the read succeeds, the nominal image begins at `0x4a000000`; with 512-byte blocks the declared 786,432 bytes are exactly 1,536 blocks, nominal range `[0x4a000000,0x4a0c0000)`. The historical branch selection and successful transfer remain unobserved. Final consumer `0x24f50` loads `spl_image_info.entry_point` at `+0x18` and invokes it with `blr`; if the entry returns, execution continues at `0x24f60`. The handoff sequence has no allocator teardown/reset, so the SPL2 arena `[0x4fd00000,0x4fe00000)` is not automatically reclaimed at this boundary; exact FIT allocation reachability remains open. See [SPL2 image-info handoff and raw-fallback extent](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-image-handoff-and-raw-extent-20261209.md). No stage-map or safety-gate change.


## 2026-12-09 SPL2 allocator zero-fill correction

Correction to the earlier allocator note: `0x25600` is a non-zeroing allocation wrapper. It multiplies count by element size, rounds the request to 64 bytes, and calls the bump allocator through `0x26088`. The FIT loader uses it for the FIT source buffer, which is then populated by the read callback. The distinct `0x26098` helper performs allocation followed by a zero-fill via `0x26ba0`. The normal arena remains `[0x4fd00000,0x4fe00000)`; this correction changes no memory bounds or safety gates. Detailed correction: [SPL2 FIT-buffer allocator semantics](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-fit-buffer-allocator-semantics-20261209.md).


## 2026-12-09 SPL2 FIT source buffer vs component destinations

The FIT/FDT path reads header `totalsize`, rounds the read length to the block size, then allocates a 64-byte-rounded source blob through `0x25600` from the SPL2 arena `[0x4fd00000,0x4fe00000)`. This is a parser/source buffer, not the final image destination. FIT component parsing in `0x25304` obtains a component load address from existing image-info state or FIT-node metadata, validates bounds (including a 128 MiB cap), issues a block read to an aligned working destination, checks the returned byte count, and moves the component to its exact image address. Image-info fields include load address `+0x10`, entry point `+0x18`, and FIT-enabled `fdt_addr` `+0x20`; final entry invocation is `0x24f50`. Actual FIT node values and post-parse pointer reachability remain runtime-dependent. Detailed report: [SPL2 FIT source-buffer and image-destination trace](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-fit-buffer-and-image-destination-trace-20261209.md). No stage-map or safety-gate change.


## 2026-12-09 FIT destination alignment correction

Correction: the FIT component working destination is rounded **up**, not down, to a 64-byte boundary before the aligned block read; the component is then moved to the exact image address to account for the leading displacement. The detailed report carries this correction. No ownership or safety-gate change.


## 2026-12-09 spl_image_info field-name correction

Correction: in the pinned U-Boot v2026.10 `struct spl_image_info` layout with FIT enabled, offset `+0x20` is `fdt_addr`, not a generic image pointer. `boot_device` is `+0x28`, `offset` `+0x2c`, and `size` `+0x30`. The FIT report and current-state summary now use the correct field name; runtime value and use remain open.


## 2026-12-09 FIT component property-source refinement

The pinned SPL2 property strings and helper call sites identify the FIT component metadata used by the loader: `load` at `0x25d18`, `entry` at `0x25d28`, `data-offset` at `0x25d88`, `data-position` at `0x25dd0`, and `data-size` at `0x25e18`. The component destination comes from the FIT `load` property; if absent, SPL2 falls back to an existing `spl_image_info.load_addr` at `+0x10`, and errors if neither exists. The FIT `entry` property populates `spl_image_info.entry_point` at `+0x18`. The FIT-enabled `+0x20` field is `fdt_addr`, not a generic image pointer. This makes the destination metadata-driven, but the runtime FIT values remain unavailable.


## 2026-12-09 SPL2 FDT address production

The selected FIT configuration's FDT handling is traced through `0x25548`. SPL2 computes an 8-byte-aligned candidate immediately after the primary image: `(load_addr + size + 7) & ~7`. It pre-seeds a local `spl_image_info.load_addr` with this candidate, resolves the configuration's `fdt` property, and if present loads the referenced FDT image through `0x25304`; otherwise it copies a context-provided blob from `[x18,#0x10]` to the candidate. On success it stores the candidate in outer `spl_image_info.fdt_addr` at `+0x20`. The FIT source/parser buffer in `[0x4fd00000,0x4fe00000)` is not directly stored in this handoff field. Runtime FIT values, fallback source identity/lifetime, possible overlaps and next-stage FDT consumer remain unknown. Detailed report: [SPL2 FDT address producer/consumer trace](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-fdt-addr-producer-consumer-trace-20261209.md). No stage-map or safety-gate change.


## 2026-12-09 SPL2 FDT fallback source provenance

Additional static finding: SPL2 derives `x18` from fixed initial stack value `0x52a00` minus `0x2138`, aligned to 16 bytes. Its local clear at `0x25c60` starts at `x18+0x140` the captured SPL2 disassembly contains no store to `[x18,#0x10]`. That slot is read only in the alternate FDT path when the selected configuration's `fdt` property lookup fails; code treats it as a blob pointer, reads a size field at `+4`, and copies to the computed FDT destination. Earlier Boot0 or inherited stack contents could still populate it, so runtime uninitialized state is not proven. But SPL2 itself neither initializes nor validates the pointer in this path. The fallback source provenance and bounds are unresolved; do not treat the copy as proven safe. For the referenced-FDT path, the local image-info load address is preseeded to the candidate and may be replaced by the FIT node's explicit `load` property; the final outer `fdt_addr` receives that resulting address. See the FDT trace report for detail.


## 2026-12-09 Boot0 → SPL2 FDT fallback slot provenance

Cross-stage static trace confirms SPL2 sets `sp=x18=0x508c8` from stack anchor `0x52a00` minus `0x2138`; the no-`fdt` fallback pointer slot `[x18,#0x10]` is therefore `0x508d8`. Inner Boot0 enters SVC mode and sets its initial stack pointer to `0x58000`; the slot is 30,504 bytes below that pointer. Boot0's identified BSS clear `[0x2e1a8,0x2e810)` excludes it, and no direct absolute reference to `0x508d8`/ `0x508c8` was found in the reviewed ARM/Thumb disassembly. Largest single explicit stack subtraction is 980 bytes, but this is not a whole-call-chain high-water proof. Indirect writes, deep stack paths, exact Boot0→SPL2 transfer and runtime slot contents remain unknown. The no-`fdt` path remains an unproven inherited-pointer input; no safety approval follows. Detailed report: [Boot0 → SPL2 FDT fallback stack-slot provenance](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-boot0-spl2-stack-slot-provenance-20261209.md).


## 2026-12-09 outer Boot0 stage relocation and handoff

Outer Boot0 at `0x20400` snapshots CPU state, uses temporary SVC stack `0x57000`, validates the in-place candidate through `0x204e0`, then conditionally selects source `0x21000`/length `0x10000` (inner Boot0) or source `0x31000`/length `0xc000` (SPL2). A 0x44-byte trampoline is copied to `[0x50000,0x50044)`; a 0x48-byte CPU context is copied to `[0x52000,0x52048)`. The relocated trampoline copies the selected payload to `0x20000`, restores CPSR/registers/stack state, and branches to `0x20000`. It writes the stage marker at `0x20028`. None of these explicit destination ranges reaches the SPL2 no-`fdt` fallback slot `0x508d8`. The outer temporary stack and inner Boot0 stack are anchored at `0x57000` and `0x58000`; full call-chain stack high-water remains unproven. Thus outer Boot0's explicit stage handoff is not a producer for the fallback pointer, but indirect/deep-stack writes and runtime contents remain unresolved. Detailed report: [Outer Boot0 stage relocation and handoff](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-outer-boot0-stage-relocation-handoff-20261209.md).


## 2026-12-09 outer Boot0 selector branch and stack-bound refinement

Selector details: if bit 16 of status word `0x070001f8` is set, outer Boot0 validates the 64 KiB image at `0x21000` and selects inner Boot0. If clear, it validates that candidate and checks additional state/handshake values; on the successful path it selects SPL2 at `0x31000` for a 48 KiB copy. These are alternative payloads, not sequential stages in the same transfer. Therefore inner Boot0's `0x58000` stack is not active when SPL2 is selected. Outer selector/handoff uses temporary SP `0x57000`; `0x204e0` reserves 64 bytes and its deepest helper `0x207c0` adds 16 bytes before a leaf helper, so the maximum visible nested stack use is 80 bytes (lowest SP approximately `0x56fb0`). The selector/handoff stack cannot reach `0x508d8`. Combined with the explicit copy ranges already recorded, no normal outer SPL2-selection/handoff write to the fallback slot is identified. This is bounded static negative evidence; runtime slot contents and unrelated indirect writes remain unknown. The prior Inner Boot0 stack-distance comparison is not a live predecessor relationship for the SPL2 branch. See the corrected outer Boot0 report.


## 2026-12-09 critical correction: SPL2 `x18+0x10` is `gd->fdt_blob`, not a stack slot

Earlier notes called `0x508d8` a stack slot because SPL2 initializes both `sp` and `x18` to `0x508c8`. This is inaccurate. On AArch64 U-Boot, `x18` is the global-data pointer (`gd`). In the pinned U-Boot v2026.10 `struct global_data` layout, `bd` is at +0x00, `new_gd` at +0x08, and `fdt_blob` at +0x10. Thus `x18=0x508c8` is the global-data base and `0x508d8` is `gd->fdt_blob`; the coincident `sp` value does not make it a stack local. SPL2 reads this field at `0x2559c/0x255b4` on the no-`fdt` fallback and no store to `[x18,#0x10]` appears in the captured SPL2 image. The fallback treats it as an FDT pointer, reads totalsize at +4, and copies that many bytes. Producer and pointer/length/destination validation remain unproven. This supersedes the earlier stack-slot interpretation and inner-Boot0 stack-distance comparison. Detailed report: [SPL2 gd->fdt_blob field identification](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-gd-fdt-blob-field-identification-20261209.md).


## 2026-12-09 field-layout qualification superseded

The following v2024.10 layout caveat is obsolete for the captured SPL2: the payload identifies itself as U-Boot SPL 2026.10, and the matching v2026.10 AArch64 layout confirms `x18+0x10 == gd->fdt_blob`. See the version/layout confirmation section below.


## 2026-12-09 SPL2 FDT-pointer provenance: copied, not cleared

Correction to the previous intermediate finding: the SPL2 global-data relocation helper `0x251a4` computes new base `0x4fcffec0` and calls `0x26c08(new_base, old_base=0x508c8, length=0x138)`. Disassembly of `0x26c08` confirms it is memcpy, not memset. The earlier `0x25c60` memset clears `[0x50a08,0x50b40)`, excluding old context field `0x508d8`. The field is therefore copied unchanged to `0x4fcffed0`, then read by FDT fallback at `0x2559c/0x255b4`. Its pre-SPL2 producer/value remains unknown. If NULL, the fallback skips FDT copy; if non-NULL, it reads totalsize at +4 and copies without visible pointer/range/magic/length/overlap validation. Detailed report: [SPL2 global-data relocation and FDT-pointer provenance](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-gd-relocation-copy-provenance-20261209.md). The earlier claim that the field is zeroed is withdrawn.


## 2026-12-09 pre-SPL2 FDT-pointer origin audit

The initial context FDT-pointer field at `0x508d8` is copied unchanged by SPL2's global-data relocation to `0x4fcffed0`. The bounded normal outer Boot0 selector/handoff path does not write `0x508d8`: its temporary stack is around `0x57000`, explicit writes are trampoline `[0x50000,0x50044)`, saved context `[0x52000,0x52048)`, SPL2 destination `[0x20000,0x2c000)`, and marker `0x20028`. This narrows the producer search but does not exclude Boot ROM/platform initialization or unrelated dynamic writes. Pointer value and no-`fdt` FIT branch reachability remain unresolved. Report: [pre-SPL2 context FDT-pointer origin audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-pre-spl2-context-fdt-pointer-origin-20261209.md).


## 2026-12-09 SPL2 version/layout confirmation: x18+0x10 is gd->fdt_blob

The nested 49,152-byte SPL2 payload (SHA-256 `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`) contains `U-Boot SPL 2026.10 (Oct 02 2026 - 00:00:00 +0000)`. Upstream v2026.10 binds AArch64 `gd` to `x18` and lays out the first unconditional `global_data` fields as `bd` +0x00, `new_gd` +0x08, `fdt_blob` +0x10, `cur_serial_dev` +0x18. Thus `x18+0x10` is best identified as `gd->fdt_blob`; earlier uncertainty based on v2024.10/v2018.05 is superseded. The old field at `0x508d8` is copied to `0x4fcffed0`; SPL2 has only two direct loads and no direct store to it. Upstream `fdtdec_setup()` can populate the field, but there is no evidence yet that this function is linked/reached in this SPL2. Producer and initial value remain unresolved. Report: [SPL2 version/layout confirmation](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-gd-fdt-blob-version-layout-confirmation-20261209.md).


## 2026-12-09 SPL2 early gd initialization audit

The actual nested SPL2 payload identifies itself as U-Boot SPL 2026.10; upstream v2026.10 confirms `x18` is AArch64 `gd` and `gd->fdt_blob` is at +0x10. The startup sequence at `0x24ad8–0x24af0` sets `sp=x18=0x508c8`; `0x25c60` clears only `[0x50a08,0x50b40)`; `0x20460` clears BSS `[0x30000,0x304f0)` and performs early board/clock/I2C work. No direct store to `[x18,#0x10]` or identifiable `fdtdec_setup()` call was found. The allocator later memcpy-copies the old `gd->fdt_blob` at `0x508d8` to `0x4fcffed0`. Thus the field is inherited from pre-SPL2 memory unless an aliased/indirect producer exists; its actual value remains unknown. H616 SRAM-C documentation is only reference context, not H700 proof. Report: [SPL2 early gd initialization audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-early-gd-initialization-audit-20261209.md).


## 2026-12-09 SPL2 FDT fallback trigger correction

The fallback at `0x2559c` is reached when the FDT-node lookup helper `0x251e4` returns any negative value, as shown by `tbz w0,#31,0x255d4` at `0x25598`. Matching U-Boot v2026.10 `spl_fit.c` confirms negative returns can mean missing `fdt` property, malformed property, no string for the requested index, or unresolved FDT image node. It is therefore broader than “FIT config has no fdt property”. A non-NULL inherited `gd->fdt_blob` is then copied using totalsize without visible pointer/range/magic/length/overlap validation. No boot partition p4 image/FIT config is present in reports, so stock fallback reachability remains unverified. Report: [SPL2 FDT fallback trigger semantics](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-fdt-fallback-trigger-semantics-20261209.md).


## 2026-12-09 stock boot p4 FIT audit: p4 contains no FIT

The stock boot partition was obtained read-only (`adb shell sha256sum /dev/mmcblk0p4`, then base64 chunked dump) at `67,108,864` bytes, SHA-256 `41cfaa8f9ade4a5e05a89188abb7db154243e38b8e19c53b730f0a45ff325516`, identical to the historical `rg34xx-boot-p4-metadata.json` partition hash, so the analysed object is the stock partition.

p4 is an **Android boot image v2** (`ANDROID!`, page 2048, `name=sun50i_arm64`), not a FIT container. A byte-wise scan of all 64 MiB for big-endian `0xd00dfeed` returns six FDTs — five `sun50iw9` kernel DTBs (`model=sun50iw9`, `compatible=allwinner,h616 / arm,sun50iw9p1`, 574 nodes) plus one 2,336-byte DTBO overlay with `fragment@1/fragment@2/__symbols__`. **None of the six has an `/images` or `/configurations` node at any depth**, so p4 contains no FIT configuration, no `firmware`/`kernel`/`fdt`/`loadables`/`ramdisk` properties, and therefore no `fdt` property whose lookup could fail.

Structural map: boot image #1 at `0x0` (gzip kernel `0x800`/7,018,071 B, 512-byte cpio stub ramdisk `0x6B2000`, dtb `0x6B2800`/137,770 B exactly matching `dtb_size`), a TOC1 remnant at `0x2800000` (a `monitor` item header with load `0x48000000` and commit `f30a720` matching vendor BL3-1, the DTBO at `0x281A400` with size `0x920`, and a DTB at `0x281AE00`), a second Android boot image at `0x3000000`, and three large `0xFF` regions. The TOC1 item offsets coincide with a package base of `0x26FF800` (monitor `+0x100800` and DTBO `+0x11AC00` are exact), but `0x26FF800-0x2800000` is entirely `0xFF`, so the package header and u-boot item are not in p4. The `ANDROID!` at `0x2843949` is not page-aligned and yields implausible v2 fields, so it is a coincidental match, not an image.

Cross-check against the card: the p4 inside the verified candidate image (SHA-256 `7dd52040…`) differs from stock p4 in exactly one region, `0x283E200-0x28461C3` (19,648 bytes), and all six FDTs are byte-identical. The "no FIT in p4" finding therefore holds for both the device partition and the image copy.

Consequence for the `0x2559c` fallback: reaching it requires a successfully parsed FIT, a selected configuration, and a negative return from the `0x251e4` `fdt`-property lookup. Because p4 contains no FIT and no configuration at all, **a FIT parsed from p4 cannot reach that lookup**, so the fallback cannot be triggered by p4's own content (CONFIRMED, bounded negative). Whether the real fallback fires remains CONDITIONAL/UNKNOWN: the SPL2 FIT read source (partition and 512-byte sector) is still unobserved, and the inherited `gd->fdt_blob` value is still unknown. A FIT living elsewhere whose selected configuration lacks a resolvable `fdt` would still trigger the fallback, but that is not established by p4 evidence. The p4 TOC1 remnant is not a FIT and cannot stand in for one. No runtime reachability claim is made from static presence alone.

Report: [stock boot p4 FIT audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-stock-boot-p4-fit-audit-20261209.md). Minimal next evidence: establish the SPL2 FIT read source statically or by a read-only dump of the candidate boot_package region, then parse that FIT's `default` configuration for `fdt`/`loadables`, and enumerate the `0x251e4` negative-return branches in disassembly. No device write, payload execution, MMIO, SRAM paint/canary, DMA, or boot-config change; the 64 MiB image was not uploaded.


## 2026-12-09 SPL2 FIT source-offset attribution

Host-side re-analysis of the archived SPL2 disassembly traces the FIT source offset calculation. The clean-cold FIT loader derives a base from its eGON header: captured `0x20010=0xc000` becomes 96 sectors, capped at 64; captured `0x20028=0` does not take the conditional `+0x1f0` adjustment. The optional 16-sector adjustment is driven by bits [5:3] of the MMC EXT_CSD `PARTITION_CONFIG` byte (EXT_CSD[179]); the code initializes the corresponding device field to `0xff`, conditionally replaces it from the 512-byte EXT_CSD response, and separately modifies the low three `PARTITION_ACCESS` bits. If EXT_CSD is unavailable (as expected for an SDHC card) or boot-partition-enable is zero, the helper maps the value to zero and adds 16 sectors. Thus, under the inventory's SDHC identification and 512-byte block-size assumptions, the most likely candidate is **LBA 80**; LBA 64 remains possible for an MMC configuration with a nonzero boot-partition-enable value.

The byte offset is converted to block units by `spl_load_info.read` and presented to `0x28470`. A separate complete controller-registration/operation-table trace now closes the immediate lower dispatch: only registered block-device ID 0 is constructed for this path, using controller host record `0x30000368` and MMIO base `0x04020000`; operation dispatch `0x27f34` reaches `0x29d1c`, which transfers data through the controller FIFO using CPU-driven PIO (not DMA). See [SPL2 MMC0 controller read-path trace](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-mmc0-controller-read-trace-20261209.md). This supersedes the earlier draft's unresolved `0x03001860` indirect-target hypothesis. The physical connector/card namespace represented by controller 0 is still not identified, and runtime source-sector/offset values and successful transfer remain unknown. The controller base matches Linux `sdc0`; the board baseline says RG34XX has no eMMC, so do not relabel the controller as eMMC based only on `removable=0`. Under the conditional same-whole-user-area interpretation, sector 80 would overlap captured Boot0 bytes, where no FIT is present; this discrepancy does not identify an alternate namespace or prove stock runtime use. The generic loader table registers callback `0x25c40` for boot-device codes 1, 2, and 3, but the candidate device list is runtime-populated; callback registration does not prove selection. The outer Boot0 selector algorithm is statically known, but the actual inner-Boot0 versus SPL2 runtime branch remains unobserved.

**Status:** source-offset formula CONFIRMED; EXT_CSD field semantics STRONGLY SUPPORTED; LBA 80 is the most likely conditional candidate for the reported SDHC medium; controller block-read/PIO path CONFIRMED; physical-media namespace and runtime source-sector/offset CONDITIONAL/UNKNOWN; successfully parsed stock FIT and `0x2559c` fallback reachability UNKNOWN. p4 remains excluded as a FIT source. Detailed report: [SPL2 FIT source-offset attribution](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-fit-source-offset-attribution-20261209.md). No device operation or safety-gate change.

## 2026-12-09 outer Boot0 SPL2 selector trace

Host-side analysis of the archived AArch32 outer Boot0 disassembly establishes an explicit dual-candidate selector. The captured inner Boot0 component at VMA `0x21000` (size `0x10000`) hashes to FNV-1a `0x8fb6d562`, matching its embedded expected value. The SPL2 component at VMA `0x31000` (size `0xc000`) hashes to `0xa53ccffb`, also matching its embedded expected value. Thus both components are present and integrity-valid in the captured package.

The selector at `0x204e0` implements the RTC/WDT policy decoded in [the primary Boot0 selector audit](rg34xx-primary-boot0-outer-selector-audit-20261129.md): RTC word `0x070001f8` bit 16 selects stock inner Boot0 (matches H616-compatible reference-map `SP_STDBY_FLAG_REG` bit 16 (the archived live FDT lists `allwinner,h616` and `arm,sun50iw9p1`); exact H700 field semantics are not proven); either nonzero GP14/GP15 word at `0x07000138/13c` selects stock inner Boot0 (attempt/recovery marker); otherwise the clean-cold candidate validates both payload hashes, requires WDT MODE bit 0 clear at `0x030090b8`, configures and reads back WDT CFG/MODE/CTRL (`0x030090b4/b8/b0`), and commits the pair with `BSP1` (`0x42535031`) before returning SPL2 source `0x31000`. Fail-closed predicates can retain inner Boot0 or stop transfer. This establishes the software branch policy and register roles; it does not provide the live RTC/GP14/GP15/WDT values from the historical boot or establish undocumented H700 silicon semantics beyond the matched source/capture. The trampoline at `0x50000` copies the selected source to `0x20000` and jumps there; the SPL2 header branch targets `0x20060`.

**Status:** selector algorithm and both candidate integrity checks CONFIRMED; actual runtime branch outcome UNKNOWN; whether SPL2 FIT loader runs UNKNOWN; FIT source physical-media namespace remains unresolved; immediate controller 0 PIO read path is confirmed. Detailed report: [outer Boot0 inner/SPL2 selection-path audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-outer-boot0-spl2-selection-path-20261209.md). This is static-only evidence and does not open any hardware authorization gate.


## 2026-12-09 SPL2 sector-to-MMC-command argument closure

A host-side re-read of the pinned stock SPL2 AArch64 disassembly now closes the next link after the controller PIO trace. `spl_load_info.read` converts the byte offset to block units; `0x28470` retains the start block in `x22`, checks `start+count`, and advances it by completed chunks. The CMD17/CMD18 construction at `0x28548–0x2858c` places the derived address in command descriptor `+8`. The per-device field at descriptor `+0x2c` is now traced to the SD OCR CCS bit: the initialization path sends CMD8 and ACMD41 (`0x29`), stores the OCR response at `+0x4c`, extracts bit 30 at `0x28cd0` / `0x29158`, and stores it at `+0x2c`. CCS=1 selects block addressing (command argument is the sector); CCS=0 selects byte addressing (sector × block size). Operation dispatch reaches `0x29d1c`, which writes command descriptor `+8` to controller argument register `base+0x1c`, then starts the command at `base+0x18`. Thus **sector-to-command-argument propagation and the address-mode bit's OCR producer are CONFIRMED**.

The Linux inventory identifies the card as SDHC, consistent with CCS=1 and direct sector addressing, and the RG34XX board baseline says no eMMC and TF boot; TF1 is therefore the likely physical medium for controller 0. Still unknown: the actual SPL2 OCR response at the historical boot, source-sector base and selected loader/header branch, exact board pin/connector mapping, and whether the callback ran and FIT read completed. Candidate sector 80 is not yet a proven physical TF1 LBA. Detailed evidence: [SPL2 sector-to-MMC-command argument trace](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-sector-to-mmc-command-argument-20261209.md). No hardware access or safety-gate change.


## 2026-12-09 SPL2 source-sector vs primary Boot0 placement

A cross-check of the raw SPL2 disassembly against the inventory collector closes an important contradiction. The captured eGON header field `0x20010=0xc000` gives 96 sectors, capped at 64; captured boot-state byte `0x20028=0` does not take the `+0x1f0` branch. The no-EXT_CSD sentinel `0xff` maps PARTITION_CONFIG bits [5:3] to zero and the source helper adds 16 sectors, yielding candidate sector 80. The SD path derives its address mode from OCR CCS bit 30; the Linux inventory identifies SDHC, consistent with block addressing and command argument 80.

The only `0x2a0a4` call site invokes host initialization with index 0; the resulting MMC object embeds its block descriptor and uses controller `0x04020000` (Linux `sdc0`). No partition-specific block descriptor or GPT start-sector addition appears in this SPL2 read path. The inventory collector explicitly captures primary Boot0 from whole-card LBA 16 for 256 sectors; thus LBA 80 is file offset `0x8000` in the exact 128 KiB primary Boot0 image. I scanned that region through EOF: no FDT or U-Boot legacy image magic appears. Secondary Boot0 is separately captured at LBA 512.

**Consequence:** under the same whole-card namespace, a successful SPL2 FIT load from candidate sector 80 is contradicted: the captured primary Boot0 bytes contain no FDT or legacy U-Boot header. The raw fallback's declared 768 KiB read overlaps 224 KiB of directly inspected primary/secondary Boot0 captures (LBA 80–271 and 512–767); both contain no FDT or legacy U-Boot header. The remaining 544 KiB of the LBA 80–1615 extent is uncaptured, so raw fallback is unsupported but not conclusively excluded. This makes the historical SPL2 branch outcome the central unresolved issue: it may not have been selected, or an SPL2 attempt may have failed and later booted through inner Boot0; the latter is only a plausible hypothesis because the selector commits GP14/GP15 markers and arms WDT before SPL2. Do not claim a watchdog reset occurred. The exact physical connector mapping remains likely TF1 (SD CMD8/ACMD41, no-eMMC RG34XX baseline, Linux sdc0) but is not proven solely by controller address.

Detailed report: [SPL2 source-sector vs primary Boot0 placement](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-spl2-source-sector-vs-boot0-placement-20261209.md). Next static work: trace GP14/GP15 marker clearing across inner Boot0, monitor/BL31/BL33 and kernel sources; determine whether marker is one-shot and whether a successful boot clears it. Runtime branch remains UNKNOWN; no hardware/safety gate change.


## 2026-12-09 GP14/GP15 attempt-marker clear-path audit

Outer Boot0 accessors `0x207c0/0x207f0/0x20810` read/write RTC words `0x07000138` and `0x0700013c`. Before SPL2 handoff, selector `0x204e0` writes inner-Boot0 FNV hash `0x8fb6d562` to GP14, verifies GP15 is zero, writes `BSP1` (`0x42535031`) to GP15, then verifies the pair. Failure paths after partial/full commit stop/clear watchdog state but do not visibly clear GP14/GP15; success leaves the pair set while handing off to SPL2.

A direct-reference scan of archived inner Boot0 AArch32/Thumb/AArch64, TOC1 monitor and packaged U-Boot disassemblies found no direct GP14/GP15 address-construction or access pattern. The captured Linux inventory reports kernel 4.9.170 and `sunxi_rtc_shutdown`, but no reboot/GPR-specific symbols in its filtered symbol list. A public Allwinner H6 4.9 RTC-driver reference uses one configurable GPR (`gpr_offset/gpr_len/gpr_cur_pos`) for reboot reason; the H616 example uses GPR6, not GP14/15. Exact RG34XX vendor kernel config and live RTC node GPR properties remain unavailable, so kernel clearing remains UNKNOWN.

H616 User Manual reference map identifies `0x07000138/13c` as GP14/GP15 and `0x070001f8` as `SP_STDBY_FLAG_REG`; the archived live FDT advertises `allwinner,h616` compatibility alongside `arm,sun50iw9p1`. This makes the map a relevant software reference, but not a H700-specific silicon proof. The raw archived `live-fdt.dtb` has now been parsed directly (SHA-256 `ac881af246301997aca321265d6b7f70cdf5b451`): RTC node `/soc@03000000/rtc@07000000` declares `compatible=allwinner,sunxi-rtc`, `reg=0x07000000/0x200`, `gpr_offset=0x100`, `gpr_len=8`, `gpr_cur_pos=6`. The standard RTC reboot notifier, if enabled, therefore targets GP6 (`0x07000118`), not GP14/15; exact `CONFIG_SUNXI_BOOTUP_EXTEND` state and any non-standard kernel/BL33 clear path remain unknown. Detailed audit: [GP14/GP15 marker clear-path report](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-p1-outer-boot0-gp14-gp15-marker-clear-audit-20261209.md). A WDT-reset then inner-Boot0 recovery after SPL2 failure remains plausible, not proven. No hardware/safety gate change.
