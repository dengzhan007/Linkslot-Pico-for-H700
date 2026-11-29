# H700 Generic Timer and GIC evidence review — 2026-11-29

## Scope and evidence classes

This review now includes a publicly posted decompiled RG34XX DTB dump, in addition to a `sun50iw9p1` Linux 4.9 family source tree and H700 runtime logs. The project now independently decodes its own pinned RG34XX TOC1 DTB in CI. The inventory DTB is 144,384 bytes with SHA-256 `c28c87380ffab00148bf4dc457e70b8c6c576470dcfbc53df64addddf89603a1`; the CI audit verifies this hash, and the host unit test now asserts the GIC/timer topology directly from the parsed FDT. The third-party gist is a corroborating cross-reference, not the primary evidence.

Pinned public source:
- [sun50iw9p1.dtsi at CrealityTech/sonic_pad_os commit 7f37a7f](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/linux-4.9/arch/arm64/boot/dts/sunxi/sun50iw9p1.dtsi)
- [sun50iw9p1-pinctrl.dtsi at the same commit](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/linux-4.9/arch/arm64/boot/dts/sunxi/sun50iw9p1-pinctrl.dtsi)
- [RG34XX bootlog and decompiled target DTB gist](https://gist.github.com/macromorgan/3e12146a63b53c5b61e4e3c7d4547a0e) (created 2024-12-16; DTB excerpt is near the end of the gist)
- [BaseOS H700 boot-speed kernel log at commit d299e271](https://github.com/pvaibhav/BaseOS/blob/d299e27139abf2b2f5e83489c2b8537405b5c9d0/experiments/h700-boot-speed/evidence/kernel-initcalls-full.dmesg)

## Source facts found

The public `sun50iw9p1.dtsi` declares:
- GIC compatible strings `arm,cortex-a15-gic` and `arm,cortex-a9-gic`.
- Distributor register region `0x03021000..0x03021fff`.
- CPU interface region `0x03022000..0x03023fff`.
- Additional virtualization regions at `0x03024000` and `0x03026000`.
- A GIC maintenance PPI declaration of ID 9.
- `arm,armv8-timer` with four PPI entries, in DT order 13, 14, 11, 10, and `clock-frequency = 24000000`.

The matching BaseOS H700 Linux 4.9 boot log reports:
- `arm_arch_timer: Architected cp15 timer(s) running at 24.00MHz (virt)`.
- `arch_sys_counter` at 24 MHz and a 56-bit sched_clock.
- All four Cortex-A53 CPUs started at EL1.

This establishes that the Linux runtime on the observed H700 software stack uses the ARM architected virtual timer at 24 MHz. At the time this section was first written, the matched BL31 entry-register trace had not yet been incorporated. The later section **Matched BL31 timer-access handoff** supersedes the earlier uncertainty about the AArch32 EL1 read-only counter access. Linux's DT PPI wiring and GIC ownership/configuration still cannot be reused by LK without separate qualification.

## RG34XX-specific DTB dump cross-check

The RG34XX gist includes a decompiled DTB section with these literal properties:

- GIC node `interrupt-controller@03020000`, compatible `arm,cortex-a15-gic` / `arm,cortex-a9-gic`, with `interrupt-controller` and three interrupt cells.
- GIC `reg` tuples resolve to:
  - distributor: `0x03021000`, size `0x1000`;
  - CPU interface: `0x03022000`, size `0x2000`;
  - additional regions: `0x03024000`, size `0x2000`, and `0x03026000`, size `0x2000`.
- GIC maintenance interrupt tuple is PPI 9.
- `timer_arch` uses `arm,armv8-timer`, references the GIC phandle directly, and lists PPI IDs 13, 14, 11, 10 in that order. `clock-frequency = 0x16e3600` = 24,000,000 Hz.
- The same DTB dump contains an `interrupt-controller@0` node compatible with `allwinner,sunxi-wakeupgen`; the root interrupt-parent points to this wakeupgen phandle, while the architected timer explicitly points to the GIC phandle.

This matches the independently decoded, hash-pinned project inventory DTB and is now covered by `test_rg34xx_gicv2_and_architected_timer_topology`. It establishes the DT description in the captured boot package, not the secure-world programming or BL33 ownership of those interfaces. The GIC node's presence and Linux binding are not an authorization to initialize it from LK.

The bootlog portion of the same gist reports the BL31 normal-world exit and prints a next-image SPSR value, but it does not identify a validated Linkslot BL33 entry capture. Do not infer the Linkslot entry exception level or counter trap controls from that line. Linux later booting at EL1 only describes Linux's own entry/runtime state.

## Matched BL31 timer-access handoff — binary-backed emulator evidence

The existing matched BL31 ERET artifact `rg34xx-bl31-eret-entry-state` (run [#46235758510](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46235758510)) includes these ordered system-register writes before ERET:

- `HCR_EL2 = 0`
- `CNTHCTL_EL2 = 3`
- `CNTVOFF_EL2 = 0`
- `SCR_EL3 = 0x31`, `SPSR_EL3 = 0x1d3`, `ELR_EL3 = 0x4a000000`

The same audit decodes the handoff as Non-secure AArch32 SVC, ARM state, with IRQ/FIQ/abort masked. The timer-specific interpretation is:

- `CNTHCTL_EL2=3` sets the AArch32 PL1 physical-counter enable and physical-timer enable bits. `HCR_EL2=0` leaves the usual EL2 trap controls clear.
- `CNTVOFF_EL2=0` means the virtual counter has no offset from the physical count.
- The active Linkslot BL33 wrapper is AArch32. Its `mrrc p15, 1, ..., c14` reads `CNTVCT`; on Cortex-A53's Armv8.0 architecture, EL1 virtual-counter access is architecturally available (the later FEAT_ECV EL1TVCT trap control is not part of this core). The AArch32 `mrc p15,0,...,c14,c0,0` reads `CNTFRQ`, which is accessible at EL1.
- This makes the existing AArch32 *read-only monotonic counter* implementation consistent with the matched BL31 handoff. It does not establish the actual silicon value returned by `CNTFRQ`; the 24 MHz DTB/Linux evidence is supporting evidence, not a captured BL33 register read.

The project-side assertion now pins `HCR_EL2`, `CNTHCTL_EL2`, and `CNTVOFF_EL2` in `tools/audit-monitor-entry-state.py`; H700 BL31-to-BL33 entry-state audit [run #46256702567](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46256702567) passed with the expanded assertions. This is binary-backed Unicorn execution of the matched monitor, not a physical H700 register capture.

**Updated disposition:** the matched monitor's counter-access setup is no longer an unknown for the read-only AArch32 CNTVCT path. Keep `h700_arch_timer_init()` out of production startup until the first controlled target validation and runtime service ordering are approved. A monotonic time source still does not provide the LK scheduler's periodic interrupt callback. GIC PPI selection, interrupt group/security, CPU interface ownership and routing remain unqualified.

## Allwinner wakeupgen Linux-driver behavior (reference only)

Reviewed the Allwinner `irq-sunxi-wakeupgen.c` implementation at [YuzukiHD/TinyVision commit 356b949](https://github.com/YuzukiHD/TinyVision/blob/356b94946a4887b721423f41711c7bc94fe74a18/kernel/bsp/drivers/irqchip/irq-sunxi-wakeupgen.c):

- The source describes WakeupGen as a PMU always-on interrupt extension used with the ARM GIC for wake-from-low-power events; during normal operation external interrupts are delivered directly to the GIC.
- Its hierarchical IRQ domain forwards ordinary enable/disable/mask/unmask/EOI/type/affinity operations to the parent GIC domain.
- Its domain translation explicitly rejects PPIs (`param[0] != 0`); it accepts SPI-style entries only.
- Its wake-source callback invokes Allwinner SIP SMC functions `SET_WAKEUP_SRC` / `CLEAR_WAKEUP_SRC`. This is a Linux wake-management path, not a requirement for the Linkslot runtime timer and not authorization to call SMC from LK.

This matches the RG34XX DTB topology: root interrupt-parent points to WakeupGen, while the architected timer node explicitly names the GIC phandle. It does not reveal the secure firmware's current GIC group/ownership state or validate a BL33 SMC contract.

## Consequences for Linkslot LK

1. The matched BL31 emulator trace now establishes the AArch32 SVC handoff and timer-control writes for the read-only CNTVCT path. Keep `h700_arch_timer_init()` uncalled by production startup until a controlled target validation confirms the counter frequency and service initialization behavior.
2. The current timer provider is only a read-only counter reader. It does not configure a comparator, program a timer interrupt, or initialize the GIC. A monotonic clock provider is not a scheduler-tick provider.
3. The board-specific Linux DT dump confirms the Linux timer PPI list (13/14/11/10), but do not select any of them for LK. Linux's binding does not establish which interrupt is available to BL33/LK, its group/security state, priority, enable state, routing, or whether BL31 retains ownership.
4. Do not copy the MTK GammaOS LK GIC driver into H700 production code. The Allwinner Linux wakeupgen driver is an IRQ-domain wrapper that forwards to the GIC and uses SMC for wake-source policy; it is not a GIC hardware driver. Its Linux behavior does not establish the secure firmware's BL33 contract.
5. The existing H700 LK platform still lacks a board-qualified early GIC and periodic timer provider. Keep the scheduler timer unimplemented and fail closed.

## Remaining evidence needed

- Obtain matching Allwinner BL31 source/build configuration or a validated read-only handoff capture that proves the BL33 exception level and timer counter-access controls.
- Obtain a physical, separately approved read-only validation of the counter frequency and monotonic progression at the intended Linkslot entry point; the current BL31 result is emulator-backed, not silicon readback.
- Establish GICv2 security/group/ownership and per-CPU interface state from matching target firmware source; do not probe it by speculative MMIO.
- Only after those inputs exist, design separate host-verifiable contracts for a read-only time source and a periodic scheduler interrupt provider.

## Safety disposition

Static source review only. No target MMIO, system-register probing, SMC/PSCI calls, payload execution, device I/O, TF/media write, firmware write, or hardware application occurred.

Safety flags remain:
- `H700_MEMORY_LAYOUT_APPROVED=false`
- `candidate_eligible=false`
- `hardware_qualified=false`
- `hardware_applied=0`
