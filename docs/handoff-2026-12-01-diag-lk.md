# Handoff: diagnostic minimal BL33 (2026-12-01 late evening)

This is a **historical snapshot** as of **2026-12-01 22:50 (+08)**. It was superseded on
2026-12-02 by [CURRENT-STATE.md](CURRENT-STATE.md), which is the sole current status source.
Keep this file only for its original diagnostic procedure and evidence trail; do not treat
its milestone summary or build instructions as current without rechecking the active branch.

## 1. Where things actually stand

Milestone A is **not closed**. The entry marker was observed, but the later 2026-12-02
diagnostic capture still ended in watchdog reset and stock fallback; slot lifetime and
repeatable cold-boot acceptance remain open. The original 2026-12-01 observations below
are historical evidence, not the current milestone verdict.

| Question | Answer | Evidence |
| --- | --- | --- |
| Does the minimal LK reach BL33 and write UART0? | Yes, observed on silicon; repeatability is not yet accepted | 2026-12-01/02 entry captures; latest result remains PASS_WITH_FALLBACK_BOOT |
| Why 16.7 s of silence after the marker? | `h700_minimal_boot()` ends in `platform_halt()`; the capsule-armed watchdog resets the SoC | `target/rg34xx_h700/init.c`; 16.739 s measured |
| Why did later boots stop showing the marker? | `/usr/sbin/baseos-update` reinstalls the *pinned* fast loader on every stock start | `/data/boot-native-v1/install.log` + byte-matching `-before.bin` backups |
| Is there an RTC "attempt" state to clear? | **No.** `GP14/GP15` is a transient interlock held while `baseos-update` writes the card | `stock latch held (f7bed1c8 42535031)`, `42535031` = ASCII `BSP1` |
| Is the 16.7 s reset the capsule watchdog? | **Yes — confirmed from the BL33 side on 2026-12-02** | `DIAG_WDT_MODE=0x000000b1` (bit0=1) at entry, 16.756 s gap, then stock BOOT0 to `login:` (see §4.1) |

Withdrawn conclusions (do **not** re-derive them): "capsule is a one-shot state machine",
"a discharged RTC reads an undefined non-zero pair", "writing `GP14/GP15 = 0` is the way back
in", "removing the battery resets the attempt". See
[rtc-retention-power-cycle.md](rtc-retention-power-cycle.md) §11 for the closing argument, and
[journal/2026-12-01.md](journal/2026-12-01.md) entries 21:25 and 21:42 for the raw evidence.

**Never do these again:** remove the main battery for this purpose; write any RTC/GP register.

## 2. What changed in this session

The minimal BL33 entry no longer prints one line and stops. It now emits a fixed, read-only
diagnostic block and *then* stops.

`target/rg34xx_h700/init.c` — `h700_minimal_boot()`:

