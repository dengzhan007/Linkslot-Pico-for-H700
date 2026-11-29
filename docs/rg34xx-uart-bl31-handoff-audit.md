# RG34XX UART0: SPL → BL31 → AArch32 SVC BL33 handoff audit

**Scope:** RG34XX non-SP / H700, exact native build pin and exact captured vendor monitor.
**Result:** static source/binary path supports UART0 being initialized before BL31 and reused by the vendor monitor before BL33. **M1-S1 remains OPEN**: physical pad identity, target fuse/SPC effect and live BL33-entry register state are not proven.

## 1. Evidence pins

| Object | Pin / result |
|---|---|
| BaseOS native builder | `cbe253a43f46cf551cc9a6c79a84015bde3686cf` |
| U-Boot v2026.10 peeled source commit | `5508406582f6f7120dce0c4b3059819a41788db2` |
| U-Boot v2026.10 source archive | SHA-256 `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739` |
| deployed/rebuilt vendor monitor | 107,216 B, SHA-256 `676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31` |
| RG34XX native-generation reproduction | [BaseOS run #45301188593](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/45301188593) |
| host monitor-audit regression | [H700 boot audit #1510](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45999160104), Linux + Windows pass |

The monitor hash is the exact `monitor` item from the target's captured TOC1/native firmware. The disassembly offsets below are **offsets within this extracted 107,216-byte image**, not relocated monitor virtual addresses.

The host audit tool is `tools/audit_rg34xx_bl31_uart.py`; its regression tests are `tools/test_audit_rg34xx_bl31_uart.py`. The tool requires the exact 107,216-byte input and SHA-256 above. It validates fixed instruction words, AArch64 branch targets, MOVZ/MOVK-constructed MMIO addresses, and the SPC loop bounds. It does not execute code or access a device.

## 2. SPL performs the early UART0 setup before BL31

The pinned U-Boot v2026.10 `board_init_f()` sequence in
[`arch/arm/mach-sunxi/board.c`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/arch/arm/mach-sunxi/board.c)
is:

```text
sunxi_sram_init()
tzpc_init()
timer_init()
clock_init()
gpio_init()
spl_init()
preloader_console_init()
sunxi_board_init()
```

The BaseOS `spl/build-early-mmc.py` transformation replaces the normal
`spl_init()` call with `spl_early_init()` and inserts `baseos_early_mmc()`
before `sunxi_board_init()`. It does not remove the preceding clock, GPIO or
preloader-console calls.

### 2.1 Clock and pinmux

For `CONFIG_MACH_SUN50I_H616`, the pinned U-Boot source gives:

- `clock_init()` calls `clock_init_uart()`.
  [`clock.c`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/arch/arm/mach-sunxi/clock.c)
  and
  [`clock_sun50i_h6.c`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/arch/arm/mach-sunxi/clock_sun50i_h6.c)
  configure APB2 from OSC24M with N=1/M=1 (24 MHz), set the selected UART
  gate bit in CCU offset `0x90c`, and deassert its reset bit.
- For `CONFIG_CONS_INDEX == 1`, H616 `gpio_init()` assigns PH0 and PH1 to
  `SUN50I_H616_GPH_UART0` and enables pull-up on PH1.
  [`board.c`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/arch/arm/mach-sunxi/board.c).
  The H616 UART0 mux value is 2.
- [`serial.h`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/arch/arm/include/asm/arch-sunxi/serial.h)
  maps UART0 to `0x05000000` for the H6/H616 generation. The non-DM legacy
  console in
  [`sunxi-common.h`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/include/configs/sunxi-common.h)
  uses that UART0 base and a 24 MHz NS16550 input clock.
- `CONFIG_CONS_INDEX` is defined by
  [`drivers/serial/Kconfig`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/drivers/serial/Kconfig)
  with default 1 when the console index is specified. The archived reproduction
  artifact does not include the complete generated `.config`, so the default
  is a source-level configuration expectation, not a separately archived
  config-file readback.

### 2.2 Console initialization is linked into the exact native SPL

U-Boot `preloader_console_init()` calls `serial_init()` and then enables the
SPL console:
[`common/spl/spl.c`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/common/spl/spl.c).

The #45301188593 AArch64 SPL symbol map contains:

| Symbol | Image offset |
|---|---:|
| `board_init_f` | `0x20460` |
| `clock_init_uart` | `0x2087c` |
| `clock_init` | `0x2095c` |
| `baseos_early_mmc` | `0x23440` |
| `sunxi_board_init` | `0x24cb8` |
| `spl_early_init` | `0x24f78` |
| `preloader_console_init` | `0x25170` |
| `serial_init` | `0x2a374` |

The build log compiles the legacy/non-DM serial path:
`spl/drivers/serial/serial.o`, `serial_ns16550.o` and `ns16550.o`.
The #45301188593 symbol map contains `eserial1_device` and
`eserial1_init`, but no `eserial2_device` through `eserial6_device`.

In the pinned
[`serial_ns16550.c`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/drivers/serial/serial_ns16550.c),
`eserial1_device` is compiled only when `CFG_SYS_NS16550_COM1` is defined;
`default_serial_console()` selects it for `CONFIG_CONS_INDEX == 1`.
The U-Boot serial Kconfig defaults `SPECIFY_CONSOLE_INDEX` on for non-DM
SPL serial and gives `CONS_INDEX` a default of 1.
[`sunxi-common.h`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/include/configs/sunxi-common.h)
maps `CFG_SYS_NS16550_COM1` to `SUNXI_UART0_BASE`; the H6/H616
[`serial.h`](https://github.com/u-boot/u-boot/blob/5508406582f6f7120dce0c4b3059819a41788db2/arch/arm/include/asm/arch-sunxi/serial.h)
defines that base as `0x05000000`. The same console index controls the H616
PH0/PH1 GPIO branch and the UART gate/reset bit in `clock_init_uart()`.

Together, the exact link map, compiled legacy serial objects, Kconfig defaults
and source selection rules make `CONFIG_CONS_INDEX=1` / COM1 / UART0 the
strong build-level inference for this SPL. The generated `.config` was not
retained in the CI artifact, so this is **not** a direct config-file readback
or runtime trace. It does, however, narrow the linked console device to
COM1/UART0 rather than merely assuming that any UART might be used.


**H616 TZPC note:** the pinned U-Boot `tzpc_init()` header path is a no-op
for H616; do not count that call as proof of peripheral security permissions.
The vendor monitor's SPC/CCU security setup is a separate later stage.

## 3. The exact vendor monitor reuses the enabled UART before BL33

The target monitor's AArch64 code contains these fixed-offset calls:

| Image offset | Call target | Static interpretation |
|---|---:|---|
| `0x21a8` | `0xc0d4` | UART gate selector/helper |
| `0x21b4` | `0x2c78` | security/SPC setup |
| `0xc11c` | `0xbfa4` | UART base/configuration helper |

### 3.1 UART gate-selection and reuse branch

The helper at `0xc0d4` reads CCU UART gate/reset register
`0x0300190c`, scans the six UART gate bits from index 0 through 5, and
selects the lowest enabled index. It passes the selected index and a
“gate already enabled” flag to `0xbfa4`.

At `0xbfa4`:

- **Existing gate path:** when the flag is set, it computes
  `0x05000000 + index * 0x400`, stores the selected UART base in the
  monitor's internal global slot, and branches directly to the common return
  path. It does not reprogram CCU gate/reset or the UART divisor registers.
- **Fallback path:** when no UART gate bit is enabled, it configures the
  gate/reset state, reads/configures APB2 at `0x03001524`, and programs the
  UART registers. The fallback constants encode a 24 MHz input clock and
  115,200 baud divisor arithmetic.

One subtlety: the caller at `0x21a8` places values in argument registers
before calling `0xc0d4`, but the callee immediately overwrites them. Those
caller-side constants are **not** used as arguments by the decoded helper
and are deliberately not cited as evidence of UART configuration.

This makes the intended sequence clear: the SPL configures the UART first;
the monitor then detects an already-open UART gate and adopts that controller
instead of rewriting its clock/divisor state. This is a static branch/data-flow
conclusion from the exact monitor bytes, not a live register readback.

## 4. BL31 prepares non-secure peripheral access before A32 SVC BL33

The target monitor's BL33 preparation path calls the function at `0x2c78`
from offset `0x21b4`. Its instruction sequence constructs and writes:

| Register | Target address | Value | Static interpretation |
|---|---:|---:|---|
| SPC DEC_PORT_SET ports 0–13 | `0x03008004 + 0x10*n`, n=0..13 | `0xffffffff` | 14 decode-port set writes |
| CCU security switch | `0x03001f00` | `0x00000007` | security-switch configuration |
| R_PRCM security switch | `0x07010290` | `0x00000007` | security-switch configuration |
| DMA security register | `0x03002020` | `0x00000fff` | DMA channel security mask |
| Additional SPC register | `0x030080e0` | `0x00000001` | semantics unresolved |

The matching-family reference is ARM Trusted Firmware's H616 implementation at
pinned commit
`87cc230066271910096e025cf07376dba6c361d8`:
[`sunxi_security.c`](https://github.com/ARM-software/arm-trusted-firmware/blob/87cc230066271910096e025cf07376dba6c361d8/plat/allwinner/common/sunxi_security.c),
[`sunxi_bl31_setup.c`](https://github.com/ARM-software/arm-trusted-firmware/blob/87cc230066271910096e025cf07376dba6c361d8/plat/allwinner/common/sunxi_bl31_setup.c),
and
[`sunxi_spc.h`](https://github.com/ARM-software/arm-trusted-firmware/blob/87cc230066271910096e025cf07376dba6c361d8/plat/allwinner/sun50i_h616/include/sunxi_spc.h).

The TF-A reference explicitly describes these writes as preparing peripherals
for non-secure-world access, **but also warns that SPC writes may not take
effect unless a particular fuse is burnt (an erratum)**. The target monitor's
values are not byte-for-byte identical to the upstream reference (notably the
R_PRCM value and DMA mask), and `0x030080e0` is not explained by the public
H616 SPC header. Therefore the target binary proves that the monitor attempts
this setup; it does not prove the target fuse condition or effective
non-secure access at BL33 entry.

The target path later prepares the AArch32 SVC BL33 entry at
`0x4a000000` with SPSR `0x1d3`. The security sequence's placement in that
preparation path is strong static ordering evidence, not an execution trace.

## RG34XX non-SP physical-board equivalence and UART pad evidence

A signed manufacturer `Declaration Letter of Model Difference`, dated
2026-06-17, is available as FCC document 9400819 (SHA-256
`28138824031a0f7e4ff395ce800b8b4bb9062184b114bf60d55884d3130a8bcf`).
It names FCC ID `2AJU8-RG34XXSP`, lists `RG 34XXSP, RG 34XX, RG CubeXX,
RG 40XXV, RG 40XXH, RG SP, RG DS, RG DDS, RG DS Pro`, and states that the
models share the same PCB board, circuit, structure and internals, differing
only by model number and colour. The declaration is signed by the applicant's
manager. See the
[original one-page declaration PDF](https://device.report/m/28138824031a0f7e4ff395ce800b8b4bb9062184b114bf60d55884d3130a8bcf.pdf)
and its
[FCC exhibit entry](https://fccid.io/2AJU8-RG34XXSP/Letter/Declaration-Letter-of-Model-Difference-9400819).

The associated 2026-06-15 FCC Part 15.247 report CTA26060900901
(FCC ID `2AJU8-RG34XXSP`) identifies its test sample as RG34XXSP V1.0;
page 2 repeats the model-commonality assertion. See the
[40-page test report](https://device.report/m/01bdfd2898f5171e5885aa83c80a2fc5bfaf6bff027ac94b28bdfdfef077e12d.pdf).

The four-page `Internal Photos` exhibit is FCC document 9400823 (SHA-256
`3ff489bb32e9b47a56097c164a191453e16561d76c4ca3a50ebe3ddfc3cab1d2`).
Its page 3 shows the H700 mainboard front and page 4 the reverse side:
[original four-page PDF](https://device.report/m/3ff489bb32e9b47a56097c164a191453e16561d76c4ca3a50ebe3ddfc3cab1d2.pdf).
These are useful visual references for the declared common board family,
but neither side has PH0/PH1 test-pad, TX/RX, GND or net labels. The FCC
filing exposes its schematic as metadata-only, not as a downloadable
schematic/boardview.

### Independent community cross-check of the SP-side UART mapping (2026-11-27)

A read-only review of [fotlim/android_device_anbernic_rg34xxsp_h700_lineage](https://github.com/fotlim/android_device_anbernic_rg34xxsp_h700_lineage/tree/fa90b3a30f3d75bc9239609276b3bfa9e122788f) found a separate SP-device hardware record:

- `docs/HARDWARE.md` at blob `c0df1dcffa686ece164f62140195027240058636` records the debug port as UART0 on PH pins, 115200 8N1, based on that SP unit's stock firmware.
- `kernel/dtb/rocknix-rg34xx-sp-reference.dts` at blob `ca6b6c2db84f8a46e7711fb76381ea600f42943e` decodes `uart0-ph-pins` as `PH0\0PH1` with function `uart0`, maps `serial0` to `/soc/serial@5000000`, and sets `stdout-path = "serial0:115200n8"`.

This independently corroborates the H700-family PH0/PH1 ↔ UART0 function mapping and console rate on an RG34XX-SP software/board reference. It does **not** identify a test pad, TX/RX/GND solder point, pad voltage, or a traceable PH0/PH1-to-pad route. The repository is specifically for the SP model and is not a physical inspection of the target RG34XX non-SP board. It therefore adds pin/function corroboration only; it does not change M1-S1 qualification or authorize UART writes.

**Evidence classification:** a manufacturer/lab assertion of model-level PCB
commonality plus reference photos of an RG34XXSP sample. It is not direct
inspection of the specific non-SP board and does not identify a safe solder
point. Do not import test-pad locations from the SP community `device-facts.md`
or infer that a photographed via is UART0. The physical UART0 path remains
unqualified until the target non-SP PCB revision and a labelled/traceable
PH0/PH1-to-pad mapping are established.

## 5. What is now established, and what remains open

**Established by pinned source / exact binary:**

- H616 SPL has an early UART initialization path: APB2 24 MHz, UART gate/reset,
  PH0/PH1 UART0 mux for console index 1, and serial console initialization.
- The exact target monitor contains a UART gate selector and a reuse branch
  that avoids reprogramming an already-enabled UART.
- The exact target monitor invokes a multi-register SPC/CCU/PRCM/DMA security
  setup routine on the BL33 preparation path.
- The FDT/Linux runtime report independently confirms UART0/PH0/PH1 after
  Linux startup, but not at BL33 entry.

**Not established:**

- The complete generated SPL `.config` and the actual runtime value of every
  console option are not separately archived with the reproduction artifact.
- No live BL33-entry readback of CCU gate/reset, APB2, UART divisor/FIFO, PIO
  mux or SPC permission state exists.
- Target SPC fuse state and the effect of the `0x030080e0` write are unknown.
- The exact RG34XX PCB revision, UART0 test-pad identity, physical routing,
  voltage level and electrical connection are not established.
- No proof-of-life payload has been run; this audit does not authorize one.

**Gate conclusion:** UART0 is now a substantially better-supported
proof-of-life candidate and its SPL→BL31 handoff has a concrete static model.
M1-S1 remains **OPEN / NOT APPROVED** until the physical signal path and the
required access state are independently qualified. G2/G3 remain OPEN and
`H700_MEMORY_LAYOUT_APPROVED=false`, `hardware_applied=0`.



## 6. 2026-11-29 generated U-Boot config and matched monitor UART trace

### 6.1 Generated H700 defconfig

The new [H700 UART0 source audit #4](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46239025207) checks out:
- BaseOS native builder `cbe253a43f46cf551cc9a6c79a84015bde3686cf`
- U-Boot source `5508406582f6f7120dce0c4b3059819a41788db2`

It runs `make anbernic_rg35xx_h700_defconfig` and asserts the generated `.config` values:
- `CONFIG_SPL_SERIAL=y`
- `CONFIG_BAUDRATE=115200`
- `CONFIG_CONS_INDEX=1`
- `CONFIG_SYS_NS16550=y`
- `CONFIG_UART0_PORT_F` is not set
- `CONFIG_DEBUG_UART` is not set

The generated config also reports `CONFIG_DM_SERIAL=y`; the native SPL reproduction build log independently records the legacy serial objects `spl/drivers/serial/serial.o`, `serial_ns16550.o` and `ns16550.o`. Do not conflate the global DM_SERIAL setting with the SPL's selected serial implementation. The exact BaseOS native builder's later config mutations are not reproduced by this standalone `make defconfig` step, but its source script only adjusts the documented SPL BSS/AXP options and does not modify these UART selections.

### 6.2 Matched monitor execution trace

The Linkslot [H700 BL31 to BL33 entry-state audit #16](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46238449114) now machine-checks the exact monitor's UART0 output and register writes before ERET:
- UART0 THR/console base: `0x05000000`; expected BL31 exit and next-image messages are present in the captured console.
- `UART0+0x04` = `0` — **corrected 2026-11-29: this is DLH while DLAB=1, not IER.** No IER write occurs in this fallback trace.
- `UART0+0x08` FCR = `7`.
- `UART0+0x0c` LCR = `3` (8N1).
- `UART0+0x10` MCR = `3`.

The default verifier starts with zero-filled CCU MMIO, so this trace exercises the monitor's fallback branch, not its existing-gate reuse branch. Its ordered UART trace shows DLAB=1, DLH=0, DLL=13, then LCR=3/8N1 and console output; the monitor also writes `0x0300190c=0x00010001` to enable UART gate/reset. This is matched-binary Unicorn evidence for the fallback path only. It does not establish the divisor or clock inherited from the real SPL at BL33 entry. A second emulator run now seeds the SPL-derived gate/reset and UART divisor state to test the reuse branch; until that assertion passes, do not claim the reuse path is emulated. Neither trace proves physical PH0/PH1 pad mux or APB2/UART0 clock at BL33 entry.

The same execution asserts:
- `SCR_EL3=0x31`, `SPSR_EL3=0x1d3`, `ELR_EL3=0x4a000000`.
- `SCTLR_EL1=0x30c00820`, with M/C/I bits clear.
- `VBAR_EL1=0` at ERET; the LK wrapper must install its vector table before any potentially faulting operation.

**Updated gate conclusion:** the generated config, native SPL build evidence, exact monitor binary path and emulator trace now form a coherent static/host-execution model for UART0 from SPL through the monitor to BL33. M1-S1 nevertheless remains **OPEN / NOT APPROVED**: no live BL33-entry register readback, target SPC/fuse qualification, PH0/PH1 physical pad-to-testpoint mapping, electrical validation or proof-of-life payload execution exists. The opt-in polling-only candidate described in Section 7 is host-tested but remains disabled. Do not enable or execute it, or change clock/reset/pinmux state, until those gates are separately approved.


## 2026-11-29 opt-in inherited-state UART0 writer candidate

A minimal candidate now exists in `platform/h700/uart0_inherited.c/.h`:

- Default build remains silent. `platform/h700/rules.mk` adds the driver object and defines `H700_UART0_DEBUG_ENABLE` only when the explicit build variable `H700_UART0_DEBUG_ENABLE=yes` is supplied.
- When explicitly compiled in, `_dputc` delegates to a bounded polling helper: read UART0 `USR` at `0x0500007c`, wait for `TFNF[1]`, then write the byte to `THR` at `0x05000000`.
- The helper does not write DLL/DLH, IER, FCR, LCR, MCR, CCU, reset, or PIO. Polling is bounded (100,000 iterations by default); timeout drops the character.
- `tools/test_h700_uart0_inherited.py` covers immediate-ready, delayed-ready, timeout, and disabled/no-MMIO behavior with mocked registers.

Validation:
- [H700 UART0 source audit #9](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46239595332) passed, including the host tests and generated H700 defconfig assertions.
- [H700 AArch32/AArch64 compile check #753](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46239590967) passed AArch64, AArch32 ARM-state and AArch32 Thumb-2 compile jobs with the candidate source compiled.

**Safety boundary:** this is a host-tested opt-in code candidate only. The build flag is not enabled in the default configuration, no target image was generated or run, and no UART MMIO was performed on the device. Do not set `H700_UART0_DEBUG_ENABLE=yes` until M1-S1 physical pad/access qualification and explicit hardware-test approval are complete. M1-S1 remains OPEN / NOT APPROVED.


### Build integration correction — 2026-11-29

The opt-in object and compile define are owned by `platform/h700/rules.mk`, not the board target rules. The host test now asserts that the object is added only inside `ifeq ($(H700_UART0_DEBUG_ENABLE),yes)`, that the board target rules do not define the flag, and that the default `_dputc` path remains silent. [UART source audit #9](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46239595332) passes these checks. The helper also compiles in AArch64/AArch32 ARM/Thumb in [arch check #753](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46239590967).


### 6.3 Seeded SPL-inherited reuse-path execution

[H700 BL31 to BL33 entry-state audit #28](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46240058468) completed successfully with a second emulator run. The verifier was instrumented with a **synthetic** SPL-derived UART0 state:
- CCU gate/reset register `0x0300190c = 0x00010001` (UART0 gate bit 0 and reset-deassert bit 16)
- DLL=13, DLH=0, LCR=3 (8N1)
- modeled input clock 24 MHz and baud 115200

The matched monitor then emitted the expected console markers while:
- not rewriting `0x0300190c` (CCU gate/reset)
- not rewriting `0x03001524` (APB2 clock)
- not writing DLL/DLH
- not setting DLAB

This is a binary-backed Unicorn execution of the monitor's existing-gate reuse branch under the synthetic SPL-derived seed. Together with the unseeded fallback run #23, it validates both monitor branches in the emulator. **It does not prove the actual device had the seeded state at BL31 entry**; no physical CCU/UART register readback, pad electrical qualification or test-point mapping was performed. M1-S1 remains OPEN / NOT APPROVED.

## 2026-11-29 ordered BL31 UART write trace

Audit #28's uploaded Unicorn artifact records the ordered writes. In the monitor fallback branch, LCR.DLAB is set before offset +0x04 is written with zero and offset +0x00 with 13; these aliases are DLH and DLL, respectively. The monitor then clears DLAB, restores LCR=0x03, configures FCR=0x07 and emits 380 THR bytes. **There is no IER write in this trace**; the previous `IER=0` interpretation should not be used.

In a separate run with synthetic SPL-inherited UART0 state, the monitor emits 380 THR bytes but does not reprogram DLL/DLH, the UART CCU gate/reset or APB2 clock. This is a modeled reuse-path result only: the seed values come from source/config analysis and are not physical register readbacks. M1-S1 remains open.



## 2026-11-29 native SPL handoff source boundary check

A bounded read of the exact matched BaseOS-MultiFrontend source
`cbe253a43f46cf551cc9a6c79a84015bde3686cf` was performed for:

- `experiments/h700-boot-speed/spl/native-boot.c`
- `experiments/h700-boot-speed/spl/native-handoff.h`
- `experiments/h700-boot-speed/spl/native-cache-off.S`

Within `baseos_vendor_handoff()`, the visible sequence calls
`sunxi_board_init()`, powers selected PLL outputs, performs the native
handoff/package work, disables EL3 cache/MMU, programs the monitor RVBAR and
requests the EL3 reset. The visible function contains no explicit UART0
clock, gate/reset or PIO pinmux write. The handoff header defines no UART
state contract. The cache-off assembly only handles EL3 cache/MMU state.

**This is a scope boundary, not proof that UART state is untouched by the
entire SPL.** The transitive implementation of `sunxi_board_init()`, the
SPL serial driver initialization path and any earlier Boot0 setup are outside
these three files. The source audit therefore cannot establish that PH0/PH1
or the UART0 input clock are configured and retained at the moment of BL31
ERET. The monitor's synthetic seeded Unicorn run remains a model, not a
physical readback.

Next source-only step is narrowly defined: resolve the exact U-Boot source
revision and call graph used to build the deployed native SPL, then inspect
only the transitive `sunxi_board_init()` and SPL serial/pinctrl/clock
initialization path. If the exact build inputs or source revision cannot be
matched to the deployed firmware, stop and classify M1-S1 as requiring a
separately approved read-only silicon observation. Do not infer a physical
pad route from the Linux DTS or FCC model-equivalence letter, and do not
enable the optional UART writer.

No hardware access, MMIO, register writes, firmware writes or payload
execution occurred.



## 2026-11-29 exact U-Boot SPL UART0 initialization chain closed at source level

The earlier source-inventory-only boundary is superseded by a direct call/order
audit of the exact pinned inputs:

- U-Boot: `u-boot/u-boot@5508406582f6f7120dce0c4b3059819a41788db2`
- BaseOS native builder: `dengzhan007/BaseOS-MultiFrontend@cbe253a43f46cf551cc9a6c79a84015bde3686cf`
- U-Boot archive SHA pin in the BaseOS SPL builder:
  `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`

The audit now asserts, rather than merely searching for, these source contracts:

1. The exact H700 defconfig selects `CONFIG_MACH_SUN50I_H616=y`; the generated configuration has `CONFIG_CONS_INDEX=1`, `CONFIG_SPL_SERIAL=y`, `CONFIG_BAUDRATE=115200`, `CONFIG_SYS_NS16550=y`, and no `CONFIG_UART0_PORT_F` or `CONFIG_DEBUG_UART`.
2. In the H616 branch of SPL `gpio_init()`, U-Boot configures GPH0 and GPH1 for UART0 and enables the GPH1 pull-up.
3. `clock_init()` calls `clock_init_uart()`. The H6/H616 implementation selects OSC24M for APB2, opens the UART gate, and deasserts UART reset.
4. `board_init_f()` orders `clock_init()`, `gpio_init()`, `spl_init()`, and `preloader_console_init()` before the BaseOS early-MMC handoff. The BaseOS builder inserts `baseos_early_mmc()` before `sunxi_board_init()`; the native handoff then calls `sunxi_board_init()`, performs cache-off, and requests the BL31 reset.
5. The NS16550 path uses a 24 MHz input clock and the configured 115200 baud rate. Its divisor calculation rounds to 13, matching the ordered BL31 monitor trace. The matched `sunxi_board_init()` body contains no UART clock/gate or GPH0/GPH1 pinmux reconfiguration.

Validation: [H700 UART0 source audit #14](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46244681538) passed all steps, including exact U-Boot/BaseOS checkouts, generated defconfig, inherited-writer host tests, and the new source-chain assertions. Artifact: [h700-uart0-source-audit](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46244681538/artifacts/15303820837).

**Updated source-level conclusion:** the pinned SPL configures PH0/PH1 (GPH0/GPH1) as UART0, selects 24 MHz APB2, enables the UART0 gate/reset, and initializes the NS16550 divisor before the native handoff. The monitor's seeded reuse-path trace is consistent with that chain. This closes the source-level UART clock/pinmux/divisor inheritance question for these exact pins and build inputs.

**Still not physically qualified:** this does not read back live silicon registers, establish that the deployed firmware was built from byte-identical inputs beyond the recorded pins, identify a labelled PH0/PH1 test point or connector on the non-SP RG34XX PCB, qualify SPC/fuse access, or verify electrical output. Keep `H700_UART0_DEBUG_ENABLE` disabled. M1-S1 remains OPEN / NOT APPROVED pending separately approved read-only hardware qualification. Do not repeat this source audit absent a changed source pin or new firmware evidence.
