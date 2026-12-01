# RTC retention power-cycle: clearing the one-shot capsule attempt

Status: **CLOSED — this document is closed and its premise is withdrawn (2026-12-01 21:42).** There is no one-shot attempt state to clear. The `GP14`/`GP15` pair is a *transient interlock* held by `/usr/sbin/baseos-update` while it rewrites the fast loader during a stock start, and it is cleared (back to `(0,0)`) as soon as the write finishes — which is exactly what was measured at 20:55. What looked like a consumed attempt was in fact the installer having already replaced the candidate with the pinned loader. See §11. **Do not remove the battery and do not write any RTC/GP register.**

## 1. Why a power cycle is not enough

The raw-capsule v2 outer reads, before it dispatches, three pieces of persistent state:

| Site | Role |
| --- | --- |
| `0x070001f8` | RTC retention word read by the capsule outer |
| `0x07000138` (GP14) | attempt pair, low half |
| `0x0700013c` (GP15) | attempt pair, high half |

`attempt_commit()` writes these once and the outer then selects the stock or the native branch from them. The design is fail-closed: after a commit, a second boot with an identical card takes the stock path.

The 2026-12-01 double capture established this empirically. Two cold boots of the same card produced 450 byte-identical bytes and then diverged; the second boot emitted no `H700_MINIMAL_LK_ENTRY` and no `HELLO! BOOT0`.

Those three sites live in the **RTC retention domain**, which is not powered from the SoC core rails. On an H700 handheld there is normally no separate coin cell; the domain is held by the **main battery**. A logical poweroff therefore does not clear it, and neither does leaving the unit off for days with the battery installed.

The only non-invasive way to clear it is to remove the state's power source, i.e. disconnect the main battery.

## 2. Preconditions

