# RG34XX BL31 RTC scratch / GP2 audit — 2026-11-29

## Executive result

The matched stock BL31's PSCI SYSTEM_OFF callback reads AON address 0x07000108. If the value is exactly 0x0e, it writes 0x02 to the same address and calls the shared PMIC SYSTEM_RESET helper before continuing through the ordinary system-off path if WFI returns. This branch sets AXP2202 register 0x27 bit 1 (restart) and does not write the 0xf0=0x08 charging marker used by the separate battery/VBUS charger-mode branch.

The address is not exclusive to this callback. The full-image decoded MMIO scan and expanded disassembly windows show multiple BL31 suspend/resume/state-marker writers. The exact source of the value 0x0e is not identified.

## SYSTEM_OFF special branch

- Callback reads 32-bit value at 0x07000108 (instruction 0x48001eec).
- If the value is 0x0e, it writes 0x02 back (the sequence begins at 0x48001ef4) and calls helper 0x48001d34 (call at 0x48001f04).
- Helper 0x48001d34 checks AXP2202 variant IDs (primary chip ID 0x01 or extended ID 0x02), invokes the battery/VBUS status helper, then performs a read-modify-write of PMIC register 0x27 setting bit 1 and executes WFI. It does not set register 0xf0 to 0x08 in this path.
- X-Powers AXP717 documentation defines register 0x27 bit 1 as restart behavior and bit 0 as Soft PWROFF. Therefore this RTC-marker branch is a restart request, distinct from the normal AXP2202 soft-poweroff branch and distinct from the charger-marker restart branch.
- WFI return is a static control-flow possibility; no runtime restart was attempted or observed.

## Other decoded BL31 accesses to 0x07000108

The full-image CPU/MMIO candidate scan and new disassembly windows identify these additional accesses:

| Instruction address | Operation | Value / source |
|---|---|---|
| 0x48001eec | read | SYSTEM_OFF condition check |
| 0x4800c438 | write | 0x11000000 |
| 0x4800c46c | write | 0x11000001 |
| 0x4800c644 | write | 0xff000004 (constant propagated from preceding MOV instructions) |
| 0x4800c650 | write | 0xff000003 |
| 0x4800c668 | write | 0xff000002 |
| 0x4800c68c | write | 0xff000001 |
| 0x4800c6a4 | write | 0xff000000 |
| 0x4800c6e8 | write | 0x88000001 (error marker) |
| 0x480122a0 | write | 0x22000000 |
| 0x48014040 | write | 0x0000000f |

The 0x4800c41c routine writes a sequence of 0x11xxxxxx progress markers while calling power/resume helpers. The 0x4800c630 routine stores a caller-provided value and then writes 0xff000003 / 0xff000002 / 0xff000001 markers, with a conditional error marker. The 0x48012280 and 0x48014030 windows show additional state initialization paths. These are firmware state markers, but their full semantic mapping is not established here.

No store of 0x0e to 0x07000108 appears in the decoded BL31 access set. The apparent dynamic store at 0x4800c644 is resolved by preceding MOV instructions to the constant 0xff000004; the resume path then writes 0xff000003, 0xff000002, 0xff000001 and 0xff000000, with 0x88000001 as an error marker. No dynamic caller-supplied write remains among these identified accesses. This still does not identify an external Linux/bootloader writer of 0x0e.

## Public software cross-references (not target ownership proof)

- The BaseOS source file src/baseos-regs.c labels 0x07000108 as rtc_gp2.
- Allwinner Linux 4.9 header drivers/media/rc/sunxi-ir-rx.h defines RTC_108 as 0x07000108. This shows another software subsystem can refer to the same AON address, but the matching implementation was not present in the inspected source tree; do not infer that IR wrote 0x0e on RG34XX.
- AXP2601 battery-gauge BSPs also use 0x07000108 as AXP2601_FLAGE_REG on some sun50iw10 builds. The inspected YuzukiHD/TinyVision driver uses it as an SOC/charge-curve cache and writes values with flag bits plus SOC; it did not show a write of 0x0e. AXP2601_IRQ_LOWSOC_EN=0x0e is an IRQ-enable constant in a header, not proof that the RTC scratch value 0x0e came from that driver.
- The target RG34XX inventory currently identifies the AXP2202 PMIC path; no AXP2601 runtime node/driver ownership has been established for this device.

## Engineering disposition

1. Do not assign a product meaning to RTC value 0x0e yet. It is not emitted by the decoded fixed BL31 marker sequences; an external boot/kernel writer remains the leading unresolved source.
2. Do not clear, repurpose or write RTC GP2 from Linkslot.
3. Keep the stock BL31's RTC-marker restart branch intact during initial bring-up. Do not conflate it with the explicit charger-mode branch that writes 0xf0=0x08.
4. Next static step: search the exact target Linux/bootloader lineage for writes of 0x0e to RTC GP2 and trace the SYSTEM_RESET caller context. No p4 reads or hardware actions are needed.

## Evidence and safety

