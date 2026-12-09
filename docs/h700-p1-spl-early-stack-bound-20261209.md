# H700 P1 — direct-SPL early stack bound audit (2026-12-09)

## Status

**OPEN / incomplete.** The existing 528 B figure is a diagnostic logger-path sum only. It is not the maximum early-SPL stack depth, and it cannot be used as a stack budget or global call-graph bound.

This report is restricted to host-side ELF, disassembly, GCC stack-usage metadata and CI build provenance. No device read, card write, MMIO access, security-register write, firmware execution or payload execution was performed.

## Exact production artifact baseline

Direct SPL audit #170, workflow run [48211193150](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48211193150), artifact #16241950109:

- production raw SPL: 49,152 B; SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`
- production ELF SHA-256 `bf36cf9e4b1ee06a71ef48666ce861062358d2b87fcf3a7b8774c164d64436d1`
- linker map SHA-256 `c025fcf566a06b7df8d9f9f620764722e2c875497a9d26e204fb767c3b42c54f`
- ELF `.text` `[0x20060,0x2a248)`; `.rodata` starts `0x2a248`; `.bss` `[0x30000,0x306c0)`
- `CONFIG_SPL_STACK=0x52a00`; early stack top after `board_init_f_alloc_reserve` is `0x508c0`
- early GD `[0x508c0,0x50a00)`; early malloc-f `[0x50a00,0x52a00)`
- 111 production SPL `.su` files / 1,047 function records; plus 22 separate P4 shim object `.su` files. The 133 total covers both build products, not 133 SPL files.

A repeat direct-SPL audit #171 (run `48220501916`, artifact `16245436707`) completed successfully and reproduced the same raw SPL, production ELF and map hashes, plus the same 111 SPL `.su` files / 1,047 records. The stage-map/checker/test-only changes did not alter the production SPL binary.

Production ELF prologue sizes directly decoded from this exact #170 ELF:

| Function | Stack allocation |
|---|---:|
| `board_init_f` | 32 B |
| `preloader_console_init` | 16 B |
| `baseos_early_mmc` | 64 B |
| `baseos_vendor_handoff` | 112 B |

The relevant production path includes `board_init_f → preloader_console_init`, then `board_init_f → baseos_early_mmc`. The MMC path contains `mmc_initialize`, `mmc_init`, block reads and indirect block-device callbacks. The conditional vendor handoff calls `sunxi_board_init`, reads the TOC package via `mmc_bread`, parses/copies the selected u-boot item, then calls direct ERET. These four frames are anchors, not the total nested path.

## Production direct-call path found in the exact ELF

The production SPL `.su` records and disassembly establish this reachable SD-card path:

`board_init_f` (32 B) → `baseos_early_mmc` (64 B) → `mmc_init` (320 B) → `sd_get_capabilities` (448 B) → `mmc_send_cmd` (0 B) → `sunxi_mmc_send_cmd_legacy` (96 B) → `mmc_update_clk` (32 B) → `get_timer` (32 B).

**Known nested stack depth on this path: 1,024 B.**

Evidence:
- `board_init_f` calls `baseos_early_mmc` in the exact production ELF; `baseos_early_mmc` calls `mmc_init` after `mmc_initialize` and device lookup.
- `mmc_init`'s SD initialization path calls `sd_get_capabilities`; its 448 B frame is visible in the production `.su` file and ELF prologue (`sub sp, sp, #0x1c0`).
- `mmc_send_cmd` dispatches through `mmc->cfg->ops->send_cmd`. The pinned sunxi MMC driver installs `sunxi_mmc_send_cmd_legacy` in `sunxi_mmc_ops`; its frame is 96 B.
- The driver has a timeout/error path that calls `mmc_update_clk`; its frame is 32 B and it calls `get_timer`, whose frame is 32 B.
- The board's `board_mmc_init` creates MMC port 0 with `sunxi_mmc_init(0)`; the U-Boot v2026.10 board source describes port 0 as typically the SD card slot.

This is a statically reachable failure/recovery path, not a measured device high-water mark. The ordinary command-success path omits the `mmc_update_clk` recovery frame and is 992 B on the same enclosing path. Both figures exclude any asynchronous exception/interrupt stack contribution.

The MMC-v4 `mmc_startup_v4` frame is 624 B, but its own entry checks `IS_SD(mmc)` and returns before allocating that frame for an SD card. The 608 B `mmc_read_and_compare_ext_csd` frame is likewise part of the MMC EXT_CSD path, not the SD initialization path. These large `.su` values must not be blindly summed into the SD path; conversely, they remain relevant if the selected device is ever changed to eMMC/MMC.

### Indirect-edge resolution status

The #170 ELF traversal and linked callback objects resolve the active early-profile edges:

| Indirect dispatch | Exact ELF / linked-data target | Status |
|---|---|---|
| `mmc_send_cmd` / `mmc_set_ios` | `sunxi_mmc_send_cmd_legacy` / `sunxi_mmc_set_ios_legacy` | Resolved |
| `mmc_get_op_cond` `ops->init` | `sunxi_mmc_core_init` | Resolved |
| MMC `getcd`, `get_b_max`, busy-poll callback | NULL slots in linked `sunxi_mmc_ops`; board getcd returns -1 | Resolved to bounded fallbacks |
| `baseos_checkpoint` block callbacks | `mmc_bwrite` / `mmc_bread` | Resolved |
| block hardware-partition callback | `mmc_select_hwpartp` in the linked MMC block driver | Resolved; current hwpart 0 / part 0 returns without EXT_CSD switching |
| `schedule` callback | `mmc_cyclic_cd_poll` → `mmc_getcd` | Resolved; re-entry guard checked before scheduler prologue |
| `_vprintf` output callback | `putc_normal` → direct serial `putc` → `eserial1_device` → NS16550 | Resolved for early direct-SPL state |
| I2C adapter callbacks | sole `twsi2` adapter: `twsi_i2c_init/read/write` | Resolved; adapter bus ID 2 |
| serial init / putc / puts | `eserial1_device` and `eserial1_*` wrappers | Resolved |
| `__mmc_switch` wait callback | MMC-only EXT_CSD path; not selected for SD | Excluded from current SD profile |

