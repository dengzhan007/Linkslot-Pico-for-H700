# RG34XX / H700 single-core startup static audit

Date: 2026-11-26

Status: **CPU0-ONLY INITIAL HANDOFF IS A HYPOTHESIS; CPU1–CPU3 STATE IS UNKNOWN AT BL33 ENTRY AND THROUGHOUT LK LIFETIME.**
This is a host-only review of the exact uploaded Boot0 image, pinned BaseOS SPL
source, matched BL31 monitor payload, and the H616 register manual as a family
reference. It is not a live CPUCFG readback and does not authorize executing a
new BL33 payload.

## 1. Inputs and reproducibility

Primary Boot0 capture:

- File: `reports/rg34xx-inventory-20261126-timer/boot0-primary.bin`
- Size: 131,072 bytes
- SHA-256: `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`
- eGON checksum: valid
- Load address used for disassembly: `0x00020000`

The file named `boot0-secondary.bin` is a second Boot0 image copy/slot, not
CPU1 firmware. The two 128 KiB captures should not be confused with per-core
firmware images.

The exact static audit is automated by:

- `scripts/audit-rg34xx-boot0-cpu-reset.py`
- `scripts/audit-rg34xx-bl31-memory.py`
- `scripts/test-audit-rg34xx-bl31-memory.py`