1. prints `H700_MINIMAL_LK_ENTRY` first, unchanged, so old captures stay comparable;
2. prints `H700_DIAG_BEGIN`;
3. `DIAG_CPSR`, `DIAG_SP` (no memory access);
4. announces then reads `0x030090b0/b4/b8` (watchdog CTRL/CFG/MODE);
5. announces then reads `0x40000000` (DRAM base) and `0x4a000000` (the image's own first word);
6. announces then reads `0x03000024` (SYS_CFG VER) **last**, because it is the only access here
   never exercised from BL33;
7. prints `H700_DIAG_END`; then `platform_halt()`.

### The hard constraint that shapes this set

`platform/h700/arch/h700_pio_mmu_mapping.c` installs exactly three identity sections before this
code runs:

| Window | Contents |
| --- | --- |
| `0x40000000`–`0x80000000` | 1 GiB DRAM, normal write-back |
| `0x03000000`–`0x03100000` | SYS_CFG / PIO / CCU / GIC / timer, Device/XN |
| `0x05000000`–`0x05100000` | UART0 aperture, Device/XN |

`0x07000000` (RTC: `GP14/GP15` at `0x07000138`/`0x0700013c`, retention at `0x070001f8`) is
**not mapped**. A read there from BL33 takes a data abort and would destroy the very evidence
this path produces. That is why the RTC interlock can only be observed from booted Linux.

Every register is **announced before it is dereferenced**, so if one access hangs the bus and the
watchdog resets the SoC, the last printed line names the offending register.

`scripts/test-h700-minimal-entry-unicorn.py` was updated to match: it now maps the SoC and DRAM
windows, allows exactly those reads, asserts the **exact address set**
(`{0x030090b0, 0x030090b4, 0x030090b8, 0x03000024}` plus `0x40000000`), requires ≥2 `_dputs`
calls, and requires the output to start with the marker and end with `H700_DIAG_END`.

## 3. Artifacts and how to rebuild

| Item | Value |
| --- | --- |
| Diagnostic LK raw | **7436 B**, sha256 `105b8cdc063e0c96b6446b2719ccddb8ad7643019ca5c2da7aefc8058bb2ff47` |
| Produced by | workflow **H700 minimal LK link regression**, run `46662245728`, artifact `15495691108` |
| Candidate image | **1 498 415 104 B**, sha256 `91e08006d9f1bd84667041b338339b7522c22ba588ad5bacf396daf5e9595e4b` |
| Capsule inside it | sha256 `ea8c4eaef8045b90c6b318c216709ca0655973e44462279841dc7701556ff0ba` |
| Firmware inside it | sha256 `a579cb745dcc5ffd22dc71826b03296f916a7cc9e9823ef2afa40b39113847fa` |
| Native generation | `9b0f9a53a3374d325097d3dda5c48ac2edcd59f3d7a8192658b9d3a4f470b9d0` |

### Where the image is right now

A verified copy is already on this machine, ready to be written to a card:

```
F:\h700-images\rg34xx-h700-diag-91e08006.img       1 498 415 104 B
sha256 91e08006d9f1bd84667041b338339b7522c22ba588ad5bacf396daf5e9595e4b
```

It was extracted from the CI diagnostics artifact `15495349421` of run `46662589734` (that run
built the image successfully and then failed only on a stale sha pin, which is now corrected). The
diagnostic strings were confirmed present inside it, in the `firmware.bin` region:

| string | image offset |
| --- | --- |
| `H700_DIAG_BEGIN` | `0xbc3fe2a` |

From GitHub instead: run **46662589734** → artifact **`h700-uart-native-reproduction-diagnostics-46662589734`**
(506 MB zip) → `build/reproduction/candidate/rg34xx-h700-test-candidate.img`.
The later run `46672741225` uses the corrected pins and should produce the canonical
`…-candidate` artifact; check it before rebuilding anything.

Rebuild chain (all in CI, no local toolchain needed):
1. Edit `target/rg34xx_h700/init.c` (or `platform/h700/*`) → push to
   `porting/linkslot-1.0.45-feasibility`. This triggers **h700-minimal-link-regression**.
2. Take the new `lk-bl33-overlay-uart0-optin-link-only.bin` from that run's artifact, note its
   **byte size and sha256**.
3. Update three things in `.github/workflows/h700-uart-native-reproduction.yml`:
   `UART_RAW_SHA256` (env, top of file), the artifact id in the "Restore and validate UART opt-in
   LK raw" step, and the `= <bytes>` / sha check in the same step plus the two asserts
   (`raw_bytes`, `raw_sha256`) further down.
4. Push → **H700 UART native SPL capsule reproduction** assembles the candidate. Its own
   `expected_candidate` assert must be re-pinned to the new image sha on the first run; the run
   fails *after* a successful build, printing the new sha in `preflight.json`.

Note: this workflow's container bootstrap retries apt on both schemes because `:80` to the Ubuntu
archive is intermittently black-holed on these runners while `:443` works, and `ubuntu:24.04`
ships no CA bundle.

## 4. Testing it on the device

Keep the card as-is until you have read §5; the candidate is single-boot by design.

1. Write `rg34xx-h700-test-candidate.img` to the TF card.
2. Console powered off, TTL wired as always: **GND→P1, RXD→P3, TXD floating**, adapter jumper 3V3.
3. Start the capture **first**:
   ```powershell
   cd F:\workspace\LAPTOP-2K0HVGIV\2026-11-25-11-10-26\Linkslot-Pico-for-H700
   powershell -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 -Capture -Port COM3 -Seconds 60
   ```
4. Wait for `Keep board power OFF until the capture window opens.`, then press power.
5. Expect roughly 340 bytes, then 16.7 s of silence, then the stock BOOT0 fallback to `login:`.
   The entire sequence finishes inside the 60 s window.

The verdict helper now also prints a `diagnostics` section, and states whether the watchdog was
still **armed** at BL33 entry.

### Expected capture

```
H700_MINIMAL_LK_ENTRY
H700_DIAG_BEGIN
DIAG_CPSR=0x........
DIAG_SP=0x........
DIAG_WDT_CTRL?
DIAG_WDT_CTRL=0x........
DIAG_WDT_CFG?
DIAG_WDT_CFG=0x........
DIAG_WDT_MODE?
DIAG_WDT_MODE=0x........
DIAG_DRAM0?
DIAG_DRAM0=0x........
DIAG_SELF0?
DIAG_SELF0=0x........
DIAG_SYSCFG?
DIAG_SYSCFG=0x........
H700_DIAG_END
... 16.7 s silence ...
[277]HELLO! BOOT0 is starting!
... stock BOOT0 chain ...
rg34xx login:
```

### How to read it

| Observation | Meaning |
| --- | --- |
| `DIAG_WDT_MODE` bit0 = 1 | The capsule's arming is still live at BL33 entry: the 16.7 s reset is the watchdog, confirmed from the BL33 side |
| `DIAG_WDT_MODE` bit0 = 0 | Something already disarmed it before handoff; the reset then needs another explanation |
| `DIAG_SELF0` = `0xea000407` | BL33 read back its own first instruction word; the loader placed the image where we think it did |
| Sequence stops right after `DIAG_SYSCFG?` | The SYS_CFG read is the one that stalls; it is intentionally last so nothing else is lost |
| Sequence stops earlier | The announce line above the gap names the register responsible |
| No marker at all | The card is not carrying the candidate any more — see §5 |

### 4.1 Actual result (2026-12-02 08:47, COM6, image `91e08006…`)

Capture `uart-COM6-115200-20261202-084704.{log,bin}`: 112,933 B / 260 chunks, first byte `+7.861 s`,
last `+57.848 s`. Classifier exit **6 → `PASS_WITH_FALLBACK_BOOT`**.

| Line | Value | Reading |
| --- | --- | --- |
| `DIAG_CPSR` | `0x600001d3` | AArch32 SVC, ARM state, I/F/A masked — the expected handoff mode |
| `DIAG_SP` | `0x4a003cfc` | stack inside the 32 KiB extent, near its top |
| `DIAG_WDT_CTRL` | `0x00000000` | restart strobe register readback; zero does not mean watchdog disabled |
| `DIAG_WDT_CFG` | `0x00000001` | timeout action selects whole-system reset |
| `DIAG_WDT_MODE` | `0x000000b1` | **bit0 = 1 → enabled; [7:4] = 0xb → 16 s interval** |
| `DIAG_DRAM0` | `0xffd6dfef` | DRAM readable; the value carries no meaning (LK never initialised DRAM) |
| `DIAG_SELF0` | `0xea000407` | exactly the image's first instruction word — loader placed BL33 where expected |
| `DIAG_SYSCFG` | `0x00003b02` | the risky SYS_CFG read completed; sequence not truncated |

Full block, `H700_DIAG_END` included, then 16.756 s of silence (previous run: 16.739 s), then stock
BOOT0 at `+25.262 s`, `rg34xx login:` at `+32.701 s`.

**What this closes:** the 16.7 s reset is the capsule-armed watchdog, confirmed positively from the
BL33 side rather than inferred from its period. **What it does not close:** boot ownership — the
candidate still ends in `platform_halt()` and the stock chain takes over, so record entry PASS only.

## 5. The card reverts itself after the first boot (important)

Every **stock** start runs `/usr/sbin/baseos-update` (from rcS's `baseos-update boot-check`). When
the card's fast loader does not match the installed generation it:

1. copies the current blobs to `/data/boot-native-v1/{primary,firmware}-before.bin`,
2. writes the pinned capsule body + header and the pinned firmware back over them,
3. holds `GP14/GP15` = `(cookie, "BSP1")` while writing and clears them afterwards,
4. logs `installed` and `attempts` counters in `/data/boot-native-v1/`.

So the candidate survives exactly **one** boot. This is the real meaning of "one chance", and it
is why boots 2..n of the same card look like stock.

**Re-arming without reflashing 1.5 GB:** the device keeps the candidate blobs, because
`-before.bin` is the copy taken *before* the overwrite:

```sh
# over root adb, device booted into the stock BaseOS
adb shell 'dd if=/data/boot-native-v1/primary-before.bin  of=/dev/mmcblk0  bs=512 seek=16     conv=notrunc'
adb shell 'dd if=/data/boot-native-v1/firmware-before.bin of=/dev/mmcblk0p4 bs=512 seek=81920 conv=notrunc'
```

Then cold boot and capture. Verify with `dd | sha256sum` against §3 before trusting the run.
This is a **card write**: it needs its own authorization, and the honest fallback if it goes
wrong is reflashing the image.

## 6. Deliberately not done

- No RTC/GP register write, no battery removal, no MMIO write of any kind.
- No watchdog feeding inside LK: the reset is the designed recovery path and removing it would
  make a crash unrecoverable. Feeding belongs in a later iteration, only if the diagnostic window
  proves too short.
- No change to the capsule protocol, the SPL, or the pinned LK beyond the board hook.
- Four safety gates unchanged: `bootable=false`, `installable=false`, `hardware_qualified=false`,
  `payload_execution_authorized=false`.

## 7. Obvious next steps

1. ~~Capture the diagnostic block on silicon and read the watchdog state (§4).~~ **Done 2026-12-02 (§4.1):
   armed, reset understood.** The window is now the binding constraint, not the diagnosis.
2. Add a bounded feed loop in `h700_minimal_boot()` *after* the diagnostic block, sized so a crash
   still resets within a few seconds. 16.7 s is enough to print, not enough to do anything real.
3. Then move from "proof of entry" to real work: PIO/PI12 access qualification, DRAM read-back
   beyond the first word, or handing control to the pinned LK instead of halting.
