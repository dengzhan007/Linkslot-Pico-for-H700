# RG34XX H700 P0 watchdog one-shot hardware run — 2026-12-02

This report archives the first hardware execution of the P0 watchdog-feed variant: a
diagnostic BL33 that prints `H700_WDT_HEARTBEAT=0x…` for each feed and then waits a bounded
delay before the next one. The run was authorised exactly once, for one cold boot.

**Outcome: the boot path behaved as designed, the P0 heartbeat contract did not.**
`H700_MINIMAL_LK_ENTRY` and the full diagnostic block printed, heartbeat 1 printed, then the
SoC stayed silent for 16.806 s and reset into the stock BOOT0 chain. Seven heartbeats are
missing. Verdict `FAIL_P0_HEARTBEAT_SEQUENCE` (classifier exit 8), boot verdict
`PASS_WITH_FALLBACK_BOOT`.

## Result

| Question | Answer |
| --- | --- |
| Did the candidate enter BL33 and write UART0? | Yes — marker plus the whole diagnostic block, `H700_DIAG_END` included |
| How many heartbeats printed? | **1 of 8** (`H700_WDT_HEARTBEAT=0x00000001`) |
| Was the sequence value correct? | Yes — first value is `0x00000001`, no gaps, but the sequence stops there |
| Any feed error reported? | No — `H700_WDT_P0_FEED_ERROR` never appeared |
| Did the stock chain come back? | Yes — `HELLO! BOOT0` at +33.733 s, `rg34xx login:` at +41.236 s |
| Is the delay of 750,000,000 iterations shorter than the watchdog window? | **No.** Heartbeat 2 never appeared within 16.806 s, so one delay is at least ~16.79 s |

## Provenance

- Image (authorised object): whole-card SHA-256
  `4935c4e512af62cbebc29669beef44385f61eb594eb3406bafe37b5e077121c6`, 1,498,415,104 B
- P0 LK raw: 7,924 B, `26cd79d354789efdff4cf48392ce27c31ed05c4719e72f3e66ff243ee13cce7f`
- P0 parameters: feed count 8, bounded delay 750,000,000 CPU iterations (an iteration count,
  not seconds)
- Firmware `26c823a8d1642455f2fd374db34707387398d9b7f1c14573868f5d6408bea2da`,
  capsule `5603b38683438cf091da174004fe4f5489275d7bd606ab948de5853e5bde8020`,
  generation `b32ac527b8247e2a24fb2507ec778d70dc05883486c485b3a6b112aadac30f55`
