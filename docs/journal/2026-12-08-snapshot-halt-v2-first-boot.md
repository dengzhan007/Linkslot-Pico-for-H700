# 2026-12-08 H700 v2 first-boot snapshot result

## Scope and source evidence

Primary user report: [reports/h700-v2-first-boot-uart-20261208-230108.md](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/h700-v2-first-boot-uart-20261208-230108.md).

Reports branch commits:
- `7b591aa0197be1abb659d6a465c2e7c3b251e4c7`: adds the v2 first-boot UART report.
- `fb0aa7462555b2725a2169209ef8c9408d380788`: adds the original UTF-16 UART capture.
- `e43666f4a0a206bb7ff0f65bee85693dd17c1a4f`: adds a base64 copy of the raw UART capture because NUL bytes do not survive the text path.

This record analyzes only the uploaded report. No device connection, reboot, card write, or hardware action was performed during this analysis.

## Test-TF integrity

The report records:
- Target: Disk 3, Generic STORAGE DEVICE, USB, serial `000000000272`.
- Image size: 1,498,415,104 bytes.
- Image SHA-256: `97b8c37baa8482a33ff2ed9ddf2b18161640df0cbc98e0805770d651c1cbcdeb`.
- Readback covered exactly offsets [0, 1,498,415,104), not the larger physical card capacity.
- Readback SHA-256 exactly matched the image SHA-256.
- Write used exclusive file access; Windows read-only was set immediately after writing. The earlier FAT32 metadata drift was not repeated.
- Physical card capacity was 31,914,983,424 bytes. Therefore the report correctly compares only the image-sized range, not the whole physical disk.

The report says automount remains disabled and Disk 3 remains read-only. The original system TF was not used.

## Observed UART result

Capture: COM3, 115200 8N1, no flow control, 120-second window. The report includes the full decoded log and its SHA-256.

Exact snapshot line:

```text
EL1ENTRY SCTLR=0000000000c50838 TTBR0=ce7c620741105278 TTBR1=e564038165a4c270 TCR=0000000000000000 MAIR=44e048e000098aa4
```

Observed follow-on output includes:
- `DRAM: 1024 MiB` before the snapshot line.
- Vendor BOOT0 banner and DRAM training output afterward.
- `32bit,1 ranks training success`, `Memtest Pass`, `Dram DST Success`.
- LPDDR4, 1024 MiB, DRAM clock 672 MHz.
- MMC initialization, boot-package load, u-boot/monitor/DTB entries, BL3-1 startup.
- `Booting Linux on physical CPU 0x0`.

The capture proves entry into the Linux kernel boot path, not completion of Linux boot or userspace startup. The two BL3-1 TSP messages (`tsp_ep_info->pc is NULL` and `Error initializing runtime service tspd_fast`) are recorded as stock output; this capture alone does not establish their broader impact.

## Register interpretation

Assuming the emitted names correspond to the stated AArch64 EL1 system registers:
- `SCTLR_EL1.M = 0` (bit 0 clear): stage-1 MMU is disabled at the snapshot point.
- `SCTLR_EL1.C = 0` (bit 2 clear): EL1 data-cache enable bit is clear.
- `SCTLR_EL1.I = 0` (bit 12 clear): EL1 instruction-cache enable bit is clear.
- `TCR_EL1 = 0`.
- TTBR0/TTBR1 values were captured, but with `SCTLR_EL1.M=0` they are not evidence of an active stage-1 translation regime and must not be treated as valid active page-table roots.
- MAIR was captured, but a value alone does not prove that translation tables use it.

This is a useful pre-translation baseline. It does not establish cache coherency outside the EL1 control bits, physical DRAM ownership, security attribution, or the state of CPU1–CPU3 and other bus masters.

## Snapshot halt versus stock fallback

The UART shows the diagnostic snapshot line followed by the stock BOOT0 banner and normal vendor boot-package / BL3-1 / Linux-kernel output.

The ordering is compatible with the intended diagnostic sequence in which the diagnostic SPL captures state and parks, then the early watchdog resets the SoC and the restored stock Boot0 boots from LBA16. However, this capture contains no explicit reset-cause register or independent reset marker. Therefore:
- Snapshot execution is **observed**.
- Stock boot-chain output after the snapshot is **observed**.
- A watchdog reset between those outputs is **plausible and consistent with the design**, but not proven by this UART capture alone.
- Do not classify this as an uninterrupted return from the snapshot logger to the stock Boot0 path without auditing the exact final ELF/control flow.

The next work is host-only: inspect the exact v2 SPL source and build audit, verify the logger's terminal instruction loop and the early watchdog enable/timeout path, and determine whether the observed BOOT0 output is the expected watchdog fallback. Do not request another hardware run merely to resolve a question answerable from the ELF.

## Qualification boundary and next gate

This result does not close P1 memory ownership, cache/MMU safety, secondary CPU, TrustZone/SPC, IOMMU, DMA, or other bus-master gates. The observed MMU/cache enable bits are clear at the sample point; that does not make DRAM generally safe to allocate or access.