- Matched monitor SHA-256: 676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31.
- Full-image CPU/MMIO scan and expanded RTC windows are emitted by the BL31 static audit CI workflow; runs #204 (46167196017) and #205 (46167205435) passed.
- Static source/metadata analysis only. No RTC/MMIO/SMC/PMIC/I2C access, no payload execution, no p4 read, no TF/Boot0/TOC1 write, no firmware flashing and no hardware application.
- Safety gates remain H700_MEMORY_LAYOUT_APPROVED=false, hardware_applied=0, candidate_eligible=false, hardware_qualified=false.
## Clarification: the helper is shared with SYSTEM_RESET

Cross-reading the adjacent callback window shows that helper 0x48001d34 is also called directly by the SYSTEM_RESET callback at 0x48001ed4. The SYSTEM_OFF RTC-marker path calls the same helper at 0x48001f04 after changing RTC GP2 from 0x0e to 0x02.

On the AXP2202 path, helper 0x48001d34 calls the battery/VBUS status helper 0x48001c50, then reads register 0x27, sets bit 1, writes it back and executes WFI at 0x48001da4. It does not test the status helper's return value and does not write DATA_BUFFER3 / register 0xf0. This is the shared PMIC system-reset sequence, not the separate charger-mode restart sequence.

Therefore the RTC GP2 value 0x0e selects the SYSTEM_RESET helper from within SYSTEM_OFF; the writer and semantic meaning of 0x0e remain unresolved.
## Register identity cross-check

The H616 reference manual identifies the RTC block at base 0x07000000 and defines GP_DATA_REGN at offset 0x0100 + N*0x0004 for N=0..15. Therefore offset 0x0108 is GP_DATA2. Mainline H616 DTS maps the RTC block at 0x07000000; the SenkOS RG34XX DTS identifies the board as allwinner,sun50i-h700 and inherits the RG35XX Plus/H616 family DTS. BaseOS independently labels 0x07000108 as rtc_gp2. This is a register-map/source cross-check, not a live hardware read.
## Follow-up CI and constant-propagation verification

- The expanded RTC windows and SYSTEM_RESET call-site pins passed in audit run #207 (46167517794); the structured RTC branch report passed in #210 (46167613256).
- The resume-marker constant sequence is now pinned in the host audit. Run #211 (46167807233) validated the script word additions and #212 (46167819035) validated the JSON report changes.
- Runs #213 (46167830080) and #214 (46167917285) failed because the test initially expected the 0x88000001 store at 0x4800c6ec. The disassembly shows the actual store at 0x4800c6e8 (with MOV at 0x4800c6e0 and MOVK at 0x4800c6e4); the test and report site were corrected, and run #215 (46167927540) passed.
- The #215 artifact confirms the resume sequence 0xff000004 -> 0xff000003 -> 0xff000002 -> 0xff000001 -> 0xff000000 and the 0x88000001 error marker. No decoded store of 0x0e was found.
## Public target-lineage search for the 0x0e writer

Reviewed public lineage sources at CrealityTech/sonic_pad_os commit 7f37a7fbf4ad59907034715e3d967b9177de1cd4:

- The Linux 4.9 tree contains the `RTC_108 0x07000108` definition in `drivers/media/rc/sunxi-ir-rx.h`, but the corresponding IR receiver implementation is not present in that tree. No writer of 0x0e was found there.
- The ARISC AXP2202 PMU driver (`lichee/arisc/ar100s/driver/pmu/pmu_axp2202.c`), U-Boot AXP2202 PMU/BMU drivers (`lichee/brandy-2.0/u-boot-2018/drivers/sunxi_power/pmu_axp2202.c` and `bmu_axp2202.c`), and AXP2202 DTS include do not reference 0x07000108, 0x7000108 or RTC GP_DATA2.
- The BaseOS `src/baseos-regs.c` labels 0x07000108 as `rtc_gp2` in its register inventory; this is not evidence of a writer.
- The AXP2601 battery-gauge reference implementation in YuzukiHD/TinyVision uses the same address as an SOC/charge-curve cache on some sun50iw10 builds, but the inspected driver does not write 0x0e. The public RG34XX compatibility data identifies AXP2202, not AXP2601.

Result: no writer of 0x0e has been found in the reviewed public RG34XX/Allwinner Linux, ARISC or U-Boot source lineage. The remaining possibilities include code omitted from the public source tree, a different earlier boot stage, or another runtime component. No one source can be named as the owner yet.
## Non-AXP2202 reset fallback

The shared reset helper 0x48001d34 uses the AXP2202 PMIC register-0x27 path when the PMU ID matches AXP2202. Otherwise it calls 0x480072c4, a SoC watchdog reset helper, then executes WFI. The watchdog helper writes base 0x030090a0: WDT_CFG at 0x030090b4 = 1, WDT_MODE at 0x030090b8 = 0x11, and WDT_CTRL at 0x030090b0 = 0x14af. The H616/H700-family DTS maps 0x030090a0 as the watchdog block; BaseOS's register inventory labels the same offsets `wdt_cfg`, `wdt_mode` and `wdt_ctrl`.

This fallback is not an AXP2101 PMIC operation. The earlier AXP2101 register-0x10 comparison is not applicable to helper 0x480072c4. For the RG34XX target, the parent FDT identifies AXP2202, so the PMIC reset path is expected; the watchdog fallback remains the firmware's non-AXP2202 contingency. No watchdog MMIO write or reset was performed.