- Built by workflow **H700 UART native SPL capsule reproduction**, run
  [#46793571144](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46793571144)
  at `2984d8b5`, artifact `15562654261`
- Capture host: LENOVO 82MS, Windows 10 19045, USB-SERIAL CH340 on `COM6`
  (`VID_1A86&PID_7523`), 115200 8N1, no flow control, DTR/RTS deasserted
- UART wiring: `GND→P1`, `RXD→P3`, `TXD` floating (receive-only)

## Timeline (capture chunk timestamps, coarse — not a calibrated clock)

| Time | Event |
| --- | --- |
| +6.155 / +6.321 / +7.512 s | three pre-power-on line-noise chunks: `00`, `00`, `99 ff` — not device output |
| +16.302 s | `U-Boot SPL 2026.10 (Oct 02 2026 …)` — power-on is ~+16.2 s |
| +16.365 / +16.428 s | `DRAM:` / `1024 MiB` |
| +16.862 s | `NOTICE: BL3-1: v1.0(debug):f30a720` |
| +16.926 s | `Next image spsr = 0x1d3` → `H700_MINIMAL_LK_ENTRY` → diagnostic block → `H700_WDT_H` |
| +16.927 s | `EARTBEAT=0x00000001` (heartbeat 1 completes, split across two chunks) |
| +16.927 → +33.733 s | **16.806 s of silence, zero bytes** |
| +33.733 s | `[277]HELLO! BOOT0 is starting!` — warm-reset re-entry into BOOT0 |
| +35.9 – +36.1 s | six `read_calibration error` lines, then `training success` / `Dram DST Success` |
| +37.928 s | `Linux version 4.9.170 …` |
| +41.236 s | `rg34xx login:` |

Total capture: 4,088 bytes in 35 chunks.

## Diagnostic block

Identical to the 2026-12-02 morning run except two values that carry no meaning:

```
DIAG_CPSR=0x600001d3     DIAG_SP=0x4a003edc
DIAG_WDT_CTRL=0x00000000 DIAG_WDT_CFG=0x00000001 DIAG_WDT_MODE=0x000000b1
DIAG_DRAM0=0xfff6dfff    DIAG_SELF0=0xea000407  DIAG_SYSCFG=0x00003b02
```

`MODE.bit0 = 1` again confirms the watchdog was armed at BL33 entry, and `SELF0` still equals
the image's first instruction word, so the loader placed BL33 at `0x4a000000` as intended.
`SP` was `0x4a003cfc` in the morning run and `DRAM0` was `0xffd6dfef`; neither is a contract.

## Interpretation — deliberately narrow

The feed loop body is `emit heartbeat → write CTRL once → bounded delay`. Heartbeat 1 is
therefore always followed by the full 750,000,000-iteration delay, and heartbeat 2 only prints
after that delay returns. It did not return within 16.806 s. That gives a lower bound on the
delay of ~16.79 s, i.e. ≥ 22.4 ns per iteration (≤ 44.7 M iterations/s) on this part at this
clock and memory configuration.

What this capture **cannot** decide:

- Whether the `CTRL = 0x000014af` write actually reloads the watchdog. The fallback interval
  (16.806 s) is indistinguishable from the unfed runs (16.781 s and 16.756 s), and feed 1
  happens within a millisecond of the marker, so "feed took effect and expired 16.7 s later"
  and "feed did nothing and the capsule-armed timer expired" produce the same timeline.
- Whether the feed path is correct at all. It was never exercised twice in one boot.

The only way to separate these is to make the heartbeats observable inside the window: shrink
the per-feed delay so all eight print, then check whether the fallback moves later by roughly
the accumulated delay. That is a new build and a new authorisation; nothing in this report
authorises it.

## What this does not change

- Boot ownership is still **not** established: the candidate halts, the watchdog resets, stock
  wins. Entry PASS only.
- No MMIO write other than the single keyed `CTRL` restart strobe inside the shipped binary;
  this host did no MMIO, no RTC/GP access, no memory canary, no card write.
- All hardware gates stay false: `bootable=false`, `installable=false`,
  `hardware_qualified=false`, `device_io_performed=false`,
  `payload_execution_authorized=false`, `H700_MEMORY_LAYOUT_APPROVED=false`.

## Verification limits (recorded, not glossed over)

- The whole-card readback of `4935c4e5…` was performed by the operator before power-on. The
  archiving host could not repeat it: no removable disk was present (`Get-Disk` /
  `Win32_DiskDrive` showed only five internal NVMe/SATA disks) and no copy of the P0 image
  existed on that host. The authorisation is therefore bound to the operator's readback value.
- Capture chunk timestamps include host-side buffering and USB latency; they support ordering
  and rough gaps only. Inter-heartbeat spacing cannot be derived from this run at all, because
  there is only one heartbeat.

## Files

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `README.md` | this file | see `SHA256SUMS.txt` |
| `verdict.txt` | 2,281 | unedited classifier output for this capture |
| `capture/uart-COM6-115200-20261202-103708.log` | 9,107 | timestamped lines plus hex heads |
| `capture/uart-COM6-115200-20261202-103708.bin.gz` | 1,807 | raw bytes, 4,088 B uncompressed, gzip'd because the repo ignores `*.bin` as a build output |

`gzip -dc capture/uart-COM6-115200-20261202-103708.bin.gz` reproduces the raw capture with
SHA-256 `74d045d51779ee0de79604945551742d1c163c25a2b0f5c3e78a71c4ffe60b3b`.
