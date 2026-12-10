# P1 P4 global watchdog-deadline contract — 2026-12-10

## Status

The global deadline callback and fail-closed loader checks are now implemented and host-tested, but no runtime qualification is claimed. The entry sample is captured after private stack/VBAR setup and before UART diagnostics/BSS clear, passed through the A32 ABI, and emitted as a raw entry-to-open tick delta. CNTFRQ is read and sanity-checked; the backend rejects invalid or stagnant timer state. MMC/SD waits, PIO, FAT boundaries, CRC chunks and final jump all consult the shared predicate. The software abort threshold remains provisional; end-to-end shim latency and watchdog margin are **not hardware-qualified**.

The direct-SPL handoff currently reloads the watchdog immediately before ERET. H616-family reference semantics and prior RG34XX P0 captures indicate a nominal 16-second whole-system watchdog window, but the exact H700 TRM semantics are still not available. The proposed software deadline is therefore a conservative abort policy, not proof that the silicon watchdog cannot expire earlier.

## Required contract

1. **Start at the earliest shim instruction.** Capture the 64-bit architectural counter at the earliest safe point in `h700_shim_reset`: after private stack setup, SCTLR M/C clearing and installation of the shim's own VBAR, but before the first diagnostic UART poll and BSS clear. Preserve it in r4/r5 and pass it to `h700_shim_main(uint64_t entry_ticks)`. The timestamp handoff is implemented; the deadline is not. Do not start the budget in `h700_shim_platform_open()`.
2. **Use a verified counter frequency.** Read CNTFRQ through the architectural register, validate it as non-zero and within a documented plausible range, and confirm that CNTPCT advances. The current hard-coded `H700_SHIM_CNTFRQ_HZ=24000000` is an assumption, not a runtime frequency readback. The 24 MHz HOSC used by the MMC clock tree is not by itself proof of CNTFRQ.
3. **Fail closed on timer faults.** A zero/invalid frequency, inaccessible/stalled counter, or detected loss of monotonic progress must make the deadline predicate return expired. Do not let the NOP fallback authorize a payload jump. The existing fallback may remain solely to let legacy per-operation timeout code unwind, but a timer-fault latch must independently force abort.
4. **One global elapsed-time budget.** Use unsigned counter subtraction so counter wrap is handled: `elapsed_ticks = now - entry_ticks`. A provisional 14-second software abort threshold is measured from the shim entry sample. It is not a proven 2-second watchdog margin: SPL reloads the watchdog before ERET, and the interval from that reload to the shim sample is not measured. Keep the threshold explicitly provisional until H700 watchdog semantics and current-image timing are independently corroborated. Do not claim 14 seconds is a proven worst-case bound.
5. **Check every phase and wait loop.** The same deadline predicate must be checked:
   - before and after UART diagnostic output (UART remains best-effort and bounded);
   - during SD controller reset, command completion, OCR negotiation, card-busy waits and clock-update loops;
   - during PIO FIFO drain, command/data completion and recovery;
   - before/after CCU/pin setup and each SD/FAT operation;
   - during FAT cluster/directory traversal and each block-read request;
   - before/after every payload source read and between CRC/copy chunks;
   - immediately before the final jump.
6. **No jump after expiry.** Any phase expiry or timer fault returns a distinct timeout/fault result to the caller. The loader must not invoke `target->jump` if the deadline is expired, including the boundary between final CRC success and jump.
7. **No watchdog-feed workaround.** Do not add a shim watchdog reload. The intended product payload V4 service loop remains the first feed owner. A future feed change requires a separate design/review because it changes the handoff contract.

## Interface shape to implement

- Extend `struct sunxi_mmc_io` with an optional `int (*deadline_expired)(void *context)` callback. Existing host fixtures with a NULL callback retain their current behavior; the P4 backend supplies the callback.
- Check the callback inside every polling loop in `sunxi_sd_card_init.c`, `sunxi_mmc_clock.c`, and `sunxi_mmc_pio_read.c`. Map expiry to the existing timeout result (or add a distinct deadline result if callers need to distinguish it); do not spin until the local timeout after the global deadline.
- Expose a small P4 deadline predicate to the payload loader. The pure host loader must keep a weak default returning “not expired”; the real shim backend overrides it. Check before and after `read_at`, on each 4 KiB payload chunk, after CRC, and immediately before `target->jump`.
- The FAT/block adapter must check the deadline before starting a block transfer and after it returns. FAT traversal loops must either call the same predicate or be demonstrably bounded tightly enough that one iteration cannot consume the remaining budget. A bounded cluster count alone is not a time bound.
- Keep diagnostics best-effort: diagnostic output cannot hold the deadline path indefinitely or convert a timer fault into permission to continue.

## Required host validation

1. MMC callback NULL preserves existing clock, SD identify and PIO tests.
2. A callback that expires immediately aborts each MMC wait path without exhausting its local timeout.
3. A callback that expires during FIFO drain/recovery returns failure and does not report a successful sector read.
4. Loader expiry before header read, after header read, between payload chunks, after CRC and immediately before jump never calls the jump callback.
5. Timer initialization rejects zero frequency and a non-advancing counter; timer-fault state always reports expired even if the legacy software delay accumulator advances.
6. Entry timestamp is passed correctly through the A32 AAPCS boundary and is not clobbered by the early UART helpers; verify assembly/disassembly and a host/model ABI test where feasible.
7. Build the exact BL33 + payload variants, inspect final slot usage and ensure the existing memory-layout manifest remains unapproved.

## Measurement and evidence boundary

