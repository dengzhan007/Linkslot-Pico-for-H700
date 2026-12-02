# RG34XX H700 P0 watchdog one-shot hardware run (v2) — 2026-12-02 13:25

This report archives the **second** hardware execution of the P0 watchdog-feed variant. The
run was authorised exactly once, for one cold boot, on whole-card SHA-256 `0279d25d…`. It is
the follow-up to `reports/p0-wdt-heartbeat-20261202/`, which produced one heartbeat out of
eight.

**Outcome: the same one-heartbeat result, but this time it also measures the loop rate.**

The intent of v2 was to fix the first run's design flaw by keeping one step inside the capsule
window. It did not: `H700_WDT_HEARTBEAT=0x00000001` printed at `+26.724 s`, the SoC then went
silent for 16.774 s and reset into the stock BOOT0 chain. Seven heartbeats are again missing.
Verdict `FAIL_P0_HEARTBEAT_SEQUENCE` (classifier exit 8), boot verdict
`PASS_WITH_FALLBACK_BOOT`.

Because the loop already feeds **before** reporting (`feed → heartbeat → delay`), a step that
never returns within 16.774 s is a direct measurement of the delay, and therefore of the loop
rate. That is the one thing v2 adds to v1's evidence.

## Result

| Question | Answer |
| --- | --- |
| Did the candidate enter BL33 and write UART0? | Yes — marker plus the whole diagnostic block, `H700_DIAG_END` included |
| How many heartbeats printed? | **1 of 8** (`H700_WDT_HEARTBEAT=0x00000001`) |
| Was the sequence value correct? | Yes — `0x00000001`, but the sequence stops there |
| Any feed error reported? | No — `H700_WDT_P0_FEED_ERROR` never appeared |
| Did the stock chain come back? | Yes — `HELLO! BOOT0` at +43.498 s, `rg34xx login:` at +50.995 s |
| Is one step (150,000,000 iterations) shorter than the watchdog window? | **No.** Heartbeat 2 never appeared, so one step is ≥ 16.774 s |
| Implied loop rate | **≤ 8.94 M iterations/s** (150,000,000 / 16.774 s) |

## Why v2 failed — and why it is not evidence against the feed

v1 printed the heartbeat first, then fed, then delayed 750,000,000 iterations. Its author
measured that delay as "≥ 16.79 s" and derived a rate of ~44.7 M iterations/s from it. **That
was a lower bound inverted into a rate.** Sizing v2 at 150,000,000 iterations from that number
should have given ~3.4 s per step; the silicon says ≥ 16.774 s, i.e. at most 8.94 M
iterations/s.

So v2 reproduced v1 exactly:

| Version | Parameters | Heartbeats | heartbeat → fallback |
| --- | --- | ---: | ---: |
| v1 (10:37) | 8 × 750,000,000 | 1 | 16.806 s |
| v2 (13:25) | 8 × 150,000,000 | 1 | 16.774 s |

Both captures are therefore still **indistinguishable** between "the strobe reloads the timer
and it expires ~16.7 s later" and "the strobe does nothing and the capsule-armed timer expires".
Nothing in this capture says the feed primitive is wrong — it says the delay was mis-sized
twice.

## What this capture cannot decide

- Whether `CTRL = 0x000014af` reloads the watchdog. One heartbeat inside a full window cannot
  separate the two explanations above.
- Any inter-heartbeat spacing, or the shape of the delay, since only one heartbeat exists.
- Whether the feed path runs more than once in a boot. It ran once and then the SoC reset.

Separating them requires a sequence that is observable **inside** the window and still spans
it. The v3 parameters derived from the bound above are 48 feeds × 4,000,000 iterations
(≤ 0.45 s per step, ≥ 21.6 s total). That is a new build and a new authorisation; nothing in
this report authorises it.

## Provenance

- Image (authorised object): whole-card SHA-256
  `0279d25daabcc19edfae0de511bf0c3955999d29141e466035a1c792faa22003`, 1,498,415,104 B
- Artifact inner `.img.zst`: 93,875,893 B, `3c26436c8a70cca544cf44eb3155a1f90fe6f1f2577b7f2face7924f04e1c0a0`
  (`zstd -t` clean, decompresses to the whole-card image above)
- Artifact ZIP: `9756367c7f92975a26ba99ae0935269faa6a2d8a5c7181e219318e7d9494aa36`
  — three different hashes, three different purposes; the ZIP hash is not the image hash
- P0 LK raw: 7,924 B, `933c1057bee83753682df63a6c355fa387334ceac68218eac42f6c60f7cc7f5b`
- P0 parameters: feed count 8, bounded delay 150,000,000 CPU iterations (an iteration count,
  not seconds)
- Capsule `344cbfc11cd9baa5aba0aa0fbed4548dbb1dcbe239829838c50e8cf5c81cff0e`,
  firmware `fe3603d69272a1d7a956cf8a688c9ad024835f952cf165780e05c673684daa36`