The stdio-device `fputs`/`fflush` callbacks and `putc`'s stdio mux are gated by `GD_FLG_DEVINIT`, which is clear before direct ERET. The no-default-serial fallback has a static recursion cycle, but the linked default-console function returns non-NULL `eserial1_device`, so that failure path is not taken in this build.

A syntactic `board_init_f` traversal following direct `BL` calls and unconditional function-tail `B` branches includes 141 function symbols and identifies 26 indirect `BLR/BR` sites. This is an over-approximation: it includes the `board_init_f` continuation after `baseos_early_mmc`, even though that callee has no `RET` and never returns. A path-sensitive pass removes that dead continuation; `spl_relocate_stack_gd` and `board_init_r` remain unreachable. All six production `.su` records marked `dynamic` (`_do_help`, `fs_devread`, `fs_devwrite`, `fdtdec_add_aliases_for_id`, `himport_r`, `print_buffer`) are outside this reachable set. This is a static current-profile result; alternate stdio/MMC configurations and arbitrary corrupted callback state are not covered.
## 2026-12-09 production console / cyclic / DRAM / panic path closure

Re-opened the exact production artifact from direct-SPL audit #170 (run `48211193150`, artifact #16241950109). Artifact identity matches the production baseline: raw SPL 49,152 B, SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`; production ELF SHA-256 `bf36cf9e4b1ee06a71ef48666ce861062358d2b87fcf3a7b8774c164d64436d1`; map SHA-256 `c025fcf566a06b7df8d9f9f620764722e2c875497a9d26e204fb767c3b42c54f`.

### Console output and newline-triggered scheduler

The production ELF resolves the active early-console path:

`printf` → `_vprintf` → `putc_normal` → `putc` → `serial_putc` → `get_current` → `_serial_putc` → `ns16550_putc`.

- `printf` frame = 176 B; `_vprintf` = 144 B; `putc_normal` / `putc` = 0 B.
- `serial_putc` = 32 B and `get_current` = 16 B, but both frames are popped before the selected serial driver's indirect putc callback is entered.
- `_serial_putc` = 32 B. For LF it first emits CR, then restores its own frame and tail-branches to `ns16550_putc(LF)`; therefore its frame is not live when LF invokes the scheduler.
- `ns16550_putc` has no stack frame. LF tail-branches to `schedule`; CR does not.
- Thus ordinary `printf` newline output enters `schedule` while the `printf` and `_vprintf` frames remain live, but the serial wrapper frames above do not overlap the scheduler frame.

### Cyclic callback and scheduler re-entry

- The only production `cyclic_register` call in the early MMC path registers `mmc_cyclic_cd_poll` (32 B).
- The callback calls `mmc_getcd` (32 B). In this exact board profile, `board_mmc_getcd` returns -1 and `sunxi_mmc_ops.getcd` is NULL; `mmc_getcd` therefore takes the constant-present fallback. The callback does not enter `mmc_deinit`.
- `schedule` frame = 80 B. Its `GD_FLG_SCHED_RUNNING` test occurs before the prologue; a nested LF emitted by the scheduler's own warning `printf` returns without allocating a second scheduler frame.
- The resolved normal `printf` → LF → scheduler → MMC cyclic callback path is **464 B**: 176 + 144 + 80 + 32 + 32.
- The scheduler's conditional >5 ms callback-warning print is **400 B at the warning `printf` entry**: schedule 80 + warning `printf` 176 + `_vprintf` 144. Character emission transiently adds `_serial_putc` 32 B, so this subpath peaks at 432 B. The cyclic callback has already returned before the warning is printed, so its 64 B is not simultaneously live. If the callback exceeds 5 ms while an outer `printf` is still active, both outer and warning `printf` frames remain live; see the conditional 1,216 B checkpoint path below.
- `ns16550_getc` also calls `schedule` while polling, but serial input is not called from the `board_init_f` early boot path; it is not included in the startup call-path totals.

### DRAM and panic paths

The exact production ELF and .su records establish these additional nested paths (each includes the board-init / early caller frames shown):

| Reachable path | Frame sum |
|---|---:|
| `board_init_f` 32 → `baseos_early_mmc` 64 → `mmc_init` 320 → error `printf` 176 → `_vprintf` 144 → `_serial_putc` 32 | **768 B** | error-print paths bypass the sole `cyclic_register` call; `schedule` sees an empty list and returns before allocating its 80 B frame |
| `sunxi_board_init` 32 → `sunxi_dram_init` 112 → `mctl_auto_detect_dram_size` 112 → `mctl_core_init` 96 → `udelay` 48 → `schedule` 80 → cyclic callback 64 | **544 B** |
| `sunxi_board_init` 32 → `sunxi_dram_init` 112 → `mctl_calc_size` 32 → newline `printf` 176 → `_vprintf` 144 → `schedule` 80 → cyclic callback 64 | **640 B** |
| `sunxi_board_init` 32 → `sunxi_dram_init` 112 → `panic` 144 → `vprintf` 96 → `_vprintf` 144 → newline `schedule` 80 → cyclic callback 64 | **672 B** |

The DRAM `mctl_core_init` delay calls use `udelay`, which calls `schedule`; the callback is active because MMC initialization and callback registration precede `sunxi_board_init`. `mctl_calc_size` emits `printf`, so its LF path also reaches the callback. The panic sum is conservative for a newline-containing panic format; if the format has no LF, `panic_finish` emits the LF after `vprintf` returns, producing a smaller path.

The exact active generic-timer implementation of `get_ticks` is a zero-frame leaf. A separate weak `lib/time.c` .su record names another `get_ticks` with 16 B, but that implementation is not selected in the linked ELF; do not add 16 B to the MMC path.

### Updated known-path comparison