CI: [#45808401081](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45808401081)
(commit `fc5901ee49b502eab298a52b7e38add8f9611a66`), all steps passed.
Artifacts:
- Boot0 source capture: [15109809483](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45808401081/artifacts/15109809483)
- BL31 / Boot0 audit report and reachable disassembly:
  [15110218249](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45808401081/artifacts/15110218249)

## 2. Boot0 Thumb routine

Boot0 is loaded at `0x20000`. The relevant routine and caller are:

- Reset helper: PC `0x221e0`, file offset `0x31e0`（**corrected 2026-11-29**：早前写作 PC `0x231e0`，那是把 file offset 直接当 VMA；本文件已声明 Boot0 载入 `0x20000`，故 VMA 须减 `0x1000`）
- Caller / feature gate: PC `0x22224`（同上，早前写作 `0x23224`）
- Gate register: `0x03006248`, inside the H616 SID peripheral address window
  `[0x03006000,0x03007000)` at offset `0x248`.
- Gate instruction sequence: load word, `LSLS r3, r3, #2`, then `BPL`.

The shift moves original bit 29 into N. If bit 29 is clear, the branch skips
the two helper calls. If bit 29 is set, the caller invokes the helper with
`r0=2` and `r0=3`. The helper is not called with `r0=1`. The public H616
manual register tables do not define the word at SID offset `0x248`, so its
bit29 meaning is unknown. The audit does not dump or interpret the full SID
block; a future pre-BL33 device snapshot should expose only this single masked
bit (`(readl(0x03006248) >> 29) & 1`) to avoid collecting unrelated chip data.

The helper computes the one-hot mask `1 << r0` and performs these operations:

1. Read/modify/write `0x090100c4`: clear the selected bit.
2. Read/modify/write `0x09010044`: OR the selected one-hot bit into the word.
3. Read/modify/write `0x09010000`: write `value & ~(1 << r0)`.

For the H616 reference semantics of `C0_RST_CTRL[3:0]`, zero asserts a core reset and one deasserts it. Therefore step 3 **clears** the selected core reset bit; it does not release the core. If the register still has the H616 power-on default low nibble `0x1`, CPU1-CPU3 remain reset and CPU0 is released. The Boot0 code does not establish the live pre-helper value of the register, so this remains a conditional inference, not a measured result.

## 3. Register-reference limits and anomalies

The H616 User Manual v1.0 describes the cluster register block at
`C0_CPUX_CFG = 0x09010000`:

| Address | H616 register name |
|---|---|
| `0x09010000` | `C0_RST_CTRL` |
| `0x09010010` | `C0_CTRL_REG0` |
| `0x09010040` / `+0x44` | CPU0 RVBAR low / high |
| `0x09010048` / `+0x4c` | CPU1 RVBAR low / high |
| `0x09010050` / `+0x54` | CPU2 RVBAR low / high |
| `0x09010058` / `+0x5c` | CPU3 RVBAR low / high |
| `0x09010080` | `C0_CPU_STATUS` |
| `0x090100c0` / `+0xc4` | `DBG_REG0` / `DBG_REG1` |

Two target-specific discrepancies must remain open:

- Boot0 ORs the core2/core3 mask into `0x09010044`. In the H616 manual
  this is `RVBARADDR0_H`, the **CPU0** reset-vector high word; CPU2 and CPU3
  have separate high registers at `0x09010054` and `0x0901005c`. Do not
  interpret the write to `0x09010044` as per-core RVBAR programming. Its
  purpose on the RG34XX H700 has not been identified, and it must not be
  modified based on the H616 register naming alone.
- The helper writes `DBG_REG1.C_DBGPWRUPREQ[3:0]`, but the H616 manual marks
  those bits read-only. The H700 behavior may differ; the effective result of
  this write is not established.

The same H616 reference gives `C0_RST_CTRL` reset default
`0x13ff0101`: low bits [3:0] are `0001b`; zero asserts reset and one
deasserts reset. This is useful family-level evidence, not proof that the H700
register default or the device's live value is identical.

Reference: H616 User Manual v1.0, §3.1 (SID window) and
§3.2.4–3.2.5.17, pp.30, 35–41:
https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf

## 4. Native SPL and BL31 cross-check

Pinned BaseOS source:
`dengzhan007/BaseOS-MultiFrontend` commit
`cbe253a43f46cf551cc9a6c79a84015bde3686cf`.

The native SPL handoff selects and writes one primary RVBAR low/high pair:

- `writel(0x48000000, (void *)rvbar)`
- `writel(0, (void *)(rvbar + 4))`

The selected base is `0x09010040` for the H616 branch, or the alternate
`0x08100040` branch. The reviewed handoff function contains no direct write
to `C0_RST_CTRL` and no writes to the other per-core RVBAR offsets.

The matched BL31 control-flow audit recovers these CPU-related MMIO writes:

- `0x09010010` (`C0_CTRL_REG0`) at `0x48002fb4`
- `0x08100020` (CPU subsystem control) at `0x48002fc8`

It does not recover direct references to `C0_RST_CTRL`, `DBG_REG1`, or
CPU1-CPU3 RVBAR address registers. The `C0_CTRL_REG0` path sets the CPU0
AArch64 mode bit when its board-selection branch is taken. This is bounded
static evidence only; indirect address calculation, secure firmware services,
other exception paths and runtime CPU-control behavior are not fully modeled.


## 5. BL31 PSCI CPU_ON callback (confirmed in the matched binary)

A separate exact-binary audit now follows the platform operation table and its
indirect dispatch, rather than relying only on the instructions reachable by
direct branches from BL31's first entry.

- The platform ops table is at `0x480165f8`. Its nine 64-bit entries are:
  `0x48002510, 0x4800254c, 0x4800264c, 0x48002878, 0x48002680,
  0x480026c4, 0x480025a0, 0x48002574, 0x48002544`.
- Setup code at `0x480029bc` stores this table pointer through its output
  pointer; the registration callsite is `0x48009dec`.
- The global string `psci_plat_pm_ops` is present. Dispatch code loads the
  global pointer at `0x4801bfc0`, loads offset `+8` (the second function
  pointer), moves it to `x5`, and branches through `x5` at
  `0x48008640`. A second path repeats the slot selection at
  `0x480086a0..0x480086dc`.
- In the standard TF-A `plat_psci_ops_t` layout, the second member is
  `pwr_domain_on`. The selected callback is `0x4800254c`; its BL at
  `0x4800255c` reaches `0x48002d78`.
- Table slot +56, the standard `pwr_domain_on_finish` member, is also
  non-null at `0x48002574`. Standard TF-A PSCI setup advertises
  `PSCI_CPU_ON_AARCH64`, FID `0xc4000003`, when both power-on callbacks
  are non-null. The matched table satisfies that condition, subject to
  the exact vendor implementation retaining the standard TF-A setup rule.
- The low-level routine receives a target core index in `W0` and a
  non-secure entry address in `X1`. It programs a per-core RVBAR, then
  executes a SoC-selected power/reset sequence. One branch accesses
  `C0_RST_CTRL=0x09010000`, `C0_CTRL_REG0=0x09010010`,
  `AON_POWERON_RESET=0x07000440`, `AON_CLAMP=0x07000444` and
  `DBG_REG0=0x090100c0`.
- The selector register `0x03000024` is SYS_CFG VER_REG (H616 family
  reference), **not** the SID window. The H616 manual lists SYS_CFG base
  `0x03000000` and VER_REG offset `0x24` (page 133). Its public field
  table documents bits [13:8] but leaves [7:0] undefined (page 134); the
  firmware's low-bit die selector is therefore not described by that manual.
- BL31 reads VER_REG and tests `VER_REG & 7`. The decoded RVBAR helper
  selects:
  - low3 = 0: `0x09010040 + core * 8`
  - low3 = 1..7: `0x08100040 + core * 8`
- The pinned BaseOS native SPL at commit
  `cbe253a43f46cf551cc9a6c79a84015bde3686cf` uses
  `(readl(0x03000024) & 7) == 2` to select the alternate bank
  `0x08100040`; otherwise it selects `0x09010040`.
- **This is a real selector-rule mismatch.** The two implementations agree
  only for VER_REG low3 values `0` and `2`; they diverge for
  `1, 3, 4, 5, 6, 7`. If the target value is one of those six values,
  the initial SPL CPU0 RVBAR bank and the later BL31 PSCI per-core RVBAR
  bank would differ. No claim is made that the target currently has one of
  those values.
- The H616-oriented linux-sunxi tools database independently associates
  H616 with main RVBAR bank `0x09010040`, alternate bank `0x08100040`,
  and VER_REG `0x03000024`. Its FEL helper treats a nonzero low byte as
  the alternate die. Upstream U-Boot's sunxi Kconfig likewise describes
  SRAM_VER_REG[7:0] as the H616 variant selector and uses the alternate
  bank when nonzero. These corroborate the *existence* of a die selector,
  but they do not resolve the different equality test in this project's
  pinned SPL or establish H700-specific semantics.
- The target selector value has not been read. A trusted read-only probe
  needs only `readl(0x03000024) & 7`; do not dump the full SYS_CFG word.
  Do not change the SPL or BL31 selector based on H616 naming alone. First
  establish the target value and intended H700 mapping, then make both
  stages use one identical tested rule.
- Added `scripts/read-h700-rvbar-selector-readonly.py`: run it as root on
  the running RG34XX/H700 Linux system with
  `python3 scripts/read-h700-rvbar-selector-readonly.py --json`. It opens
  `/dev/mem` with `O_RDONLY`, performs one 32-bit read at
  `0x03000024`, and emits only the masked low-three-bit value plus each
  stage's calculated bank and match status. It never prints the raw word,
  reads no other register, and performs no MMIO write.
- A Linux-runtime selector sample is useful because VER_REG is a version
  selector, but it is not a pre-BL33 readback of CPU reset/status state.
  The latter remains a separate early-handoff gate.

References:
- H616 User Manual v1.0, SYS_CFG/VER_REG register list and field table,
  pages 133–134:
  https://linux-sunxi.org/images/1/1d/H616_User_Manual_V1.0.pdf
- linux-sunxi RVBAR/die-variant database:
  https://github.com/linux-sunxi/sunxi-tools/blob/master/soc_info.c
- linux-sunxi FEL alternate-RVBAR selection:
  https://github.com/linux-sunxi/sunxi-tools/blob/master/fel.c
- Upstream U-Boot H616 alternate RVBAR Kconfig explanation:
  https://qemu.googlesource.com/u-boot/+/c7aafb20ce9937f1e178ded46d8f22742f54c982/arch/arm/mach-sunxi/Kconfig

This is strong static evidence that the matched vendor BL31 **can start
secondary CPUs on a PSCI power-on request**. It is not evidence that BL31
automatically starts them during its initial handoff to BL33. The current
diagnostic BL33 must not call PSCI CPU_ON unless SMP/coherency and per-core
initialization are deliberately implemented and reviewed.

Reproducible CI:
[#45816600012](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45816600012)
passed. The exact vendor source revision and callback ABI have not been
recovered; the mapping to `pwr_domain_on` uses the standard TF-A operation
table layout plus the matched binary's registration/dispatch structure.
Reference interface:
https://github.com/ARM-software/arm-trusted-firmware/blob/master/include/lib/psci/psci.h

## 6. Current assessment

| Core | Static source evidence | Confidence |
|---|---|---|
| CPU0 | Native SPL programs the primary RVBAR; BL31 has a CPU0 mode setup path | High for primary handoff |
| CPU1 | Boot0 helper does not target it; BL31's PSCI callback can power it on on request | **UNKNOWN at BL33 entry and throughout LK lifetime** |
| CPU2 | Boot0 may alter reset state only under an undocumented gate; BL31 PSCI callback can release it on request | **UNKNOWN at BL33 entry and throughout LK lifetime** |
| CPU3 | Same unresolved Boot0 gate and request-driven BL31 PSCI path as CPU2 | **UNKNOWN at BL33 entry and throughout LK lifetime** |

The combined evidence supports a CPU0-only **initial handoff** hypothesis,
but BL31 contains a callable PSCI CPU_ON path that can later release a
secondary core. This does **not** close the single-core startup gate. The
exact target H700 register semantics, bit29 feature-gate value, pre-BL31
mutations, and state at BL33 entry remain unmeasured.

### Direct-SPL route delta (2026-12-08)

A separate bounded host audit of the exact direct-SPL final ELF and captured
`.config` found that this build disables U-Boot multi-entry, spin-table,
`CONFIG_ARMV8_PSCI`, and SMP-enable startup; its weak `smp_kick_all_cpus`
hook is a one-instruction `ret`. The compiled AArch32 RMR hook writes only
one selected primary RVBAR pointer before resetting the current core. It does
not write the secondary RVBAR offsets in that hook. See
[direct-SPL CPU startup audit](h700-direct-spl-cpu-startup-audit-20261208.md).

This narrows what the **direct-SPL code itself** initiates; it does not prove
the state inherited from outer/inner Boot0, nor CPU1–CPU3 live reset, power,
coherency, or parking at BL33 entry. The H700 selector value and register
semantics also remain unobserved. Keep the single-core gate **UNKNOWN** until a
trusted read-only pre-BL33 snapshot is available. Do not invoke the matched
BL31 `PSCI_AFFINITY_INFO` helper as a probe: the prior audit showed that this
path writes CPU-control registers.

## 6.1 Linux-time CPU and PSCI inventory (2026-12-02)

The second RG34XX root-ADB read-only inventory
([`reports/rg34xx-inventory-20261202/README.md`](https://github.com/dengzhan007/Linkslot-Pico-for-H700/blob/reports/reports/rg34xx-inventory-20261202/README.md))
records:

- Linux `4.9.170 #19` has `CONFIG_ARM_PSCI_FW=y`,
  `CONFIG_DMA_SUNXI=y` and `CONFIG_SUNXI_IOMMU=y`.
- At the time Linux was running, `/sys/devices/system/cpu/online` and
  `present` both reported `0-3`; CPU0–CPU3 shared one `cpufreq-dt`
  policy.
- The live platform-device listing contains
  `1f01c00.s_cpuscfg` (`allwinner,s_cpuscfg`), but the captured excerpt
  shows no bound driver symlink for that node.

These are useful post-kernel-handoff facts only. Linux may have brought up
secondary CPUs after BL33; the four CPUs being online now does not show
whether CPU1–CPU3 were held in reset, parked, or otherwise inactive at the
earlier BL31→BL33 transition. Likewise, the lack of a Linux driver symlink
for `s_cpuscfg` does not establish that the controller was untouched by
Boot0, SPL, BL31 or secure firmware. The config flag
`CONFIG_ARM_PSCI_FW=y` confirms Linux was built with PSCI firmware support;
it does not show a PSCI CPU_ON call occurred during initial handoff.

**Updated conclusion:** CPU1–CPU3 remain UNKNOWN at BL33 entry. CPU0-only
must remain an LK policy constraint (do not issue PSCI CPU_ON, enable SMP,
or assume shared-core quiescence) until trusted pre-BL33 or otherwise
time-correlated evidence establishes the state and its lifetime. This Linux
inventory does not change the gate.

## 6.2 2026-12-02 whole-image CPUCFG callback cross-check

Workflow [#591](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46840179359)
re-ran the matched-BL31 full-image scanner (monitor SHA
`676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`).
The candidate report contains 20 C0 CPUX_CFG and 4 CPU_SUBSYSTEM decoded
memory-operation candidates; these are overlapping-decode candidate counts,
not unique transactions or runtime observations.

The primary-entry reachable disassembly narrows the initial CPUCFG path to
the CPU0 mode-selection helper at `0x48002f9c`–`0x48002fd0`. It reads
`VER_REG[2:0]` via `0x48002d18` and selects one of two CPU0 mode-control
register paths: `C0_CTRL_REG0` at `0x09010010` (set bit 24 when low3 is zero),
or `CPU_SUBSYS_CTRL` at `0x08100020` (set bit 0 when low3 is nonzero).
This is a CPU0 execution-mode setup path. It is **not** a readback of
`C0_RST_CTRL`, `C0_CPU_STATUS`, or CPU1–CPU3 reset/RVBAR state.

The separate PSCI `affinst_on` table member at `0x4800254c` calls the
low-level CPU_ON sequence at `0x48002d78`. That request-driven function
programs the selected per-core RVBAR and changes target-core reset, power,
clamp, mode and debug-control registers, including `C0_RST_CTRL`,
`C0_CTRL_REG0`, `AON_POWERON_RESET`, `AON_CLAMP` and `DBG_REG0`. Its
presence proves a later PSCI request can alter a secondary core's state;
it does not show that the callback ran during initial BL31→BL33 handoff.

The earlier whole-image scan had not yet assigned the non-entry CPUCFG
candidates to a callable firmware interface. Workflow #614 now maps a
subset to the standard PSCI `AFFINITY_INFO` SMC64 route; see §6.3. This
identifies a callable request path and its register side effects, not a
runtime invocation or initial-handoff activity. Other unassigned paths
must remain UNKNOWN; do not label them CPU_OFF or suspend without a
separate dispatch/call-site proof.

**Updated CPU-state conclusion:** the scan strengthens the distinction
between CPU0's initial mode setup and later CPU-management callbacks, but it
does not determine CPU1–CPU3 state at BL33 entry. Keep CPU1–CPU3 UNKNOWN;
do not enable SMP, issue PSCI CPU_ON, or assume all secondary cores are
quiescent. No device MMIO, new payload execution or boot-media write occurred.

## 6.3 PSCI AFFINITY_INFO is a callable, side-effecting CPU-state path

Workflow [#614](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46844534953)
pins the dispatch and complete helper body in the matched monitor
(107,216 bytes; SHA-256
`676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31`).
The standard PSCI SMC64 function ID is `0xC4000004` (`PSCI_AFFINITY_INFO`);
Arm TF-A defines the same ID in its PSCI interface.

### Dispatch and argument flow

- The common SMC dispatcher at `0x4800989c` selects its SMC64 fast-call path.
- It adds `0x3bffffff` to the 32-bit FID; `0xc4000004` wraps to table index
  `3`. The dispatch byte at `0x48017f58 + 3` is `0x04`.
- The signed table offset resolves to branch target `0x48009980`, which calls
  handler `0x480097e0`.
- At the SMC ABI boundary, target affinity is in `X1` and the lowest affinity
  level is in `X2`. The dispatcher remaps them to handler-entry `X0` and
  `X1`, respectively. After affinity checks, the handler extracts MPIDR
  `Aff0` with `UXTB` at `0x4800982c` and passes that core index to the helper.
- The handler calls trampoline `0x480029b8`, which branches to the full
  helper `[0x48002eb8,0x48002f9c)`.

### Observed helper behavior in the matched binary

The helper first polls `C0_CPU_STATUS` at `0x09010080` until bit
`1 << (Aff0 + 0x10)` is set. It then follows one of two code paths based on
the return value of the selector helper at `0x48002d18`:

- One branch reads `DBG_REG0` (`0x090100c0`), clears the selected core bit
  and writes it back; reads `AON_CLAMP` (`0x07000444`), sets the selected
  core bit and writes it back; then reads `C0_RST_CTRL` (`0x09010000`),
  sets the selected core bit and writes it back.
- The other branch computes `0x09010060 + 4*Aff0`, clears bit 8 and writes
  the word, then reads `0x07000470 + 4*Aff0`, sets bit 1 and writes it,
  then reads the `0x09010060 + 4*Aff0` word again and sets bit 0.
- Both branches converge on a per-core word at `0x70000450 + 4*Aff0`;
  if its value is not `0xff`, the helper writes `0xff`.

The code proves these address calculations and read/write operations in the
matched binary. It does **not** establish the exact H700 field names or
electrical/power semantics for `0x09010060 + 4*Aff0`,
`0x07000470 + 4*Aff0` or `0x70000450 + 4*Aff0`. Those remain unclassified;
the H616 register map is not sufficient to name H700-only/undocumented
fields.

### Safety and P1 consequence

Although the FID is named `PSCI_AFFINITY_INFO`, this vendor implementation
does not provide a passive status read: a valid request can poll CPU status
and modify debug, clamp, reset and per-core control words. **Do not call
`PSCI_AFFINITY_INFO` as a diagnostic probe** and do not infer that invoking
it would be a safe way to discover CPU1–CPU3 state.

The dispatch path is callable through an SMC request, but there is no
evidence that it was invoked during the initial BL31→BL33 handoff. This
finding does not establish whether CPU1–CPU3 were released, parked or held
in reset at BL33 entry. Their state remains **UNKNOWN**; CPU0-only remains
an LK policy constraint. No device SMC, MMIO read/write or payload execution
was performed by this audit.

CI: [#614](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46844534953);
artifact: [#15586280716](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46844534953/artifacts/15586280716).

## 7. Required proof before executing diagnostic BL33

Collect a read-only snapshot from a trusted **pre-BL33** environment (not from
normal Linux after the kernel has brought CPUs online):

- `C0_RST_CTRL`: `0x09010000`
- `C0_CPU_STATUS`: `0x09010080`
- `RVBARADDR0_L/H`: `0x09010040`, `0x09010044`
- `RVBARADDR1_L/H`: `0x09010048`, `0x0901004c`
- `RVBARADDR2_L/H`: `0x09010050`, `0x09010054`
- `RVBARADDR3_L/H`: `0x09010058`, `0x0901005c`
- `DBG_REG0/1`: `0x090100c0`, `0x090100c4`
- `CPU_SUBSYS_CTRL` relevant status: base `0x08100000`

For H616, `C0_CPU_STATUS[27:24]` reports per-core AMP/SMP mode
(`0=AMP`, `1=SMP`) and `[19:16]` reports per-core WFI standby; these
fields help interpret a snapshot but do not replace reading `C0_RST_CTRL`.
H700 field equivalence must be confirmed before decoding the live values.

Do not enable SMP, assign `MEMBASE/MEMSIZE`, set
`H700_MEMORY_LAYOUT_APPROVED`, write Boot0/TOC1/SD, or execute a new BL33
payload until the live handoff state and recovery path have been reviewed.
No hardware MMIO read/write, boot-media write, flash, or payload execution
was performed during this audit.


## Runtime selector probe result — /dev/mem is unusable on this kernel (2026-11-26)

The read-only collector was run on the connected RG34XX and reached the
actual register-read operation, but **no selector value was obtained**.

- Report commit:
  `8c084fc21ca29b9afa341adca944c7d553417e29`; report folder:
  [reports/rg34xx-rvbar-selector-20261126](https://github.com/dengzhan007/Linkslot-Pico-for-H700/tree/reports/reports/rg34xx-rvbar-selector-20261126).
- Target: Linux `4.9.170 #19`, shell identity `uid=0(root)`. The image has
  no system `python3` in PATH, so the portable CPython 3.12.16 bundled with
  the LEI-V4 frontend was used. The script copy matched the host MD5
  `2739be359c087d9bae318dc461bf2d73`.
- One read was attempted: `os.pread(fd, 4, 0x03000024)` on an
  `O_RDONLY` `/dev/mem` descriptor. It returned `[Errno 14] Bad address`,
  exit 2, and zero stdout bytes. A separate `dd` of the same address
  returned the same EFAULT.
- The earlier PIO capture probe independently found the same
  offset-independent failure at offset 0, a single byte, and a full page
  of low RAM. `CONFIG_DEVMEM=y`; `CONFIG_STRICT_DEVMEM` is not set.
  Therefore this is not a selector-address-specific failure or a Python
  `pread` incompatibility, and the common strict-devmem `EPERM` gate is
  not the explanation.
- The device report found no SYS_CFG register node in the available
  debugfs register views: no sunxi register-dump node, and
  `debugfs/regmap` lists only four unrelated devices. No debugfs mount,
  module load, boot-argument modification, kernel-protection weakening,
  MMIO write or boot-media write was attempted.

**Interpretation:** the target's `VER_REG[2:0]` remains unknown. The failure
must not be converted into a guessed value or inferred from H616-family
references. Stop all userspace `/dev/mem` retries on this kernel. A future
runtime sample requires a reviewed kernel-side mapping/read interface for
SYS_CFG; a pre-BL33 instrumented capture is additionally required to prove
the CPU reset/RVBAR state at initial handoff. Neither path has been built or
run. The SPL/BL31 selector mismatch is still open, and no selector code
change is justified.

`hardware_applied=0`; the matched diagnostic BL33 has not been executed or
flashed, and SMP remains disabled.


## Kernel-module preflight and LK-side MMU alternative (2026-11-26)

The latest read-only device preflight is committed on the reports branch at
`2963c8c479486a98c5202dad86e14dbe6e0f466f`:

- Report: [rg34xx-kmod-preflight-20261126](https://github.com/dengzhan007/Linkslot-Pico-for-H700/tree/reports/reports/rg34xx-kmod-preflight-20261126).
- The running Linux `4.9.170 #19` has `CONFIG_MODULES=y`,
  `CONFIG_MODULE_UNLOAD=y`, `CONFIG_KALLSYMS=y`, `CONFIG_DEVMEM=y`,
  and `CONFIG_STRICT_DEVMEM` unset.
- It has no `/lib/modules/4.9.170/build`, kernel `Makefile`,
  `Module.symvers`, or `/usr/src/linux*`. Thus a version-matched
  out-of-tree module cannot be built from the installed image.
- `syscon` is registered, but debugfs/regmap exposes only four unrelated
  devices; there is no SYS_CFG regmap view. `/proc/iomem` lists the PIO
  sub-range but no separate resource for SYS_CFG at `0x03000000`.
- No module was built or loaded and no register was accessed. The
  `/dev/mem` EFAULT is not a selector value. Stop userspace retries.

### Existing LK MMU coverage

The H700 LK hook `platform/h700/arch/h700_pio_mmu_mapping.c` calls
`arm_mmu_map_section(0x03000000, 0x03000000, DEVICE_SHARED | RW | XN)`
before `arch_enable_mmu()`. The 1 MiB AArch32 section is
`[0x03000000, 0x03100000)`, so it contains both:

- SYS_CFG VER_REG at `0x03000024`;
- RG34XX PIO at `0x0300b000`.

The mapping is installed by `arch_early_init` before
`target_early_init`. Compile-time assertions and the host fake-MMU regression
now pin both addresses to this section. This closes a *page-table coverage*
question only; it does not prove that BL31 leaves SYS_CFG readable from the
eventual BL33 security state, that the peripheral bus responds, or that the
register read is fault-free.

### Next safe experiment

The preferred next step is no longer an on-device kernel module. It is a
narrow LK-only diagnostic design:

1. Review the pinned LK AArch32 Data Abort vector and exception frame contract.
2. Add a recovery-contained accessor that attempts exactly one aligned
   32-bit read at `0x03000024`; on abort it records a fault status and resumes
   without retrying. No writes, other addresses, or broad register dump.
3. Decide how the masked value `VER_REG & 7` / fault status is returned without
   allocating memory or changing the boot-media contract.
4. Only after the source path and recovery are host-tested should a diagnostic
   BL33 execution be considered, with the existing recovery/rollback plan.

A post-entry LK read can establish a later VER_REG value, but **cannot**
prove the reset/RVBAR registers' state at the earlier BL31→BL33 handoff.
That remains a distinct pre-BL33 capture gate. The selector-rule mismatch
between the pinned SPL and BL31 remains unresolved; no code change is
authorized by a guessed value.

`hardware_applied=0`; no MMIO read/write was performed by this report.


## Data Abort recovery constraint (2026-11-26)

The exact GammaOS LK pin `9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`
uses `arch/arm/exceptions.S::arm_data_abort` to save an AArch32 fault frame
and branch to `arm_data_abort_handler`. The handler in
`arch/arm/faults.c` calls `exception_die(frame, -8, ...)`, whose terminal
path calls `halt()` and loops. The current path is **fatal**, not recoverable.

Therefore the new LK-side MMU coverage assertions do not authorize a read of
SYS_CFG or PIO. A contained diagnostic needs a separately reviewed assembly
exception-return path that restores the complete saved context and returns
only when the fault PC matches the one probe load. Unrelated Data Aborts must
still halt. The saved frame includes SPSR, user/system SP and LR, r0-r12 and
the abort LR/PC field; PC adjustment must follow the pinned ARM exception
semantics and the probe instruction's execution state/width.

The detailed source inventory and requirements are in
[h700-lk-data-abort-recovery-audit.md](h700-lk-data-abort-recovery-audit.md).
No register read or write was made; `hardware_applied=0`.


## 6. 2026-11-27 — CI #94 revalidation and interpretation boundary

The same captured Boot0 primary and matched monitor were re-audited by
[BL31 static audit #94](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45956263984).
The complete `audit-matched-bl31` job passed; its generated
[Boot0/BL31 report artifact](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45956263984/artifacts/15178254258)
and separate [read-only source capture](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45956263984/artifacts/15178074907)
preserve the binary inputs and machine-readable results.

The generated `BOOT0-CPU-STARTUP.md` makes the reset-bit interpretation
explicit:

- Boot0's helper is called only for core indices 2 and 3, gated by bit 29 of
  `0x03006248`; it is not called with core index 1.
- The helper writes `C0_RST_CTRL & ~(1 << core)` at `0x09010000`.
  Under the H616 family reference semantics, a zero bit asserts reset and a
  one bit deasserts reset. This operation therefore cannot release the
  selected core; from an asserted state it leaves reset asserted, and from a
  deasserted state it asserts reset. It does **not** prove that CPU1 receives
  an explicit helper call.
- The reset default `0x13ff0101` comes from the H616 manual, not an H700
  live readback. The exact H700 meaning of `0x03006248[29]` remains unknown.
- `0x09010044` is named CPU0 RVBARADDR0_H in the H616 manual, while the
  helper ORs core2/core3 one-hot masks into it. This discrepancy remains
  unresolved and must not be “fixed” by speculative writes.

Consequently, CPU1–CPU3 hold-off remains **PROBABLE, not device-verified**.
Do not enable SMP or execute a diagnostic BL33 on the strength of this static
result alone. Before any such execution, obtain a trusted read-only
pre-BL33 snapshot of `C0_RST_CTRL` (`0x09010000`), `C0_CPU_STATUS`
(`0x09010080`), RVBARADDR0–3 and DBG_REG0/1, plus the single masked
feature bit `(readl(0x03006248) >> 29) & 1`. Do not read/dump the full SID
window and do not use an uncontained `/dev/mem`/mmap path.

The #94 report and capture were generated by host-side static analysis only.
No CPUCFG read/write, Boot0/TOC1 write, flash operation or payload execution
was performed. `hardware_applied=0` remains unchanged.


## 8. Reconciliation update — BL33 entry snapshot does not prove secondary-core hold-off (2026-11-29)

The older wording in the opening status and parts of this audit describing CPU1–CPU3 initial hold-off as “probable” must not be interpreted as a qualification result. The combined Boot0/SPL/BL31 review leaves their state **UNKNOWN** at the exact BL33 entry boundary:

- Boot0's helper is gated by undocumented `0x03006248[29]`, is called only for core indices 2 and 3, and clears selected bits in `C0_RST_CTRL` under H616 reference semantics. The H700 bit meaning and live register semantics are not established. Its unusual `0x09010044` write must not be decoded as CPU2/3 RVBAR using H616 names.
- The native SPL handoff writes only the selected primary RVBAR pair in the reviewed function. This is not a complete proof that secondary cores remain reset: earlier Boot0 state, monitor preparation, other SPL code, reset defaults and warm-reset state are not fully closed.
- BL31's PSCI CPU_ON callback is request-driven. It proves a later route can power a core on, not that the monitor automatically starts cores during initial BL33 entry.
- The existing CRT0 entry snapshot records only SP, LR, R4 and CPSR. Its observed contract is AArch32 SVC (`CPSR.M=0x13`) with IRQ/FIQ masked for the reported `0x1d3` sample. It does not capture the original R0–R3/R8–R12, SCTLR, SCR/security state, GIC state, CPUCFG reset/status/RVBAR registers, or any secondary-core execution state. It is a software entry-context breadcrumb, not a hardware handoff-state snapshot.
- The CRT0 wrapper changes VBAR immediately after the four-value capture. It does not read or write CPUCFG/PSCI state. Expanding the capture requires a separately reviewed entry ABI design because the wrapper must preserve incoming registers before using scratch registers and must publish data only after BSS initialization without losing the pre-clear sample.

Therefore CPU0-only remains a **design constraint to be enforced**, not a demonstrated device property. Do not use this audit to justify enabling SMP, sharing unsynchronized heap/VFS state, or executing a diagnostic payload. Required closure remains a reviewed pre-BL33 source/control-flow proof or a separately authorized, recovery-contained early capture of the relevant CPUCFG state. No hardware access or payload execution was performed for this update.
