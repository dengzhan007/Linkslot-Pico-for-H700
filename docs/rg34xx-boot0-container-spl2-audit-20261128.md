# RG34XX Boot0 container and embedded SPL2 audit — 2026-11-28

## Scope and source provenance

This report analyzes the read-only TF-card captures in:

- \`reports/rg34xx-inventory-20261127-uart/boot0-primary.bin\` — read from \`/dev/mmcblk0\`, LBA 16, 256 sectors (128 KiB).
- \`reports/rg34xx-inventory-20261127-uart/boot0-secondary.bin\` — read from \`/dev/mmcblk0\`, LBA 512, 256 sectors (128 KiB capture; declared Boot0 image is 64 KiB).
- \`reports/rg34xx-inventory-20261127-uart/live-fdt.dtb\` — same inventory capture.
- Collector implementation: \`scripts/collect-rg34xx-readonly-inventory.sh\`.

These are the project's RG34XX TF-card captures, not eMMC boot partitions. No hardware writes or payload execution were performed.

## 1. Primary container layout

The 128 KiB primary capture is not a flat single Boot0 executable. It contains three aligned eGON-tagged headers:

| File offset | Declared size | Header word at +0x14 | Interpretation |
|---:|---:|---|---|
| \`0x0000\` | \`0x20000\` (128 KiB) | \`0x30\` | Outer eGON Boot0 container; standard checksum passes |
| \`0x1000\` | \`0x10000\` (64 KiB) | \`0x30\` | Embedded eGON Boot0 component; standard checksum passes |
| \`0x11000\` | \`0xC000\` (48 KiB) | \`SPL\\x02\` | Nonstandard SPL2 component; do not apply the standard Boot0 checksum rule |

The embedded Boot0 component's 15-profile \`DRAM.ext\` table is at relative offset \`0x348\`, therefore absolute file offset \`0x1348\`. The outer container also has a separate marker at \`0x348\` followed by one plausible profile. Those are distinct structures and must not be conflated.

## 2. Primary-inner versus secondary Boot0

The primary's inner Boot0 image (\`primary[0x1000:0x11000]\`) and the secondary standalone image (\`secondary[0:0x10000]\`) are near-identical:

- Primary inner SHA-256: \`b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b\`
- Secondary declared-image SHA-256: \`4701a85e4db7e8339b91b92f691a83cc954ec63a09369087c2e41d80eafa9f5d\`
- Exactly five bytes differ: offsets \`0x0c\`, \`0x0f\` (checksum), \`0x34\` (debug byte), \`0xa3\` (active \`dram_tpr6\` high byte), and \`0xac\` (active \`dram_tpr12\` low byte).

| Field | Primary inner | Secondary |
|---|---:|---:|
| debug byte | 3 | 0 |
| DRAM type | LPDDR4 (8) | LPDDR4 (8) |
| DRAM clock | 672 MHz | 672 MHz |
| \`dram_tpr6\` | \`0x3e808080\` | \`0x40808080\` |
| \`dram_tpr12\` | \`0x06070706\` | \`0x06070707\` |

The outer primary header's active 32-word DRAM parameter block is byte-for-byte equal to the embedded primary Boot0 block. The 15-profile table is present in both the primary inner Boot0 and secondary standalone Boot0. This is direct evidence that the two Boot0 copies carry a very similar H700 LPDDR4/672 MHz configuration with two small timing-field differences; it does not establish which copy or profile the hardware selected.

## 3. Embedded SPL2 build label

The component at \`0x11000\` has:

- eGON.BT0 magic;
- nonstandard header tag bytes \`SPL\\x02\`;
- declared size \`0xC000\`;
- platform string at component offset \`0x2c\`:

\`allwinner/sun50i-h700-anbernic-rg35xx-2024\`

This is a real build/platform label in the RG34XX TF-card capture. It is not safe to dismiss, but it is also not proof of an incompatible board configuration. Anbernic may deliberately share this H700 SPL across RG34XX and RG35XX 2024, with board differentiation occurring in later device-tree/boot-package stages. That hypothesis must be verified against the SPL's actual hardware assumptions and the TOC1 package.

The embedded SPL2 component's standard eGON checksum is not asserted because its header tag is nonstandard. The current audit records it as a distinct component rather than falsely labelling it a corrupt Boot0 image.

## 4. Candidate Boot0-to-SPL2 handoff correlation

Static inspection of the outer Boot0 entry stub found:

- the instruction at runtime address \`0x20488\` loads PC from a literal at file offset \`0x494\`;
- that literal is \`0x50000\`;
- the SPL2 component begins with ARM word \`0xea000016\`, which branches to component offset \`0x60\`;
- if the SPL2 component is loaded at VMA \`0x50000\`, that branch target is \`0x50060\`.

This address relationship is consistent with the outer Boot0 handing off to the embedded SPL2 component at \`0x50000\`. It is not yet proof of the full copy path, active component selection, or control-flow reachability. The next disassembly pass therefore maps the embedded SPL2 component at candidate VMA \`0x50000\`, separately from the outer and inner Boot0 images.

## 5. Same-device RG34XX identity evidence

The live FDT from this same inventory capture contains:

- root model string \`sun50iw9\`;
- compatibles \`allwinner,h616\` and \`arm,sun50iw9p1\`;
- board marker \`:rg34xx_v1\`;
- PMIC compatible \`x-powers,axp2202\`;
- \`twi@0x07081400\` and \`twi5\`;
- regulator nodes including \`axp2202-dcdc3\`.

Thus the same TF-card inventory contains an RG34XX-v1 live FDT while its embedded SPL2 header advertises an RG35XX-2024 build path. This is a cross-component naming discrepancy on the target device, not a reason to relabel the hardware as RG35XX. The compatibility question is whether the SPL2 code's DRAM/PMIC/strap/power assumptions are shared by RG34XX v1.


## 6. TOC1 package evidence: later stage is RG34XX-v1 labelled

The same reports-branch inventory includes a 1,310,720-byte TOC1 package:

- SHA-256: \`e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604\`
- String index contains \`rg34xx_v1\` at offsets \`0xa40d0\` and \`0x12b52b\`; the filtered TOC1 string set contains no \`rg35xx\` label.
- It contains \`U-Boot.armv7\` and \`U-Boot 2018.05 (May 26 2026 - 13:55:09 +0800) Allwinner Technology\`.
- It contains BL31 source-path strings including \`plat/sun50iw9p1/bl31_sunxi_setup.c\`, \`bl31/bl31_main.c\`, and \`bl31/context_mgmt.c\`.
- It contains PMU driver symbols/strings \`pmu_axp2202_probe\`, \`bmu_axp2202_probe\`, \`PMU: AXP2202\`, plus the AXP2202 regulator names.
- Its FDT-related strings include \`x-powers,axp2202\`, \`axp2202-dcdc3\`, and the RG34XX-v1 marker. The live FDT has the same RG34XX-v1 and AXP2202/TWI identity.

This materially narrows the SPL2 naming discrepancy: the embedded SPL2 component is labelled RG35XX-2024, but the later TOC1 package carries RG34XX-v1 board data and AXP2202 PMU support. That is consistent with an intentionally shared H700 SPL followed by a board-specific TOC1/U-Boot/BL31 package. It is not yet proof that the SPL itself is hardware-generic; its DRAM/PMIC/strap assumptions still need to be checked.

The SPL2 string index also shows \`U-Boot SPL 2026.10 (Oct 02 2026)\`, \`spl_load_simple_fit\`, and DRAM failure/unsupported-configuration diagnostics. The SPL2 ARM-mode disassembly reveals AArch64-looking instruction encodings in the component. Therefore the ARM-only disassembly is not sufficient for the main SPL code; the next pass adds a separate AArch64 disassembly from candidate component offset \`0x188\`.

The TOC1 scan now validates one embedded FDT at file offset `0x11b800`, total size 139,822 bytes, with `:rg34xx_v1` and AXP2202 compatible strings. This establishes the presence of RG34XX-v1 board data in the package, but does not prove which FDT is selected at runtime or identify all component boundaries.


## 7. SPL2 AArch64 PMIC regulator path

The SPL2 component is mixed-mode: its early header/entry stub is ARM-state code, while valid AArch64 instruction sequences appear from candidate component offset \`0x188\`. The AArch64 disassembly is therefore required for the main SPL logic; the ARM-only listing is not a reliable decode of that region.

The AArch64 listing provides a target-specific DCDC voltage path:

- At candidate VMA \`0x54cec\`, the code requests 940 mV through wrapper \`0x5a318\` (regulator ID 2 / DCDC2).
- At \`0x54cf8\`, it requests 1100 mV through wrapper \`0x5a324\` (regulator ID 3 / DCDC3).
- It then prints the \`DRAM:\` banner and calls \`0x53608\`, the next DRAM-initialization routine.
- Inside that DRAM path, code around \`0x53720\` reads the DRAM type and selects DCDC3 voltage: LPDDR4 type 8 -> 1100 mV; LPDDR3 type 7 -> 1200 mV; other types -> 1500 mV. It calls the same DCDC3 wrapper and waits 1000 ms.

The regulator table at candidate VMA \`0x5aafc\` (component-relative offset \`0xaafc\`) contains 10-byte entries:

| Regulator ID | Rail | Control register | Enable mask | Voltage register | Voltage mask | Range / step |
|---:|---|---:|---:|---:|---:|---|
| 2 | DCDC2 | \`0x80\` | \`0x02\` | \`0x84\` | \`0x7f\` | 500–1540 mV / 10 mV |
| 3 | DCDC3 | \`0x80\` | \`0x04\` | \`0x85\` | \`0x7f\` | 500–1840 mV / 10 mV |

The voltage setter computes the code from the table's minimum and step. Therefore 940 mV on DCDC2 maps to code \`0x2c\`; 1100 mV on DCDC3 maps to code \`0x3c\`. The SPL2 I2C read/write helpers pass slave address \`0x34\`, one-byte register addresses and one-byte data through a bus callback table. The helper at \`0x50678\` performs a read-modify-write that ORs an enable mask into a control register; however, the call sites recovered so far prove the voltage-setting calls, not the complete DCDC enable sequence.

This register table matches the AXP717 SPL driver's DCDC2/DCDC3 register layout audited earlier, while the same RG34XX inventory's live FDT and TOC1 identify the PMIC as \`x-powers,axp2202\`. This is strong evidence that the stock RG34XX SPL2 uses an AXP717-compatible DCDC register map for its AXP2202-labelled PMIC path. It does not prove the physical silicon identity or complete register-map equivalence.

The bus helpers at \`0x5779c\` and \`0x57804\` dispatch through a descriptor selected from global field \`x18 + 264\`; the descriptor table begins at \`0x5b6b0\`. Descriptor entry 0 stores link-time callback addresses \`0x27d30\` (read) and \`0x27c20\` (write), which relocate by \`+0x30000\` to valid SPL2 AArch64 functions at \`0x57d30\` and \`0x57c20\`. Those functions read the descriptor's controller index at offset \`+56\`. Entry 0 and entry 1 both specify controller index 2. The controller lookup at \`0x57ae0\` returns MMIO base \`0x07081400\` when the index is 2 and reports an unknown bus for other indices. Thus the stock SPL2 contains an R-TWI0 backend at exactly the RG34XX FDT/KNULLI \`twi5\` base. The selector \`x18 + 264\` is read but no explicit assignment was found in the SPL2 code; whether entry 0 or 1 is selected remains open, although both route to controller index 2. The I2C transaction helpers pass slave address \`0x34\` through this descriptor path.

This independently corroborates the LPDDR4 1100 mV / LPDDR3 1200 mV voltage policy seen in SenkOS. The later TOC1 DTB and raw Boot0 DRAM.ext/Thumb audit directly confirm PH6/PH7/PH8/PH10, LSB-first bit packing and profile 14/15 selection. The separate SPL2 three-candidate test loop is not yet proven to consume the Boot0-selected profile.
The nine-entry descriptor-table/selector regression passed on Linux and Windows in H700 audit run #1860: [run #1860](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46149592319). The Linkslot feasibility run #1090 is still in progress; no result is claimed.




## 8. RG34XX TOC1 DTB confirms the SenkOS DRAM strap pins

This section supersedes the earlier statement that SenkOS's PH6/PH7/PH8/PH10 strap mapping had not been confirmed for RG34XX.

The extracted TOC1 package contains four components: \`u-boot\`, \`monitor\`, \`dtbo\`, and \`dtb\`. The package's DTB payload is 144,384 bytes (SHA-256 \`c28c87380ffab00148bf4dc457e70b8c6c576470dcfbc53df64addddf89603a1\`); its valid FDT occupies 139,822 bytes (SHA-256 \`7017a8f970234f7518e7f417fa9f86dd4ad3e46529bc5282c05a31e9f007dbc5\`). It contains the \`:rg34xx_v1\` board marker and the same AXP2202/R-TWI0 topology as the live RG34XX FDT.

The FDT's \`/soc@03000000/dram_select_para\` node contains:

- \`select_mode = 1\`, which Allwinner's sys_config documentation defines as GPIO-based automatic DRAM profile selection (mode 2 is GPADC; mode 3 is GPIO+GPADC).
- \`gpadc_channel = 1\` is present in the configuration, but mode 1 is the GPIO-only mode.
- \`select_gpio0\` through \`select_gpio3\` all reference pinctrl phandle \`0x4b\`, which resolves to \`allwinner,sun50iw9p1-pinctrl\` at \`/soc@03000000/pinctrl@0300b000\`.
- The six GPIO cells after that phandle encode port index 7, pin numbers 6, 7, 8 and 10, GPIO input function 0, pull-up 1, and default drive/data values. Allwinner's port numbering maps index 7 to port H. These are therefore **PH6, PH7, PH8 and PH10**, in the same order as SenkOS's strap patch.

The same DTB contains two relevant profiles:

| Profile node | DRAM type | Type ID | Clock |
|---|---|---:|---:|
| \`dram_para14\` | LPDDR3 | 7 | 672 MHz |
| \`dram_para15\` | LPDDR4 | 8 | 672 MHz |

This is now direct RG34XX package evidence that the four SenkOS strap pins are configured as DRAM-selection inputs and that the package carries LPDDR3/LPDDR4 profiles 14 and 15. It materially validates the pin mapping on RG34XX; SenkOS is no longer merely a source of unverified pin assumptions.

The stock Boot0 Thumb disassembly now closes the runtime sampling-order and profile-index questions. The actual selector reads the Boot0 image's own `DRAM.ext` block; the later FDT node is a matching configuration copy, not the structure directly consumed by this Boot0 routine. The exact Boot0 algorithm and its limits are detailed below.


### Stock Boot0 Thumb-code confirms GPIO sampling and profile lookup

The raw primary Boot0 capture is 128 KiB, SHA-256 \`bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f\`. Its inner 64 KiB image begins at file offset \`0x1000\` and is linked at \`0x20000\`.

The Boot0 \`DRAM.ext\` block begins at inner-image offset \`0x348\` (VMA \`0x20348\`):

- Signature: \`DRAM.ext\`.
- Byte \`+0x350\`: \`select_mode=1\`.
- Byte \`+0x351\`: GPADC channel field \`1\` (not used by the mode-1 GPIO-only branch).
- Four 8-byte GPIO descriptors at \`+0x354 + i*8\`:
  - \`08 06 00 01 ff ff 00 00\`
  - \`08 07 00 01 ff ff 00 00\`
  - \`08 08 00 01 ff ff 00 00\`
  - \`08 0a 00 01 ff ff 00 00\`
- The first descriptor byte is the one-based port value 8; Boot0 subtracts one before applying the \`0x24\`-byte PIO-bank stride. Thus it resolves to port index 7 / PH. The second byte is the pin number. The remaining descriptor bytes encode GPIO mux/pull/drive/data settings; the pull field is 1.

The Thumb code at VMA \`0x2340e\` loads the mode byte at \`DRAM.ext + 0x350\`; VMA \`0x23412\` compares it with 1 and branches to the GPIO sampler at \`0x23418\`. That sampler:

1. Uses the PIO data-register base literal \`0x0300b010\` (inner-image literal at offset \`0x3580\`).
2. For each of four descriptors, reads the port value at descriptor offset \`+0\`, subtracts one, multiplies by \`0x24\`, and reads the GPIO data register.
3. Reads the pin number at descriptor offset \`+1\`, forms \`1 << pin\`, masks and extracts the sampled bit.
4. Shifts the result by a bit position initialized to zero, ORs it into the result, increments the bit position, advances the descriptor pointer by 8 bytes, and repeats until four GPIOs have been sampled.

Therefore the bit mapping is exact and LSB-first:

| DRAM.ext entry | RG34XX pin | Result bit |
|---:|---|---:|
| 0 | PH6 | 0 |
| 1 | PH7 | 1 |
| 2 | PH8 | 2 |
| 3 | PH10 | 3 |

The four-bit result is then used as a **one-based profile number**. The Thumb code at VMA \`0x23482\` computes the selected index. If it is zero, it branches to \`0x234a0\` and scans the profile table; if nonzero, it subtracts one at \`0x23488\`, shifts by seven (128-byte profile stride) at \`0x2348a\`, adds the DRAM.ext base at \`0x2348c\`, and checks the first word at profile-table base offset \`0x374\` at \`0x2348e\`. If the selected entry is empty, it logs the invalid-profile path and falls back to the table scan. A valid selected 128-byte profile is copied to the active DRAM parameter block at inner VMA \`0x20038\` (literal at inner offset \`0x3584\`).

The Boot0 DRAM.ext table has 15 profiles. Profiles 1–13 are DDR3 type 3 at 792 MHz. The two RG34XX-relevant entries are:

| Four-bit selector | Profile | Type ID | DRAM | Clock | TPR6 |
|---:|---:|---:|---|---:|---:|
| \`1110b\` = 14 | 14 | 7 | LPDDR3 | 672 MHz | \`0x2fb08080\` |
| \`1111b\` = 15 | 15 | 8 | LPDDR4 | 672 MHz | \`0x40808080\` |

This directly confirms SenkOS's **14 → LPDDR3** mapping on RG34XX, including the exact pin order. The stock Boot0 implementation is more general than the SenkOS patch's simplified "14 else LPDDR4" rule: it performs a direct profile-index lookup, and selector values 1–13 address DDR3 profiles. Our port must preserve the lookup semantics and fail closed on unexpected/unsupported indices; it must not silently map every non-14 value to LPDDR4.

The public RG34XX Boot0 runtime log reporting LPDDR4 type 8 at 672 MHz is consistent with profile 15, but does not contain the raw GPIO sample. The actual electrical strap level on each pin is therefore not independently measured by this static audit.

The Boot0 DRAM.ext/Thumb sampler regression is now green on both host platforms: H700 audit run #1852 passed Linux and Windows after correcting the profile-zero fallback branch assertion ([run #1852](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46149278892)); the follow-up documentation-state run #1853 also passed both jobs ([run #1853](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46149296929)).



### Extracted later-stage identities

- The U-Boot payload is AArch32 ARM-state code, begins with entry word \`0xea00018e\`, contains \`U-Boot.armv7\`, and identifies itself as \`U-Boot 2018.05 (May 26 2026 - 13:55:09 +0800) Allwinner Technology\`. Its strings include \`pmu_axp2202_probe\` and \`bmu_axp2202_probe\`.
- The monitor payload is AArch64, begins with entry word \`0x1400003e\`, and contains TF-A source paths \`plat/sun50iw9p1/bl31_sunxi_setup.c\` and \`plat/sun50iw9p1/plat_pm.c\`. It includes PSCI CPU on/off/suspend implementation strings such as \`psci_afflvl0_on\`, \`psci_afflvl0_off\` and \`psci_afflvl0_suspend\`.
- The monitor also contains generic TF-A error strings for a platform that has not exported PSCI System Off/System Reset hooks. String presence is not enough to prove those hooks are absent in this binary; the actual platform operation table and call paths must be traced.
- These are extracted vendor-stage references from the RG34XX TOC1 package, not outputs that can be safely executed as project firmware.

A new regression test \`tools/test_rg34xx_stock_toc1_dtb.py\` pins the TOC1/package payload hashes, FDT identity, PMIC/TWI node, GPIO strap tuples, LPDDR3/LPDDR4 profile IDs and regulator voltage ranges. The H700 audit workflow now fetches the read-only reports branch before running the host tests on Linux and Windows.



## 9. SPL2 contains a separate three-candidate DRAM fallback table

A follow-up read of the SPL2 data table and AArch64 control flow reveals a second mechanism that must not be conflated with the DTB's GPIO strap declaration:

- Candidate table VMA: \`0x5a7f4\`; component-relative offset: \`0xa7f4\`.
- Candidate stride: \`0x30\` bytes.
- The DRAM initialization/test loop at VMA \`0x53608\` initializes an index to zero, allows indices 0 through 2, and computes \`base + index * 0x30\`. It calls \`0x538dc\` to save CPU registers/stack context, then calls candidate-specific routines at \`0x527d8\` and \`0x5287c\`.
- The three embedded candidate records are all 672 MHz:
  - Candidate 0: LPDDR4 type 8; \`dram_tpr6=0x3e808080\` (matches the active Boot0 primary header block).
  - Candidate 1: LPDDR3 type 7; \`dram_tpr6=0x2fb08080\` (matches the RG34XX DTB's \`dram_para14\`).
  - Candidate 2: LPDDR4 type 8; \`dram_tpr6=0x40808080\` (matches the RG34XX DTB's \`dram_para15\`).
- The candidate-specific routines call the low-level helper at `0x50980`, which manipulates DRAM-controller MMIO beginning at `0x03001540`; the `0x5287c` path also copies a 64-byte scratch block to/from physical address `0x40000000`, and `0x52984` performs further memory checks. The outer loop branches on the candidate DRAM type and requests DCDC3 1100 mV for type 8, 1200 mV for type 7, and 1500 mV for other types; the 1000 ms delay is visible in the disassembly.

This establishes that the stock SPL2 has a fixed three-entry candidate table and a bounded sequential candidate loop. It does **not** yet establish that the loop is selected by the DTB's \`dram_select_para\` GPIOs, nor that it implements SenkOS's "strap value 14 selects LPDDR3" rule. The GPIO configuration and the SPL2 candidate loop are separate pieces of evidence until the code path joining them is recovered.

A regression test now pins all three candidate records, loop/voltage instructions, controller-helper call sites and the \`0x40000000\` scratch address in the raw RG34XX Boot0 capture. \`0x538dc\` is a context-save helper, not the DRAM initializer. The next analysis should trace \`0x527d8\`, \`0x5287c\`, \`0x50980\`, and the outer caller/global state to determine candidate acceptance/failure semantics and whether strap inputs influence candidate order or selection.



## 10. BL31 PSCI dispatch: reset path found, system-off hook unresolved

The AArch64 monitor contains the TF-A PSCI core and the H700 platform path \`plat/sun50iw9p1/plat_pm.c\`. Static disassembly identifies the following dispatch behavior:

- The PSCI System Off handler around VMA \`0x9eb0\` obtains the primary PSCI platform-ops pointer from global address \`0x3c000 + 4032\`, then checks the System Off callback at structure offset \`+48\`. If the pointer is null, the generic TF-A path emits \`Platform has not exported a PSCI System Off hook.\` The handler also checks a separate platform-action table at global \`0x3c000 + 4040\`, offset \`+56\`, before calling the primary System Off callback.
- The PSCI System Reset handler around \`0x9f08\` checks the primary PSCI platform-ops callback at global \`0x3c000 + 4032\`, structure offset \`+56\`, and calls it indirectly when present. If it is null, it emits the corresponding generic missing-System-Reset-hook message. A separate platform-action callback at global \`0x3c000 + 4040\`, offset \`+64\`, is checked before the primary reset callback is invoked.
- A platform reset routine exists around \`0x2578\`: it logs \`ERROR: Sunxi System Reset\`, calls reset sequence \`0x1ec8\`, executes \`WFI\`, and if execution continues logs \`Sunxi System Reset: operation not handled.\` before entering the fatal path. This is strong evidence of a platform reset implementation in this monitor.
- The reset sequence at \`0x1ec8\` manipulates platform state and calls lower-level helpers; its complete PMU/RTC/WDT effects are not yet resolved.

No corresponding named \`sunxi_system_off\` implementation or platform System Off routine has been identified in the monitor strings/code reviewed so far. The PSCI dispatcher explicitly supports a nullable System Off callback at primary ops offset \`+48\`; the actual ops-table initialization and runtime pointer value have not yet been recovered. Therefore **PSCI_SYSTEM_OFF is unproven and must not be assumed available**; the generic missing-hook message is the null-callback path, not proof that this captured binary takes that path.

The monitor also contains generic PSCI CPU on/off/suspend code and the H700 \`plat_pm.c\` path, including universal-standby strings. This confirms the code family has suspend-related machinery, but it does not establish that the desired Linkslot product should use suspend; the project requirement remains no standby/suspend as a user-facing power mode.

The regression test \`tools/test_rg34xx_stock_toc1_dtb.py\` now pins the monitor's PSCI dispatch field offsets and the platform reset call/WFI sequence. Next work is to recover the actual PSCI platform-ops table initialization, prove whether System Off is exported, and trace the reset routine's PMIC/RTC/WDT dependencies.


## 11. Independent public UART sample remains separate

The published macromorgan RG34XX UART sample reports PMU AXP2202 and DRAM_VCC 1100 mV before DRAM training. That sample is not part of the reports-branch binary inventory, and the captured Boot0 image contains \`BOOT0 commit : %s\` rather than a fixed build hash. Do not match the public sample's displayed \`749c1f9a-dirty\` identifier to this binary or claim that the public log is this exact binary's runtime trace.

The public log remains useful independent RG34XX corroboration. The project's own read-only runtime capture reports DCDC3 at 1100 mV, and the stock SPL2 AArch64 code now provides a direct DCDC3 voltage-setting path. Whether the public UART's `DRAM_VCC` message originates in Boot0 or SPL2 remains unproven.

## 12. Required next static work

1. Trace candidate routines at \`0x527d8\` and \`0x5287c\`, controller helper at \`0x50980\`, and the state that selects/advances the three-entry table; determine whether PH6/PH7/PH8/PH10 strap inputs influence it.
2. Parse the TOC1 header/component table and validate embedded FDT blobs; identify BL31/U-Boot payload boundaries and the selected RG34XX-v1 FDT.
3. Trace the DCDC enable/read-modify-write call path and exact PMU probe sequence; the voltage-setting calls and R-TWI0 backend are already statically identified.
4. Establish whether the RG35XX-2024 SPL2 build label is a shared vendor target or board-specific, and verify its remaining DRAM/PMIC/power assumptions against RG34XX-v1 evidence.
5. Recover BL31 PSCI platform-ops initialization and prove whether System Off is exported; trace the reset routine's PMIC/RTC/WDT dependencies. No writes are authorized.

## 13. Safety state

This was read-only parsing, hashing, string extraction and static ARM/AArch64 disassembly only.

- No Boot0/TOC1/TF write.
- No PMIC/TWI transaction.
- No MMIO/SMC or physical I/O.
- No DRAM content access.
- No payload execution or firmware flashing.
- \`H700_MEMORY_LAYOUT_APPROVED=false\`
- \`hardware_applied=0\`
- \`candidate_eligible=false\`
- \`hardware_qualified=false\`


The selector provenance is more specific than a generic unassigned global: the SPL2 path sets \`x18\` from the return value of an external call at VMA \`0x4f7d4\` (call site \`0x54a88\`), then passes that context to another external helper at \`0x4f3e8\`. Both addresses are outside the captured SPL2 component linked at \`0x50000\`. The field \`[x18 + 264]\` is read by the bus helpers but no direct assignment to that field appears in the captured SPL2 code. The external helper/context initialization is therefore the remaining selector-provenance boundary; do not infer the selected descriptor from the table alone.



## 14. Correction: SPL2 x18 context construction and I2C selector provenance

A re-review of the retained static disassembly artifact from H700 audit run #1848 (artifact SHA-256 `19259d1d08778b14872de090c1ee18b0507d3940457c0433c962bf4e408cc26a`) corrects the earlier selector-provenance paragraph at the end of this report.

- The earlier claim that SPL2 sets `x18` from an external call at VMA `0x4f7d4` with call site `0x54a88`, then passes it to `0x4f3e8`, is **withdrawn**. In the SPL2 AArch64 disassembly linked at VMA `0x50000`, `0x54a88` is `WFI` and `0x54a8c` branches back to it. It is not a call site.
- The actual visible context setup begins at `0x54ad8`: load stack-top literal `0x52a00`, align SP to 16 bytes, pass SP to `0x55c50`, restore SP from its return value, then assign that result to `x18` at `0x54aec`. The call at `0x54af0` enters `0x55c60`.
- `0x55c50` subtracts `8504 (0x2138)` from the supplied SP and aligns the result down to 16 bytes. Thus the observed `x18` base is locally stack-derived, not returned by the previously alleged external helper.
- `0x55c60` computes `x18 + 0x140`, clears `0x138` bytes at that sub-buffer through the local fill helper, and stores the resulting pointer at `[x18 + 272]`.
- `0x551a4` stores `0x4fd00000` and `0x100000` at `[x18 + 272]` / `[x18 + 280]`, stores `0x4fcffec0` at `[x18 + 96]`, then copies `0x138` bytes from the context at `x18` to that backing buffer. These observed stores do not assign `[x18 + 264]`.
- The I2C transaction helpers at `0x57738` onward still load the selector from `[x18 + 264]` and use it to index the nine-entry descriptor table. In the reviewed SPL2 disassembly, no direct store to `[x18 + 264]` was found. This does **not** prove that the value is never initialized indirectly or by code outside the captured component; its initialization and runtime value remain unresolved.
- The distinct store at `0x5a118` writes `0x40000000` to `[x19 + 264]`, where that function's `x19` is the global table base `0x60000368`; it is not a write to the I2C context field `[x18 + 264]`.

A regression was added to `tools/test_rg34xx_stock_boot0_reports.py` to pin the WFI loop, stack-derived `x18` setup, local context helper, and observed context-field stores. It explicitly preserves the unresolved selector boundary rather than assigning a speculative descriptor index.

**Updated disposition:** the context base is now understood as stack-derived. The I2C descriptor selector's provenance is still open. Remove the previously cited `0x4f7d4 / 0x54a88 / 0x4f3e8` chain from future reasoning. Next static work must identify any indirect initialization of context offset 264, including callers and memory-copy sources, before inferring which I2C descriptor is selected.

All evidence remains read-only static disassembly. No target execution, PMIC/TWI transaction, MMIO/SMC, DRAM content access, media write, or firmware flashing was performed or authorized.


## 15. SPL2 callback registry reached from 0x54fd4

The callback enumeration was traced in the retained read-only SPL2 AArch64 disassembly (candidate VMA 0x50000; artifact from H700 audit run #1848, artifact SHA-256 19259d1d08778b14872de090c1ee18b0507d3940457c0433c962bf4e408cc26a).

- Function 0x54fd4 constructs a callback-record range beginning at 0x5b6f8 and ending at 0x5b758. Its loop advances x28 by 0x18 bytes, so the captured range contains four 24-byte records.
- Each record is consumed as fields at +0, +8 and +16. The +8 values observed are 12, 1, 2 and 3. The +16 callback pointers are 0x20288 for the first record and 0x25c40 for the remaining three records. The +0 values are 0x2adad, 0x2b281, 0x2b27c and 0x2b275; their semantic type is not yet established.
- At 0x550e8 the code loads the callback pointer from [x28+16], then at 0x550ec executes BLR x2. The call arguments are x0=SP+0x90 and x1=SP+0x68; the return value is checked at 0x550f0/0x550f4. A zero return continues through the local completion path; a nonzero result is propagated into the loop's error handling.
- The callback target addresses are outside the captured SPL2 component's 0x50000-linked code range. The same numeric addresses occur in the separately extracted U-Boot ARMv7 payload disassembly, but that is a different payload/instruction-set context. This numeric overlap is not sufficient to establish that those U-Boot routines are the targets called by the AArch64 BLR, nor to assign their semantics. The target mapping, execution state and component ownership remain unresolved.
- The callback invocation receives a temporary record/context at SP+0x90 and a second structure at SP+0x68; the call site does not pass x18 directly. This narrows the immediate dataflow but does not rule out an indirect write through globals, a copied context pointer, or a separate context reference. No assignment to [x18+264] is proven by this trace.

**Disposition:** callback enumeration is now structurally understood, but it does not close selector provenance. Do not identify callback 0x20288 or 0x25c40 with a U-Boot routine solely from the address overlap. Next static work is to resolve the callback address space/loader mapping and execution state, identify the actual target code, then audit its reachable stores and aliases for a write/copy into the x18 context field at offset 264. Keep the selector unresolved until that proof exists.

All work was read-only artifact inspection and disassembly. No payload was executed, no hardware or MMIO/SMC was accessed, and no PMIC/TWI, DRAM, TF, Boot0 or TOC1 writes were performed.


## 16. SPL2 callback pointers resolve through the component relocation delta

This section supersedes the unresolved target-address mapping in section 15 and corrects the provisional monitor-address comparison made during the follow-up review.

- The callback table at VMA `0x5b6f8` contains four 24-byte records. Their fields are:
  - name pointer `0x2adad`, ID 12, callback pointer `0x20288`;
  - name pointer `0x2b281`, ID 1, callback pointer `0x25c40`;
  - name pointer `0x2b27c`, ID 2, callback pointer `0x25c40`;
  - name pointer `0x2b275`, ID 3, callback pointer `0x25c40`.
- The name pointers resolve under the same `+0x30000` relocation delta as the callback pointers: `0x5adad` = `FEL`, `0x5b281` = `MMC1`, `0x5b27c` = `MMC2`, and `0x5b275` = `MMC2_2`.
- The callback pointers likewise resolve into the captured SPL2 AArch64 component linked at VMA `0x50000`: `0x20288 + 0x30000 = 0x50288`; `0x25c40 + 0x30000 = 0x55c40`. This is independently corroborated by the I2C descriptor table: its stored read/write pointers `0x27d30` / `0x27c20` resolve to valid SPL2 functions `0x57d30` / `0x57c20` using the same delta. The earlier claim that the callback targets were outside the SPL2 component is therefore withdrawn.
- Callback `0x50288` is a valid SPL2 function entry. It loads two words from global `0x5b588`, calls `0x54a48`, and returns zero if that call returns. The callee writes the pair back to `0x5b588`, prepares a reset trampoline, writes `RMR_EL3 = 2`, then enters the `WFI` loop at `0x54a88`. Its record label is `FEL`; this is a reset-management/FEL path, not evidence of I2C selector initialization.
- Callback `0x55c40` is a four-instruction wrapper that sets `x4=64`, `w3=0`, `x2=0`, then tail-branches to `0x559a0`. That shared body consumes the record ID and device structure, performs object lookup/allocation and enters the device initialization path (including `0x58e04`). Its three records are explicitly labelled `MMC1`, `MMC2`, and `MMC2_2`.
- Neither callback entry directly stores to `[x18+264]`. A complete direct-reference inventory of the captured SPL2 AArch64 listing shows loads from `[x18+264]` in the I2C selector helpers, but no direct store to that field anywhere in the listing. This does not exclude an indirect write through a pointer alias or an unobserved initialization source; selector provenance and runtime value remain unresolved.
- The provisional comparison against monitor disassembly at an artificially assigned VMA of `0x20000` is not a valid runtime mapping. The pinned TOC1 provenance fixture records the monitor destination as `0x48000000`; the apparent same-numbered monitor instructions at offsets `0x288` and `0x5c40` must not be treated as callback targets. The valid explanation is the SPL2-local `+0x30000` relocation mapping above.

A regression was added to `tools/test_rg34xx_stock_boot0_reports.py` to pin all four callback records, their labels, the `+0x30000` target mapping, and key instructions at `0x50288`, `0x54a48`, `0x55c40`, and `0x559a0`.

**Updated disposition:** callback ownership and execution state are now resolved as SPL2 AArch64 code. The callbacks enumerate FEL and MMC device paths; they do not establish the I2C descriptor selector. Next work is to audit the pre-enumeration context setup and all structure-copy/alias paths for a write into context offset `0x108` (`[x18+264]`), and to trace any selector-bearing value passed through the MMC/device initialization helpers. Do not infer a descriptor index from the fact that descriptor entries 0 and 1 both route to R-TWI0.

All evidence remains read-only artifact inspection and static disassembly. No payload execution, physical I/O, MMIO/SMC, PMIC/TWI transaction or write, DRAM content access, TF/Boot0/TOC1 write, or firmware flashing was performed or authorized.


## 17. x18 alias and initialization-boundary audit

The callback mapping now allows a more targeted review of the context field consumed by the I2C helpers. The complete captured SPL2 AArch64 listing was re-scanned for direct x18 references and the visible register aliases.

- The only visible general-register alias of the context base in the relevant initialization path is at `0x54d0c`: `x20 = x18`. The subsequent store at `0x54d14` writes the DRAM-init return value to `[x20+32]`; it is not an offset-264 write.
- The `0x53900` / `0x5392c` pair saves and restores the x18 register value in a separate global CPU-context save block beginning at `0x600290`. The store is `[global_context+96]`, not a write through the x18 context pointer.
- At `0x551ac`, x18 is passed as the source pointer to the copy helper. The destination is the backing region at `0x4fcffec0`, and the copy length is `0x138`; this copies data out of the x18 context and does not initialize the source context.
- The `0x55c60` initializer clears `0x138` bytes beginning at `x18+0x140`. The I2C selector field is at `x18+0x108`, which lies before that clear range. Therefore this observed memset does not establish a zero/default value for the selector.
- Across the full captured AArch64 disassembly, direct stores through x18 target offsets 0, 48, 96, 124, 148, 272, 280, 284 and 288 (including pair stores); none targets offset 264. The I2C helper family reads `[x18+264]` to index the nine-entry descriptor table.
- The MMC callback path reaches the MMC/device initialization body at `0x559a0` and device routine `0x58e04`. The visible x18 alias/save/copy paths above do not assign the selector. This does not rule out a deeper indirect pointer alias or initialization performed outside the captured SPL2 component.

**Updated disposition:** the selector field at offset `0x108` remains genuinely unresolved. Do not assume it is zero merely because the context is stack-derived, and do not infer it from descriptor-table entries 0/1. The next audit should identify the stack/temporary-memory initialization owner and inspect any indirect stores/copies into the x18 allocation before the first I2C transaction. Keep all hardware execution and writes disabled.

A regression now pins the known x18 alias, CPU-context save/restore, memset range, and copy-out boundaries in `tools/test_rg34xx_stock_boot0_reports.py`.

All work remains static inspection of the captured binary. No target execution, physical I/O, MMIO/SMC, PMIC/TWI operation, DRAM content access, media write, or firmware flashing was performed or authorized.

## 17. 2026-11-29 correction: outer Boot0 trampoline and actual selected-stage load VMA

This section supersedes the earlier candidate SPL2 VMA of `0x50000` and the associated `+0x30000` relocation interpretation in sections 4, 7, 9, 14, 15 and 16.

The exact primary capture (`128 KiB`, SHA-256 `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`) contains three distinct executable components:

| Component | File offset | Size | eGON branch target when loaded at `0x20000` |
|---|---:|---:|---:|
| Outer selector/container | `0x0000` | `0x20000` | `0x20400` |
| Inner standard Boot0 | `0x1000` | `0x10000` | `0x21300` |
| SPL2 | `0x11000` | `0x0c000` | `0x20060` |

### Outer selector and temporary trampoline

- The outer eGON entry at `0x20400` reaches selector routine `0x204e0`. Its successful path reaches `0x20488: LDR pc, [pc, #4]`; the literal at file offset `0x494` / VMA `0x20494` is `0x50000`.
- `0x20768` copies the 0x44-byte code range `0x20840..0x20883` to `0x50000`, and copies the 0x48-byte saved-state helper `0x20498..0x204df` to `0x52000`. Thus `0x50000` is a temporary trampoline, not the SPL2 load address.
- The copied trampoline at `0x50000` copies the selected source image (`r0`, length `r1`) to `0x20000`, restores saved CPU state, copies the boot-media byte into the selected image header offset `0x28`, and branches to `0x20000`.
- The selector contains two candidate extents: inner Boot0 at source `0x21000`, length `0x10000`; and SPL2 at source `0x31000`, length `0x0c000`. Its image-integrity routine uses FNV-1a constants `0x811c9dc5` and `0x01000193`, not CRC.
- The selection logic also reads hardware state, including `0x070001f8` and `0x07000138/0x0700013c`, and performs further checks before returning a candidate. The live values were not captured; therefore this static audit does not establish whether the captured boot selected inner Boot0 or SPL2.

### Corrected inner Boot0 and SPL2 entry interpretation

- The primary container's outer entry `0x20400` is not the inner Boot0 entry. If the selector chooses the inner image, its own header at file offset `0x1000` branches to `0x21300` after the trampoline loads it at `0x20000`.
- The standalone secondary Boot0 also branches to `0x21300`. The primary inner Boot0 and secondary image differ at only five recorded bytes (checksum, debug byte, and two DRAM timing bytes); the existing secondary entry CFG therefore describes the same executable code path present in the primary inner Boot0, subject to those data differences. The CPU2/CPU3 helper path is not exclusive to the alternate-position copy; it exists in the primary inner Boot0 if that candidate is selected. Its runtime gates remain unknown.
- If the selector chooses SPL2, its header branch target is `0x20060`, and the AArch64-looking region at component offset `0x188` has load VMA `0x20188`. All previous SPL2 absolute VMAs derived as `0x50000 + component_offset` must be rebased by subtracting `0x30000`. Component-relative offsets and instruction bytes are unchanged.
- SPL2 absolute callback/name/descriptor pointers such as `0x20288`, `0x25c40`, `0x27d30`, and `0x27c20` already resolve inside the component at load base `0x20000`; no `+0x30000` relocation should be applied.

The earlier conclusion that the primary eGON entry CFG did not reach the candidate CPU-startup chain was scoped to the outer container and did not model its PC-relative `LDR pc` trampoline transfer. It must not be used to conclude that the primary stock-position image lacks the inner Boot0 CPU helper path. The exact selected stage remains unresolved until the selector's runtime conditions are independently evidenced.

The disassembly workflow and host regression now use the corrected SPL2 load VMA `0x20000` and pin the outer trampoline, candidate extents, and all three eGON branch targets. No target MMIO, SID/eFuse read, payload execution, storage write, firmware write, or hardware application was performed.