- The SD/MMC timeout-recovery path is **1,024 B**, the largest non-warning error/recovery path.
- The MMC error-print path inside `mmc_init` is 768 B including the transient `_serial_putc` frame; the cyclic callback is registered only on the success return path at `0x28a0c`, so earlier error prints do not add the callback frame.
- A conditional schedule-warning nesting path reaches **1,216 B at warning-printf entry and 1,248 B high-water** if the MMC cyclic callback exceeds 5 ms while the outer checkpoint-timeout `printf` is still active; the high-water includes transient `_serial_putc` 32 B during CR emission.
- These are static path sums, not measured high-water, safe stack capacity, or a global maximum.

### Exception/interrupt scope

The exact production `spl.config` has `CONFIG_IRQ` disabled and `CONFIG_ARMV8_SPL_EXCEPTION_VECTORS` disabled. This means the standard SPL IRQ/exception stack path is not configured in this build. It does not prove that all asynchronous EL3/SError/abort conditions are impossible; no hardware exception high-water claim is made.

### Conditional vendor-handoff nesting and checkpoint block-I/O path

The exact ELF also exposes a conditional path from `board_init_f` through `baseos_early_mmc` into `baseos_vendor_handoff`. The branch is taken only when the early handoff state flag is nonzero; the handoff function further checks EL3 and its mode field before calling `sunxi_board_init`. Its live outer frames are therefore `board_init_f` 32 B + `baseos_early_mmc` 64 B + `baseos_vendor_handoff` 112 B.

The `baseos_checkpoint` indirect block callbacks are resolved to `mmc_bwrite` (176 B) and `mmc_bread` (144 B), installed by the MMC block-device creation path. A further indirect edge inside `mmc_poll_for_busy` is resolved from the exact linked `sunxi_mmc_ops` object at `0x2a278`: callback slot `+0x38` is NULL, so it uses `mmc_send_status`; the card-detect slot `+0x18` is also NULL. This prevents an unbounded board callback from being silently omitted in the current profile.

The largest newly quantified vendor-handoff path is the checkpoint write timeout/error path:

`board_init_f` 32 + `baseos_early_mmc` 64 + `baseos_vendor_handoff` 112 + `baseos_checkpoint` 48 + `mmc_bwrite` 176 + `mmc_poll_for_busy` 64 + `printf` 176 + `_vprintf` 144 + `schedule` 80 + `mmc_cyclic_cd_poll` 32 + `mmc_getcd` 32 = **960 B**.

The timeout print is called after the per-iteration `mmc_send_status` frame has returned, so it is not added to that status-command branch. The alternative `mmc_bwrite → mmc_poll_for_busy → udelay → schedule` path is smaller. The TOC `mmc_bread` error-print path under the vendor-handoff outer frames is 816 B. Without the >5 ms warning print, the conditional vendor-handoff DRAM paths are 752 B (`udelay`), 848 B (`mctl_calc_size` printf) and 880 B (panic formatting). If the callback-warning print is taken while those frames are live, the corresponding nested paths are 1,008 B, 1,104 B and 1,136 B.

**Updated comparison:** 1,024 B is the largest non-warning recovery path. The conditional checkpoint-timeout + scheduler-warning path is 1,216 B at warning-printf entry and 1,248 B character-output high-water if the cyclic callback exceeds 5 ms; this is the largest identified conditional high-water. Neither figure is a global maximum, measured high-water or safe stack capacity.

### Live SPL stack at direct ERET

The conditional vendor-handoff route is now composed through its terminal handoff:

`board_init_f` → `baseos_early_mmc` → `baseos_vendor_handoff` → `baseos_direct_handoff` → `h700_el3_enter_a32` → `ERET`.

- `baseos_direct_handoff` is a four-byte tail branch; `h700_el3_enter_a32` only writes VBAR_EL1, SCR_EL3, SPSR_EL3 and ELR_EL3, then DSB/ISB/ERET. Neither allocates a stack frame.
- The three caller frames remain live at ERET: `board_init_f` 32 B + `baseos_early_mmc` 64 B + `baseos_vendor_handoff` 112 B = **208 B**.
- Using the already-derived early SP at `0x508c0`, the conditional ERET path's SP is therefore `0x507f0`. This is the live frame depth at the handoff boundary, not the path's earlier high-water and not proof that the abandoned stack range is reusable.
- The largest non-warning error/recovery path before handoff is 1,024 B. The largest identified conditional high-water path inside `baseos_vendor_handoff` is 1,248 B if the cyclic callback exceeds 5 ms during the checkpoint timeout warning path.

The separate preloader banner uses `puts → serial_puts → _serial_puts → _serial_putc`; it runs before MMC initialization registers the cyclic callback. Its LF therefore does not add the later MMC cyclic callback stack. Post-registration early logging paths in this ELF use the already-bounded `printf/_vprintf` route.

### Remaining production indirect-edge audit and PMIC/I2C path

A second disassembly traversal from `board_init_f`, following direct `BL` calls and unconditional function-tail `B` branches, reaches 141 function symbols and identifies 26 indirect `BLR/BR` sites. The six `.su` records marked `dynamic` (`_do_help`, `fs_devread`, `fs_devwrite`, `fdtdec_add_aliases_for_id`, `himport_r`, `print_buffer`) are not in this reachable function set.

Active-profile indirect targets resolved from exact linked data/code:

| Indirect edge | Exact target / behavior |
|---|---|
| `baseos_checkpoint` read/write callbacks | `mmc_bread` / `mmc_bwrite` |
| `schedule` callback | `mmc_cyclic_cd_poll` → `mmc_getcd` |
| `_vprintf` output callback | `putc_normal` → `putc`; early `GD_FLG_DEVINIT` is clear, so direct serial path |
| serial init / putc / puts | `default_serial_console` returns `eserial1_device`; `eserial1_*` wrappers resolve to the NS16550 serial implementation |
| I2C init / read / write | sole linked adapter `twsi2` at `0x2b238`: `twsi_i2c_init`, `twsi_i2c_read`, `twsi_i2c_write`; its bus ID is 2 |
| MMC `send_cmd` / `set_ios` / `init` | `sunxi_mmc_send_cmd_legacy` / `sunxi_mmc_set_ios_legacy` / `sunxi_mmc_core_init` |
| MMC `get_b_max` / `getcd` / busy-poll callback | corresponding `sunxi_mmc_ops` slots are NULL; use bounded config/card-present/status fallbacks |
| block-driver hardware-partition callback | `mmc_select_hwpartp`; current descriptor requests hwpart 0 and calloc-initialized current part is 0, so it returns before MMC EXT_CSD partition switching |

