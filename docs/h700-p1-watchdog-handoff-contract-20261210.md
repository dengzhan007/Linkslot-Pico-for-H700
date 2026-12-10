# H700 P1 — direct-SPL watchdog handoff contract (2026-12-10)

## Scope and verdict

Host-only source/build-pipeline audit of the exact direct-SPL build recipe and the P4 BL33/payload source. No device access, MMIO, card write, firmware change, payload execution, or watchdog operation was performed.

**Finding:** the current direct-SPL build explicitly configures a whole-system watchdog before normal SPL initialization, reloads it immediately before the EL3-to-Non-secure-EL1 handoff, and relies on the second-stage payload's service loop to keep it alive. The intermediate BL33 shim does not contain a watchdog feed. Its complete SD/FAT/load/CRC path therefore has to finish before the configured watchdog expires.

## 1. Build identity and early watchdog setup

The production workflow `.github/workflows/h700-spl-direct-build.yml` pins BaseOS-MultiFrontend commit `cbe253a43f46cf551cc9a6c79a84015bde3686cf` and U-Boot v2026.10 archive SHA-256 `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`. It invokes `scripts/build-h700-spl-direct.py`, which loads that pinned checkout's `experiments/h700-boot-speed/spl/build-early-mmc.py` and calls its builder with `dram=True`, a TOC package, and neither persistent nor raw-capsule mode.

In that builder's ordinary (non-persistent, non-raw) branch, it inserts the following at the beginning of U-Boot `board_init_f()`, before BSS clearing, `spl_early_init()`, and the call into `baseos_early_mmc()`:

```c
writel(1,      (void *)0x030090b4);
writel(0xb1,   (void *)0x030090b8);
writel(0x14af, (void *)0x030090b0);
```

This is not inferred from a generic upstream build: the exact builder is imported and executed by the project's direct-SPL build driver, and the workflow pins its source commit.

## 2. Register interpretation (H616-family reference)

The Linux H616 device tree identifies the watchdog block at `0x030090a0`, size `0x20`, compatible with `allwinner,sun50i-h616-wdt` / `allwinner,sun6i-a31-wdt`. The H616 User Manual register list identifies:

| Address | Register | Meaning |
|---|---|---|
| `0x030090b0` | WDOG_CTRL | keyed restart strobe |
| `0x030090b4` | WDOG_CFG | reset destination |
| `0x030090b8` | WDOG_MODE | interval and enable |

The manual's programming example sets CFG=1 for whole-system reset, sets MODE interval, enables bit 0, and reloads by writing `(0xA57 << 1) | 1` to CTRL. The direct-SPL literal `0x14af` is exactly `(0xA57 << 1) | 1`.

The MODE literal `0xb1` sets interval code `0xb` and enable bit 0. The H616 manual maps interval code `0xb` to 512,000 watchdog clock cycles; the watchdog clock is OSC24M/750 = 32 kHz, giving 16 seconds. Thus the intended H616-reference configuration is a **16-second whole-system-reset watchdog**, not a 16-second interrupt-only timer.

**Applicability and silicon corroboration:** the project's H700 U-Boot target inherits the H616-family platform implementation, and the Linux H616-family DTS corroborates the block address/compatible. An H700 RG34XX silicon capture already exists in reports/p0-wdt-heartbeat-20261202/ and its v2/v3 follow-ups: the diagnostic BL33 readback reported CTRL=0, CFG=1, MODE=0xb1. The v1/v2 no-effective-feed cases reset after 16.806/16.774 s; v3 issued the same keyed CTRL=0x14af strobe 47 times and remained alive for 159.674 s without stock fallback. This directly corroborates the register roles and reload behavior on the target silicon, although it is an earlier P0 image, not the current direct-SPL build. A H700-specific TRM/chapter remains unavailable.

## 3. Handoff-time reload

The direct patcher `scripts/patch-h700-spl-direct.py` inserts, after the successful `u-boot` TOC item check and `baseos_checkpoint(card, 34)`, but before `baseos_direct_handoff(0x4a000000, 0x4a001000)`:

```c
writel(0x14af, (void *)0x030090b0);
baseos_direct_handoff(...);
```

The EL3 stub then writes VBAR_EL1, SCR_EL3=0x31, SPSR_EL3=0x1d3, ELR_EL3, barriers, and ERET. The watchdog write is therefore a separate MMIO side effect in the C handoff caller, not part of the EL3 assembly stub. It reloads the already configured watchdog immediately before leaving SPL.

## 4. BL33 shim gap and second-stage feed