No payload execution, BL33 copy, Linkslot launch, allocator enablement, DMA enablement, firmware write, or security-register write is authorized by this result. Keep all such gates closed.

The v2 test was performed once. Do not repeat the hardware test unless a later host-side audit identifies a specific unresolved question that cannot be settled from existing evidence and a new exact-image authorization is obtained.


## Follow-up: exact diagnostic SPL audit artifact

The exact diagnostic SPL audit artifact from run `48053836340`, artifact `16163179915`, was independently downloaded and inspected after writing the first-boot record. Its `entry-snapshot-diagnostic.json` binds the same ELF SHA-256 `d8ca660b55485ec80a00bbd06f39414ba0f861ffee01884edd5b81f1e7a43326` and raw SPL SHA-256 `3441213f60ea920cb6d3897ade78bbd00bcc4cbfbfde97a8f06f66ec1d2d73e7` declared by the v2 image preflight.

The static audit reports:
- `halt_after_snapshot=true`
- `parks_in_el3_after_snapshot=true`
- `toc_package_read_before_halt=false`
- `bl33_copy_before_halt=false`
- `direct_handoff_called=false`
- snapshot logger symbol/call chain checked; logger call PC `0x23cc8`.

This materially strengthens the interpretation: the custom diagnostic path is statically designed to park in EL3 after printing the snapshot, before TOC package read and BL33 copy. The later stock BOOT0 output in the UART capture therefore fits a reset/restart after the EL3 park, followed by the restored stock Boot0 fallback. The exact reset source is still not directly measured; watchdog reset is the leading explanation, not a register-confirmed fact. No second hardware run is needed to establish that the diagnostic ELF's intended terminal path is a park.

The diagnostic artifact did not include the ELF binary itself, but its audit JSON, raw image, build inputs, map, and stack-usage evidence are available. This host audit does not prove that every silicon-side reset mechanism behaved exactly as intended.


## Terminal-loop correction from patcher source

The exact patcher source at the diagnostic build commit is `scripts/patch-h700-spl-direct.py`. Its `SNAPSHOT_HALT_INSERT` is:

```c
h700_spl_print_el1_entry_snapshot();
for (;;)
    __asm__ volatile ("nop");
```

Therefore the diagnostic does **not** execute WFI; it spins indefinitely in EL3 after the CR-terminated register line. The audit artifact's `parks_in_el3_after_snapshot=true` refers to this terminal NOP loop. The later BOOT0 output requires a reset or a second independent start; watchdog reset is the leading explanation given the known early-watchdog behavior, but the UART report does not contain a reset-cause readout.

The linked diagnostic SPL config also records `CONFIG_WATCHDOG_TIMEOUT_MSECS=16000`, `CONFIG_SYSRESET_WATCHDOG_AUTO=y`, and `CONFIG_WDT_SUNXI=y`, while `CONFIG_SPL_WATCHDOG` is disabled. These Kconfig values alone do not prove which stage armed the watchdog or the actual silicon reset cause. The early watchdog arming path and inherited timer state still need source-level verification before treating the reset mechanism as proven.


## Follow-up: inherited early-watchdog path in the pinned BaseOS builder

The exact BaseOS source pinned by the diagnostic workflow is `dengzhan007/BaseOS-MultiFrontend@cbe253a43f46cf551cc9a6c79a84015bde3686cf`.

In `experiments/h700-boot-speed/spl/build-early-mmc.py`, the ordinary (non-raw-capsule) build path injects the early setup writes at the beginning of `board_init_f()`, before BSS clear, SPL peripheral initialization, and serial console initialization:

```c
writel(1, (void *)0x030090b4);
writel(0xb1, (void *)0x030090b8);
writel(0x14af, (void *)0x030090b0);
```

The builder's generated report explicitly records `early_watchdog: true`. The same build path later enters `baseos_early_mmc()`, restores stock Boot0 to primary LBA16, enters `baseos_vendor_handoff()`, initializes DRAM, and reaches checkpoint 31. The diagnostic patcher then prints the snapshot and spins forever in EL3 using NOPs, with no watchdog servicing in that terminal loop.

This closes the design-level sequence:
1. Early watchdog setup occurs before the diagnostic snapshot.
2. The diagnostic reaches the post-DRAM snapshot and enters the EL3 NOP park.
3. The watchdog is not serviced by the park loop.
4. The already-restored stock Boot0 is available at primary LBA16 for the next ROM boot.

Therefore the UART's stock BOOT0 / vendor boot-package / BL3-1 / Linux-kernel sequence is the **expected watchdog-fallback behavior with high confidence**, not evidence that the snapshot logger returned or that the diagnostic directly handed off to BL33. The exact silicon reset cause still was not read, so retain that final measurement caveat. The 16,000 ms Kconfig timeout is not used as proof of the hardware watchdog's inherited timeout; the actual armed timer state was not read.

No further hardware run is needed for this diagnostic objective. The one authorized v2 run observed the intended pre-TOC snapshot and the expected stock fallback sequence.