The generic stdio `fputs`/`fflush` callbacks and `putc`'s stdio-device mux are present in the ELF but gated behind `GD_FLG_DEVINIT`; the direct-SPL ERET path occurs before `board_init_r`/stdio initialization, so they are not active in this profile. The `__mmc_switch` wait callback is an MMC/EXT_CSD path and is not part of this SD-card profile. The no-default-serial fallback has a static `get_current → puts → serial_puts → get_current` recursion cycle, but the linked weak default-console function returns the non-NULL `eserial1_device`, so that failure cycle is not taken by this build.

#### PMIC/TWI nested stack

The conditional vendor-handoff `sunxi_board_init` path also performs AXP PMIC accesses before DRAM init. The linked `twsi2` adapter's bus ID 2 makes `twsi_get_base` take its valid-base return, not its invalid-bus `printf` error branch. The deepest normal TWI path is:

`board_init_f` 32 + `baseos_early_mmc` 64 + `baseos_vendor_handoff` 112 + `sunxi_board_init` 32 + `axp_set_dcdc` 32 + `pmic_bus_setbits/clrbits` 48 + `twsi_i2c_read` 96 + `i2c_begin` 48 + `twsi_wait` 48 + `udelay` 48 + `schedule` 80 + cyclic callback 64 = **704 B**.

The invalid `twsi_get_base` bus-ID printf branch would add a separate error path, but the linked adapter supplies bus ID 2 and this branch is excluded for the active board profile. TWI wait/reinit/stop delay paths are all bounded through `udelay → schedule`; none exceed the 704 B normal PMIC path.

**Current-profile result:** active early serial, MMC, cyclic, block-device, I2C and PMIC indirect edges are resolved. This does not claim alternate stdio configurations, MMC/eMMC profiles or arbitrary corrupted callback state are covered. The direct-call graph and callback resolution are static evidence, not silicon high-water.

### Reconciliation of the independent local-Agent report

The report `reports/h700-spl-production-stack-path-audit-20261209.md` (reports branch, commit `e00b47aa608986f9833abdea47499944a4d4a839`) independently decoded the same #170 production ELF/map/raw hashes. Its 1,024 B SD/MMC recovery path is confirmed. It also proposed a 1,040 B `mmc_set_ios → sunxi_mmc_set_ios_legacy → mmc_set_mod_clk → printf → schedule → cyclic` path. Rechecking the exact CFG shows that the proposed 1,040 B sum incorrectly adds the cyclic callback and the 80 B scheduler frame:

- The ELF has exactly one `cyclic_register` call, at `0x28a0c`. On that branch, `mmc_init` sets the return value and branches to its epilogue at `0x28658`; it returns. This block is not a predecessor of the later `mmc_set_ios` call at `0x28c60`.
- The `0x28c60` mode-retry/error path therefore runs before registration. No earlier cyclic callback registration exists in this ELF.
- `schedule` checks `gd->cyclic_list` at `0x25620` and returns at `0x25724` before its 80 B prologue if the list is empty. Thus neither the 80 B schedule frame nor the 64 B callback frame is live on this path.
- Corrected conditional path sum is **864 B**: board_init_f 32 + baseos_early_mmc 64 + mmc_init 320 + sunxi_mmc_set_ios_legacy 48 + mmc_set_mod_clk 48 + printf 176 + _vprintf 144 + `_serial_putc` 32. `serial_putc` restores its 32 B frame before tail-branching to the driver. The printf branch itself is guarded by the clock-divider checks at `0x29578/0x29580`; whether it is taken for the selected SD clock remains conditional. Even if taken, it does not exceed 1,024 B.
- The same CFG correction applies to pre-registration `mmc_init` error prints: the complete serial path is **768 B**, not 800/880/944 B. The earlier 800 B sum incorrectly counted both `serial_putc` and `_serial_putc` as simultaneously live; `serial_putc` restores its frame before tail-branching to the driver.

This does not invalidate the independent report's useful findings: exact 1,024 B recovery path, MMC-only 1,104/1,184 B branches (excluded from current SD profile), and the need to retain alternate-profile caveats. It also does not displace the separate **1,216 B** checkpoint-timeout + scheduler-warning path: that path occurs after successful `mmc_init`, so the cyclic callback is registered and the scheduler prologue is active. The local report did not include this later timing/error nesting case.

### Conditional scheduler-warning nesting: 1,248 B high-water (1,216 B warning-entry snapshot)

The exact #171 ELF shows that `schedule` measures each cyclic callback and, if it exceeds 5,000 µs, prints a warning with `printf` before returning. The warning format string ends in LF and therefore attempts scheduler re-entry; `GD_FLG_SCHED_RUNNING` is still set and the scheduler entry guard returns before allocating another 80 B frame. The callback has already returned before the warning print; do not add callback frames to the warning-print stack.

The current MMC callback is short: `mmc_cyclic_cd_poll` (32 B) calls `mmc_getcd` (32 B); `board_mmc_getcd` is a weak stub returning -1, the linked `sunxi_mmc_ops.getcd` slot is NULL, and `mmc_getcd` therefore returns present (1). The callback has no loop or MMIO operation in this profile. However, the build does not establish a hard no-preemption/timer-stall bound: `save_boot_params_ret` executes `MSR DAIFClr, #0x4` (clears the asynchronous-abort mask) and does not establish the inherited IRQ/FIQ mask state. The >5 ms warning branch is therefore not formally excluded by current evidence.

If the MMC write-timeout `printf` emits LF while the cyclic callback exceeds 5,000 µs, the outer `printf/_vprintf` remains live while `schedule` prints its warning. The path is:

