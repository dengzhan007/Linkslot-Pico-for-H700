# RG34XX Milestone A: minimal LK proof-of-life path

**Status (2026-12-01 21:42 — milestone A reproduced and closed):** the marker is deterministic. Two independent flashes and two cold boots both produced `H700_MINIMAL_LK_ENTRY` at `+2.600 s`, and the two captures are byte-identical (3737 B; the 19:30 run differs only by one leading noise byte). The marker sits directly after `Next image spsr = 0x1d3` and ends in LF while every BL31 line ends in CRLF, so it is LK's own UART0 writer. **BL33-entry UART0 writability is proven, not inferred.** The 16.739 s of silence that follows is not a failure: `h700_minimal_boot()` ends in `platform_halt()`, and the capsule-armed watchdog resets into the stock BOOT0 chain after ~16.78 s, which is the designed fail-closed recovery. The candidate "disappearing" after that first boot is also explained: `/usr/sbin/baseos-update` reinstalls the pinned fast loader on every stock start (`/data/boot-native-v1/install.log`, with byte-matching `-before.bin` backups of the candidate). The earlier "one-shot attempt state" reading is withdrawn — see [rtc-retention-power-cycle.md](rtc-retention-power-cycle.md) §11. DRAM ownership, bootability, installability and further execution authorization remain unqualified.
**Pinned LK:** `TheGammaSqueeze/lk-mt6785@9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`

## Decision

Milestone A does **not** need to bring up the full LK kernel scheduler or Linkslot runtime. The pinned LK startup can be given a deliberately reduced proof-of-life entry path that reuses the existing H700 BL33 CRT0/vector overlay, runs a minimal `kmain`, emits one bounded diagnostic marker through a separately qualified output provider, and then halts.

This is the shortest credible path to prove that the active RG34XX native SPL → vendor BL31 → AArch32 SVC BL33 chain can enter our LK image. It avoids making GIC, periodic scheduler timer, RTC, storage, Rust, display, audio and input prerequisites for the first proof.

## Source evidence and exact boundary

Pinned `kernel/main.c::kmain()` normally performs:

1. `thread_init_early()`
2. `arch_early_init()`
3. `platform_early_init()`
4. `target_early_init()`
5. constructors
6. `heap_init()`
7. `thread_init()`
8. `dpc_init()`
9. `timer_init()`
10. create bootstrap and I/O threads, enable interrupts, idle

The pinned `kernel/timer.c::timer_init()` unconditionally registers a periodic platform timer (normally 10 ms). It is called before `bootstrap2()`, where `platform_init()`, `target_init()` and `apps_init()` occur. Consequently, the normal kernel path requires a working early scheduler timer/interrupt provider before board runtime initialization. That is a full-runtime prerequisite, not an unavoidable prerequisite for executing a minimal LK proof-of-life.

The H700 CRT0 overlay already establishes the BL33 vector base before entering the pinned reset path. The reset path:
- saves the incoming r4 boot argument;
- configures exception-mode stacks and an SVC stack using the linker-provided `abort_stack_top`;
- copies initialized data if required;
- clears `[__bss_start, _end)`;
- calls `kmain()`.

Therefore a Milestone A-specific `kmain` can avoid `arch_early_init()`, `platform_early_init()`, `target_early_init()`, constructors, heap, threads, DPC, `timer_init()`, `platform_init()`, `target_init()` and `apps_init()`. This compile-time bring-up mode is implemented behind H700_BUILD && H700_MINIMAL_BOOT; normal LK kmain remains the default when the opt-in define is absent.

## Milestone A dependency classification

