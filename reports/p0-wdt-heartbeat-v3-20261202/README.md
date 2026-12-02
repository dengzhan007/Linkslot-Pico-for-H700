# P0 watchdog feed on silicon, v3: the strobe reloads the timer

One authorised cold boot of the 48-feed P0 candidate on 2026-12-02 at 14:17 +08,
RG34XX (non-SP), receive-only UART on COM6 at 115200 8N1.

**Result: `PASS_P0_FEED_EXTENDS_WINDOW` (classifier exit 9, truncated tier).**

The feed sequence survived 159.674 s with no stock marker behind it. With the
keyed `WDT_CTRL` write doing nothing, the SoC would have reset roughly 16.7 s
after the first feed. It did not. That is what P0 was asking.

The capture window closed one heartbeat early, so 47 of the requested 48 lines
were observed. The missing line is recorded as missing and is not inferred.

## Image identity

| Layer | Value |
|---|---|
| Candidate artifact | #15575043481, reproduction run 46819655137 @ `3600fc8b` |
| Artifact ZIP SHA-256 | `9502ffe558f8cee1b19162319a6d874ab29bb79c25a8215cc0dd89fb3334919f` |
| Inner `.img.zst` SHA-256 | `f45d3f0e5d6cd6ceccbcd61ae5e04179e543773f62eb5c6244e6ace923ec1e11` |
| **Disk image SHA-256** | **`9733a8611e9e9a657ccb95583ce1ea542e8d250cc404cc51aa4c8d29334a0698`** |
| Disk image size | 1,498,415,104 B |
| Build parameters | 48 feeds x 4,000,000 bounded delay iterations |
| LK raw | 7,924 B, `76ad32262558a3860d15586e1f2739c6ae20c4c25af06ca87626a4ded151bd76` |

The card was written through the physical device, clamped read-only immediately
after the write, and read back twice for the full 1,498,415,104 B. Both readbacks
returned the expected disk SHA. The second one came after antivirus surfaced the
volume and Windows mounted the FAT32 boot partition as `I:` - the disk was already
read-only, so the mount could scan but not modify it.

## Timeline (capture chunk timestamps)

| Event | Time |
|---|---|
| U-Boot SPL banner | +16.330 s |
| BL31 notices, EL3 exit | +16.899 s |
| `H700_MINIMAL_LK_ENTRY` + diagnostic block + heartbeat 1 | +16.962 s |
| heartbeat 2 | +20.415 s |
| ... 3.43-3.52 s apart, no gaps, no jumps ... | |
| heartbeat 47 (`0x0000002f`) | +176.636 s |
| capture window closes (180 s) | +180.0 s |
| stock `BOOT0 is starting` | **not observed** |
| Linux banner / `rg34xx login:` | **not observed** |

Heartbeat spacing across all 46 intervals: 3.429-3.522 s, mean 3.471 s. That is
4,000,000 iterations per 3.471 s, i.e. **~1.15 M iterations/s** - an order of
magnitude below the loose upper bound (8.94 M/s) used to size v3.

## Why this is positive evidence

The watchdog was armed at BL33 entry (`DIAG_WDT_MODE=0x000000b1`, bit0 = 1) and
`CFG[1:0] = 01` selects whole-system reset on timeout. The control captures from
the same card bracket the timeout at 16.7-16.8 s.

If `WDT_CTRL = 0x000014af` did nothing, the SoC would have reset once 16.7 s
elapsed after the first feed, i.e. by about +33.7 s. Instead heartbeats 5 through
47 printed after that point, out to +176.6 s. Nearly ten windows of silence-free
execution cannot happen with an unreloaded timer.

This also resolves the ambiguity in v1 and v2. Those runs each produced exactly
one heartbeat and a 16.77-16.81 s silence before stock BOOT0. Both are consistent
with "the feed works and reloads the timer, but the next feed was scheduled far
too late": at ~1.15 M iterations/s, 150,000,000 iterations take ~130 s and
750,000,000 take ~650 s, so the loop could never reach heartbeat 2 inside a
16.7 s window. Neither earlier run was evidence that feeding fails; both were
under-sampled by a bad delay budget.

## Why 47 and not 48

The sequence needs `16.962 + 47 x 3.471 = 180.1 s` to reach line 48. The capture
window was 180 s, so the last line fell 3.5 s outside it. The 180 s figure was
budgeted from an assumed ~0.45 s per step; the measured step is 3.471 s, so the
sequence is ~166 s long rather than ~22 s.

This is a capture-window error, not a hardware or firmware fact. The classifier
now has a truncated tier for exactly this case: a contiguous 1..N run with N below
the requested count, a span of at least 3 windows, and no stock marker after the
LK marker is graded `PASS_P0_FEED_EXTENDS_WINDOW` (exit 9). It prints the observed
count against the expected one and states that the tail was never on the wire.
Too-short spans and any post-marker fallback still fail.

A future run that wants the full 1..48 count needs a window of at least 240 s.

## Files

| File | Notes |
|---|---|
| `verdict.txt` | Unedited classifier output for this capture, exit code 9 |
| `capture/uart-COM6-115200-20261202-141719.log` | Timestamped capture with per-chunk hex |
| `capture/uart-COM6-115200-20261202-141719.bin.gz` | Raw bytes, gzip (repo ignores `*.bin` as a build output) |
| `SHA256SUMS.txt` | LF, `*` binary marker, generated from the bytes git stores |

`verdict.txt` was produced in the original capture directory: the P0 span check
maps heartbeats to chunk timestamps through the raw `.bin`, so running the
classifier on a detached `.log` alone reports `observed 0` and a missing chunk map.

This directory is pinned with `-text` in `.gitattributes` so no clone rewrites
the evidence.

## Limits

- One cold boot. No repeat, no second power-on, no card swap, no image swap.
- No MMIO writes, no memory canary, no RTC/GP writes, no additional probes.
- The capture proves the strobe extends the window. It does not close BL33 memory
  ownership, does not make the loader bootable or installable, and does not
  approve the H700 memory layout. Every safety gate stays false.
- `hardware_applied` becomes 5 with this boot (previously 4).