- The console is fully powered off and unplugged from USB.
- The TF card in the slot is the candidate card (`rg34xx-h700-test-candidate.img`, SHA-256 `88d6ec75...b8918`). It may also be removed during the wait; it is not needed to clear the domain.
- Host side is ready: `tools/uart-capture.ps1` at SHA-256 `b1499789...` and `tools/h700-firstboot-verdict.ps1` at `f816f40c...`, COM3 free, TTL wiring unchanged: **GND to P1, RXD to P3, TXD left floating, adapter jumper on 3V3.**
- A log destination exists, e.g. `F:\uart\`.

## 3. Procedure

1. **Open the shell** far enough to reach the battery connector. Do not desolder anything. If the pack is soldered rather than a JST plug, stop and report; that variant is out of scope for this step.
2. **Unplug the battery.** Verify the screen stays dark and no LED remains lit.
3. **Wait 30 minutes minimum.** Longer is harmless. The retention domain has only decoupling capacitance behind the pack, so the actual clear happens in seconds; the wait is to remove doubt, not because the domain is slow.
4. **Reconnect the battery** and close the shell.
5. **Start the host capture first**, then power the console on. Never the other way round, or the first bytes are lost. Wait for the `Keep board power OFF until the capture window opens` line before pressing power:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\tools\h700-firstboot-verdict.ps1 -Capture -Port COM3 -Seconds 40
   ```
   `-Port` implies `-Capture`, and `-Baud` defaults to 115200. Do not supply `-Port` without intending a fresh capture: classifying a stale log from `-Dir` would re-report an old PASS for a run that never happened.
   Or capture and judge in separate steps:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\tools\uart-capture.ps1 -Port COM3 -Baud 115200 -Seconds 40 -OutDir F:\uart
   ```
6. **Hand over the resulting `.log`** together with the verdict output.

## 4. Expected outcomes

**Outcome A, attempt cleared (the point of the exercise).** The capture reproduces the 2026-12-01 19:30 shape: SPL banner, `DRAM: 1024 MiB`, BL31 with `Next image address = 0x4a000000`, then `H700_MINIMAL_LK_ENTRY` at roughly `+5.8 s` in the same 402 B block as the last BL31 line, followed by `HELLO! BOOT0`. Verdict should be `0 PASS_MINIMAL_LK_ENTRY`.

**Outcome B, still consumed.** No marker, no `HELLO! BOOT0`, 450-byte prefix matching the earlier runs. This means the domain did not lose power: either the pack was not actually disconnected from the RTC rail, or a second hold-up source exists on this board. Verdict will be `7 STOCK_DISPATCH_ATTEMPT_CONSUMED` when `-PriorLog` is supplied.

**Outcome C, no bytes at all.** A host or wiring fault, not a device result. Verdict `3 SILENT_NO_BYTES` or `5 TOOL_FAILURE_PORT_NOT_OPENED`. Run `-SelfTest` before drawing any conclusion.

## 5. Collateral effects to expect

- **The RTC time will be wrong.** The clock is in the domain being cleared, so the console will come up with a stale or epoch date. This is expected and is itself weak evidence that the domain lost power.
- **Host-side log timestamps remain authoritative.** `uart-capture.ps1` stamps blocks from the host clock, so the `+X.XXXs` offsets stay meaningful even when the device clock is wrong.
- **The window is single-use again.** If outcome A occurs, the attempt pair is recommitted on that boot. A further replay requires another removal.

## 6. What this step does not do

- It does not rewrite the card and does not change the capsule protocol.
- It performs no MMIO write, in particular no explicit write to GP14/GP15. That path stays unaudited and unauthorized.
- It does not feed the watchdog and does not explain the 16.781 s silence; that question is untouched by this procedure.
- It does not alter any safety gate: `bootable=false`, `installable=false`, `hardware_qualified=false`, `payload_execution_authorized=false`.

## 7. If outcome B repeats

Escalation order, weakest to strongest:

1. Longer disconnect, and confirm the pack lead is the only supply to the board.
2. Inspect for a backup supercapacitor or coin cell near the PMIC (`axp2202`, i2c-5 `0x34`) and disconnect that too.
3. Explicit GP14/GP15 write. This is an RTC MMIO write and requires a separate audit and an explicit authorization record before it is attempted.

## 8. First execution result (2026-12-01 20:35)

Battery removed, 30 minutes, reinstalled, capture started first.

- Capture: `uart-COM3-115200-20261201-203541.log` / `.bin`, 783 B, 7 chunks, `+0.020 s` to `+9.210 s`.
- Path: SPL banner `+5.135 s`, `DRAM: 1024 MiB` `+5.197 s`, BL3-1 380 B `+5.695 s`, `[    0.000000] Booting Linux` `+6.257 s`, `rg34xx login:` `+9.210 s`.
- **This is outcome B: no marker, no `HELLO! BOOT0`, no reset re-entry.** The SPL/BL31 prefix is byte-identical to the 19:30 run that did print the marker (`identical=True`), so the card and the flash are not in question. Verdict `STOCK_DISPATCH_ATTEMPT_CONSUMED`, exit 7.

Two mutually exclusive explanations remain, and the log cannot separate them:

**(A) The battery was not truly disconnected.** A different lead was unplugged, or the board carries a second hold-up source (supercapacitor, coin cell, charge-path branch).

**(B) The domain did lose power, and the capsule refused on purpose.** Per `m1-oneshot-capsule-audit.md` §2.2, `baseos_raw_adopt()` falls into WFI unless the *exact* outer-owned attempt pair and watchdog state are present; per §2.3 the outer dispatches on `retention + exact attempt pair`, and `entry.S` ends refusals in an infinite WFI loop. If a cleared retention word is read as "state missing" rather than "state fresh", the outer unconditionally takes the stock branch. That produces a log indistinguishable from (A).

(B) matters because it would mean this procedure is not a reset at all: removing the battery would move the state to a shape the outer is *less* willing to honour. In that case the path is closed and the only ways forward are a different capsule protocol or a purpose-built M1 outer with no RTC dependency.

**One weak signal, recorded as a hypothesis only.** Comparing the two stock-direct boots (19:51 vs 20:35; the 19:30 run is not comparable because its login came after a BOOT0 re-entry):

| Segment | 19:51 | 20:35 | Δ |
| --- | --- | --- | --- |
| SPL→DRAM | 0.063 s | 0.062 s | −0.001 |
| DRAM→BL31 | 0.507 s | 0.498 s | −0.009 |
| BL31→Linux | 0.504 s | 0.562 s | +0.058 |
| Linux→login | 1.766 s | 2.953 s | **+1.187** |

The first three segments match within 9 ms; the entire difference sits in the kernel-start segment, which is the shape expected from an RTC probe timing out after the domain lost power. Unconfirmed: card read variance or another cold-start effect could produce the same thing.

**Decisive test.** Read the clock. If the domain lost power, device time must be wrong. Prefer `dmesg` over `date`, because network time sync can silently repair `date`:

```sh
adb shell dmesg | grep -iE "rtc|axp"
adb shell cat /sys/class/rtc/rtc0/since_epoch
adb shell date
```

- Wrong time or RTC probe errors in `dmesg` → (B). Stop repeating this procedure; it cannot work.
- Correct time and a clean RTC probe → (A). Look for the second hold-up source.

## 9. CORRECTION (2026-12-01 20:55): §9 as written below is superseded

The reasoning in §9 rested on one inference: that a boot which "must" have taken native
and did not implies the attempt pair read back non-zero. That inference was tested
directly afterwards with `tools/rtc-gp-clear` (static aarch64, mmap on /dev/mem, read
only) and it is **wrong**:

```
GP14 0x07000138 = 0x00000000    WDT_CTRL 0x030090b0 = 0x00000000
GP15 0x0700013c = 0x00000000    WDT_CFG  0x030090b4 = 0x00000001
RET 0x070001f8  = 0x00000000    WDT_MODE 0x030090b8 = 0x00000000
```

The pair is a clean `(0,0)` and the retention word is zero. So:

- **Writing GP14/GP15 to zero is pointless. Do not run `--commit`.** The values are
  already zero.
- §9.2's "undefined non-zero pair" and §9.3's "converted a recoverable state into an
  unrecoverable one" are both **withdrawn**. The hidden premise was that the register
  state observed *after* a full stock boot equals the state that was present *at* the
  20:35 boot. It does not: `WDT_CFG = 1` is residue from `arm_watchdog()`, which the
  capsule only writes on the native branch, proving the watchdog domain was touched and
  then partially reset (`WDT_MODE` back to 0).
- Per `capsule.c`, this observed state satisfies **every** precondition for native:
  `resume = 0`, `boot_plan((0,0), 0, CAPSULE_COOKIE) = NATIVE_ATTEMPT`,
  `WDT_MODE & 1 = 0`.

What remains unexplained is therefore not the attempt pair but why the 20:35 boot did not
take native while holding (or after having held) a state that permits it. The next
evidence must come from a cold boot taken **while the state is known clean**, not from
further register writes.

`mmap` on `/dev/mem` reaching device memory here is itself a new capability: `read(2)`
returns `Bad address` for the same addresses, `mmap(2)` succeeds because
`CONFIG_STRICT_DEVMEM` is off.

---
## 9b. Original analysis (SUPERSEDED — kept for traceability, see the correction above)

Root-caused on 2026-12-01 20:42-20:50 from the live device over root ADB plus the capsule source. No MMIO write was performed; the read path was access only.

### 9.1 The domain really did lose power

Two independent readings, both only obtainable while the stock BaseOS was running:

- `rtc0` = **PCF8563** at i2c-5 `0x51` (separate chip). Kernel log on every boot: `rtc-pcf8563 5-0051: low voltage detected, date/time is not reliable`, then `hctosys: unable to read the hardware clock`. That is the VL bit latched: the chip's own supply fell below threshold.
- `rtc1` = **sunxi-rtc** (the SoC RTC that owns `0x07000138` / `0x0700013c` / `0x070001f8`). Three samples:

  | sample | uptime | rtc1 `since_epoch` | difference |
  | --- | --- | --- | --- |
  | 1 | 68.75 s | 467 s | 398.25 |
  | 2 | 71.86 s | 470 s | 398.14 |
  | 3 | 74.95 s | 473 s | 398.05 |

  The difference is constant and both advance at the same rate, so `rtc1` is not continuing a preserved count — it restarted from zero. Back-solving the zero point gives ≈ 20:34:29, i.e. the moment the battery pack was reconnected, about one minute before the 20:35 capture. `rtc1` reads `1970-01-01 00:07:36`.

So (A) is excluded: the battery was really disconnected and the retention domain really lost power.

### 9.2 Yet the capsule still did not take native — the decisive logical step

`native/capsule/capsule.c`:

```c
int resume = !!(read32(RETENTION) & 0x10000);
if (resume) return prepare_copy(STOCK);                  /* stock */
struct attempt_pair pair = pair_read(&io);
if (boot_plan(pair, 0, CAPSULE_COOKIE) != NATIVE_ATTEMPT)
    return prepare_copy(STOCK);                          /* stock */