| Item | Classification | Reason / stopping condition |
|---|---|---|
| Exact BL33 entry address and image header/entry packaging | **Host gate 已闭合（Milestone A minimal candidate）** | ELF32/ARM entry `0x4a000000`、A32 branch/vector、vendor header、32 KiB active loader extent 与 native/SPL/capsule 同代配对均有 host 证据；run #46354681574 的 provenance manifest 还验证 ELF→raw byte-exact 并记录 ELF/map/linker/package hashes。仍非 bootable/installable，不是硅片 handoff 资格化 |
| Linker VMA/LMA, image extent, BSS and 8 KiB CRT0 exception/SVC stack | **Host gate 已闭合（UART opt-in candidate）** | UART-enabled raw 6,420 B，`_end=0x4a00393c`，8 KiB stack `[0x4a001918,0x4a003918)`，runtime span 14,652 B，均位于 `[0x4a000000,0x4a008000)`；linker/map 与 Unicorn bounds 检查通过，run [#46561793567](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561793567)。Silicon ownership remains an independent A-risk |
| BL33 runtime footprint 与 DRAM ownership | **Host footprint 已闭合；硅片 ownership 仍为 A-risk；低 DRAM app arena 为 B-deferred** | 当前 6,420 B UART raw 的 runtime `_end=0x4a00393c`、8 KiB stack `[0x4a001918,0x4a003918)`、无 heap/page table/framebuffer/DMA；synthetic UART0 Unicorn 仅模型 USR/THR，不模拟 DRAM owner。匹配 BL31 first-ERET trace 对 slot 记录 0 CPU read/0 write，但 DMA/secure-world/cache alias/other bus masters 与硅片差异仍未排除；不得把 1 GiB DRAM、1 MiB nominal arena 或 `0x4a0e0000` policy bound 当作分配授权 |
| CPU mode / entry register and cache/MMU contract | **Partially closed for matched path** | Actual matched BL31 binary in Unicorn explicitly writes `SCR_EL3=0x31`, `SPSR_EL3=0x1d3`, `ELR_EL3=0x4a000000`, and `SCTLR_EL1=0x30c00820` (M/C/I clear); explicit zero writes cover TTBR0/1, TCR, MAIR/AMAIR, ACTLR, CPACR and VBAR. See the 2026-11-29 ERET audit. This is not physical silicon qualification; VBAR is zero until the wrapper installs it.
| Minimal `kmain` that does not call the normal scheduler path | **A-implementation** | Can be implemented and host-checked without a GIC/timer provider |
| Diagnostic output path | **A-risk / host integration + synthetic execution closed; hardware unqualified** | UART opt-in ELF/raw/package provenance 已闭合；真实 UART-enabled LK ELF/raw 在 Unicorn synthetic-MMIO 模型中走完 `_start → lk_bl33_entry → kmain → h700_minimal_boot → _dputs → platform_halt` 并捕获 `H700_MINIMAL_LK_ENTRY\n`。只允许 UART0 `USR` 读与 `THR` 写：22 次/22 次，无其他 MMIO；run [#46561793567](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561793567)，artifact #15446520536。此模型把 `USR.TFNF` 强制置 ready，不模拟物理时钟、SPC/fuse、pad、FIFO 或电气行为；BL33 handoff UART 权限仍未资格化 |
| GIC + 10 ms scheduler timer | **B-deferred** | Needed by normal LK kernel path; bypassed by minimal `kmain` |
| Heap, newlib, RTC, SDC0/VFS, Rust runtime | **B-deferred** | Not touched by a no-heap proof-of-life |
| Display, audio, input, emulator cores, cloud/MOD/Web | **C-deferred** | Product functionality, not first entry proof |

## UART0 opt-in diagnostic host packaging — 2026-11-30（历史状态；已被 2026-12-01 合成执行与候选配对证据取代）

The existing minimal-link regression already compiles and links a separate
`H700_UART0_DEBUG_ENABLE=1` ELF while asserting that the default silent ELF
does not contain `h700_uart0_putc_inherited`. This remains a link-only
qualification; it does not execute the UART writer.

The host package step passed in [H700 minimal LK link regression #46425097087](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46425097087), artifact #15381031129, built from commit `33085b64bf23c318a5d2f216fb3c0865273b43eb`. The final artifact's 100 SHA256SUMS entries all verify; the package report parses as valid JSON and ends with a real newline.

Measured outputs:
- opt-in ELF: 75,820 B, SHA-256 `9ddec9aa4630e9817d174e394045c09d41e3e8703869d5896a113750e2900c56`;
- opt-in raw: 6,420 B, SHA-256 `3ce4ce1e5a9c147e47b8a3a38a188e65dab933a31b26e93181a9ec587fdae41a`;
- vendor-header wrapped diagnostic: 6,656 B, SHA-256 `fd5667806ce98710429400aedcdbbaeec55975d84e2ae10736e6f1eb03516839`;
- runtime `_end=0x4a00393c`, within the 32 KiB slot.

The workflow now additionally:
- converts only the opt-in ELF to a separate raw binary with `llvm-objcopy`;
- wraps that raw with the pinned vendor header template using
  `scripts/package-h700-bl33.py`;
- records raw/package SHA-256 and byte counts in
  `uart0-optin-host-package.json`;
- asserts the wrapper marks the package non-installable and not
  hardware-validated.

This is deliberately **not** the native firmware/SPL/capsule pairing step.
No SPL or capsule is generated, no test-TF image is assembled, and the
default silent raw/package remains unchanged. The opt-in package is a
host-side diagnostic artifact only; it is not bootable, installable or
authorized for execution. The physical P3 TX route is confirmed, but BL33
UART MMIO permission and clock continuity remain unqualified. Silicon
memory ownership and secondary-core state also remain open. Do not write
this artifact to a card or execute it.

## What this changes

The previous plan treated a real LK scheduler timer/GIC provider as a near-term blocker. That was too broad for Milestone A. It remains a blocker for **Milestone B normal LK runtime**, but it should no longer prevent construction of a reduced first-boot candidate.

The reduced path is already linked and packaged as a full host candidate. The P3=PH0/UART0-TX board route has also been confirmed by two passive stock cold boots, and the UART-enabled LK path emits its marker in a synthetic UART0 Unicorn model. The remaining Milestone A blockers are silicon-side BL33 slot ownership/lifetime, actual BL33-entry UART0 access/clock/SPC/fuse qualification, and separate one-shot payload execution authorization. `H700_MEMORY_LAYOUT_APPROVED=false` remains in force.

### Important link-closure qualification

The source-level bypass proves that the minimal `kmain` branch does not *execute* normal scheduler initialization. The actual pinned LK CRT0, exception vectors, minimal `kmain`, board hook and default-off debug backend have since been linked together with no unresolved symbols; the UART-enabled variant also has ELF/raw/map provenance and synthetic execution coverage. This closes the host link-dependency question for Milestone A (run [#46561793567](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561793567)). Scheduler/GIC hardware initialization and normal LK runtime remain **B-deferred**; none of this qualifies the silicon handoff or memory ownership.

The default H700 debug backend deliberately remains silent. A separate UART0 opt-in ELF/raw/vendor-header package is now paired with matching native firmware, SPL and capsule, then reproduced as the full-disk host candidate (run [#46561380945](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561380945), artifact #15446063411). The exact UART-enabled LK path also emits `H700_MINIMAL_LK_ENTRY` under synthetic UART0 MMIO (run [#46561793567](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561793567)). The candidate is still not bootable/installable/hardware-qualified; physical P3 TX mapping does not prove BL33-entry UART access.

## Implementation status — 2026-11-29

- Implemented opt-in H700_MINIMAL_BOOT in the pinned LK overlay. With both H700 defines present, kmain() calls only h700_minimal_boot() before normal LK initialization; non-minimal builds retain the normal path.
- The RG34XX board hook emits the marker through _dputs() and halts. H700 _dputc() is silent, so the current hook is deterministic but not externally observable.
- Linkslot LK Rust #1144 (run 46232325035, commit d8cb1a4) passed. Its regression compiled the exact extracted minimal kmain() and relocatably linked it against the sole board-hook stub. The pinned CRT0/vector overlay link also passed, but that link still used a placeholder kmain.
- A follow-up regression now composes the extracted minimal kmain object with the actual pinned CRT0 and exception-vector objects in one no-undefined host link. It replaces the placeholder kmain with a non-returning h700_minimal_boot stub. Commit b92d2c37e647f0b6bfb0494ae7e4739c1a630def; CI result pending.
- These are host-only compile/link checks. They do not approve the 0x4a000000 memory layout, produce an installable image, prove BL31 handoff, or make the diagnostic marker observable.

## Current bounded tasks — 2026-12-01

**Host-side Milestone A work already closed; do not repeat it:** actual pinned LK CRT0/vector + minimal `kmain` link, AAPCS-aligned stack and exception-path checks, UART-enabled ELF/raw/map provenance, same-generation native/SPL/capsule pairing, capsule semantic delta, full candidate disk-image readback, and synthetic UART0 Unicorn execution. Current evidence:
- Minimal LK link + synthetic UART0 marker: [run #46561793567](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561793567), commit `321d290219f8020610ade2e098eafb19342b20ea`.
- Native/SPL/capsule + complete host candidate: [run #46561380945](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561380945), commit `d7c8d874a32e4e7601221c3560ad06b4e20991b9`, artifact #15446063411.

**Remaining A-level hardware qualification:** the 32 KiB BL33 slot `[0x4a000000,0x4a008000)` still lacks silicon-side ownership/lifetime approval across BL31 handoff. The matched Unicorn trace's 0 CPU data reads/writes is not a grant and does not exclude DMA, secure-world, cache aliases or other bus masters. Separately, physical P3=PH0/UART0-TX mapping is now closed by two passive stock cold boots; the unresolved UART question is specifically whether BL33 inherits usable APB2/UART clock and SPC/fuse access. Do not re-open pad search, PI12 speculation, broad DRAM scans or completed binary/source audits without a new exact evidence source.

**User-side evidence already listed for later, not a current work request:** the next root ADB session can capture both retention PFN pages and the Linux-time CPUCFG/RVBAR snapshot; exact commands and limits are in [h700-bl33-memory-ownership.md](h700-bl33-memory-ownership.md), section "2026-12-01 待下一次 root ADB 连接时采集的两组数据". These are supplementary Linux-time snapshots and cannot approve the BL33 slot or prove pre-BL33 CPU state.

**Stop condition:** do not repeat closed host link/package/provenance tests or broad memory scans. Until new evidence changes the ownership question, continue only with bounded, source-driven code/test maintenance that does not pretend to qualify silicon. Do not write a TF card or execute the candidate until the memory, observation and execution gates are separately reviewed and the user gives explicit one-shot authorization. All hardware safety flags remain false.


## 2026-11-29 BL33 entry cache/MMU contract result

The earlier open question is closed for the exact matched RG34XX monitor/Boot0/TOC1 path at the binary-backed Unicorn execution level. [H700 BL31 to BL33 entry-state audit #16](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46238449114) asserts the actual ERET tuple and explicit EL1 register writes. `SCTLR_EL1=0x30c00820` has M/C/I clear; `SCR_EL3=0x31`, `SPSR_EL3=0x1d3`, and `ELR_EL3=0x4a000000` are also explicitly written. The verifier is binary-backed but remains an emulator, not physical silicon qualification. `VBAR_EL1=0` at ERET, so the wrapper must install vectors before any operation that could fault.

The matched monitor trace records 387 ordered UART0 writes at `0x05000000`: MCR=`3`, DLAB sequence `LCR=0x80`, `DLH=0`, `DLL=13`, then `LCR=0`/`3` (8N1), FCR=`7`, followed by THR console output. **There is no IER write in this fallback trace**; the earlier `IER=0` label was incorrect because offset `+0x04` aliases DLH while DLAB is set. Divisor 13 would yield ~115384.6 baud with a 24 MHz input clock, but the actual BL33-entry clock and physical PH0/PH1 pad route remain unproven.

This does not authorize a target image, firmware write, payload execution, or hardware application. The no-heap minimal path is separately constrained to the existing 32 KiB BL33 slot; full runtime DRAM allocation remains unapproved.


## 2026-11-29 bounded memory-path update

The matched BL31 data-access trace is now machine-checked by [H700 BL31 to BL33 entry-state audit #14](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46236819174): 47,799 CPU data accesses (22,513 reads, 25,286 writes) all landed in the reserved `[0x48000000,0x49000000)` monitor window; none landed in `[0x40080000,0x42000000)`. The trace is limited to the verifier's mapped `[0x40000000,0x50000000)` DRAM and ends at the first ERET. It does not prove DMA, upper 768 MiB, cache aliases, post-ERET secure-world activity, or physical silicon behavior.

More importantly for Milestone A, the minimal no-heap path does not need the separate low-DRAM application arena. The target-address overlay link now enforces that the flat image and runtime BSS/`_end`, including the 8 KiB CRT0 exception/SVC stack, stay within the already designated 32 KiB BL33 slot `[0x4a000000,0x4a008000)`. The compile/link step passed in Linkslot LK Rust feasibility #1147 (run [46237732146](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46237732146)); the complete workflow completed successfully. The linked raw image was 5,924 bytes, `_end=0x4a003748`, and the 8 KiB stack was `[0x4a001724,0x4a003724)`. This is a host target-link result, not a bootable image or hardware authorization.

The low-DRAM interval remains unapproved and may still be needed for the full Linkslot runtime, heap, cores and payloads. Do not remove the fail-closed `H700_MEMORY_LAYOUT_APPROVED` gate for normal builds.


## 2026-11-29 UART0 proof-of-life candidate narrowed

The unseeded matched BL31 binary trace [#23](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46239502514) exercises the monitor fallback branch because the emulator's CCU gate/reset state is zero-filled. It emits the expected exit/next-image messages through UART0 at `0x05000000` and writes:
- `UART0+0x04 = 0` (DLH while DLAB=1; this is not an IER write)
- `UART0+0x08 = 7` (FCR)
- `UART0+0x0c = 3` (LCR: 8N1)
- `UART0+0x10 = 3` (MCR)

The read-only Linux captures in reports branch independently show `earlyprintk=sunxi-uart,0x05000000`, `console=ttyS0,115200`, PH0/PH1 muxed to UART0 and APB2/UART0 at 24 MHz. These are two complementary but non-identical observations: the monitor's binary-backed trace proves its own UART register writes and output in the emulator; the Linux capture proves the later kernel's configured serial path. Neither proves the physical pad/clock/baud state at BL33 entry. The ordered trace explicitly shows BL31 programming DLL=13 and DLH=0 under DLAB; the remaining uncertainty is the actual UART input clock and physical pinmux/pad state at BL33 entry.

**Next bounded static task:** establish the UART input clock and physical pinmux/pad inheritance across Boot0 → native SPL → BL31, and verify that the existing UART0 writer's status/THR offsets match the H700 UART block. The divisor itself is now proven from the ordered BL31 trace. Do not add physical MMIO or pad probing; hardware observation remains unauthorized.


## 2026-11-29 inherited-state UART0 output candidate

The source/monitor evidence now supports a narrowly scoped polling-only writer, implemented behind `H700_UART0_DEBUG_ENABLE=yes`. It only polls UART0 `USR.TFNF` and writes `THR`; it does not reprogram baud, line format, FIFO, clock, reset or pinmux. Host tests and AArch64/AArch32 ARM/Thumb cross-compilation passed (UART source audit #9 and arch check #753). The flag is not enabled by default. No target image or device test is authorized; M1-S1 remains OPEN / NOT APPROVED.


## 2026-11-29 minimal LK link closure with real debug/halt path

Dedicated fast regression [H700 minimal LK link regression #2](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46240642078) passes. The 32 KiB slot link includes actual pinned LK CRT0 and exception vectors, the extracted minimal `kmain`, real H700 board hook, generic logger, default-off H700 debug backend, and real pinned `arch_disable_ints`. Only the unused heap-service lifecycle callback is stubbed.

- Raw ELF32/ARM image: 6,252 bytes; 26,516 bytes headroom in the 32 KiB loader extent
- `_end=0x4a003890`; 8 KiB exception/SVC stack `[0x4a00186c,0x4a00386c)`
- Vector table `0x4a001000`; BL33 branch target `0x4a001024`
- The default link asserts that the optional `h700_uart0_putc_inherited` MMIO writer is absent

This is a host link/layout proof only. It does not create a vendor-header package, approve a DRAM allocation, qualify hardware, or authorize a device test.

## 2026-11-29 UART trace correction and inherited-state result

The audit script was corrected in commit `e9cdb2747a6dc7d06208c65e1e9926ff0b6a4274` to report DLH rather than IER for the fallback write at offset +0x04 while DLAB=1. H700 BL31-to-BL33 entry-state audit #29 [run 46241929067](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46241929067) passed on that correction; #30 [run 46241932616](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46241932616) also passed after the documentation update. Its artifact confirms `dlh=0`, `ier_write_observed=false`, DLL=13, FCR=7, LCR=3, MCR=3 and 387 ordered fallback writes.

The same artifact confirms the separate synthetic SPL-inherited path: 380 THR writes, no DLL/DLH rewrite, no DLAB enable, no CCU gate/reset rewrite and no APB2 clock rewrite. The synthetic seed is still not a physical register readback. The default LK build still excludes `h700_uart0_putc_inherited`; the opt-in writer remains disabled. UART M1-S1 is open only for physical access/pad/clock qualification, not for more monitor-branch reverse engineering.

## 2026-11-29 inherited UART writer source contract closed

The source-level check that the optional writer uses the correct H700 UART IP offsets is closed. The pinned vendor driver confirms `USR=0x7c`, `TFNF=bit 1`, `THR=0x00`; its early console uses the same poll-then-write sequence. H700 UART0 source audit #9 [run 46239595332](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46239595332) passed, including host tests for ready, timeout and disabled/no-MMIO paths.

No further UART driver/source changes are justified by current evidence; the opt-in backend-to-writer compile/link integration is now host-closed. The remaining M1-S1 gap is physical BL33-entry qualification: UART MMIO/SPC access, active clock/divisor continuity and PH0/PH1 pad route. Those require a separately approved read-only hardware observation or a new exact matched firmware artifact; they are not closed by Linux runtime, source inference or Unicorn. The default minimal image must continue to omit the optional UART writer. Do not expand the Milestone A scope with unrelated peripheral bring-up.


## 2026-11-29 pre-VBAR entry sequence hardened and linked-disassembly verified

The first BL33 instructions previously loaded `__lk_vectors_start` using the assembler literal-pool form `ldr r0, =__lk_vectors_start` before writing VBAR. Although the matched handoff has MMU/cache disabled, this introduces an avoidable data-memory access before the exception vector base is installed. Replaced it with PC-relative `adr r0, __lk_vectors_start`; the address is within ADR range because the entry wrapper is adjacent to the +0x1000 vector table.

The fast regression now checks both source and final linked disassembly: the vector address is formed using a PC-relative ADD/SUB from PC, no LDR appears before the VBAR MCR, and the MCR is followed by ISB. The actual linked bytes show:

- `0x4a001024: mrs r5, apsr`
- `0x4a001028: mov r6, sp`
- `0x4a00102c: mov r7, lr`
- `0x4a001030: 0xe24f0038  sub r0, pc, #56` → `r0=0x4a001000`
- `0x4a001034: 0xee0c0f10  mcr p15, 0, r0, c12, c0, 0` (VBAR)
- `0x4a001038: isb`

The final linked disassembly has no memory load before VBAR installation. H700 minimal LK link regression [run 46248520956](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46248520956) passed, including the real CRT0/vector/minimal-kmain link and package artifact [15304789112](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46248520956/artifacts/15304789112). AArch32/AArch64/Thumb-2 compile plus storage-host regression [run 46248520952](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46248520952) also passed.

This closes one avoidable pre-vector data-read risk in the source/linked-image path. It does not prove exception behavior on silicon, BL33 memory ownership, output observability, bootability, or hardware qualification. The artifact remains non-bootable/non-installable and no target payload was executed.


## 2026-11-30 executable minimal-entry host proof (supersedes earlier placeholder-link notes)

The latest minimal-link workflow no longer stops at a symbol/link proof. It compiles the actual pinned LK CRT0/vector overlay, extracted `kmain`, RG34XX H700 board hook, generic logger and silent H700 debug/halt backend into a 6,252-byte raw image. `scripts/test-h700-minimal-entry-unicorn.py` executes that image from `_start` through `platform_halt` under Unicorn, with a 32 KiB-only memory map and fail-closed external-memory/MMIO hooks. Run [#46341851889](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46341851889) passed; every expected symbol was hit exactly once and no external memory/MMIO access occurred.

During this work the emulator exposed a real 4-byte CRT0 self-relocation error: the overlay had inserted an offset-load instruction after `mov r0, pc`, but retained the old PC-relative label distance. The computed source became `0x49fffffc`. `scripts/apply-h700-lk-overlay.py` now uses `adr r0, .Laddr` before subtracting `.Laddr - _start`; the source regression asserts this and the Unicorn path now reaches the board halt hook.

This is **not** a bootable/qualified device image. Unicorn seeds `CPSR=0x1d3` from the separately audited BL31 handoff rather than executing BL31 ERET; it does not model MMU/cache coherence, DMA, SPC/fuse, clocks, pads or physical UART/PI12. The default `_dputs` provider is silent. The exact 6,252-byte raw has now passed through the pinned native/SPL/capsule fixture in external host-only run [#46342928259](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46342928259), artifact #15342209640. The 32 KiB loader extent and vendor header were preserved; native generation/cookie binding, 36 capsule cases and 2 entry cases passed. （历史状态，已作废于 2026-11-30）该次 run 的 cleanup false-negative 已由后续外部 fixture run [#46346670420](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420) 重跑并通过；不得将此处旧失败快照视为当前阻断。 All memory/install/hardware gates remain false.

> **已作废（2026-11-30）**：此处的 fixture rerun、同代 stock capsule binary 与 delta 分类待办已由后续外部 run [#46346670420](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420) / artifact [#15344845895](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420/artifacts/15344845895) 完成；当前 AAPCS-aligned raw 的 59-byte / 9-range semantic audit 已通过。不要重复执行这项工作。当前只保留后文列出的 Milestone A 硅片侧 ownership 与外部可观测通道门槛。


## 2026-11-30 AAPCS-aligned early stack and latest paired generation (supersedes prior raw hash)

The first 6,252-byte raw passed Unicorn and native/SPL/capsule pairing, but runtime stack instrumentation found the pinned GammaOS LK `crt0.S` declares its 8 KiB abort/initial stack with `.align 2`, providing only 4-byte alignment. This placed `abort_stack_top` at `0x4a00386c`, violating the 8-byte AAPCS alignment expected at C entry points. The Linkslot overlay now narrowly patches that exact stack declaration to `.align 3`; `scripts/test-h700-lk-overlay.py` also aligns the synthetic BSS section to 8 bytes and asserts `abort_stack_top & 7 == 0`. `scripts/test-h700-minimal-entry-unicorn.py` samples SP at `kmain`, `h700_minimal_boot`, `_dputs`, and `platform_halt`, checking both stack bounds and 8-byte alignment.

Linkslot run [#46346077675](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46346077675) passed with the corrected layout: raw SHA-256 `40c6ad62d8058a17ce975dd7f1a25754efd2a350b5dd1a0a20e2d6553b08a491`, `_end=0x4a003894`, runtime span 14,484 bytes, early stack `[0x4a001870,0x4a003870)` (8 KiB), sampled SP range `0x4a003860..0x4a003870`, each C entry sampled once, zero external memory/MMIO accesses.

This address shift changed the raw's embedded stack/snapshot addresses, so all previous native/capsule pairing and the earlier 58-byte semantic audit belong to the superseded raw. The latest exact raw was paired in external host-only fixture run [#46346224098](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346224098), then provenance-corrected in [#46346670420](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420), artifact [#15344845895](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420/artifacts/15344845895). Current generation `7f27078b518cd6ec7853b6c3715fe9d8bf7e9d1ca8d5e3d4d59722b52b51c3d7`; capsule SHA-256 `55c62e4f469b578dcfb73937809dee51c620ba359e66d4028810940f26deb569`; delta versus stock is 59 bytes / 9 ranges, all mapped by `HOST_SEMANTIC_AUDIT_PASS`, stock 64 KiB byte-exact; 36/36 capsule cases and 2/2 entry cases passed.

> **历史状态已被 2026-12-01 证据更正：** 下述静态审计完成时，RG34XX 非 SP 的 PH0/TX 物理焊盘尚未识别；随后两次 stock/BaseOS 冷启动已确认 **P3=PH0/UART0 TX**，见下文 "2026-11-30 first receive-only capture"。因此现在不再搜索 TX 焊盘；PH1/RX 与 P2 身份仍未知，但不阻挡单向输出。BL33 入口 UART 时钟/SPC/fuse 状态仍未闭合。
>
> **Remaining Milestone A hardware gates (host gates closed):** the matched BL31 Unicorn trace observed 0 CPU data reads/writes to the candidate 32 KiB BL33 slot before first ERET; this does not prove silicon ownership or exclude DMA, secure-world, cache or physical-bus effects. The source/binary-backed SPL→BL31 UART setup model still does not establish target fuse effectiveness or live BL33-entry access. The exact target DTB labels PI12 as work_led, but pinned native SPL panel sequencing only configures PI14/PI15; matched BL31 PIO candidates are in PH registers only. No source evidence shows PI12 configured/toggled at BL33 entry, and original kernel consumer/polarity remain unknown. PI11 is low-power LED and must not be repurposed. Do not use PI12 as the current first-boot marker. Data Abort linked-vector and seeded-ABT recover/fail-stop host regression are closed (runs [#46350220235](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46350220235) and [#46351526336](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46351526336)). Default debug backend remains silent. No payload execution, Boot0/TOC1/TF write or firmware install has been authorized or performed.

## 2026-11-30 one-session passive UART0 pad qualification protocol

This is a preparation protocol, not an instruction to open the device now and not hardware-test authorization. The goal is to avoid repeated disassembly and avoid driving an unknown pad.

### Required evidence and equipment

- Exact target: RG34XX **non-SP**, with its exact PCB revision and both board sides identifiable in photographs. Do not substitute SP pad coordinates or SP board photos.
- Use the known-good stock/BaseOS TF card for this identification pass, not the custom LK candidate.
- A DMM for ground/voltage checks. For serial identification, a **USB-TTL adapter operated receive-only is sufficient and is the preferred instrument**: its RX input is a high-impedance logic-level receiver that decodes 8N1 directly, which is exactly the pass criterion below. A high-impedance oscilloscope or logic analyzer is optional corroboration, not a prerequisite. Confirm the adapter's I/O level is 3.3 V (not the 5 V jumper position) and its maximum input rating before attaching it. Do not assume the pad voltage is 3.3 V from the SoC family alone.
- Insulated fine probe tips and a stable, non-conductive board support. No soldering is required for the initial identification pass; if passive probing cannot reach a pad, stop rather than improvise.

### One-session sequence

1. Before opening, power the handheld fully off, remove the TF card and disconnect external power. Preserve the original card. Record the exact model marking and any visible PCB revision text.
2. Open once and photograph both PCB sides at high resolution, square-on, with silkscreen, connectors, shields and every exposed test pad visible. Include a scale reference; redact serial numbers and MAC labels. Do not infer a net from pad proximity or from an SP photograph.
3. While unpowered, identify a ground reference with DMM continuity against more than one known ground candidate. Do not assume the USB shell is ground until continuity confirms it. Attach the measurement ground only after confirmation.
4. With power still off, enumerate only exposed, safely accessible test pads. Measure each candidate's DC voltage during the normal stock boot before connecting a digital input. Reject any point whose voltage/range is unknown or exceeds the instrument rating. Never connect an adapter's TX/output pin to the board.
5. Reinsert the stock TF card and boot the unmodified stock/BaseOS system. Capture candidate pads passively against the confirmed ground through cold boot and the period when the known `ttyS0,115200` Linux console emits text. The exact-device runtime inventory already records PH0/PH1 as UART0 and `console=ttyS0,115200`; this is Linux-runtime evidence, not BL33-entry evidence.
6. Identify PH0/TX only if a candidate pad produces a repeatable waveform that decodes as the expected UART0 console at 115200 baud, 8 data bits, no parity, 1 stop bit, and whose decoded text matches the stock console. Repeat a cold boot to reject incidental activity. Record pad coordinate, idle voltage, measured high/low levels, capture sample rate, decoded text and a photograph showing the probe location.
7. PH1/RX is not required for the Milestone A one-way proof-of-life marker. Do not connect or drive it during this pass. Do not probe SoC BGA balls, alter pinmux, write registers, or run a custom payload.

### USB-TTL receive-only procedure (replaces the "no instrument" stop condition)

A USB-TTL adapter is a UART receiver, not merely a cable. It satisfies step 6 directly by producing decoded characters, so the earlier decision to stop for lack of an oscilloscope/logic analyzer no longer applies. Rules:

1. **Adapter self-test before touching the board.** Short the adapter's own TX to its RX and confirm typed characters echo back in the terminal. This separates "adapter/driver/terminal broken" from "board produced no output" and removes the dominant false negative.
2. **Wiring is three conductors, no more.** Adapter GND to a confirmed board ground (P1 or the USB shell, continuity-checked); adapter **RX** to one candidate pad; adapter **TX left unconnected**. Never connect VCC — the handheld supplies its own power. Never connect the adapter's TX or 5 V pin to any pad.
3. **Terminal settings.** 115200 baud, 8 data bits, no parity, 1 stop bit, no flow control. Enable logging to a file before power-on so the raw bytes are preserved.
4. **One candidate per power cycle.** Connect first, then insert the stock card and power on. Watch through the whole boot, including the period after the splash when the Linux console is expected.
5. **Interpretation.** Any decoded ASCII, even garbled, proves serial data is electrically present. Readable text consistent with the stock boot sequence proves TX. Garbled output is diagnosed in this order: probe contact, then baud rate (try 115200, 921600, 1500000), then level mismatch — not by rewiring.
6. **Silence is ambiguous.** A pad with no characters may be RX (an input the device never drives) or may not be UART at all. Silence alone never downgrades a candidate to "not UART"; only a failed repeatable decode on all plausible bauds, with the adapter self-test passing, moves the search to another pad.
7. **DMM averaging is not evidence.** A UART idles high and only dips the average while transmitting, and hold-off is idle, so a DC average is not a serial-data indicator. Use it only for level and safety checks.



### Pass/fail and boundary

- **PASS for physical TX mapping only:** one exact non-SP exposed pad has repeatable, correctly decoded `ttyS0` output, with ground and voltage range measured and documented.
- **FAIL / stop:** no repeatable UART waveform; ambiguous pad identity; uncertain ground or voltage; unstable probe contact; risk of bridging adjacent pads; or any need to solder/drive an unknown signal. Preserve photos and measurements, then stop for a new evidence review.
- A PASS maps the stock Linux PH0/TX signal to a physical pad. It does **not** prove UART0 MMIO/SPC access, clock/divisor continuity at BL33 entry, DRAM ownership, candidate bootability, or permission to execute the opt-in ELF. Those gates remain independent. **At the time this preparation protocol was first drafted, the UART opt-in package was link-only; that package-status sentence was superseded by the 2026-12-01 full candidate reproduction recorded at the end of this plan.**

### 2026-11-30 first receive-only capture: P3 decodes, P2 does not

- **Setup.** Device is an RG34XX running **BaseOS** (allowed by step 5; not the candidate LK image). CH340 adapter, 115200 8N1, no flow control. Adapter loopback self-test passed before the board was touched. Three conductors only: adapter GND to the P1-confirmed board ground, adapter RX to one candidate pad, adapter TX left floating, VCC never connected. Logging started before power-on; each candidate received its own cold boot.
- **P2.** 36 B in 60 s, all `00` plus scattered bytes (`00 00 01 08 24 ff fc 00 de 00 fa 00 01 00`). No decodable frame, no text.
- **P3.** 879 B in 6 chunks, first chunk at `+2.351 s`, decoded with zero framing errors as the stock/BaseOS console:
  - `U-Boot SPL 2026.10 (Oct 02 2026 - 00:00:00 +0000)` / `DRAM: 1024 MiB`
  - `NOTICE:  BL3-1: v1.0(debug):f30a720`, `Built : 16:02:57, 2024-06-26`, `Next image address = 0x4a000000`, `Next image spsr = 0x1d3`
  - `Linux version 4.9.170 ... #19 SMP PREEMPT Tue May 26 13:58:08 CST 2026`, `bootconsole [earlycon0] enabled`, `rg34xx login:` at `+5.922 s`
- **Status: PASS — repeatability closed.** A second cold boot on the same pad (2026-11-30 20:51) produced 881 B / 17 text lines identical to the first capture, zero line-level differences; the only extra bytes were a 2-byte power-on transient (`00 fe`) decoded as `?`. First line at `+2.733 s`, `login:` at `+5.626 s` (0.38 s later than the first run, within power-on jitter). Step 6's repeat requirement is therefore satisfied and the P3 pad mapping is closed at the "physical TX net" scope only.
- **BL33 observation gap.** SPL and BL31 printed normally and Linux printed again later, yet nothing appeared between them, while the BL33 entry is the candidate slot `0x4a000000`. BL33-entry UART0 writability (clock, SPC, fuse) is therefore still unproven; this capture cannot close it.
- **Kernel-stage silence.** After `bootconsole [earlycon0] enabled` the log jumps straight to `login:` with ~5.5 s of nothing. Physical UART is not the kernel console on this stock image. Do not expect kernel-stage output as a Milestone A acceptance signal.
- **Not established here.** PH1/RX net identity, P2's role, candidate bootability, DRAM ownership, or any safety-gate change.
- **Standing wiring for later passes.** GND (P1) + adapter RX (P3) only. Adapter TXD stays floating. Do not jumper TXD to P2 on the assumption that P2 is RX: P2's role is unidentified, and its measured behaviour is indistinguishable from P3 (0 V when off, ~3.28 V when on), so it may well be another output — two drivers fighting is the failure mode to avoid. Connect TXD to P2 only when a later pass genuinely needs to transmit and P2's identity has been established by independent means.
- No device opening, probing, soldering, card write, target MMIO or payload execution is authorized by this document. The eventual candidate test still requires its own complete preflight and explicit per-test user authorization.

## 2026-11-30 secondary CPU hold-off static evidence and execution gate

The latest identity-matched Boot0/BL31 audit completed successfully: [run #46372381883](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46372381883), [artifact #15354757753](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46372381883/artifacts/15354757753), report `BOOT0-CPU-STARTUP.md`.

- On the normal clean-cold outer-selector path, the 48 KiB SPL2 candidate performs an A32-to-A64 warm-reset handoff and programs the primary RVBAR pair before entering vendor BL31. This is not evidence that CPU2/CPU3 were started.
- The separate inner stock Boot0 CPU reset helper is only conditionally reached under bit 29 of `0x03006248`, whose meaning/value is unknown. It clears a debug power-up request, ORs a one-hot value into `0x09010044`, and clears a bit in `C0_RST_CTRL`. Under the H616 reference map, `0x09010044` is CPU0 RVBARADDR0_H, not CPU2/CPU3 RVBAR high words; do not interpret this as secondary vector programming.
- H616 reference reset-default `C0_RST_CTRL=0x13ff0101` has CPU1–CPU3 asserted. This is family-level reference only; H700 alias semantics and the live reset state have not been read. Native SPL writes the primary RVBAR pair only. The evidence supports **secondary-core hold-off probable, not hardware-verified**.

**Read-only capture helper (host-validated only):** `scripts/read-h700-cpu-state-readonly.py` provides a bounded `/dev/mem` `O_RDONLY` + `pread` snapshot for `VER_REG`, `C0_RST_CTRL`, `C0_CPU_STATUS`, both candidate RVBAR banks (primary `0x09010040`, alternate `0x08100040`, cores 0–3 low/high words), and `DBG_REG0/1`. It does not mmap, write, or try fallback access. The result is a Linux-time snapshot, not a pre-BL33 capture; all addresses/alias semantics remain subject to H700 confirmation. If `/dev/mem` returns EFAULT or any short read, stop and preserve the error; do not use devmem writes, experimental modules, or payload probes as substitutes. The helper is prepared for later use through the already trusted root ADB/SSH environment; no device command was run in this change.

**Pre-execution gate:** before any diagnostic BL33 payload is executed, collect read-only `C0_RST_CTRL (0x09010000)`, `C0_CPU_STATUS (0x09010080)`, `RVBARADDR0–3`, and `DBG_REG0/1` through an already trusted environment. Do not write these registers, do not enable SMP, and do not change shared CPUX PLL settings until CPU1–CPU3 state is established. If the existing trusted environment cannot safely expose these values, keep the gate open; do not substitute a guessed register write or an experimental payload.

This static result does not block continued host-side work or the UART pad-identification preparation. It is a separate execution safety gate. No hardware MMIO, device readback, payload execution, or firmware write occurred in this audit.


## 2026-12-01 UART-enabled minimal LK synthetic execution and full candidate artifact

### UART-enabled minimal LK entry: host synthetic-MMIO execution

- Workflow [H700 minimal LK link regression run #46561793567](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561793567), commit `321d290219f8020610ade2e098eafb19342b20ea`, artifact #15446520536, completed successfully.
- The artifact contains the UART opt-in ELF (75,820 B, SHA-256 `9ddec9aa4630e9817d174e394045c09d41e3e8703869d5896a113750e2900c56`), raw (6,420 B, SHA-256 `3ce4ce1e5a9c147e47b8a3a38a188e65dab933a31b26e93181a9ec587fdae41a`), map, vendor-header package and `uart0-minimal-entry-unicorn.json`.
- Unicorn executed `_start → lk_bl33_entry → kmain → h700_minimal_boot → _dputs → platform_halt`; the synthetic UART0 model captured exactly `H700_MINIMAL_LK_ENTRY\n`. It performed 22 reads of `UART0.USR` and 22 writes to `UART0.THR`, and rejected every other external access. The runtime span is 14,652 B, `_end=0x4a00393c`, and the 8 KiB stack is `[0x4a001918,0x4a003918)`.
- This proves the linked software control flow and the intended USR/THR access sequence only. `USR.TFNF` is forced ready in the model; there is no physical clock, SPC/fuse, pad, FIFO, electrical or BL31-to-BL33 silicon handoff model. `bootable=false`, `installable=false`, `hardware_qualified=false`, `device_io_performed=false`, `payload_execution_authorized=false` remain unchanged.

### Full-disk candidate reproduced and uploaded

- Workflow [h700-uart-native-reproduction run #46561380945](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46561380945), commit `d7c8d874a32e4e7601221c3560ad06b4e20991b9`, completed successfully; candidate artifact #15446063411.
- Candidate `rg34xx-h700-test-candidate.img`: 1,498,415,104 B, SHA-256 `88d6ec7501379c6caa769a20dcc60047065154481a70f38ff842e228536b8918`. The compressed `.img.zst` is 93,876,875 B, SHA-256 `6cbcc52dd830ba12c127eb13b4e39fc19911caa721888fc32fbaae8dcd5d4cd2`; downloaded artifact passed `zstd -t`.
- `candidate-artifact.json` and `preflight.json` both report all five readback checks true and `source_unchanged=true`. Candidate changes remain limited to the 59-byte capsule delta and 19,582 firmware bytes inside the 32 KiB loader extent; no other full-disk differences.
- This is a reproducible host candidate, not a bootable/installable image and not authorization to write a TF card. Memory ownership and single-execution authorization remain separate closed gates. No device I/O, card write, payload execution or hardware readback occurred.