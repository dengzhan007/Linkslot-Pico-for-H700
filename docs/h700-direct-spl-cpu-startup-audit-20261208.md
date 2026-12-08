# H700 direct-SPL CPU startup audit (2026-12-08)

**Repository / branch:** `dengzhan007/Linkslot-Pico-for-H700` / `porting/linkslot-1.0.45-feasibility`  
**Scope:** host-only examination of the exact final direct-SPL ELF and captured `.config`; no device access.  
**Status:** the direct-SPL build has no enabled secondary-entry/startup feature path in the checked configuration. **CPU1–CPU3 live reset/power/parking state remains UNKNOWN.** This does not close T8 memory ownership.

## 1. Reproducible inputs

- H700 direct SPL build audit #120, run [47986510065](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47986510065), artifact ID `16135526398`.
- **Repeat validation:** H700 direct SPL build audit [#125 / run 47990149265](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47990149265) @ `65252e93` success, artifact [16136422188](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47990149265/artifacts/16136422188). The workflow executed this checker against the rebuilt final ELF; `cpu-startup-audit.json` returned `verdict=checked`, `errors=[]`. The ELF SHA-256 is unchanged at `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`.
- **Selector classifier regression:** H700 boot audit tools [#2721 / run 47989956368](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/47989956368) @ `f8002bae` success on Linux and Windows; the updated probe classification passed all 256 `VER_REG[7:0]` values.
- Final ELF: `spl-direct/u-boot-2026.10/spl/u-boot-spl`, 916,400 bytes, SHA-256 `357f9c8e17731109e90c6591d6f3c21ad61abbe0a96da0f244876e88af11e460`.
- SPL raw: 49,152 bytes, SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`.
- Captured `.config`: SHA-256 `18ae725b6aa2ff46466fec6cd55e594bb8052e6975ea802e28ed01440c43d855`.
- BaseOS source: `cbe253a43f46cf551cc9a6c79a84015bde3686cf`.
- U-Boot v2026.10 archive SHA-256: `f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739`.
- Repeatable checker: `tools/audit-h700-spl-cpu-startup.py`. CI integration: `.github/workflows/h700-spl-direct-build.yml`.

## 2. AArch32 RMR hook: one primary RVBAR write

The captured configuration enables `CONFIG_ENABLE_ARM_SOC_BOOT0_HOOK=y`, `CONFIG_ARM_BOOT_HOOK_RMR=y`, and `CONFIG_MACH_SUN50I_H616=y`. The first word at SPL VMA `0x20060` is `0xea00001f`: AArch64 decodes it as `tst x0,x0`, while the AArch32 entry interpretation branches to `0x200e4`, the RMR hook. The checker verifies the exact 28-word AArch32 sequence emitted by the pinned U-Boot `boot0.h` and its literal pool in the final ELF.

The source sequence:

1. Saves the inherited AArch32 register state in the FEL stash.
2. Loads the selected RVBAR mapping pointer and reads `SRAMC_BASE + 0x24` (`0x03000024)).
3. Tests the low **8** bits; a nonzero value selects `0x08100040`, otherwise `0x09010040`.
4. Writes `CONFIG_SPL_TEXT_BASE=0x20060` once through the selected primary RVBAR pointer.
5. Executes DSB/ISB, sets the current core's RMR bits, and waits for the reset transition.

The linked hook has exactly one `str r0,[r1]` through the selected RVBAR pointer. It does not program a per-secondary RVBAR offset in this hook. This is a bounded claim about the compiled-in RMR sequence, not a complete scan of every possible CPUCFG or MMIO path in firmware.

**Selector caveat:** this direct-SPL RMR hook uses `(VER_REG & 0xff) != 0` for the alternate mapping. Do not conflate it with the older BaseOS native-SPL equality test (`& 7 == 2`) or the matched vendor BL31 helper's low-three-bit rule. The RG34XX live `0x03000024` value has not been captured for this purpose. No selector rule was changed.

Pinned source references:
- [U-Boot v2026.10 sunxi boot0.h](https://github.com/u-boot/u-boot/blob/v2026.10/arch/arm/include/asm/arch-sunxi/boot0.h)
- [U-Boot v2026.10 AArch64 start.S](https://github.com/u-boot/u-boot/blob/v2026.10/arch/arm/cpu/armv8/start.S)

## 3. Secondary-core startup profile in the linked SPL

The captured configuration has these options disabled:

- `CONFIG_ARMV8_MULTIENTRY`
- `CONFIG_ARMV8_SPIN_TABLE`
- `CONFIG_ARMV8_PSCI`
- `CONFIG_ARMV8_SET_SMPEN`
- `CONFIG_DRIVER_GICV2`
- `CONFIG_GICV3_SUPPORT_GIC600`

The final ELF also shows:

- `lowlevel_init` is the weak no-op sequence `mov x29,x30; mov x30,x29; ret`.
- `smp_kick_all_cpus` is a one-instruction `ret` stub; no direct branch in the disassembly targets it.
- No SMC or HVC instruction is present in the disassembled SPL ELF.

The combined configuration and ELF evidence supports this narrow conclusion: **the checked direct-SPL build does not intentionally launch a secondary core through U-Boot's multi-entry, spin-table, PSCI-server, or linked SMP-kick paths.** It does not establish whether CPU1–CPU3 were already released, held in reset, powered down, parked, or affected by Boot0 / secure firmware before SPL entry.

## 4. T8 interpretation and next action

| Question | Result |
|---|---|
| Does the direct-SPL RMR hook write one selected primary RVBAR entry? | **Yes**, final ELF matches the pinned source sequence |
| Does this hook program CPU1–CPU3 RVBAR offsets? | **No**, not in the checked hook |
| Does this linked SPL build contain an enabled secondary startup path? | **No**, under the captured configuration and audited weak startup hooks |
| Are CPU1–CPU3 physically quiescent at BL33 entry and throughout payload execution? | **UNKNOWN** |
| Are the TOC package, BL33 slot, or second-stage window exclusively owned? | **UNKNOWN** |

Next host-only work should concentrate on the three active direct-SPL DRAM ranges and any remaining *specific* source-backed access paths; do not repeat generic scans. A single-read `/dev/mem` collector is updated at `scripts/read-h700-rvbar-selector-readonly.py`: it reports only `VER_REG[7:0]` and derived `[2:0]`, comparing direct-RMR (`low8 != 0`), historical native-SPL (`low3 == 2`) and matched-BL31 (`low3 != 0`) bank rules. All 256 masked values are covered by host tests. **No register read was performed in this task; the live selector value and pre-BL33 CPU state remain unknown.**

## 5. Limits and safety state

This audit does not:

- prove CPU1–CPU3 reset/power/coherency/parking state at any boot stage;
- exclude earlier Boot0, secure-world, or other firmware writes;
- audit DMA/IOMMU or every possible bus master;
- prove any DRAM physical owner's lifetime, cacheability, or permissions;
- prove a successful silicon handoff, payload execution, or installable image.

No device was accessed, no storage was written, and no payload was executed. Keep:

```
H700_MEMORY_LAYOUT_APPROVED = false
candidate_eligible          = false
hardware_qualified          = false
bootable                    = false
installable                 = false
payload_execution_authorized = false
DMA                         = disabled
```

The CPU startup result narrows one T8 unknown; it does not approve any memory range or open a hardware gate.
