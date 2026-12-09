# H700 production SPL — stack-path independent audit (2026-12-09)

Read-only audit. No source, build script, workflow, branch or device image was modified; no TF card was written and no RG34XX device was accessed. All numbers below come from the production CI artifact, parsed with an independent ELF64/AArch64 scanner written for this audit (not the repository's `tools/audit-h700-spl-*.py`).

## 1. Artifact identity and inventory

| Item | Value |
|---|---|
| Workflow run | `48211193150` ("H700 direct SPL build audit"), conclusion `success`, head `b32dfb1e3382e1aeb1babcfaf24e2d22b93f0e1a` |
| Artifact | `16241950109` / `h700-spl-direct-audit`, 563,386 B, 158 files |
| Raw SPL | `spl-direct/spl.bin`, 49,152 B, SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999` — **matches the requested hash** |
| Production SPL ELF | `spl-direct/u-boot-2026.10/spl/u-boot-spl`, 916,416 B, SHA-256 `bf36cf9e4b1ee06a71ef48666ce861062358d2b87fcf3a7b8774c164d64436d1` |
| Linker map | `spl-direct/u-boot-2026.10/spl/u-boot-spl.map`, 261,104 B, SHA-256 `c025fcf566a06b7df8d9f9f620764722e2c875497a9d26e204fb767c3b42c54f` |
| Stack-usage records | 111 SPL `.su` files / 1,047 records (`spl-direct/u-boot-2026.10/spl/**`), plus 22 P4 shim object `.su` (133 total) |
| Entry / code | entry `0x20060`; `.text` `[0x20060,0x2a248)`, 41,448 B; `.rodata` `0x2a248`; `.data` `0x2b110`; `.bss` `[0x30000,0x306c0)` |

The ELF hash differs from the earlier baseline `357f9c8e…` (artifact `16237764228`, run `48207589943`) because this artifact was produced by the `--stack-usage` instrumented build. Identity is therefore carried by the **raw SPL hash**, which is identical; the `.su` set must be paired with this ELF (`bf36cf9e…`), never with the older ELF.

Section-level corrections for path work: `audit.json`'s `elf.high = 0x2b2e0` includes `.rodata`/`.data`; the executable range used here is the `.text` section header (`0x2a248`).

## 2. Frames used (production `.su`, cross-checked against ELF prologues)

| Function | Frame | Evidence |
|---|---:|---|
| `board_init_f` | 32 | `arch/arm/mach-sunxi/board.c:472` |
| `preloader_console_init` | 16 | `common/spl/spl.c:861` |
| `baseos_early_mmc` | 64 | `baseos_early_mmc.c:180` |
| `baseos_checkpoint` | 48 | `baseos_early_mmc.c:89` |
| `baseos_vendor_handoff` | 112 | `baseos_vendor_handoff.c:37` |
| `sunxi_board_init` | 32 | `board/sunxi/board.c:574` |
| `sunxi_dram_init` | 112 | `baseos_dram_select.c:105` |
| `mctl_auto_detect_dram_size` | 112 | `dram_dw_helpers.c:87` |
| `mctl_core_init` | 96 | `dram_sun50i_h616.c:1319` |
| `panic` / `panic_finish` | 144 / 16 | `lib/panic.c:41` / `:21` |
| `vprintf` / `_vprintf` / `printf` | 96 / 144 / 176 | `lib/tiny-printf.c` |
| `putc_normal`, `putc`, `eserial1_putc`, `ns16550_putc` | 0 | trampolines, no `sub sp` |
| `serial_putc` / `_serial_putc` | 32 / 32 | `serial.c:404` / `serial_ns16550.c:118` |
| `schedule` | 80 | `common/cyclic.c:118` |
| `mmc_cyclic_cd_poll` / `mmc_getcd` | 32 / 32 | `mmc.c:3127` / `:1347` |
| `mmc_initialize` / `mmc_init` | 32 / 320 | `mmc.c:3275` / `:3141` |
| `mmc_start_init` / `mmc_get_op_cond` | 32 / 112 | `mmc.c:3053` / `:2964` |
| `sd_get_capabilities` / `mmc_send_cmd` | 448 / 0 | `mmc.c:1385` / `:238` |
| `sunxi_mmc_send_cmd_legacy` / `mmc_update_clk` | 96 / 32 | `sunxi_mmc.c:548` / `:182` |
| `get_timer` | 32 | `lib/time.c:145` |
| `mmc_bread` / `mmc_bwrite` | 144 / 176 | `mmc.c:513` / `mmc_write.c:232` |
| `sunxi_mmc_set_ios_legacy` / `mmc_set_mod_clk` | 48 / 48 | `sunxi_mmc.c:541` / `:67` |
| `__mmc_switch` / `mmc_poll_for_busy` | 96 / 64 | `mmc.c:861` / `:311` |
| `mmc_set_card_speed.constprop` | 608 | `mmc.c:968` (prologue `sub sp,sp,#0x260`) |
| `mmc_startup_v4.constprop` | 624 | `mmc.c:2341` (0x270, allocated **after** the SD check) |
| `mmc_read_and_compare_ext_csd` | 608 | `mmc.c:1952` |

Dynamic/unbounded `.su` records: exactly six (`_do_help` 112, `fs_devread` 112, `fs_devwrite` 128, `print_buffer` 128, `fdtdec_add_aliases_for_id` 128, `himport_r` 176). In this ELF none of them has a caller edge at all, so none lies on any path below. They remain unbounded if reached by another build/configuration.

## 3. Call chains and path sums

Call sites verified in the exact ELF (`bl`/`b` target + decoded prologue).

**P1 — SD/MMC error path (the known 1,024 B path, re-derived):**

`board_init_f` 32 (`0x20534`) → `baseos_early_mmc` 64 (`0x234c0`) → `mmc_init` 320 (`0x285f4`) → `sd_get_capabilities` 448 (`0x27560`) → `mmc_send_cmd` 0 → `sunxi_mmc_send_cmd_legacy` 96 (`0x29af8`) → `mmc_update_clk` 32 (`0x2960c`) → `get_timer` 32 = **1,024 B**

Ordinary command-success path (no `mmc_update_clk`, but `sunxi_mmc_send_cmd_legacy` itself polls `get_timer`): 960 + 32 = **992 B**.

**P2 — console from `board_init_f` (newline path):**

`board_init_f` 32 → `sunxi_board_init` 32 (`0x24190`) → `printf` 176 → `_vprintf` 144 (`0x26934`) → `putc_normal` 0 (indirect, `info+0x18`) → `putc` 0 → `serial_putc` 32 → `eserial1_putc` 0 → `_serial_putc` 32 → `ns16550_putc` 0 → `schedule` 80 (tail branch `0x2a094` taken only when the byte is `'\n'`) = **528 B**; with the registered cyclic callback (`mmc_cyclic_cd_poll` 32 → `mmc_getcd` 32) = **592 B**.

`mmc_update_clk` is not on this path; `schedule` is entered only for the newline byte, so a non-newline character stops at 448 B.

**P3 — panic inside DRAM init, reached through the vendor handoff:**

`board_init_f` 32 → `baseos_early_mmc` 64 → `baseos_vendor_handoff` 112 (`0x236d4`) → `sunxi_board_init` 32 (`0x23cb0`) → `sunxi_dram_init` 112 (`0x24198`) → `panic` 144 (`0x23968`) → `vprintf` 96 (`0x263a4`) → `_vprintf` 144 → `putc_normal` 0 → `putc` 0 → `serial_putc` 32 → `eserial1_putc` 0 → `_serial_putc` 32 → `ns16550_putc` 0 → `schedule` 80 = **880 B**; with cyclic callback = **944 B**.

`panic_finish` (16) is called after `vprintf` returns, not nested: its branch peaks at 304 B and does not extend P3.

`dram_panic` is a 0-frame context-restore trampoline (`0x23c08`: reloads registers from `0x30490`, sets `sp` from the saved value, returns). The MCTL error paths therefore unwind instead of nesting a panic under `mctl_core_init`; adding `mctl_*` frames to a panic sum would double-count.

**P4 — console inside `mmc_init` (error prints at `0x28638`, `0x28b6c`, `0x28c80`):**

32 + 64 + 320 + console chain 528 = **880 B**; with cyclic callback **944 B**.

**P5 — checkpoint block read through the handoff:**

`board_init_f` 32 → `baseos_early_mmc` 64 → `baseos_vendor_handoff` 112 → `baseos_checkpoint` 48 → `mmc_bread` 144 (indirect) → `mmc_send_cmd` 0 → `sunxi_mmc_send_cmd_legacy` 96 → `mmc_update_clk` 32 → `get_timer` 32 = **560 B**.

**P6 — conditional: `set_ios` → `set_mod_clk` log print (only candidate above 1,024 B on the SD path):**

32 + 64 + 320 + `mmc_set_ios` 0 (`0x28c60`) + `sunxi_mmc_set_ios_legacy` 48 + `mmc_set_mod_clk` 48 + `printf` 176 + `_vprintf` 144 + `serial_putc` 32 + `_serial_putc` 32 + `schedule` 80 + callback 64 = **1,040 B**.

**P7 / P8 — conditional MMC-only branches (not SD-reachable on current evidence):**

- `mmc_set_card_speed.constprop` 608 + `mmc_send_cmd` path: **1,184 B**
- `__mmc_switch` 96 → `mmc_poll_for_busy` 64 → `printf` chain: **1,104 B**
- `mmc_startup_v4.constprop` 624: **excluded**. The function loads the card type and branches to `0x27f2c` at `0x27ce8`, *before* `sub sp,sp,#0x270` at `0x27cec`; the 624 B frame is never allocated for an SD card. This confirms the existing report's claim with a precise site.

## 4. Indirect-edge resolution

| Site | Mechanism decoded from ELF | Resolved target | Status |
|---|---|---|---|
| `mmc_send_cmd` `0x273cc` (`br x16`) | `[x0+0x10]`→`[+8]`→`[+0]` | `sunxi_mmc_ops` `0x2a278[0] = 0x29778` = `sunxi_mmc_send_cmd_legacy` | Resolved |
| `mmc_set_ios` `0x27324` | ops `[+8]` | `0x2a280 = 0x29678` = `sunxi_mmc_set_ios_legacy` | Resolved |
| `mmc_get_op_cond` `0x280bc`/`0x281f4` | ops `init` | `0x2a288 = 0x294bc` = `sunxi_mmc_core_init` | Resolved |
| `mmc_getcd` `0x28000` | ops `[+0x18]` | `0x2a290 = 0` → `cbz` → returns 1 (card present) | Resolved to constant |
| `mmc_get_b_max` `0x2799c` | ops `[+0x30]` | `0x2a2a8 = 0` → fallback `ldr w0,[x3+0x20]` | Resolved to constant |
| `serial_putc` `0x29e20` | device `[+0x38]` | `serial_device` at `0x2b1a8`, `[+0x38] = 0x2b1e0` = `eserial1_putc` | Resolved |
| `serial_puts` `0x29e4c` | device `[+0x40]` | `0x2b1e8` = `eserial1_puts` | Resolved |
| `serial_init` `0x29df4` | device `[+0x10]` | `0x2b1b8` = `eserial1_init` | Resolved |
| `_vprintf` `0x2648c`/`0x26814`/`0x26884` | `info->putc` at `[x21+0x18]` | `printf` `0x26934` stores `0x2640c` = `putc_normal` (`vprintf` stores the same at `0x268c8`) | Resolved |
| `schedule` `0x2569c` (`blr x1`) | cyclic list head `[gd+0x120]`, callback `[x19]` | `mmc_cyclic_cd_poll`, registered by `cyclic_register` at `mmc_init 0x28a0c` | Resolved on the early path; list is empty before registration |
| `baseos_checkpoint` `0x23424`/`0x23450`, `baseos_early_mmc` `0x234f8`/`0x235cc`/`0x23644`/`0x23674` | block device `[desc+0x90]` (read) / `[+0x88]` (write) | `mmc_bread` / `mmc_bwrite`, installed by `mmc_create` (`0x29468` stores `0x279a8`, `0x29474` stores `0x29060` into `mmc+0x178/+0x180`, i.e. `desc = mmc+0xf0`) | Resolved with offset mapping |
| `jump_to_image` `0x243e4`, `spl_load_simple_fit`/`h_spl_load_read`/`spl_mmc_load`, `blk_*`, `i2c_*`, `fputs`/`fflush`, `__mmc_switch` | runtime uclass/ops pointers | — | Not on the audited paths; left unresolved |

`fputs`/`fflush`/`i2c_*`/`blk_*` sites belong to console-device, I²C and block-selector APIs that the audited chains do not enter (the SPL console uses the legacy `eserial1` device via `serial_putc`/`serial_puts`).

## 5. Unresolved edges and why

1. `mmc_set_card_speed.constprop` call site `0x28d04` is guarded by `cmp w1,#0xc`; without the pinned U-Boot source semantics of that mode value the SD/MMC branch cannot be proven. It bounds P7 at 1,184 B only if taken.
2. `mmc_set_mod_clk`'s `printf` at `0x29594` sits behind two compares (`0x29578`, `0x29580`); whether it is an error-only log is a source-level question, so P6 (1,040 B) stays conditional.
3. `__mmc_switch`/`mmc_poll_for_busy` are EXT_CSD/MMC paths; for the SD card they are not proven reachable.
4. `schedule` reaches the cyclic callback only after `cyclic_register` (`0x28a0c`); prints earlier in `mmc_init` (`0x28638`) run with an empty list (P4 = 880 B there).
5. Exceptions: the image calls no `enable_interrupts` (no caller edge) and no `msr vbar_*` before the handoff stub (`0x23c3c` programs `vbar_el1`/`scr_el3`/`spsr_el3`/`elr_el3` for the ERET to BL33). No separate exception stack is established in this SPL, so a synchronous fault on any path above would consume the *same* stack, but runtime behaviour is not inferred from that absence.
6. `baseos_early_mmc` has two mutually exclusive continuations — `0x236d4` `baseos_vendor_handoff` versus `0x23750` direct `sunxi_dram_init` — so the 112 B handoff frame must never be added to the direct DRAM path.
7. `mmc_initialize` (32 B) is a sibling of `mmc_init` under `baseos_early_mmc`, not an enclosing frame.

## 6. Corrections to the current stack-bound report

- **The 528 B figure is not diagnostic-only.** 176 + 144 + 32 + 32 + 80 = 464, plus 64 for the cyclic callback, is reproducible from *production* `.su` records on the newline console path. It is still a path sum, not a bound.
- **1,024 B is confirmed exactly** (32+64+320+448+96+32+32) with each hop decoded in `bf36cf9e…`; the 992 B success variant is also confirmed (`sunxi_mmc_send_cmd_legacy` polls `get_timer` independently of `mmc_update_clk`).
- **New: a 1,040 B conditional path exists** (`set_ios` → `set_mod_clk` → `printf` → newline `schedule` → cyclic callback). It exceeds 1,024 B by 16 B and must be listed as a conditional error/log path, not as a global maximum.
- **MMC-only bounds** (1,104 B `__mmc_switch`/`mmc_poll_for_busy`, 1,184 B `mmc_set_card_speed`) must stay out of the SD path but are relevant if the boot device ever changes to eMMC.
- **`mmc_startup_v4` exclusion is now proven** by the pre-prologue branch at `0x27ce8` → `0x27f2c`.
- **`dram_panic` must not be summed as a panic frame**: it is a 0-frame context restore; MCTL failures unwind rather than nest.
- **Neither 1,024 B nor any number here is the global maximum.** There is no stack lower bound, no silicon high-water mark and no complete indirect-target closure; the global stack gate stays open.

## 7. Evidence locations

- `spl-direct/evidence.txt` (CI-generated sizes and SHA-256), `spl-direct/audit.json`, `spl-direct/entry-console-audit.json`, `spl-direct/build-inputs.json`
- `spl-direct/u-boot-2026.10/spl/u-boot-spl` — `.text` `0x20060`, `.rodata` `0x2a248`, `.data` `0x2b110`
- ops/device tables: `sunxi_mmc_ops` `0x2a278`; `serial_device` `0x2b1a8`; `printf` callback `0x2640c`
- `.su`: `spl-direct/u-boot-2026.10/spl/**` (111 files); `stack-usage-files.txt`
- key call sites: `0x20534`, `0x234c0`, `0x236d4`, `0x23750`, `0x23968`, `0x23cb0`, `0x24190`, `0x24198`, `0x241b0`, `0x26934`, `0x2648c`, `0x25450`, `0x2a094`, `0x285f4`, `0x28c60`, `0x29594`, `0x296b8`, `0x296e4`, `0x29af8`, `0x2960c`

Audit performed at base commit `808df21860974d8a7b4370356bf7faffd5734150` of `porting/linkslot-1.0.45-feasibility`.