`board_init_f` 32 + `baseos_early_mmc` 64 + `baseos_vendor_handoff` 112 + `baseos_checkpoint` 48 + `mmc_bwrite` 176 + `mmc_poll_for_busy` 64 + outer `printf` 176 + outer `_vprintf` 144 + `schedule` 80 + warning `printf` 176 + warning `_vprintf` 144 = **1,216 B at warning-printf entry**; while outputting CR, `_serial_putc` adds a transient 32 B frame, so the path high-water is **1,248 B**.

This is a **conditional timing/error path**, not a measured event. The 1,024 B SD/MMC initialization recovery path remains the largest non-warning quantified error/recovery path; 1,248 B is the largest currently identified conditional high-water path unless the callback's 5 ms bound can be proven from the exact exception/timer contract.

### Non-returning early hook: relocated SPL stack is inactive in this profile

The exact production #170 disassembly changes the interpretation of the standard SPL post-DRAM relocation objects:

- `board_init_f` at `0x20460` unconditionally calls `baseos_early_mmc` at `0x23488`.
- The exact `baseos_early_mmc` function contains no `RET` instruction. Its control-flow exits are WFI loops, or a conditional call to `baseos_vendor_handoff` followed by WFI.
- Therefore the continuation in `board_init_f` after `baseos_early_mmc` is not reached in this candidate. The call graph's unconditional tail-`B` over-approximation had included that dead continuation.
- `spl_relocate_stack_gd` is present in the ELF, but no direct call or active indirect target from this early control flow reaches it. `board_init_r` and the `crt0_64.S` relocation sequence after `board_init_f` returns are not reached.

Consequently, `spl-relocated-gd`, `spl-relocated-malloc-simple` and `spl-relocated-stack-top` describe the standard U-Boot `board_init_r` fallback profile only. They are now marked `profile=standard-spl-board-init-r`, `active_in_direct_spl=false` in the stage map, with checker expectations and mutation coverage. The current direct-SPL candidate uses the SRAM early GD/malloc/stack; it does not establish the 1 MiB relocated simple-malloc arena. These inactive ranges remain in the map for alternate-profile geometry and are not thereby approved for reuse.

### Board pre-initialization and GPIO path cross-check

The remaining early board-init paths that precede MMC callback registration are also bounded below the known maximum:

| Path | Frame sum | Notes |
|---|---:|---|
| `board_init_f` 32 → `clock_init` 16 → `clock_init_safe` 32 → `clock_h6_set_cpu_pll` 32 → `udelay` 48 → `schedule` 80 | **240 B** | before MMC cyclic registration |
| `board_init_f` 32 → `i2c_init_bus` 48 → `twsi_i2c_init` 48 → `__twsi_i2c_set_bus_speed` 32 → `udelay` 48 → `schedule` 80 | **288 B** | adapter init before MMC cyclic registration |
| `board_init_f` 32 → `preloader_console_init` 16 → `eserial1_init` 16 | **64 B** | serial init tail-dispatches after `serial_init` restores its frame; no delay callback |
| `board_init_f` 32 → `_serial_puts` 32 → LF `schedule` 80 | **144 B** | preloader banner is emitted before MMC cyclic registration; `serial_puts` / `_serial_putc` frames are popped before the LF-triggered scheduler |
| vendor outer frames 208 → `sunxi_board_init` 32 → `gpio_direction_output` 16 → `sunxi_gpio_set_cfgpin` 16 | **272 B** | GPIO set-value sibling path is the same bound; GPIO request is a zero-frame no-op |

The early clock/I2C initialization `schedule` calls occur before `mmc_init` registers the cyclic callback, so no MMC callback frame is added there. GPIO setup is direct and has no indirect driver callback in this linked SPL. These checks remain below both the 1,024 B non-warning recovery path and the 1,248 B conditional scheduler-warning high-water.

### Early-stack address geometry for current quantified paths

The early SP anchor is `0x508c0`. The largest non-warning error/recovery path is 1,024 B, reaching SP `0x504c0`. The conditional scheduler-warning path is 1,216 B at warning-printf entry and **1,248 B high-water**, reaching SP `0x503e0` (assuming the audited `board_init_f` entry SP). At the conservative conditional low SP `0x503e0`:

- distance above the already-consumed Boot0 trampoline end `0x50044`: `0x39c` = 924 B;
- distance above the end of the next currently mapped live SPL BSS `0x306c0`: `0x1f740` = 128,832 B.

The 960 B checkpoint path reaches `0x50500`; the 1,024 B SD/MMC recovery path reaches `0x504c0`; the 1,216 B warning-entry snapshot reaches `0x50400`; the 1,248 B character-emission high-water reaches `0x503e0`; the direct-ERET live SP is `0x507f0` after earlier deep frames have unwound. These are geometry checks for quantified paths only. The trampoline is sequentially consumed, and the BSS distance is not a configured stack limit. No fixed early stack extent, guard, or runtime paint/high-water is present in the evidence.

## Diagnostic .su evidence is not interchangeable with production

The paired snapshot-halt diagnostic artifact #16237694260 (same run #168) contains 114 `.su` files / 1,048 function records. It reports `baseos_vendor_handoff=32 B`. However, the diagnostic ELF itself has a 32 B prologue, while the paired production ELF #168 has a 112 B prologue for the same symbol. The snapshot-halt source variant changes the handoff function's control-flow/body and therefore changes its frame.

Consequently:
- the diagnostic `.su` records are valid for that diagnostic ELF only;
- the 528 B snapshot logger path is valid only for its bounded diagnostic call chain;
- those records cannot prove the production direct-SPL early stack maximum.

This is a material limitation in the previous stack accounting. Do not reuse the 528 B number as a production stack-depth estimate.

## Exact-production stack-usage instrumentation added

The direct-SPL build driver now accepts `--stack-usage`, which injects GCC `-fstack-usage` into the exact production SPL compile command without enabling the snapshot-halt source patch. The direct SPL CI workflow now:

1. invokes the production build with `--stack-usage`;
2. verifies that production SPL `.su` files exist;
3. uploads the production `.su` inventory alongside the exact ELF/map/raw artifacts.

The instrumentation is reporting-only. The new CI artifact must still prove that the raw SPL hash remains the known production hash above; if the raw differs, the new `.su` data must not be paired with the old production ELF.

