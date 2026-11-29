# H700 Generic Timer and GIC evidence review — 2026-11-29

## Scope and evidence classes

This review compares the H700/RG34XX runtime evidence already collected by the project with a publicly available `sun50iw9p1` Linux 4.9 source tree. The public tree is a silicon-family/platform reference, **not the exact Anbernic RG34XX vendor source**. It must not be promoted to exact-board proof.

Pinned public source:
- [sun50iw9p1.dtsi at CrealityTech/sonic_pad_os commit 7f37a7f](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/linux-4.9/arch/arm64/boot/dts/sunxi/sun50iw9p1.dtsi)
- [sun50iw9p1-pinctrl.dtsi at the same commit](https://github.com/CrealityTech/sonic_pad_os/blob/7f37a7fbf4ad59907034715e3d967b9177de1cd4/lichee/linux-4.9/arch/arm64/boot/dts/sunxi/sun50iw9p1-pinctrl.dtsi)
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

This supports that the Linux runtime on the observed H700 software stack uses the ARM architected virtual timer at 24 MHz. It is **not** proof that the BL31-to-BL33 entry state permits EL1 reads of `CNTVCT_EL0` / `CNTFRQ_EL0`, nor that the Linux DT PPI wiring and GIC ownership/configuration can be reused by LK.

## Consequences for Linkslot LK

1. Keep `h700_arch_timer_init()` uncalled by production startup until the BL31 handoff contract establishes the relevant EL2 controls (including whether EL1 physical/virtual counter and frequency-register accesses trap) and the observed EL1/EL2 execution state.
2. The current timer provider is only a read-only counter reader. It does not configure a comparator, program a timer interrupt, or initialize the GIC. A monotonic clock provider is not a scheduler-tick provider.
3. Do not select PPI 11/13/14/10 for LK based only on this family DTS. Linux's timer binding gives Linux a set of timer PPIs; it does not establish which interrupt is available to BL33/LK, its group/security state, priority, enable state, routing, or whether BL31 retains ownership.
4. Do not copy the GIC register bases or the MTK GammaOS LK GIC driver into H700 production code from this reference alone. The exact target FDT and vendor BL31 source/configuration must be reconciled first.
5. The existing H700 LK platform still lacks a board-qualified early GIC and periodic timer provider. Keep the scheduler timer unimplemented and fail closed.

## Remaining evidence needed

- Decode the original RG34XX target FDT's `interrupt-parent`, GIC compatible/reg ranges, and `arm,armv8-timer` property cells directly from the captured DTB (not only a normalized report).
- Establish the exact BL31-to-BL33 exception level and relevant counter-access controls from matching firmware source or an independently validated handoff capture.
- Establish GICv2 security/group/ownership and per-CPU interface state from matching target firmware source; do not probe it by speculative MMIO.
- Only after those inputs exist, design separate host-verifiable contracts for a read-only time source and a periodic scheduler interrupt provider.

## Safety disposition

Static source review only. No target MMIO, system-register probing, SMC/PSCI calls, payload execution, device I/O, TF/media write, firmware write, or hardware application occurred.

Safety flags remain:
- `H700_MEMORY_LAYOUT_APPROVED=false`
- `candidate_eligible=false`
- `hardware_qualified=false`
- `hardware_applied=0`