```

`src/native-attempt.h`:

```c
if (vendor_resume) return STOCK_RESUME;
if (pair.cookie || pair.marker) return STOCK_RECOVERY;   /* any non-zero -> stock */
return cookie ? NATIVE_ATTEMPT : INVALID_GENERATION;
```

`CAPSULE_COOKIE` is `fnv1a32(generation[32])` and `build.py` asserts it is non-zero, so the `cookie ?` term is always true.

Therefore **if the pair had come back as `(0,0)` with retention bit16 clear, the capsule was obliged to choose native.** The 20:35 boot chose stock (stock SPL2 sub-stage, no `HELLO! BOOT0` — that string belongs to the miniloader branch and only appears after a warm reset, which is why the 19:30 post-reset log has it and the cold boots do not).

Conclusion: the pair did **not** read back as zero. A discharged retention domain returns undefined non-zero content (typically all ones), not a clean zero.

### 9.3 Why this is worse than doing nothing

`ack_plan()` can only clear a pair that exactly matches `(generation_cookie, ATTEMPT_PENDING)`; an all-ones garbage pair returns `ACK_REFUSED`. Before the disconnection the pair held a well-formed protocol value `(cookie, 0x42535031 "BSP1")` that the protocol had a legal path to clear. After the disconnection it holds a value the protocol can never accept.

**Removing the battery therefore does not reset the attempt; it converts a recoverable state into an unrecoverable one.** Fail-closed, exactly as the audit predicted, but with a nastier edge than expected.

### 9.4 What is left

- `GP14/GP15` cannot be read from Linux to confirm: `/dev/mem` reads of `0x07000138`, `0x0700013c`, `0x070001f8` return `Bad address` (same EFAULT class as 2026-11-27), and no `devmem` binary is present. `CONFIG_STRICT_DEVMEM` is not set, so the failure is in the kernel's devmem translation, not policy.
- The only remaining ways to reach native again:
  1. **Direct MMIO write of `GP14=0, GP15=0`** (and clear retention bit16 if set), so the next boot's `boot_plan()` returns `NATIVE_ATTEMPT`. This is an RTC MMIO write: it needs a separate audit and an explicit authorization record. It is the smallest possible intervention.
  2. Write the pair back to `(generation_cookie, 0x42535031)` and arm WDT to `CFG=1/MODE=0xb1`, which would let the native SPL's `baseos_raw_adopt()` pass directly without re-running the capsule.
  3. Change the capsule protocol so an undefined non-zero pair does not mean `STOCK_RECOVERY`, or build an M1 outer with no RTC dependency at all.

**Do not repeat the battery-removal procedure.** It cannot work, and each repeat leaves the same unrecoverable pair.

## 10. Closed (2026-12-01 21:08): RTC state is not the blocker

A third cold boot was captured with the register state already proven clean (`GP14=GP15=0`,
`RETENTION=0`, `WDT_MODE=0`, measured at 20:55). It produced 782 bytes whose prefix matches the
19:30 run byte for byte up to offset **449** — exactly the offset at which
`H700_MINIMAL_LK_ENTRY` appears — and then went straight to the stock kernel, identical to
19:51 and 20:35.

So `boot_plan()` had every precondition for `NATIVE_ATTEMPT` and the capsule still handed off a
stock BL33. That closes this document's hypothesis line:

- §9's "discharged domain reads back non-zero" — withdrawn (measured zero).
- The 19:51 "one-shot capsule dispatch" — withdrawn (state was clean, behaviour unchanged).
- Battery removal and GP14/GP15 writes: **both pointless. Do not perform either.**

The difference between the one run that printed the marker and the three that did not is not in
RTC. It is in which copy of BL33 the loader consumed: the image carries the UART-opt-in LK in
exactly one place (boot partition + 40 MiB, inside `firmware.bin`), while the native SPL reads
its handoff package from LBA 32800, where the `u-boot` entry is the unpatched 1 MiB LK. See the
21:08 journal entry. Next work is media-side, not register-side.

## 11. CLOSED with a positive explanation (2026-12-01 21:42)

The candidate card was reflashed and cold-booted once more. `H700_MINIMAL_LK_ENTRY` reappeared at `+2.600 s`, and the
capture (`uart-COM3-115200-20261201-214218`, 3737 B) is **byte-identical** to the 19:30 run apart from that run's single
leading noise byte. So the marker is deterministic, and nothing about it depends on RTC state.

Three separate things were being mistaken for one:

**(a) The 16.739 s of silence is `platform_halt()`.** `target/rg34xx_h700/init.c`:

```c
void h700_minimal_boot(void) { _dputs("H700_MINIMAL_LK_ENTRY\n"); platform_halt(); }
```

The minimal LK prints its marker and stops on purpose. The capsule armed the watchdog before handoff, nothing feeds it,
and it resets after ~16.78 s into the stock BOOT0 chain. That is the designed fail-closed recovery, not a hang and not a
crash.

**(b) The candidate disappears because every stock start reinstalls the pinned loader.** `/data/boot-native-v1/install.log`
on the device, verbatim:

```
native: found primary earlier, package this, firmware other, image this, pair other, battery 98%, charger yes
native-health: stock latch held
native: stock latch held (f7bed1c8 42535031)
native: writing firmware
native: writing capsule body
native: writing capsule header
native-health: stock latch released
native: stock latch cleared; the native loader starts at the next boot
native: installed
```

The writer is `/usr/sbin/baseos-update` (shell, `DISK=/dev/mmcblk0`), triggered by rcS's `baseos-update boot-check`.
Byte-level proof, from the pre-write backups it leaves behind:

| backup | sha256 | equals |
| --- | --- | --- |
| `firmware-before.bin` | `37af672c5aa2…` | the candidate image's `firmware.bin` (p4 + 40 MiB) |
| `primary-before.bin` | `a7ede232742e…` | the candidate image's capsule (LBA 16) |
| `secondary-before.bin` | `b6edbf39af0b…` | stock backup boot0, untouched |

**(c) `42535031` in the latch line is ASCII `"BSP1"`, i.e. `ATTEMPT_PENDING`.** `f7bed1c8` is the pinned generation's
cookie. So `GP14`/`GP15` carry a short-lived interlock during the installer's card write and are returned to zero when it
finishes. The `(0,0)` read at 20:55 was the normal post-clear state, not evidence of a discharged domain.

Everything this document proposed is therefore moot:

| proposal | verdict |
| --- | --- |
| Battery removal clears the attempt | **withdrawn** — there is no persistent attempt to clear |
| Discharged RTC reads undefined non-zero (former §9) | **withdrawn** — reads `(0,0)`; the installer clears it |
| Writing `GP14 = GP15 = 0` (former §9.4) | **withdrawn** — no-op, and unrelated to entering native |

**What "one shot" actually means:** the first start after flashing a candidate always prints the marker (verified twice,
byte-identical), and every stock start afterwards replaces the candidate with the pinned loader. To get another marker,
nothing needs reflashing — `/data/boot-native-v1/{firmware,primary}-before.bin` on the device are the candidate blobs; write
them back and the shot is re-armed. That is a card write and needs its own authorization.

Next real work is on the LK side, not the register side: extend `h700_minimal_boot()` so it uses the 16.7 s window to emit
diagnostics instead of halting immediately.