- The P4 shim entry `h700_shim_start.S`, `h700_shim_main.c`, loader `h700_shim_payload.c`, and SD/FAT backend do not contain a watchdog reload. The backend mounts FAT32, opens `lk-payload.bin`, reads it into `[0x50000000,0x50200000)`, validates header and payload CRC, then jumps.
- The `--payload` variant of `scripts/build-h700-shim-image.sh` explicitly links `h700_payload_demo_main.c`, `h700_service.c`, `h700_payload_wdt.c`, and UART support.
- The payload V4 main loop calls `h700_service_step()` continuously. That calls `h700_service_poll_wdt()`, which writes `H700_WDT_RELOAD=0x14af` whenever the counter has advanced by `CNTFRQ/2`, i.e. nominally every 0.5 seconds. It emits a 30-second heartbeat and a five-minute marker. This is the active product-loop feed path; `h700_payload_wdt_run()` is a separate tested helper and should not be confused with the service-loop mechanism.

## 5. Lifecycle and remaining proof

| Phase | Watchdog action | Evidence / remaining question |
|---|---|---|
| SPL `board_init_f` entry | CFG=1, MODE=0xb1, CTRL=0x14af | exact build-script injection; H616 reference says 16 s whole-system reset |
| TOC read / DRAM init / item copy | no periodic reload found in the examined early-mmc/vendor-handoff path | whether total time always stays below 16 s is not bounded by current evidence |
| Immediately before ERET | CTRL=0x14af reload | direct patch insertion is statically verified; same strobe is silicon-validated by P0 v3 (different image) |
| P4 shim SD/FAT/CRC load | no reload found | must complete before watchdog expires; worst-case bound not established |
| Payload V4 main loop | reload at >=0.5 s intervals | source integration and build script are explicit; silicon timing/readback remains unobserved |

This creates a narrow but real timing contract: after the pre-ERET kick, the shim must reach the payload service loop before the 16-second watchdog deadline. The current source/host stack audits do not prove a worst-case upper bound for SD/FAT mount, file read, CRC, and jump below 16 seconds. Do not infer a reset occurred; no runtime watchdog capture is present.

## 6. Host-only timing-bound audit (2026-12-10)

**Verdict: no defensible end-to-end upper bound below 16 s can be derived from the current source.** Several wait paths are not globally deadline-bounded, and the existing load meter starts too late to represent shim-entry-to-payload time.

### 6.1 UART waits: bounded after the source fix

- The first UART0 TX-ready poll in `platform/h700/boot/shim/h700_shim_start.S` now has a 65,535-iteration limit. If TX is not ready, the entry marker is skipped and execution continues to stack setup; it no longer blocks before C.
- `h700_shim_early_putc` uses the same finite 65,535-iteration best-effort policy and drops a byte on timeout. The C `h700_uart0_putc_inherited()` helper already had a 100,000-iteration poll limit.
- These are instruction-count bounds, not calibrated wall-clock bounds. They remove the infinite UART-ready loops but do not by themselves prove a watchdog margin.

### 6.2 CNTPCT wait: bounded fallback after the source fix

- `sd_time_init()` still samples CNTPCT and uses a finite 200,000-NOP probe to select the initial mode.
- `sd_delay_us()` now caps each CNTPCT wait at 65,536 counter polls. If the counter does not reach the requested delta, it switches permanently to the software fallback and seeds the fallback microsecond epoch from the last CNTPCT value (`CNTPCT / 24`) so `time_ms()` does not jump backwards when the mode changes.
- The fallback delay is still a fixed NOP loop (`microseconds * 12 + 12`). It is finite for the current small MMC delay arguments and allows timeout loops to make progress while the CPU continues executing, but it is not calibrated to wall time. A stopped counter therefore no longer creates an infinite `sd_delay_us()` loop, but it still does not provide a formal 16-second deadline or a proven worst-case duration.

### 6.3 Per-operation timeouts are not a boot deadline

- SD identify uses 100 ms controller-reset, 500 ms command, 3,000 ms OCR and 2,000 ms card-busy timeout parameters; clock-update calls use 100 ms. OCR timeout is checked after a CMD55/ACMD41 pair, each command having its own 500 ms timeout, so the 3,000 ms OCR value is not a strict total wall-clock cap.
- The PIO reader uses 500 ms FIFO, 500 ms command, 2,000 ms data and 500 ms recovery timeout values. The default `SHIM_FAT_MULTIBLOCK_SECTORS=1` means one CMD17 transfer per sector. These are local operation limits, not a single deadline covering all sector reads, FAT traversal, CRC and jump.
- The FAT directory walker caps cluster-chain hops against `total_clusters`, GPT entry arrays are capped at 128 entries, and the payload loader bounds the destination to the 2 MiB window and reads in 64 KiB chunks. Those finite structural limits do not establish a time bound because each underlying block read has only local timeout handling and the time source itself is not fail-safe.