- Built by workflow **H700 P0 watchdog native SPL capsule reproduction**, run
  [#46800952488](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46800952488)
  at `e93c447f`, artifact `15567615837`
- Capture host: LENOVO 82MS, Windows 10 19045, USB-SERIAL CH340 on `COM6`
  (`VID_1A86&PID_7523`), 115200 8N1, no flow control, DTR/RTS deasserted
- UART wiring: `GND→P1`, `RXD→P3`, `TXD` floating (receive-only)

## Card write — what it took, recorded because it is repeatable

Target: `Disk 5`, Generic STORAGE DEVICE, 29.72 GB, USB. Whole-card readback after writing:
1,498,415,104 B, SHA-256 exactly `0279d25d…` (95.2 s, zero retries).

Two host-side effects had to be handled and both are worth knowing for the next run:

1. **GPT resize.** The image's GPT describes a 1.5 GB disk; the card is 29.72 GB. Windows
   rewrote ten bytes of LBA1 (`AlternateLBA`, `LastUsableLBA`, header CRC) to match the real
   card. No boot-path reader consults those fields — Boot0 reads fixed LBAs,
   SPL/BL31/LK do not parse GPT, and Linux only reads the primary entries — so this alone does
   not affect the test.
2. **Boot-partition contamination.** Windows mounted the FAT32 `boot` partition and wrote
   `System Volume Information` plus updated FSInfo/FAT structures. That *does* change
   boot-partition bytes, so it was reverted: the partition table was cleared with
   `diskpart clean` (removing the volumes so the physical writes would not be refused), then
   the image was rewritten data-area-first with GPT last and the disk set read-only
   immediately.

The lesson is that "I did not open the drive letter" is not a control: with automount enabled,
Windows initialises an arriving volume by itself. The next card should be written with
automount off (`mountvol /N`), the disk taken offline immediately after writing, and the
setting restored afterwards.

## Timeline (capture chunk timestamps, coarse — not a calibrated clock)

| Time | Event |
| --- | --- |
| +26.092 s | `U-Boot SPL 2026.10 (Oct 02 2026 …)` — first bytes of the run |
| +26.165 s | `DRAM: 1024 MiB` |
| +26.662 s | `NOTICE: BL3-1: v1.0(debug):f30a720` |
| +26.724 s | `Next image spsr = 0x1d3` → `H700_MINIMAL_LK_ENTRY` → diagnostic block → `H700_WDT_HEARTBEAT=0x00000001` |
| +26.724 → +43.498 s | **16.774 s of silence, zero bytes** |
| +43.498 s | `[280]HELLO! BOOT0 is starting!` — warm-reset re-entry into BOOT0 |
| +45.1 – +45.9 s | `read_calibration error` × several, then `Dram DST Success` |
| +47.690 s | `Linux version 4.9.170 …` |
| +50.995 s | `rg34xx login:` |

Total capture: 4,085 bytes in 34 chunks, last byte at +50.995 s.

## Diagnostic block

```
DIAG_CPSR=0x600001d3     DIAG_SP=0x4a003edc
DIAG_WDT_CTRL=0x00000000 DIAG_WDT_CFG=0x00000001 DIAG_WDT_MODE=0x000000b1
DIAG_DRAM0=0xfff6dfef    DIAG_SELF0=0xea000407  DIAG_SYSCFG=0x00003b02
```

`MODE.bit0 = 1` confirms the watchdog was armed at BL33 entry; `CTRL = 0` is the keyed
restart-strobe register and does not mean the watchdog is disabled; `CFG[1:0] = 01` selects
whole-system reset on timeout. `SELF0` still equals the image's first instruction word, so the
loader placed BL33 at `0x4a000000` as intended. `DRAM0` differs from the 10:37 run
(`0xfff6dfff`) in two bits — volatile DRAM contents, not a contract.

## What this does not change

- Boot ownership is still **not** established: the candidate halts, the watchdog resets, stock
  wins. Entry PASS only.
- No MMIO write other than the single keyed `CTRL` restart strobe inside the shipped binary;
  the capture host did no MMIO, no RTC/GP access, no memory canary.
- All hardware gates stay false: `bootable=false`, `installable=false`,
  `hardware_qualified=false`, `payload_execution_authorized=false`,
  `H700_MEMORY_LAYOUT_APPROVED=false`. `device_io_performed` counts this boot as the fourth
  observed cold start.

## Verification limits (recorded, not glossed over)

- The whole-card readback of `0279d25d…` was performed by the operator on the writing host
  before power-on, and it matched. The archiving host could not repeat it: the card had already
  been removed from the reader and was in the handheld.
- Capture chunk timestamps include host-side buffering and USB latency. They support ordering
  and roughly-one-window gaps only. The 16.774 s figure is a chunk gap, consistent with the
  capsule window, not a calibrated measurement of it.
- Only one heartbeat exists, so no span-based P0 check could be evaluated; the classifier
  reported the missing seven as a count failure.

## Files

| File | Bytes | Contents |
| --- | ---: | --- |
| `README.md` | this file | see `SHA256SUMS.txt` |
| `verdict.txt` | 2,384 | unedited classifier output for this capture, exit code 8 |
| `capture/uart-COM6-115200-20261202-132449.log` | 9,503 | timestamped lines plus hex heads |
| `capture/uart-COM6-115200-20261202-132449.bin.gz` | 1,758 | raw bytes, 4,085 B uncompressed, gzip'd because the repo ignores `*.bin` as a build output |

`gzip -dc capture/uart-COM6-115200-20261202-132449.bin.gz` reproduces the raw capture with
SHA-256 `1f9bef73cf137e7ecb2c6672ad6863c57cce00656903567880eed580353d3558`.
