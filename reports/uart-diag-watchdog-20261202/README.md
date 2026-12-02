# RG34XX H700 diagnostic BL33 on silicon — 2026-12-02

This report archives the first capture in which the minimal LK printed its full read-only
diagnostic block, and the conclusion it settles: the 16.7 s silence after the marker is the
capsule-armed watchdog, not a fault.

## Result

| Question | Answer |
| --- | --- |
| Did the whole diagnostic block print? | Yes, `H700_DIAG_BEGIN` through `H700_DIAG_END`, nothing truncated |
| Was the watchdog armed at BL33 entry? | **Yes** — `DIAG_WDT_MODE=0x000000b1`, bit0 = 1 |
| Was the candidate loaded where expected? | Yes — `DIAG_SELF0=0xea000407` equals the image's first instruction word |
| Does the candidate own the boot? | **No** — it ends in `platform_halt()`, the watchdog resets the SoC after 16.756 s, then the stock BOOT0 chain reaches `rg34xx login:` |

Classifier verdict: `PASS_WITH_FALLBACK_BOOT` (exit 6). Entry PASS only; boot ownership is not
established.

## Provenance

- Image: `rg34xx-h700-test-candidate.img`, 1,498,415,104 B,
  SHA-256 `91e08006d9f1bd84667041b338339b7522c22ba588ad5bacf396daf5e9595e4b`
- Capsule inside it: `ea8c4eaef8045b90c6b318c216709ca0655973e44462279841dc7701556ff0ba`
- Firmware inside it: `a579cb745dcc5ffd22dc71826b03296f916a7cc9e9823ef2afa40b39113847fa`
- Diagnostic LK raw: 7,436 B, `105b8cdc063e0c96b6446b2719ccddb8ad7643019ca5c2da7aefc8058bb2ff47`
- Built by workflow **H700 UART native SPL capsule reproduction**, run `46662589734` at
  `4997b95c`, artifact `15495349421`
- Written to the TF card as a whole-disk image; read-only whole-card readback matched the image
  hash before power-on

## Capture

- Port `COM6`, 115200 8N1, no flow control, receive-only; `GND→P1`, `RXD→P3`, adapter `TXD`
  floating
- `capture/uart-COM6-115200-20261202-084704.log` — 154,737 B, timestamped lines plus hex heads
- `capture/uart-COM6-115200-20261202-084704.bin.gz` — 112,933 B of raw bytes, gzip'd to 2,756 B
  because the repo ignores `*.bin` as a build output. `gzip -dc` reproduces
  `300a4258645ab7db3761259584a24d88ccdfd613a23e2a7afbc1df378815c0b4` uncompressed; `SHA256SUMS.txt`
  lists the `.gz` file itself
- 260 chunks, first byte `+7.861 s`, last byte `+57.848 s`
- `verdict.txt` — unedited output of `tools/h700-firstboot-verdict.ps1 -LogPath`

> **Checksum history (2026-12-02):** this directory predates the `-text` pin that
> later evidence directories use. `verdict.txt` and the capture log had been
> committed with normalised LF while `SHA256SUMS.txt` kept the CRLF hashes, so
> clones that do not rewrite line endings failed three of four checks and the
> CRLF manifest could not even be parsed by `sha256sum -c`. Commit `dc42e97a`
> restores the recorded bytes and rewrites the manifest as LF with `*` markers;
> every hash is the original one and the gzip/README blobs were not touched.

## Diagnostic values

| Line | Value | Reading |
| --- | --- | --- |
| `DIAG_CPSR` | `0x600001d3` | AArch32 SVC, ARM state, I/F/A masked — the expected handoff mode |
| `DIAG_SP` | `0x4a003cfc` | stack inside the 32 KiB extent, near its top |
| `DIAG_WDT_CTRL` | `0x00000000` | restart-strobe register readback; zero does **not** mean watchdog disabled |
| `DIAG_WDT_CFG` | `0x00000001` | `WDOG_CONFIG=01`: timeout resets the whole system |
| `DIAG_WDT_MODE` | `0x000000b1` | **bit0 = 1 → enabled; bits [7:4] = 0xb → 16 s interval** |
| `DIAG_DRAM0` | `0xffd6dfef` | DRAM readable; the value carries no meaning (LK never initialised DRAM) |
| `DIAG_SELF0` | `0xea000407` | the image's own first instruction word |
| `DIAG_SYSCFG` | `0x00003b02` | the risky SYS_CFG read completed |

## Timeline

| t | Event |
| --- | --- |
| `+7.861 s` | `U-Boot SPL 2026.10 (Oct 02 2026 - 00:00:00 +0000)` |
| `+8.506 s` | BL3-1 hands off; `H700_MINIMAL_LK_ENTRY` and the whole diagnostic block in the same chunk |
| `+8.506 s` | `H700_DIAG_END`, then `platform_halt()` |
| `+25.262 s` | stock `[278]HELLO! BOOT0 is starting!` — 16.756 s after the marker |
| `+32.701 s` | `rg34xx login:` |

The gap matches the 16.739 s measured on 2026-12-01. With `DIAG_WDT_MODE` bit0 set at entry and no
feeder in `h700_minimal_boot()`, the reset is attributed to the capsule watchdog with a direct
observation rather than a period coincidence.

## Register interpretation correction (2026-12-02)

The original `DIAG_WDT_CTRL=0` reading above was previously described as a "control gate not set".
That interpretation is withdrawn: `WDOG_CTRL` is the restart-strobe register, not the watchdog
enable register. The T5 Series User Manual v1.3 §3.6.6.11 specifies key `0xA57` in bits [12:1]
and W1S restart in bit 0; the Linux sunxi watchdog driver writes
`WDT_CTRL_RELOAD = (0x0a57 << 1) | 1 = 0x000014af`. Watchdog enable is `WDOG_MODE.bit0`;
`WDOG_CFG[1:0]=01` selects whole-system reset. The Linux driver maps `WDOG_MODE[7:4]=0xb`
to 16 seconds. Sources: [Allwinner T5 Series User Manual v1.3, pp. 158–163](https://dl.linux-sunxi.org/T507/Allwinner_T5_Series_User_Manual-v1.3.pdf),
[Linux sunxi watchdog driver](https://github.com/torvalds/linux/blob/master/drivers/watchdog/sunxi_wdt.c).

This correction changes only the register interpretation. It does not add evidence of silicon
watchdog feeding: the 2026-12-02 capture performed read-only accesses, and the restart write has
not yet been executed on hardware.

## Boundaries

- One run. A second cold boot of the same card was not performed: `baseos-update` reinstalls the
  pinned loader on every stock start, so the card reverted to the pinned configuration.
- This does not prove the watchdog is the only reset source, nor that the DRAM value has meaning,
  nor that the 32 KiB loader extent is owned by BL33.
- No MMIO write, no watchdog feed, no change to the capsule, the SPL or the pinned LK.
- Not bootable, not installable, not hardware-qualified; `payload_execution_authorized=false`,
  `H700_MEMORY_LAYOUT_APPROVED=false`.
