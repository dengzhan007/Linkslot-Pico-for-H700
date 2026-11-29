# H700 / sun50i_h616 TF-A PSCI and secondary-core source audit — 2026-11-29

## Question and conclusion

Does the publicly available Allwinner TF-A implementation establish that CPU1–CPU3 are parked before a non-secure BL33/LK image begins executing?

**No.** The closest reproducible public build recipe identifies upstream TF-A v2.12.0, platform `sun50i_h616`, with BL31 enabled. In that pinned source, the H616 native PSCI implementation provides CPU_ON and CPU_OFF operations, but the inspected boot-time setup does not park secondary CPUs. The helper that powers off all other CPUs is called from system-off handling, not normal BL31 initialization.

This is useful negative evidence about that upstream baseline. It is **not** proof that the RG34XX vendor BL31 is byte-identical to upstream v2.12.0, nor proof that secondary cores are executing at the Linkslot handoff. The actual stock RG34XX BL31 build/source/config remains unmatched.

## Pinned build-recipe evidence

REG-Linux H700 board configuration at commit [8c91263bf3872024bf9f41f7bf868ee11c1027fd](https://github.com/REG-Linux/REG-Linux/blob/8c91263bf3872024bf9f41f7bf868ee11c1027fd/configs/reglinux-h700.board) specifies:

- TF-A custom version `v2.12.0`
- platform `sun50i_h616`
- BL31 enabled, output `bl31.bin`

This demonstrates a real H700 software build using the upstream H616 platform port. It is a community distribution build recipe, not the RG34XX stock firmware provenance.

## Pinned TF-A v2.12.0 source findings

Source revision/tag: [ARM-software/arm-trusted-firmware v2.12.0](https://github.com/ARM-software/arm-trusted-firmware/tree/v2.12.0).

1. [`sun50i_h616/platform.mk`](https://github.com/ARM-software/arm-trusted-firmware/blob/v2.12.0/plat/allwinner/sun50i_h616/platform.mk) selects native PSCI (`SUNXI_PSCI_USE_NATIVE=1`) and disables SCPI (`SUNXI_PSCI_USE_SCPI=0`). It does not enable the later `SUNXI_NATIVE_CPU_SUSPEND` feature.
2. [`sunxi_pm.c::plat_setup_psci_ops()`](https://github.com/ARM-software/arm-trusted-firmware/blob/v2.12.0/plat/allwinner/common/sunxi_pm.c) writes the secure warm-entry vector for every CPU, then selects SCPI ops if available or native PSCI ops otherwise. Programming a warm-entry vector is not the same as powering down or parking a CPU.
3. [`sunxi_native_pm.c`](https://github.com/ARM-software/arm-trusted-firmware/blob/v2.12.0/plat/allwinner/common/sunxi_native_pm.c) wires `pwr_domain_on` to `sunxi_cpu_on(mpidr)`, and `pwr_domain_off` to GIC CPU-interface disable plus `sunxi_cpu_power_off_self()`. This establishes a PSCI CPU_ON/OFF control path, not the initial state of secondary cores at BL33 handoff.
4. [`sunxi_cpu_ops.c`](https://github.com/ARM-software/arm-trusted-firmware/blob/v2.12.0/plat/allwinner/common/sunxi_cpu_ops.c) contains the CPU power/reset sequencing. `sunxi_cpu_power_off_others()` iterates the other cores, but the v2.12.0 call site is the system-off path in `sunxi_native_pm.c`; it is not called by `plat_setup_psci_ops()` or ordinary BL31 platform setup.
5. [`sunxi_bl31_setup.c`](https://github.com/ARM-software/arm-trusted-firmware/blob/v2.12.0/plat/allwinner/common/sunxi_bl31_setup.c) initializes the generic delay timer, GIC, security setup and platform services, then returns the non-secure BL33 entry information. The inspected setup path contains no secondary-core parking routine.

### What this means

- The public upstream v2.12.0 baseline does **not** provide the CPU0-only guarantee Linkslot would need for a single-core allocator/runtime assumption.
- Its CPU_ON handler proves that BL31 has a mechanism to release a secondary CPU when PSCI is invoked. It does not prove that such a call occurs before or after Linkslot entry.
- Its all-CPU warm-vector programming means secondary reset vectors are prepared, but not that cores are powered, held in reset, parked in WFI, or executing.
- Do not infer the vendor firmware's implementation from this public baseline without a matching binary/source/config comparison.

## Important later implementation variant — not evidence of stock RG34XX firmware

A separate [Armbian TF-A patch](https://github.com/armbian/build/blob/83c4674b3aae07bc714d49d374f818c2a13880bb/patch/atf/atf-sun50iw9/0001-feat-allwinner-offer-CPU_SUSPEND-natively-on-the-H616.patch) targets TF-A `lts-v2.14.11`, not v2.12.0. It adds `SUNXI_NATIVE_CPU_SUSPEND` and a boot-time `sunxi_cpuidle_park_secondaries()` sequence: it temporarily starts each secondary core at a park stub, configures its GIC state, and hands it to the H616 CPUIDLE block for power-down. The patch's own description says that this is required because the native PSCI baseline does not already park the secondaries.

This later patch is strong corroboration that the v2.12.0 baseline must not be assumed to park cores. It is not proof that this patch, or equivalent vendor changes, are present in the RG34XX stock BL31. Do not port the patch's MMIO sequences into Linkslot.

## Project impact and decisions

1. Keep the LK heap/newlib adapter and Rust global allocator runtime gate closed. Do not rely on CPU0-only until the exact BL31 build or a separately authorized read-only per-core handoff observation proves it.
2. Do not call PSCI, manipulate CPUCFG/CPUIDLE/GIC registers, or attempt to park other cores from BL33 as a workaround.
3. Treat the H700 runtime's shared cpufreq policy (CPUs 0–3) as cluster-scoped; this audit does not establish any per-core DVFS capability.
4. Next source task is to identify the exact RG34XX stock BL31 binary/build provenance and compare its PSCI/CPU startup implementation against the pinned upstream baseline and the later park-secondaries variant. If that cannot be matched from existing artifacts, record the source-level limit rather than guessing.

## Safety boundary

This is a source/configuration audit only. No target MMIO, system-register probe, PSCI/SMC call, payload execution, device I/O, TF/media write, firmware write, or hardware application occurred.

Safety gates remain:

```
H700_MEMORY_LAYOUT_APPROVED=false
candidate_eligible=false
hardware_qualified=false
hardware_applied=0
```