CI run [48211193150](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48211193150) completed successfully. Its artifact #16241950109 contains 111 production SPL `.su` files / 1,047 function records, plus 22 separate P4 shim object `.su` files (133 `.su` files across both build products). The CI log confirms `production_spl_stack_usage_files=111`; do not describe 133 as the SPL-only count.

### SRAM address-window cross-check (reference only)

The repository's pinned source-layout checker `scripts/audit-m1-spl-sram-layout.py` cross-checks U-Boot v2026.10's H616-family `sun50i-h616.dtsi` node `sram_c: sram@28000`, with reference range `[0x28000,0x58000)`. This places the observed Boot0 trampoline `[0x50000,0x50044)`, the direct-SPL early-stack anchor `0x508c0`, and the candidate lower-stack interval `[0x50044,0x503e0)` inside that H616 reference SRAM-C window.

This is **not yet an H700 physical-ownership proof**. The H616 User Manual describes SRAM C as borrowing 128 KiB from VE and 64 KiB from DE, and says SRAM C is switched to system use only in special scenes such as boot/standby; the required switch and bus gating must be enabled. A 2026 upstream Linux H616 SRAM patch further documents SRAM C as an alias of VE/DE storage and says CPU accesses can read zero / ignore writes when CPU access is disabled. The DTSI/manual are H616 references, not verified H700 silicon evidence. They do not resolve H700 aliasing, active mux/gating state, secure/non-secure accessibility, BootROM/secure firmware reservations, other bus-master access, or the complete lifetime of SRAM C. The consumed 68-byte trampoline proves sequential reuse of only `[0x50000,0x50044)`; it does not grant the adjacent 924-byte interval. The address interval is a candidate for further audit, not an approved paint/canary range. References: [H616 User Manual v1.0 §3.1/§3.5](https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf#page=133); [upstream Linux H616 SRAM support patch](https://patchwork.armbian.eu/project/patchwork/patch/20260324164357.1607247-7-wens@kernel.org/); [mainline Linux `sunxi_sram.c`](https://github.com/torvalds/linux/blob/master/drivers/soc/sunxi/sunxi_sram.c); [Batocera H700 DE33 display patch](https://github.com/batocera-linux/batocera.linux/blob/b02c0925f646394680717531c25bbe43b30b0dec/board/batocera/allwinner/h700/linux_patches/0002-rg35xx-enable-HDMI-LCD.patch); [sun50iw9p1 vendor U-Boot `board_init()`](https://github.com/BPI-SINOVOIP/BPI-M64-bsp-4.4/blob/66bef0f2f30b367eb93b1cbad21ce85e0361f7ae/u-boot-sunxi/board/sunxi/sun50iw9p1/sun50iw9p1.c) and [its `platform.h`](https://github.com/BPI-SINOVOIP/BPI-M64-bsp-4.4/blob/66bef0f2f30b367eb93b1cbad21ce85e0361f7ae/u-boot-sunxi/arch/arm/include/asm/arch-sun50iw9p1/platform.h).

### Normal-cold SPL2 candidate also uses SRAM-C

The embedded SPL2 candidate is `[0x20000,0x2c000)`; its overlap with the H616-reference SRAM-C window is `[0x28000,0x2c000)` (0x4000 bytes). Its AArch64 startup path at `0x24ad8` loads initial SP top `0x52a00`, aligns/reserves GD and early malloc, and sets the resulting SP. It then clears BSS `[0x30000,0x304f0)` at `0x24b18–0x24b30`. This is the normal-cold SPL2 candidate in the outer selector, conditional on its RTC/attempt/WDT checks; the selected branch for the saved capture is not known. It is a separate image/profile from the inner Boot0 fallback and from the project's standalone v2 diagnostic eGON.

This gives three distinct SPL-like uses of SRAM-C addresses: the selected outer-capsule SPL2 candidate (conditional selection), the inner-Boot0 fallback (conditional selection), and the standalone v2 diagnostic SPL (directly observed on-device). Do not merge their startup stacks or BSS extents.

### Inner Boot0 adds a live BSS range inside SRAM-C

The exact primary capture's embedded inner Boot0 is loaded at `0x20000`. Its startup stub at `0x22300` sets SP=`0x58000`, calls the zeroing helper at `0x22340`, and that helper clears `[0x2e1a8,0x2e810)` (0x668 bytes), from literals at `0x2235c/0x22360`. This BSS is wholly inside the H616-reference SRAM-C interval. It is a distinct inner-Boot0 stage object, not the later direct-SPL BSS `[0x30000,0x306c0)`; the two do not overlap. Its stack low-water is not bounded here, and the outer selector's runtime choice between inner Boot0 and SPL2 remains unknown.

### v2 diagnostic gives limited direct H700 CPU-access evidence

The v2 diagnostic SPL was built from the same baseline production raw SPL (baseline SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`) with diagnostic-only changes; its ELF SHA-256 is `d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326`, raw SPL SHA-256 `3441213f60ea920cb6d3897ade78bbd00bcc4cbfbfde97a8f06f66ec1d2d73e7`. Its ELF audit records text `[0x20060,0x2b140)`, BSS `[0x30000,0x306c0)`, and the early stack anchor `0x508c0`. The UART report confirms this diagnostic SPL reached checkpoint31 and printed the five EL1 registers on the actual RG34XX; the candidate then parked, and the later vendor Boot0 banner is a separate recovery boot.

The diagnostic artifact's CR-only snapshot call chain has 528 B of named nested frames. With early SP anchor `0x508c0`, that statically identified path spans down to `0x506b0`. Because SPL crt0 clears its BSS before `board_init_f`, and the checkpoint31 path executed this stack chain and printed over UART, this is direct target evidence that the CPU could access BSS `[0x30000,0x306c0)` and the stack subrange `[0x506b0,0x508c0)` in that diagnostic boot. This is a statically reconstructed executed path, not a silicon high-water measurement. Those addresses lie inside the H616-reference SRAM-C window. This narrows the H700 question: CPU access to these *specific subranges* worked in the tested diagnostic boot. It does not establish the complete SRAM-C physical alias map, exclusive CPU ownership, no concurrent VE/DE or other-master access, full stack high-water, or safety of the adjacent candidate paint range `[0x50044,0x503e0)`. The UART capture is not a readback of `0x03000004[24]` or its bus gates.

### H616 SRAM-C mux reference (not H700 qualification)

The H616 Linux SRAM driver maps SRAM-C using the A64 SRAM-C descriptor: SYS_CFG base `0x03000000`, register offset `0x4`, bit 24, with register value 0 selecting CPU and value 1 selecting DE2 (the mapping table is `SUNXI_SRAM_MAP(1, 0, "cpu")` / `SUNXI_SRAM_MAP(0, 1, "de2")`). The previous polarity in this document was reversed and is corrected here. The same driver separately describes H616 VE SRAM at SYS_CFG+`0x0`, bit 0, with value 1 mapping to CPU and 0 to VE. H616 User Manual §3.5 says SRAM-C use requires switching the SRAM clock to AHB1 and opening the relevant module bus gate. The KNULLI H700 RG34XX boot-package DTS at commit `57afa662009641d181f57241bcc480119b131530` also declares `sram_ctrl` at `0x03000000`, plus SRAM A1 at `[0x20000,0x28000)` and SRAM A2 at `[0x100000,0x114000)`. It does not declare an SRAM-C node or its mux bits. This is H700 board-package corroboration of the control-block base, not SRAM-C mapping semantics.

A H700-targeted downstream Batocera display patch (`0002-rg35xx-enable-HDMI-LCD.patch`, commit `b02c0925f646394680717531c25bbe43b30b0dec`) adds a DE33 node with `allwinner,sram = <&sram_c 1>`, showing that the H700 Linux display integration declares SRAM-C as a DE resource. This is a software consumer declaration, not proof that DE is active during SPL or that the inherited H616 register mapping exactly matches H700 silicon. A separate `sun50iw9p1` vendor U-Boot BSP clears SYS_CFG+`0x4` bit 24 and VE/DE BGR bits in `board_init()`, but its own `platform.h` labels SRAM-C base `0x38000`, unlike the H616 reference `0x28000`; it is family/BSP precedent, not RG34XX hardware qualification. H700-specific register semantics, reset value, current bit value, gate/reset dependencies, and the stage that configures it remain unproven. Do not add an MMIO read/write to the diagnostic plan.

References: [H616 User Manual v1.0 §3.5](https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf#page=133); [Linux H616 SRAM patch 6/7](https://patchwork.armbian.eu/project/patchwork/patch/20260324164357.1607247-7-wens@kernel.org/); [Linux sunxi_sram.c](https://github.com/torvalds/linux/blob/master/drivers/soc/sunxi/sunxi_sram.c); [KNULLI H700 RG34XX boot-package DTS](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg34xx/boot_package/rg34xx.dts); [SUN50IW9P1 T507 DTS reference](https://github.com/qiaoweibiao/T507_Kernel/blob/98fcc7d3f112e51b0edfb71536da89cb2115106f/arch/arm64/boot/dts/sunxi/sun50iw9p1.dtsi).

### Boot0 and BL31 are additional SRAM-C lifetime owners

The exact RG34XX primary outer Boot0 capture has two stack anchors in the same H616-reference SRAM-C window:

- Outer selector entry `0x20400` loads SP=`0x57000`, then saves CPU state into helper bytes copied to `[0x52000,0x52048)`. The trampoline `[0x50000,0x50044)` consumes the helper, restores saved CPU state and transfers to `0x20000`. The outer stack's exact low-water and whether any bytes survive the handoff are not established.
- If the inner Boot0 candidate is selected, its entry at `0x21300` is the same executable body as the captured standalone secondary Boot0 (only five data/checksum bytes differ); the reviewed startup stub sets SP=`0x58000`. This is conditional on inner-Boot0 selection, which the outer selector's live conditions do not establish. The alternate SPL2 candidate is loaded at `0x20000`; its early stack profile is not inferred from the inner-Boot0 SP.

The matched BL31 monitor also contains a later SYSTEM_SUSPEND standby path that copies `0x9410` bytes from `[0x4800c220,0x48015630)` to SRAM `[0x20000,0x29410)`, overlays context at `0x20000`, and runs its relocated stack helper at `0x27e80` with literal stack top `0x57ff0`. The copy overlaps the H616-reference SRAM-C interval by `[0x28000,0x29410)` (0x1410 bytes). This is a conditional later runtime user, not proof that it is active during SPL. It does prove that the same physical-address window is intentionally reused by a later BL31 standby path; the exact H700 SRAM mux/retention/access state is not proven.

These additional stage users mean a whole-window reservation cannot be assigned to SPL. They do not, by themselves, show that the early-stack candidate interval `[0x503e0,0x508c0)` is concurrently overwritten. Stack extents for Boot0 and BL31 standby remain unknown; no paint/canary interval is approved.

### SRAM-C subrange owner/lifetime matrix

The following table separates known objects from unowned-by-evidence gaps. Addresses are physical-looking linker/runtime addresses from the exact captures and builds; SRAM-C classification uses the H616 reference window only.

| Interval | Known use / phase | Lifetime and unresolved owner |
|---|---|---|
| `[0x50000,0x50044)` | Outer Boot0 0x44-byte temporary trampoline | Consumed before transfer to `0x20000`; sequential reuse proven for this exact extent only. |
| `[0x50044,0x503e0)` | 924 B candidate paint/canary interval below the current 1,248 B conditional SPL path | No source-proven owner or lifetime boundary; could be reached by earlier/later downward-growing Boot0/BL31 stacks. **Not approved.** |
| `[0x503e0,0x508c0)` | Current direct-SPL stack high-water envelope (1,248 B conditional path) | Diagnostic v2 statically exercised `[0x506b0,0x508c0)` (528 B call chain); production high-water is still not measured on silicon. |
| `[0x508c0,0x50a00)` | SPL early GD, 0x140 B | Live during direct-SPL early init. |
| `[0x50a00,0x52a00)` | SPL early malloc-f pool, 0x2000 B | Live during direct-SPL early init. Boot0 saved-state helper `[0x52000,0x52048)` is sequentially reused after trampoline consumption. |
| `[0x52a00,0x57000)` | No active direct-SPL reservation in this interval | Outer Boot0 SP top is `0x57000`; its downward-growing stack extent is unknown. |
| `[0x57000,0x58000)` | Boot0 / BL31 stack-top neighborhood | Outer Boot0 SP=`0x57000`; conditional inner Boot0 SP=`0x58000`; BL31 standby SP=`0x57ff0`. All low-water extents unknown. |

Other SRAM-C-resident code/data objects are phase-specific: inner Boot0 BSS `[0x2e1a8,0x2e810)`; outer-capsule SPL2 BSS `[0x30000,0x304f0)`; direct-SPL BSS `[0x30000,0x306c0)`; conditional BL31 standby image `[0x20000,0x29410)`. SPL2 and inner Boot0 are mutually exclusive outer-selector candidates; standalone v2 diagnostic eGON bypasses that selector. These are not concurrent owners by default, but each stage's transition/retention and non-CPU master interactions still require proof.

### Early-stack reservation and guard semantics

The exact SPL config sets `CONFIG_SPL_STACK=0x52a00`, `CONFIG_SPL_SYS_MALLOC_F_LEN=0x2000`, and `CONFIG_SPL_SYS_STACK_F_CHECK_BYTE=0xaa`, but does not enable `CONFIG_SPL_SYS_REPORT_STACK_F_USAGE` or provide a nonzero `CONFIG_SPL_SIZE_LIMIT_PROVIDE_STACK`; `CONFIG_STACKPROTECTOR` is disabled. The check-byte value is only a fill pattern and does not activate stack painting by itself. The production `_main` loads the configured top into SP, calls `board_init_f_alloc_reserve`, then sets SP to its return value. The exact function subtracts `0x2138` and aligns down, yielding `0x508c0`; `board_init_f_init_reserve` places 0x140 B GD at `[0x508c0,0x50a00)` and the 0x2000 B early malloc-f arena at `[0x50a00,0x52a00)`.

This reserves GD and early malloc above the stack top; it does **not** reserve a fixed lower stack interval. The weak `board_init_f_init_stack_protection_addr` / `board_init_f_init_stack_protection` hooks are only used when `CONFIG_SPL_SYS_REPORT_STACK_F_USAGE` is enabled; that option is absent. Their 4-byte stubs are not linked into the final ELF. There is no stack-paint high-water marker or configured guard in this build. `CONFIG_SPL_STACK_R=y` describes the later relocated fallback stack, which is unreachable in this direct-SPL control flow and does not provide a bound for the active early stack.

Therefore the 1,248 B path's 924 B distance above the consumed Boot0 trampoline is only a geometric margin to a prior-stage object, not a guard or formal lower bound. The 128,832 B distance to the next currently mapped live SPL BSS is also not a reservation: intervening SRAM ownership/reservations and the exact permitted overwrite/reuse boundary are not comprehensively established. Keep early stack extent/guard **unknown**.

## What remains unproven

- A **global** maximum across every possible early-SPL profile and failure condition. The current SD/direct-SPL profile's active MMC, console, cyclic, DRAM, panic, PMIC/I2C and conditional vendor-handoff paths are now individually bounded; the largest non-warning error/recovery path is 1,024 B; a conditional schedule-warning nesting path is 1,248 B high-water (1,216 B at warning-printf entry).
- A fixed early-stack lower bound/extent or guard. The config gives a top anchor, not a reserved stack interval; address-gap calculations are not a guard.
- Hardware stack-paint/high-water for the exact production SPL. No runtime measurement was made.
- Asynchronous EL3/SError/abort behavior and any exception context not represented by the disabled standard SPL IRQ/exception-vector configuration.
- Alternate stdio mux configurations, MMC/eMMC profiles and corrupted adapter/callback state. They are explicitly outside the current SD/direct-SPL profile.
- Full recursion and compiler-helper bounds across profiles. The current serial fallback recursion is gated by the non-NULL default console; scheduler re-entry is bounded by its running flag.

The current-profile call graph resolves its active indirect targets and excludes all six dynamic-stack `.su` functions. This is not a hardware high-water measurement and does not justify stack reuse or allocator enablement.

## Next action

1. Independent local-Agent report is reconciled. Its 1,040 B `mmc_set_mod_clk` proposal is 864 B after removing scheduler/callback frames that are not active before the sole cyclic registration point. Keep its MMC-only 1,104/1,184 B branches excluded from the current SD profile; reopen only if the boot medium/profile changes.
2. The exact crt0/config review is complete: `CONFIG_SPL_STACK` is only an initial top; no nonzero SPL stack-paint limit, stack usage reporting, or stack protector is enabled. Do not infer a lower bound from the consumed Boot0 trampoline or next mapped BSS.
3. The largest non-warning recovery path is 1,024 B; the largest identified conditional high-water path is 1,248 B if the registered MMC callback exceeds 5 ms while the outer checkpoint-timeout `printf` remains active. The timer is counter-based and the callback has no loop/MMIO, but inherited IRQ/FIQ mask state is not proven. Keep this timing/exception condition open.
4. Next useful closure step is a separately built, non-production diagnostic that paints and scans a source-reviewed SRAM interval immediately before direct ERET. First establish the interval's complete prior-stage and hardware ownership; do not choose a paint range solely from address gaps. The diagnostic must not enable DMA, allocator, cache/MMU changes, security writes or payload execution.
5. A device high-water capture requires a separate replaceable test TF and explicit go-ahead for that exact diagnostic image. Until then, keep stack extent/guard and silicon high-water unknown. Keep the P4 SVC stack audit separate (8,960 B reserve / 3,140 B enumerated path); never add SPL and P4 frames across ERET.
6. P1 remains BLOCKED until the stack gate and all relevant memory-owner/cache/security gates are closed.

## Decision

No stack-space reuse, payload placement, allocator expansion, DMA enablement or hardware application is authorized by this audit. P1 remains **BLOCKED**.