- Instrument a single entry-to-jump elapsed counter, while retaining sub-phase counters for diagnosis. The existing `SHIM_LOAD_COUNTS` is not a substitute: it begins at the loader's first `read_at` and excludes SD identify, FAT mount/open, diagnostic opens/reads and earlier shim work.
- Host tests prove callback propagation and fail-closed control flow, not H700 counter frequency, timer availability, real MMC latency, or the 16-second silicon margin.
- A later authorized device capture is needed to measure current-image entry-to-payload-service time. Until then, the watchdog timing gate stays open.

## Explicitly unchanged gates

`H700_MEMORY_LAYOUT_APPROVED=false`; candidate remains ineligible, not hardware-qualified and not bootable/installable; payload execution remains unauthorized; DMA remains disabled; no SRAM-C paint/canary, allocator expansion, firmware write, TF write, new watchdog feed, or unapproved MMIO is authorized by this design.


## Partial implementation record

The entry timestamp handoff is implemented in `h700_shim_start.S`, `h700_shim_main.c` and `h700_shim_sd_backend.c`. The sample is taken only after a private stack and VBAR are installed, so it excludes those first prologue instructions but includes later diagnostics and BSS clear. The backend emits `SHIM_ENTRY_TO_OPEN_TICKS` as raw ticks; no conversion to seconds is valid until CNTFRQ is read and validated. The second-stage build-split workflow passed at commit `8aaabbc5b04a8face9d2da39031acaee6fec6a9e`, with 784 bytes of BL33 slot headroom. This validates compile/link and slot containment only. The remaining compile/Unicorn and host-regression workflows are separate; no global deadline or runtime qualification is claimed.


## CNTFRQ implementation and size headroom update

The P4 backend now reads CNTFRQ via AArch32 MRC, validates 1–100 MHz and counter advancement, and uses the read frequency for timeout-clock conversion. CNTPCT stall during delay latches `g_timer_valid=0`; that latch is not yet connected to a global fail-closed deadline. The BL33 build now applies `-Oz -flto` to its C units while compiling the freestanding ABI helper object with `-fno-lto` to preserve generated-call exports. Build-split #43 passed at `2ef674defd37c27baa2e1c3b7709cb6f36ed2517`: 30,976/32,768 B used, 1,792 B headroom. Compile/Unicorn entry checks and payload binding passed; storage host regression was still running at note time. No end-to-end deadline or hardware qualification is claimed.


## Implementation and CI update — 2026-12-10

The implementation now includes the entry counter handoff, CNTFRQ sanity validation, a 65,536-consecutive-stagnant-check timer fault latch, and a 14-second provisional abort budget. The shared predicate is wired through SD identification, MMC clock update, PIO waits/recovery, P4 setup/FAT boundaries, payload reads, CRC chunks and the final jump. The NOP delay fallback remains only for legacy timeout unwinding; once timer validity is lost, the shared predicate returns expired.

Host tests now cover immediate abort in MMC clock/SD/PIO paths and loader expiry before reads/after payload read, with no jump. Dedicated host workflow #7 passed; AArch32/AArch64 compile + Unicorn and full storage-host regression #1102 passed; second-stage #65 passed with 31,960/32,768 B BL33 use (808 B remaining), payload 7,840 B. Payload binding, minimal LK, MMC FAT and FAT32 4 MiB fixture workflows also passed.

**Watchdog limitation:** the 14-second value is an abort threshold from the shim sample, not a guaranteed margin against the whole-system watchdog. The SPL reload occurs before ERET; the pre-shim interval is not measured. H700 watchdog semantics and current-image entry-to-payload time remain unqualified. No device timing test, watchdog feed, TF write, SRAM-C operation, DMA enablement or payload execution is authorized by this change.


## Timer state-machine extraction and host tests

The policy logic now lives in `h700_shim_deadline.h`, shared by the P4 backend and a native host test. It covers the CNTFRQ 1–100 MHz sanity range, non-advancing initialization, exact deadline boundary, 64-bit unsigned wrap, a 65,536-sample stagnant-counter latch and permanent fail-closed state. Dedicated workflow #13 / run `48451650947` passed timer-state tests plus payload, MMC clock, SD identify and PIO abort regressions. AArch32/AArch64 compile + Unicorn + full storage-host regression #1109 / run `48451650830`, second-stage #72 / run `48451650861`, payload binding #76 / run `48451650781` and minimal LK #283 / run `48451650784` passed. BL33 now uses 31,992/32,768 B (776 B remaining); payload 7,840 B. No hardware timing qualification follows.


## FAT duplicate-open removal and final BL33 map

The platform backend previously called `fat_open()` once for diagnostic status and then called `h700_shim_fat_source_open()`, which called `fat_open()` again. The redundant first directory walk is removed; the production adapter now performs the only open and existing raw-open diagnostics are populated from `fat_ro_open_rc` and the resulting file size. This reduces pre-loader work without changing the file path or block protocol.

Second-stage #76 / run `48453128183` passed and produced the `h700-bl33-size-map` artifact. BL33 use is 31,920/32,768 B (848 B headroom); section sizes are .text 15,140 B, .rodata 1,696 B, .data 12 B, .bss 1,984 B, and stack 8,960 B. Largest relevant symbols: `h700_shim_main` 0x15e8, `fat_readdir` 0x5a8, `read_blocks_common` 0x494, `fat_read` 0x32c. The directory routines remain necessary for the production `fat_open()` path. Global deadline host #15 / run `48453599771` passes the final CRC-to-jump expiry test; no hardware timing qualification follows.