### 6.4 Existing load meter omits material work

`shim_counted_read_at()` starts `g_meter` only on the loader's first `read_at`. Before that point, `h700_shim_platform_open()` has already performed SD identification, clock setup, block-device setup, FAT mount, a diagnostic `fat_open()`, then `h700_shim_fat_source_open()` (which opens the file again), an independent FAT-entry sector read, and an additional 64-byte header read. The loader subsequently reads the header again and performs header/payload CRC. Consequently `SHIM_LOAD_COUNTS` measures only the loader read/CRC interval; it excludes shim entry/UART, SD identify, mount, both file-open paths and pre-loader probes.

### 6.5 Required evidence to close the timing contract

A valid closure needs one of:
1. a source-level global deadline propagated through UART, SD identify, clock update, FAT mount/open, every block read, CRC and jump, with a monotonic timer whose failure mode is bounded; or
2. a measured current-image end-to-end timing capture with timer monotonicity and watchdog margin established under worst-case supported card/read conditions, plus an explicit product payload-size ceiling.

The current source has neither. The 3,912-byte demo artifact and loader-only meter are not substitutes for a complete-path worst-case measurement. Do not claim the path fits 16 s, do not infer a watchdog reset, and do not add reload writes as a workaround without separate review and authorization.

## 7. P1 disposition

- This finding classifies the existing MMIO write; it does not add or execute any register write.
- Existing P0 v1/v2/v3 silicon reports establish a ~16.8 s timeout window and prove that the keyed 0x14af strobe extends the watchdog window on RG34XX. They do not measure the current direct-SPL pre-ERET duration or the current P4 shim-to-payload duration.
- It does not alter the DRAM memory-owner map or prove SRAM-C, SPC, SMC, cache, or DMA state.
- Before a product release, retain the watchdog policy only with a measured/defensible shim-to-payload time bound and a verified payload feed path. If the shim can exceed the deadline, any watchdog-feed change is a separate hardware-register behavior change requiring source review and explicit authorization; do not silently add writes.
- Current gates remain closed: `memory_layout_approved=false`, candidate ineligible, hardware not qualified, not bootable/installable, payload execution unauthorized.

## Sources

- Project build: `.github/workflows/h700-spl-direct-build.yml`, `scripts/build-h700-spl-direct.py`, `scripts/patch-h700-spl-direct.py`.
- Pinned builder: [BaseOS-MultiFrontend build-early-mmc.py at cbe253a](https://github.com/dengzhan007/BaseOS-MultiFrontend/blob/cbe253a43f46cf551cc9a6c79a84015bde3686cf/experiments/h700-boot-speed/spl/build-early-mmc.py).
- Pinned early MMC source: [early-mmc.c at cbe253a](https://github.com/dengzhan007/BaseOS-MultiFrontend/blob/cbe253a43f46cf551cc9a6c79a84015bde3686cf/experiments/h700-boot-speed/spl/early-mmc.c).
- H616 watchdog block in Linux DTS: [sun50i-h616.dtsi](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/allwinner/sun50i-h616.dtsi).
- H616 User Manual v1.0, §§3.6.4.3, 3.6.5, 3.6.6.11–13, pp.141, 145–146: [PDF](https://linux-sunxi.org/images/2/24/H616_User_Manual_V1.0_cleaned.pdf#page=146).
- RG34XX silicon corroboration: reports/p0-wdt-heartbeat-20261202/, reports/p0-wdt-heartbeat-v2-20261202/, reports/p0-wdt-heartbeat-v3-20261202/ on the reports branch.

### 6.6 Build validation of the bounded-wait source

The second-stage workflow run [48439524280](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48439524280), checked out at source commit `b63de4195d13a6b9b9d6340ca113560d627df44a`, passed both `manifest-unit` and `build-split`. The exact BL33 build reported `_end=0x4a007c98`, slot use 31,896 / 32,768 bytes (872 bytes remaining); the second-stage payload linked separately at `0x50000000`. The combined manifest explicitly retains `memory_layout_approved=false`. This validates compilation/linking and slot containment for the bounded-wait source; it does not validate UART behavior, timer monotonicity, silicon execution, the 16-second watchdog margin, or memory ownership.
