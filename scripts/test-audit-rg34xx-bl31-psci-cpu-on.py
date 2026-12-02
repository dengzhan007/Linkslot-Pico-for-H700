#!/usr/bin/env python3
"""Host tests for BL31 PSCI CPU_ON instruction target decoding."""
from __future__ import annotations
import importlib.util
from pathlib import Path

root = Path(__file__).resolve().parents[1]
path = root / "scripts/audit-rg34xx-bl31-psci-cpu-on.py"
spec = importlib.util.spec_from_file_location("bl31_psci_cpu_on_audit", path)
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load PSCI CPU_ON audit")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def main() -> int:
    assert ("pmic_twi_transfer_helper_48001094", 0x48001094, 0x240) in module.DISASSEMBLY_WINDOWS
    assert ("system_off_twi_slave_address_global", 0x48001C50, 0x160) in module.DISASSEMBLY_WINDOWS
    assert ("rtc_gp_data2_suspend_marker_4800c41c", 0x4800C41C, 0x80) in module.DISASSEMBLY_WINDOWS
    assert ("rtc_gp_data2_resume_marker_4800c630", 0x4800C630, 0x100) in module.DISASSEMBLY_WINDOWS
    assert ("rtc_gp_data2_state_marker_48012280", 0x48012280, 0x80) in module.DISASSEMBLY_WINDOWS
    assert ("rtc_gp_data2_init_marker_48014030", 0x48014030, 0x80) in module.DISASSEMBLY_WINDOWS
    # PMU status helper: battery-present/VBUS-good checks and VBUS IRQ-enable cleanup.
    assert module.WORDS[0x48001C70] == 0x97FFFD09
    assert module.WORDS[0x48001C74] == 0x3940BFA0
    assert module.WORDS[0x48001C78] == 0x37180060
    assert module.WORDS[0x48001C84] == 0x36280060
    assert module.WORDS[0x48001C98] == 0x52800822
    assert module.WORDS[0x48001C9C] == 0x52800000
    assert module.WORDS[0x48001CA0] == 0x97FFFCFD
    assert module.WORDS[0x48001CB4] == 0x12001800
    assert module.WORDS[0x48001CBC] == 0x52800020
    assert module.WORDS[0x48001CC0] == 0x97FFFCF5
    assert module.WORDS[0x48001CD4] == 0x97FFFCF0
    assert module.WORDS[0x48001CD8] == 0x39C0BFA0
    assert module.WORDS[0x48001CDC] == 0x36FFFD00
    assert module.WORDS[0x48001CF4] == 0x52800154
    assert module.WORDS[0x48001CF8] == 0x97FFFCE7
    # If VBUS is not initially good, the helper polls PMU status1 up to ten times.
    assert module.WORDS[0x48001D00] == 0x9100BFA3
    assert module.WORDS[0x48001D04] == 0x52800002
    assert module.WORDS[0x48001D08] == 0x52800000
    assert module.WORDS[0x48001D0C] == 0x97FFFCE2
    assert module.WORDS[0x48001D10] == 0x3940BFA0
    assert module.WORDS[0x48001D14] == 0x372FFBA0
    assert module.WORDS[0x48001D18] == 0x51000694
    assert module.WORDS[0x48001D1C] == 0x53001E94
    assert module.WORDS[0x48001D20] == 0x35FFFEF4
    assert module.WORDS[0x48001D24] == 0x17FFFFD6
    # RTC GP_DATA2 value 0x0e dispatches the shared SYSTEM_RESET PMIC helper.
    assert module.WORDS[0x48001ED4] == 0x97FFFF98
    assert module.WORDS[0x48001EF4] == 0x7100383F
    assert module.WORDS[0x48001EF8] == 0x54000081
    assert module.WORDS[0x48001EFC] == 0x52800041
    assert module.WORDS[0x48001F00] == 0xB9000001
    assert module.WORDS[0x48001F04] == 0x97FFFF8C
    assert module.WORDS[0x48001D64] == 0x97FFFFBB
    assert module.WORDS[0x48001D8C] == 0x321F0000
    assert module.WORDS[0x48001DA4] == 0xD503207F
    # Non-AXP2202 reset fallback programs the H700 SoC watchdog.
    assert module.WORDS[0x48001DA0] == 0x94001549
    assert module.WORDS[0x480072C4] == 0xD2921400
    assert module.WORDS[0x480072C8] == 0x52800021
    assert module.WORDS[0x480072CC] == 0xF2A06000
    assert module.WORDS[0x480072D0] == 0xB9001401
    assert module.WORDS[0x480072D4] == 0x52800221
    assert module.WORDS[0x480072D8] == 0xB9001801
    assert module.WORDS[0x480072DC] == 0x528295E1
    assert module.WORDS[0x480072E0] == 0xB9001001
    assert module.WORDS[0x480072E4] == 0xD65F03C0
    # The apparent RTC GP2 store at 0x4800c644 is constant-propagated to 0xff000004.
    assert module.WORDS[0x4800C61C] == 0x52800080
    assert module.WORDS[0x4800C620] == 0x72BFE000
    assert module.WORDS[0x4800C644] == 0xB9000280
    assert module.WORDS[0x4800C64C] == 0x320827E0
    assert module.WORDS[0x4800C650] == 0xB9000280
    assert module.WORDS[0x4800C660] == 0x52800040
    assert module.WORDS[0x4800C664] == 0x72BFE000
    assert module.WORDS[0x4800C668] == 0xB9000280
    assert module.WORDS[0x4800C678] == 0x320823E1
    assert module.WORDS[0x4800C68C] == 0xB9000261
    assert module.WORDS[0x4800C6A0] == 0x52BFE000
    assert module.WORDS[0x4800C6A4] == 0xB9000260
    assert module.WORDS[0x4800C6E0] == 0x52800020
    assert module.WORDS[0x4800C6E4] == 0x72B10000
    assert module.WORDS[0x4800C6E8] == 0xB9000280
    assert module.decode_bl_target(0x48009dec, 0x97ffe2f4) == 0x480029bc
    assert module.decode_bl_target(0x4800255c, 0x94000207) == 0x48002d78
    # PSCI SYSTEM_OFF/RESET lazily resolve PMU and parent-controller reg properties from TOC1 FDT.
    pmu_calls = {
        0x48001DE0: 0x48000B98, 0x48001DFC: 0x48000E60,
        0x48000E74: 0x48000974, 0x48001E0C: 0x48000B98,
        0x48001E1C: 0x48000CB8, 0x48001E3C: 0x48000F18,
        0x48000F30: 0x48000974, 0x48000F64: 0x48000508,
        0x48001E50: 0x48001024,
        0x48001ED0: 0x48001DB8, 0x48001F08: 0x48001DB8,
        0x480020E4: 0x48001DB8,
    }
    for pc, target in pmu_calls.items():
        assert module.decode_bl_target(pc, module.WORDS[pc]) == target
    # PMU reg output pointer is 0x4801b684; parent controller reg's second cell is staged at +0x68c.
    assert module.WORDS[0x48001DF0] == 0x911A12A3
    assert module.WORDS[0x48001DF4] == 0x91105C42
    assert module.WORDS[0x48000E6C] == 0xAA0303F3
    assert module.WORDS[0x48000EC0] == 0xB8217A60
    assert module.WORDS[0x4800050C] == 0x5AC00800
    assert module.WORDS[0x48001E2C] == 0x9100C3A3
    assert module.WORDS[0x48001E30] == 0x91105C42
    assert module.WORDS[0x48001E38] == 0x52800084
    assert module.WORDS[0x48001E44] == 0xB94037A0
    assert module.WORDS[0x48001E48] == 0xB9068E80
    assert module.WORDS[0x4800102C] == 0xF9018020
    assert module.WORDS[0x48000FB4] == 0xF9418000

    # PMIC TWI helper ABI: w0=operation, w1=slave, w2=register, x3=data byte pointer.
    assert module.WORDS[0x48001098] == 0x53001C25
    assert module.WORDS[0x4800109C] == 0x2A0003E6
    assert module.WORDS[0x480010A0] == 0x53001C47
    assert module.WORDS[0x48001194] == 0x710004DF
    assert module.WORDS[0x48001198] == 0x540001C1
    assert module.WORDS[0x4800119C] == 0x39400061
    assert module.WORDS[0x480011A0] == 0xB9000801
    assert module.WORDS[0x48001298] == 0x52800004
    assert module.decode_bl_target(0x480012BC, module.WORDS[0x480012BC]) == 0x48000FB0
    assert module.WORDS[0x480012C0] == 0x2A0403E0
    assert module.WORDS[0x480012C4] == 0xA8C17BFD
    assert module.WORDS[0x480012C8] == 0xD65F03C0

    # Matched AXP2202 SYSTEM_OFF: special charger branch writes DATA_BUFFER3=0x08,
    # then sets OFF_CTL bit 1 (restart) and executes WFI.
    assert module.WORDS[0x48001F44] == 0x52800100
    assert module.WORDS[0x48001F48] == 0x128001E2
    assert module.WORDS[0x48001F50] == 0x52800020
    assert module.WORDS[0x48001F68] == 0x528004E2
    assert module.WORDS[0x48001F6C] == 0x52800000
    assert module.WORDS[0x48001F80] == 0x528004E2
    assert module.WORDS[0x48001F84] == 0x321F0000
    assert module.WORDS[0x48001F8C] == 0x52800020
    assert module.WORDS[0x48001F94] == 0xD503207F
    # AXP2202 normal/fallback shutdown branches set OFF_CTL bit 0 (soft poweroff).
    assert module.WORDS[0x48002040] == 0x528004E2
    assert module.WORDS[0x48002044] == 0x52800000
    assert module.WORDS[0x48002060] == 0x32000000
    assert module.WORDS[0x48002088] == 0x528004E2
    assert module.WORDS[0x4800208C] == 0x52800000
    assert module.WORDS[0x480020A4] == 0x32000000
    assert module.WORDS[0x480020B0] == 0x52800020

    # PSCI_AFFINITY_INFO SMC64 route is distinct from affinst_on/CPU_ON.
    assert module.PSCI_AFFINITY_INFO_AARCH64 == 0xC4000004
    assert (module.PSCI_AFFINITY_INFO_AARCH64 + 0x3BFFFFFF) & 0xFFFFFFFF == 3
    assert module.PSCI_AFFINITY_INFO_FAST_TABLE == 0x48017F58
    assert module.PSCI_AFFINITY_INFO_DISPATCH_ENTRY == 0x48009980
    assert module.PSCI_AFFINITY_INFO_HANDLER == 0x480097E0
    assert module.PSCI_AFFINITY_INFO_CPU_STATE_HELPER == 0x48002EB8
    assert module.WORDS[0x48009960] == 0x386348A3
    assert module.WORDS[0x48009964] == 0x10000065
    assert module.WORDS[0x48009968] == 0x8B2388A3
    assert module.WORDS[0x4800996C] == 0xD61F0060
    assert module.WORDS[0x48009980] == 0x97FFFF98
    assert module.WORDS[0x480098B0] == 0x2A0003E4
    assert module.WORDS[0x480098B4] == 0xAA0103E0
    assert module.WORDS[0x480098B8] == 0xAA0203E1
    assert module.WORDS[0x480098BC] == 0xAA0303E2
    assert module.WORDS[0x4800982C] == 0x53001E80  # target MPIDR Aff0 -> helper core index
    assert module.decode_bl_target(0x48009980, module.WORDS[0x48009980]) == 0x480097E0
    assert module.decode_bl_target(0x48009830, module.WORDS[0x48009830]) == 0x480029B8
    assert module.decode_b_target(0x480029B8, module.WORDS[0x480029B8]) == 0x48002EB8
    # The callable affinity-info helper is not assumed to be a passive probe.
    assert module.WORDS[0x48002ED0] == 0xB9400061  # CPU_STATUS read
    assert module.WORDS[0x48002EFC] == 0xB9400061  # DBG_REG0 read
    assert module.WORDS[0x48002F04] == 0xB9000061  # DBG_REG0 write
    assert module.WORDS[0x48002F20] == 0xB9400023  # C0_RST_CTRL read
    assert module.WORDS[0x48002F28] == 0xB9000020  # C0_RST_CTRL write
    assert module.WORDS[0x48002F10] == 0xB9400061  # AON clamp-side read
    assert module.WORDS[0x48002F18] == 0xB9000061  # AON clamp-side write
    assert module.WORDS[0x48002F40] == 0xB9400060  # per-core CPUX_CFG read
    assert module.WORDS[0x48002F48] == 0xB9000060  # per-core CPUX_CFG write
    assert module.WORDS[0x48002F64] == 0xB9400060  # second per-core CPUX_CFG read
    assert module.WORDS[0x48002F6C] == 0xB9000060  # per-core CPUX_CFG bit0 write
    assert module.WORDS[0x48002F58] == 0xB9400001  # per-core AON read
    assert module.WORDS[0x48002F5C] == 0x321F0021  # per-core AON bit1
    assert module.WORDS[0x48002F60] == 0xB9000001  # per-core AON write
    assert module.WORDS[0x48002F80] == 0xB9400001  # per-core system read
    assert module.WORDS[0x48002F90] == 0xB9000001  # conditional per-core system write
    assert module.WORDS[0x48002F98] == 0xD65F03C0  # helper return
    for core in range(4):
        assert 0x09010060 + 4 * core == (0x09010060, 0x09010064, 0x09010068, 0x0901006C)[core]
        assert 0x07000470 + 4 * core == (0x07000470, 0x07000474, 0x07000478, 0x0700047C)[core]
        assert 0x70000450 + 4 * core == (0x70000450, 0x70000454, 0x70000458, 0x7000045C)[core]
    for label in ("psci_affinity_info_cpu_state_helper", "psci_affinity_info_handler", "psci_affinity_info_smc_dispatch"):
        assert any(window[0] == label for window in module.DISASSEMBLY_WINDOWS)
    affinity_window = next(window for window in module.DISASSEMBLY_WINDOWS if window[0] == "psci_affinity_info_cpu_state_helper")
    assert affinity_window[2] == 0xE4, affinity_window

    # PSCI power-management callbacks also configure DMA interrupt-enable words
    # through a dynamic base argument. This is distinct from channel ENABLE/LLI.
    assert module.DMA_CONTROLLER_BASE == 0x03002000
    assert module.DMA_IRQ_EN0 == 0x03002000
    assert module.DMA_IRQ_EN1 == 0x03002004
    assert module.OPS_MEMBER_NAMES[2:6] == (
        "affinst_off", "affinst_suspend", "affinst_on_finish", "affinst_suspend_finish"
    )
    dma_pm_calls = {
        0x48002670: 0x48002A04,
        0x480028AC: 0x48002A04,
        0x480026A8: 0x480029E8,
        0x480026F0: 0x48002BD0,
        0x48002BE0: 0x48002B24,
    }
    for pc, target in dma_pm_calls.items():
        assert module.decode_bl_target(pc, module.WORDS[pc]) == target
    assert module.decode_cond_branch_target(0x480028A0, module.WORDS[0x480028A0]) == 0x480028C4
    assert module.decode_cond_branch_target(0x48002664, module.WORDS[0x48002664]) == 0x48002674
    assert module.decode_cond_branch_target(0x48002698, module.WORDS[0x48002698]) == 0x480026B8
    assert module.decode_cond_branch_target(0x480026E4, module.WORDS[0x480026E4]) == 0x4800285C
    assert module.decode_imm19_branch_target(0x480026EC, module.WORDS[0x480026EC]) == 0x4800285C
    assert module.decode_b_target(0x48002BF0, module.WORDS[0x48002BF0]) == 0x48002A1C
    # Dynamic-base read/modify/write helper 0x48002a04 targets DMA_IRQ_EN(0).
    assert module.WORDS[0x48002A08] == 0xB9400001
    assert module.WORDS[0x48002A0C] == 0x121E7421
    assert module.WORDS[0x48002A10] == 0x321B0C21
    assert module.WORDS[0x48002A14] == 0xB9000001
    # Resume/on-finish path restores IRQ_EN(1) and IRQ_EN(0).
    assert module.WORDS[0x480029F4] == 0xB9000022
    assert module.WORDS[0x480029F8] == 0x52803D21
    assert module.WORDS[0x480029FC] == 0xB9000001
    # System suspend-finish path clears IRQ_EN(0), then runs adjacent SoC setup.
    assert module.WORDS[0x48002B38] == 0xB900003F  # transient DMA_IRQ_EN(0) clear
    assert module.WORDS[0x48002B48] == 0x529FFFE2  # mov w2,#0xffff
    assert module.WORDS[0x48002B4C] == 0xB9000002  # write 0xffff to 0x03001100
    assert module.WORDS[0x48002B80] == 0xD2840080
    assert module.WORDS[0x48002B84] == 0xF2A06040
    assert module.WORDS[0x48002B88] == 0x52801E02
    assert module.WORDS[0x48002B8C] == 0xB9000002  # DMA_IRQ_EN(1) = 0xf0
    assert module.WORDS[0x48002B90] == 0x52800160
    assert module.WORDS[0x48002B94] == 0xB9000020  # DMA_IRQ_EN(0) = 0x0b
    assert module.WORDS[0x48002B98] == 0xD65F03C0
    assert module.DMA_IRQ_EN0 == 0x03002000
    assert module.DMA_IRQ_EN1 == 0x03002004
    dma_windows = {item[0] for item in module.DISASSEMBLY_WINDOWS}
    assert {
        "psci_off_callback_dma_irq_en0_update",
        "psci_on_finish_callback_dma_irq_restore",
        "psci_suspend_callback_dma_irq_en0_update",
        "psci_suspend_finish_callback_dma_reinit",
        "dma_irq_restore_helper_480029e8",
        "dma_irq_en0_update_helper_48002a04",
        "dma_suspend_resume_helper_48002bd0",
        "dma_resume_irq_reset_and_soc_setup_48002b24",
        "pwr_domain_on_finish_soc_reinit_48002b9c",
    }.issubset(dma_windows)

    # Suspend-finish invokes a GICv2 distributor setup path; on-finish has
    # a separate CCU/CPUX-space helper. Keep their address spaces distinct.
    assert module.WORDS[0x48002A1C] == 0xD2820000
    assert module.WORDS[0x48002A24] == 0xB900001F
    assert module.WORDS[0x48002A28] == 0xB9400401
    assert module.WORDS[0x48002A3C] == 0x540000A8
    assert module.decode_cond_branch_target(0x48002A3C, module.WORDS[0x48002A3C]) == 0x48002A50
    assert module.WORDS[0x48002A6C] == 0xB8226823
    assert module.WORDS[0x48002A90] == 0xB822683F
    assert module.WORDS[0x48002AB8] == 0xB8216843
    assert module.WORDS[0x48002ADC] == 0xB8216843
    assert module.WORDS[0x48002AF0] == 0xB9000020
    assert module.WORDS[0x48002B00] == 0xB9020020
    assert module.WORDS[0x48002B1C] == 0xB9000001
    assert module.GICD_BASE == 0x03021000
    assert module.GICD_REGISTER_OFFSETS == {
        "GICD_CTLR": 0x000, "GICD_TYPER": 0x004, "GICD_IGROUPR": 0x080,
        "GICD_ICENABLER": 0x180, "GICD_ICACTIVER": 0x380,
        "GICD_IPRIORITYR": 0x400, "GICD_ITARGETSR": 0x800, "GICD_ICFGR": 0xC00,
    }
    assert any(window[0] == "psci_suspend_finish_gic_distributor_reinit_48002a1c" for window in module.DISASSEMBLY_WINDOWS)
    assert module.WORDS[0x480026B4] == 0x9400013A
    assert module.decode_bl_target(0x480026B4, module.WORDS[0x480026B4]) == 0x48002B9C
    assert module.WORDS[0x48002B9C] == 0x11020001
    assert module.WORDS[0x48002BA0] == 0x12800002
    assert module.WORDS[0x48002BA4] == 0x52941403
    assert module.WORDS[0x48002BA8] == 0x72B41403
    assert module.WORDS[0x48002BAC] == 0xB9000022
    assert module.WORDS[0x48002BB0] == 0x11100001
    assert module.WORDS[0x48002BB4] == 0x11108000
    assert module.WORDS[0x48002BB8] == 0x2A0103E2
    assert module.WORDS[0x48002BBC] == 0x11001021
    assert module.WORDS[0x48002BC0] == 0x6B00003F
    assert module.WORDS[0x48002BC4] == 0xB9000043
    assert module.WORDS[0x48002BC8] == 0x54FFFF81
    assert module.WORDS[0x48002BCC] == 0xD65F03C0
    on_finish_reinit_window = next(window for window in module.DISASSEMBLY_WINDOWS if window[0] == "pwr_domain_on_finish_soc_reinit_48002b9c")
    assert on_finish_reinit_window[1] == 0x48002B9C and on_finish_reinit_window[2] == 0x34
    assert module.ON_FINISH_SOC_REINIT_WORD_ADDRESSES == tuple(range(0x48002B9C, 0x48002BD0, 4))
    assert module.CCU_PLL1_TUN_OFFSET == 0x400
    assert module.CCU_PLL1_TUN_RESERVED_START == 0x404
    assert module.CCU_PLL1_TUN_RESERVED_END == 0x500
    assert module.CCU_RESERVED_GAP_START == 0x07C
    assert module.CCU_RESERVED_GAP_END == 0x110
    assert module.SUN50IW9_CCU_LAYOUT_REPO == "CrealityTech/sonic_pad_os"
    assert module.SUN50IW9_CCU_LAYOUT_COMMIT == "7f37a7fbf4ad59907034715e3d967b9177de1cd4"
    assert module.SUN50IW9_CCU_UBOOT_HEADER_BLOB == "1b6a62df041fd02581b0c2636bdd89464af58860"
    assert module.SUN50IW9_CCU_SPL_HEADER_BLOB == "01598bfdbc13c30c89d62849c480ccc7130c0a4e"
    assert module.SUN50IW9_CCU_IMPLEMENTATION_BLOB == "a40464482bfba02f8199834e07fa421ba514a98d"
    assert module.CCU_PLL1_TUN_RESERVED_START == 0x404
    assert module.CCU_PLL1_TUN_RESERVED_END == 0x500
    # Family sources name PLL1_TUN structurally but provide no exact H700 bit contract.    # Family register layout: +0x400 is PLL1_TUN; +0x404..+0x4ff reserved.
    assert module.CCU_PLL1_TUN_OFFSET < module.CCU_PLL1_TUN_RESERVED_START
    assert module.CCU_PLL1_TUN_RESERVED_START <= 0x41C < module.CCU_PLL1_TUN_RESERVED_END
    assert module.CCU_RESERVED_GAP_START <= 0x080 < module.CCU_RESERVED_GAP_END
    # SPL and BL31 CPU_ON RVBAR selection must agree only for known-safe
    # selector classes 0 and 2; all other low-three-bit values mismatch.
    expected_banks = {
        0: (0x09010040, 0x09010040),
        1: (0x08100040, 0x09010040),
        2: (0x08100040, 0x08100040),
        3: (0x08100040, 0x09010040),
        4: (0x08100040, 0x09010040),
        5: (0x08100040, 0x09010040),
        6: (0x08100040, 0x09010040),
        7: (0x08100040, 0x09010040),
    }
    for selector, (bl31_base, spl_base) in expected_banks.items():
        assert module.bl31_cpu_on_rvbar_base(selector) == bl31_base
        assert module.native_spl_primary_rvbar_base(selector) == spl_base
    assert module.rvbar_selector_parity() == {
        "matching": [0, 2],
        "mismatching": [1, 3, 4, 5, 6, 7],
    }
    for invalid_selector in (-1, 8, True, 1.5):
        for helper in (
            module.bl31_cpu_on_rvbar_base,
            module.native_spl_primary_rvbar_base,
        ):
            try:
                helper(invalid_selector)
            except ValueError:
                pass
            else:
                raise AssertionError("invalid VER_REG selector was accepted")
    assert module.decode_bl_target(0x48002998, 0x97fffb7e) == 0x48001790
    assert module.decode_bl_target(0x48002858, 0x97fffc20) == 0x480018d8
    assert module.decode_b_target(0x48002874, 0x17ffff83) == 0x48002680
    assert module.EXPECTED_TABLE[3] == 0x48002878
    assert module.EXPECTED_TABLE[4] == 0x48002680
    assert module.EXPECTED_TABLE[5] == 0x480026c4
    # Slot pointer values are verified, but non-CPU_ON callback semantics
    # remain unclassified until the exact vendor TF-A ABI is identified.
    assert module.EXPECTED_TABLE == [
        0x48002510, 0x4800254c, 0x4800264c, 0x48002878, 0x48002680,
        0x480026c4, 0x480025a0, 0x48002574, 0x48002544,
    ]
    assert module.OPS_MEMBER_NAMES == (
        "affinst_standby", "affinst_on", "affinst_off", "affinst_suspend",
        "affinst_on_finish", "affinst_suspend_finish", "system_off",
        "system_reset", "get_sys_suspend_power_state"
    )
    assert module.WORDS[0x48002544] == 0x52A04020
    # SYSTEM_OFF (slot 6) and SYSTEM_RESET (slot 7) callback call chains.
    assert module.EXPECTED_TABLE[6:8] == [0x480025A0, 0x48002574]
    assert module.decode_bl_target(0x480025A8, module.WORDS[0x480025A8]) == 0x48001ED8
    assert module.decode_bl_target(0x480025AC, module.WORDS[0x480025AC]) == 0x48015F14
    assert module.decode_bl_target(0x48002588, module.WORDS[0x48002588]) == 0x48001EC8
    assert module.decode_bl_target(0x4800259C, module.WORDS[0x4800259C]) == 0x48015F14
    # System-off helper's RTC GP_DATA2 transition: 0x07000108 value 0x0e -> 0x02.
    assert module.WORDS[0x48001ED8] == 0xD2802100
    assert module.WORDS[0x48001EE0] == 0xF2A0E000
    assert module.WORDS[0x48001EEC] == 0xB9400001
    assert module.WORDS[0x48001EFC] == 0x52800041
    assert module.WORDS[0x48001F00] == 0xB9000001
    assert module.decode_bl_target(0x48001F04, module.WORDS[0x48001F04]) == 0x48001D34
    # Both callbacks reach the vendor TWI transfer helper for PM-controller register 0x27.
    assert module.decode_bl_target(0x48001F5C, module.WORDS[0x48001F5C]) == 0x48001094
    assert module.decode_bl_target(0x48001F70, module.WORDS[0x48001F70]) == 0x48001094
    assert module.decode_bl_target(0x48001F90, module.WORDS[0x48001F90]) == 0x48001094
    assert module.decode_bl_target(0x48001D78, module.WORDS[0x48001D78]) == 0x48001094
    assert module.decode_bl_target(0x48001D98, module.WORDS[0x48001D98]) == 0x48001094
    assert module.WORDS[0x48001DA4] == 0xD503207F  # WFI in PM-controller fallback
    # The final EL3 handoff checks CurrentEL and branches to the reset/exception path at EL3.
    assert module.WORDS[0x48015F14] == 0xF81F0FE0
    assert module.WORDS[0x48015F28] == 0x54FFD960
    assert module.WORDS[0x48015A54] == 0xD50041BF
    # The TWI slave-address byte is read from 0x4801b684, outside the matched
    # monitor payload extent; no value may be inferred from the 0x03001000 read.
    assert module.BASE + module.SIZE == 0x4801A2D0
    assert 0x4801B684 >= module.BASE + module.SIZE
    assert module.WORDS[0x48001C64] == 0xD00000D3  # ADRP x19, 0x1b000
    assert module.WORDS[0x48001C6C] == 0x395A1261  # LDRB from global +1668
    assert module.WORDS[0x48001CE8] == 0x911A1273  # ADD x19, x19, #0x684
    assert module.WORDS[0x48001CFC] == 0x39400261  # LDRB [x19]
    assert module.WORDS[0x480017D8] == 0xD2820000  # address 0x03001000
    assert module.WORDS[0x480017DC] == 0xF2A06000
    assert module.WORDS[0x480017E0] == 0xB9400001  # read controller/global source word
    assert module.WORDS[0x480017E8] == 0xB9068001  # store to global +1664, not +1668
    assert module.SUSPEND_LEVEL_TABLE == 0x48017D70
    assert module.SUSPEND_LEVEL_CALLBACKS == (
        0x48008B84, 0x48008AB8, 0x48008A00
    )
    assert module.WORDS[0x48008E4C] == 0xF0000077
    assert module.WORDS[0x48008E54] == 0x9135C2F7
    assert module.WORDS[0x48008E64] == 0x0B160281
    assert module.WORDS[0x48008E68] == 0x6B0102BF
    assert module.WORDS[0x48008E70] == 0xF8767B60
    assert module.WORDS[0x48008E74] == 0xB4000100
    assert module.WORDS[0x48008E78] == 0xF861DAE4
    assert module.WORDS[0x48008E88] == 0xD63F0080
    assert module.WORDS[0x48008E94] == 0x910006D6
    assert module.WORDS[0x48008E98] == 0x17FFFFF3
    assert module.WORDS[0x48008A18] == 0x71000A9F
    assert module.WORDS[0x48008AD0] == 0x7100069F
    assert module.WORDS[0x48008A84] == 0xF9400C26
    assert module.WORDS[0x48008A90] == 0xD63F00C0
    assert module.WORDS[0x48008B34] == 0xF9400C26
    assert module.WORDS[0x48008B40] == 0xD63F00C0
    assert module.WORDS[0x48008C20] == 0xF9400C36
    assert module.WORDS[0x48008C54] == 0xD63F02C0
    assert module.WORDS[0x4800299C] == 0x12800060
    assert module.WORDS[0x48009768] == 0x3100101F
    assert module.WORDS[0x48009770] == 0x54000081
    assert module.WORDS[0x48009774] == 0x97FFE0A4
    assert module.decode_bl_target(0x48009774, 0x97FFE0A4) == 0x48001A04
    assert module.WORDS[0x48001B5C] == 0x94005173
    assert module.WORDS[0x48001B64] == 0xD2803700
    assert module.WORDS[0x48001B6C] == 0xF2A00040
    assert module.WORDS[0x48001B70] == 0xD61F0000
    assert module.decode_bl_target(0x48001B5C, 0x94005173) == 0x48016128
    assert (0x1B8 | (0x2 << 16)) == 0x201B8
    assert module.WORDS[0x48015D70] == 0xD5033F9F
    assert module.WORDS[0x48015D74] == 0xD503207F
    assert module.WORDS[0x48015D78] == 0x17FFFFFF
    assert module.SRAM_SUSPEND_COPY_SOURCE == 0x4800C220
    assert module.SRAM_SUSPEND_COPY_END == 0x48015630
    assert module.SRAM_SUSPEND_COPY_DEST == 0x20000
    assert module.SRAM_SUSPEND_ENTRY_SOURCE == 0x4800C3D8
    assert module.SRAM_SUSPEND_ENTRY == 0x201B8
    assert module.SRAM_SUSPEND_STACK_SETUP_SOURCE == 0x480140A0
    assert module.SRAM_SUSPEND_STACK_TOP == 0x57FF0
    assert module.SRAM_SUSPEND_COPY_END - module.SRAM_SUSPEND_COPY_SOURCE == 0x9410
    assert module.SRAM_SUSPEND_COPY_DEST + (
        module.SRAM_SUSPEND_ENTRY_SOURCE - module.SRAM_SUSPEND_COPY_SOURCE
    ) == module.SRAM_SUSPEND_ENTRY
    assert module.SRAM_SUSPEND_COPY_DEST + (
        module.SRAM_SUSPEND_STACK_SETUP_SOURCE - module.SRAM_SUSPEND_COPY_SOURCE
    ) == 0x27E80
    assert module.SRAM_SUSPEND_COPY_DEST + (
        module.SRAM_SUSPEND_SCRATCH_SOURCE_START - module.SRAM_SUSPEND_COPY_SOURCE
    ) == 0x291F0
    assert module.SRAM_SUSPEND_COPY_DEST + (
        module.SRAM_SUSPEND_SCRATCH_SOURCE_LAST - module.SRAM_SUSPEND_COPY_SOURCE
    ) + 1 == 0x29349
    assert module.WORDS[0x48001A08] == 0xF0000041
    assert module.WORDS[0x48001A0C] == 0x900000A2
    assert module.WORDS[0x48001A10] == 0x91088021
    assert module.WORDS[0x48001A14] == 0x9118C042
    assert module.WORDS[0x48001A1C] == 0xCB010042
    assert module.WORDS[0x48001A20] == 0xD2A00040
    assert module.WORDS[0x48001A28] == 0xD2A00053
    assert module.WORDS[0x48001A2C] == 0x94002415
    assert module.WORDS[0x48001A34] == 0xF00001C1
    assert module.WORDS[0x48001A3C] == 0x912E4021
    assert module.WORDS[0x48001A40] == 0xD2800602
    assert module.WORDS[0x48001A44] == 0xF2A00040
    assert module.WORDS[0x48001A48] == 0x9400240E
    assert module.WORDS[0x48001A90] == 0xD2800601
    assert module.WORDS[0x48001A94] == 0xD2801002
    assert module.WORDS[0x48001A9C] == 0xF2A90001
    assert module.WORDS[0x48001AA8] == 0x940023F6
    assert module.WORDS[0x48001B00] == 0xD2802680
    assert module.WORDS[0x48001B04] == 0x910E0021
    assert module.WORDS[0x48001B08] == 0xD2801002
    assert module.WORDS[0x48001B10] == 0x940023DC
    assert module.WORDS[0x48001B1C] == 0x910C2021
    assert module.WORDS[0x48001B20] == 0xD2800C02
    assert module.WORDS[0x48001B28] == 0xD2801A80
    assert module.WORDS[0x48001B30] == 0x940023D4
    assert module.WORDS[0x48001A54] == 0xB900C660
    for pc in (0x48001A2C,0x48001A48,0x48001AA8,0x48001B10,0x48001B30):
        assert module.decode_bl_target(pc,module.WORDS[pc]) == 0x4800AA80
    assert module.WORDS[0x4800AA8C] == 0x38636824
    assert module.WORDS[0x4800AA90] == 0x38236804
    assert module.WORDS[0x4800AA94] == 0x91000463
    assert module.WORDS[0x4800C3D8] == 0xB0000040
    assert module.WORDS[0x4800C3DC] == 0xB0000041
    assert module.WORDS[0x4800C3E0] == 0x91104000
    assert module.WORDS[0x4800C3E4] == 0x9115A021
    assert module.WORDS[0x4800C3E8] == 0x3800141F
    assert module.WORDS[0x4800C3EC] == 0xEB01001F
    assert module.WORDS[0x4800C3F0] == 0x54FFFFC9
    assert module.decode_bl_target(0x4800C3FC,0x94001F29) == 0x480140A0
    assert module.decode_bl_target(0x4800C400,0x94000006) == 0x4800C418
    assert module.decode_bl_target(0x4800C404,0x94000033) == 0x4800C4D0
    assert module.decode_bl_target(0x4800C408,0x94000084) == 0x4800C618
    assert module.WORDS[0x480140A0] == 0x58000081
    assert module.WORDS[0x480140A4] == 0x9100003F
    assert module.WORDS[0x480140A8] == 0xD65F03C0
    assert module.WORDS[0x4800C580] == 0xD2803F00
    assert module.WORDS[0x4800C584] == 0x52A00023
    assert module.WORDS[0x4800C588] == 0xF2A0E000
    assert module.WORDS[0x4800C598] == 0xB9000003
    assert module.WORDS[0x4800C594] == 0xD2803F84
    assert module.WORDS[0x4800C59C] == 0xF2A0E004
    assert module.WORDS[0x4800C5A8] == 0xB940C426
    assert module.WORDS[0x4800C5B8] == 0xB9000086
    assert module.WORDS[0x4800C460] == 0xD282A002
    assert module.WORDS[0x4800C468] == 0xF2A06002
    assert module.WORDS[0x4800C470] == 0xB9400041
    assert module.WORDS[0x4800C474] == 0x12067421
    assert module.WORDS[0x4800C478] == 0xB9000041
    assert module.WORDS[0x4800C47C] == 0x940016DF
    assert module.WORDS[0x4800C680] == 0xD282A002
    assert module.WORDS[0x4800C684] == 0xF2A06002
    assert module.WORDS[0x4800C690] == 0xB9400041
    assert module.WORDS[0x4800C694] == 0x32080421
    assert module.WORDS[0x4800C698] == 0xB9000041
    assert module.WORDS[0x4800C69C] == 0x94001657
    assert module.WORDS[0x4800C6A8] == 0xD63F02C0
    assert module.decode_bl_target(0x4800C47C,0x940016DF) == 0x48011FF8
    assert module.decode_bl_target(0x4800C69C,0x94001657) == 0x48011FF8
    assert ((0x300 << 16) | 0x1500) == 0x03001500
    assert (0xFCFFFFFF & 0x03000000) == 0
    assert (0x03000000 & 0x04000000) == 0
    assert (0x03000000 & 0x03000000) == 0x03000000
    assert module.WORDS[0x48015D14] == 0x1000FB77
    assert module.WORDS[0x48015D18] == 0xD2820141
    assert module.WORDS[0x48015D1C] == 0xD53E1000
    assert module.WORDS[0x48015D20] == 0xAA010000
    assert module.WORDS[0x48015D24] == 0xD51E1000
    assert module.WORDS[0x48015D28] == 0xD5033FDF
    assert module.WORDS[0x48015D30] == 0x10019680
    assert module.WORDS[0x48015D34] == 0xD51EC000
    assert module.WORDS[0x48015D38] == 0xD5033FDF
    assert module.WORDS[0x48015D3C] == 0xD50344FF
    assert module.WORDS[0x48015D40] == 0xD50040BF
    assert module.WORDS[0x48015D44] == 0xD53800A0
    assert module.WORDS[0x48015D48] == 0x97FFD930
    assert module.WORDS[0x48015D68] == 0x97FFCDD9
    assert module.WORDS[0x48015D6C] == 0x17FFFED7
    assert module.WORDS[0x4800C4EC] == 0x36000220
    assert module.WORDS[0x4800C4F4] == 0x35000860
    assert module.WORDS[0x4800C530] == 0x37080280
    assert module.WORDS[0x4800C50C] == 0xD503207F
    assert module.WORDS[0x4800C550] == 0xD503207F
    assert module.WORDS[0x4800C56C] == 0x34FFFEA0
    assert module.WORDS[0x4800C5FC] == 0x1400181D
    assert module.WORDS[0x4800C610] == 0x14001E9A
    # RTC soft-entry TWI and GP_DATA2 stage markers.
    assert module.WORDS[0x480129F8] == 0x94000434
    assert module.WORDS[0x48013BAC] == 0x97FFFFA7
    assert module.WORDS[0x48013BE8] == 0x321B0042
    assert module.WORDS[0x48013C04] == 0x361FFFA2
    assert module.WORDS[0x48013C1C] == 0x531F78A5
    assert module.WORDS[0x48013C2C] == 0xB9000824
    assert module.WORDS[0x48013C64] == 0xB9000827
    assert module.WORDS[0x48013C98] == 0x7100A01F
    assert module.WORDS[0x48013CC0] == 0x710004DF
    assert module.decode_bl_target(0x480129F8,module.WORDS[0x480129F8]) == 0x48013AC8
    assert module.decode_bl_target(0x48013BAC,module.WORDS[0x48013BAC]) == 0x48013A48
    assert module.decode_test_branch_target(0x48013C04,module.WORDS[0x48013C04]) == 0x48013BF8
    assert module.decode_test_branch_bit(module.WORDS[0x48013C04]) == 3
    assert not module.decode_test_branch_nonzero(module.WORDS[0x48013C04])
    assert module.WORDS[0x480122A0] == 0xB90002C2
    assert module.WORDS[0x48012338] == 0xB90002C3
    assert module.WORDS[0x48012354] == 0xB90002C3
    assert module.WORDS[0x48012370] == 0xB90002C3
    assert module.WORDS[0x48012380] == 0x94000512
    assert module.WORDS[0x4801238C] == 0xB90002C0
    assert module.decode_bl_target(0x48012380,module.WORDS[0x48012380]) == 0x480137C8
    assert module.WORDS[0x480137F0] == 0x9BC37C23
    assert module.WORDS[0x4801381C] == 0xB9000043
    assert module.WORDS[0x48013824] == 0xB9000024
    assert module.decode_test_branch_target(0x4800C4EC,module.WORDS[0x4800C4EC]) == 0x4800C530
    assert module.decode_test_branch_bit(module.WORDS[0x4800C4EC]) == 0
    assert not module.decode_test_branch_nonzero(module.WORDS[0x4800C4EC])
    assert module.decode_imm19_branch_target(0x4800C4F4,module.WORDS[0x4800C4F4]) == 0x4800C600
    assert module.decode_test_branch_target(0x4800C530,module.WORDS[0x4800C530]) == 0x4800C580
    assert module.decode_test_branch_bit(module.WORDS[0x4800C530]) == 1
    assert module.decode_test_branch_nonzero(module.WORDS[0x4800C530])
    assert module.decode_bl_target(0x4800C53C,0x94001E2D) == 0x48013DF0
    assert module.decode_bl_target(0x4800C568,0x94001E60) == 0x48013EE8
    assert module.decode_imm19_branch_target(0x4800C56C,module.WORDS[0x4800C56C]) == 0x4800C540
    assert module.decode_b_target(0x4800C5FC,module.WORDS[0x4800C5FC]) == 0x48012670
    assert module.decode_b_target(0x4800C610,module.WORDS[0x4800C610]) == 0x48014078
    assert module.WORDS[0x480126A0] == 0x97FFFE74
    assert module.WORDS[0x480126A4] == 0x14000000
    assert module.decode_bl_target(0x480126A0,module.WORDS[0x480126A0]) == 0x48012070
    assert module.decode_b_target(0x480126A4,module.WORDS[0x480126A4]) == 0x480126A4
    assert module.WORDS[0x4801612C] == 0xD53E1000
    assert module.WORDS[0x48016130] == 0x8A210000
    assert module.WORDS[0x48016134] == 0xD51E1000
    assert module.WORDS[0x48016138] == 0xD5033FDF
    assert module.WORDS[0x48016140] == 0x17FFFFDA
    checksum_expected = {
        0x48011B78: 0x29560C01, 0x48011B7C: 0x52800000,
        0x48011B80: 0x0B030023, 0x48011B84: 0x2A0103E1,
        0x48011B88: 0xEB01007F, 0x48011B8C: 0x540000C9,
        0x48011B90: 0xB8404422, 0x48011B94: 0xEB01007F,
        0x48011B98: 0x0B020000, 0x48011B9C: 0x54FFFFA8,
        0x48011BA0: 0xD65F03C0, 0x4800C43C: 0xB940C260,
        0x4800C440: 0x34000080, 0x4800C444: 0xAA1303E0,
        0x4800C448: 0x940015CC, 0x4800C44C: 0xB900BA60,
        0x4800C6C0: 0xAA1503E0, 0x4800C6C4: 0x9400152D,
        0x4800C6CC: 0xB940B822, 0x4800C6D0: 0xB900BEA0,
        0x4800C6D4: 0xB940BC20, 0x4800C6D8: 0x6B00005F,
        0x4800C6DC: 0x54FFFCC0, 0x4800C6E0: 0x52800020,
        0x4800C6E4: 0x72B10000, 0x4800C6E8: 0xB9000280,
        0x4800C6EC: 0x14000000,
    }
    for address, expected in checksum_expected.items():
        assert module.WORDS[address] == expected
    assert module.decode_bl_target(0x4800C448,module.WORDS[0x4800C448]) == 0x48011B78
    assert module.decode_bl_target(0x4800C6C4,module.WORDS[0x4800C6C4]) == 0x48011B78
    assert module.decode_imm19_branch_target(0x4800C440,0x34000080) == 0x4800C450
    assert module.decode_cond_branch_target(0x4800C6DC,0x54FFFCC0) == 0x4800C674
    assert module.decode_b_target(0x4800C6EC,0x14000000) == 0x4800C6EC
    # The checksum descriptor is separate from the SRAM standby image.
    assert module.SUSPEND_CHECKSUM_CONFIG_BASE_ADDR == 0x4801A000
    assert module.SUSPEND_CHECKSUM_CONFIG_LENGTH_ADDR == 0x4801A004
    assert module.SUSPEND_CHECKSUM_CONFIG_ENABLE_ADDR == 0x4801A008
    assert module.SUSPEND_CHECKSUM_CONFIG_LABEL_ADDR == 0x4801A010
    assert module.SUSPEND_CHECKSUM_INITIAL_BASE == 0x40000000
    assert module.SUSPEND_CHECKSUM_INITIAL_LENGTH == 0x100
    assert module.SUSPEND_CHECKSUM_INITIAL_ENABLE == 1
    assert module.SUSPEND_CHECKSUM_INITIAL_END == 0x40000100
    assert module.SUSPEND_CHECKSUM_INITIAL_WORD_COUNT == 64
    assert module.ARM_SVC_HANDLER_ADDRESS == 0x480035D0
    assert module.ARM_SVC_HANDLER_RECORD_ADDRESS == 0x48018CA8
    assert module.ARM_SVC_NAME_POINTER_ADDRESS == 0x48018C98
    assert module.ARM_SVC_NAME_ADDRESS == 0x48016AD9
    assert module.ARM_SVC_CHECKSUM_FIDS == (0x80000064, 0xC0000064)
    assert module.RTC_GP_DATA1_ADDRESS == 0x07000104
    # GP_DATA2 is the next RTC data word; U-Boot's public FEL marker uses index 2 but a distinct 32-bit magic.
    assert module.RTC_GP_DATA2_ADDRESS == 0x07000108
    assert module.UBOOT_FEL_GP_DATA_INDEX == 2
    assert module.UBOOT_FEL_MAGIC == 0x5AA5A55A
    mmio_address_words = {
        0x48010F98: 0xD2940102,
        0x48010FA0: 0xF2A08FE2,
        0x48010FF0: 0xD2960600,
        0x48010FF4: 0xD2963405,
        0x48010FF8: 0xF2A08FE0,
        0x48010FFC: 0xF2A08FE5,
        0x48011000: 0xD2963004,
        0x48011004: 0xD29A3003,
        0x48011008: 0xF2A08FE4,
        0x4801100C: 0xF2A08FE3,
        0x48011014: 0xD29C3002,
        0x48011018: 0xF2A08FE2,
        0x4801101C: 0xD29E3001,
        0x48011024: 0xF2A08FE1,
        0x48011078: 0xD2960C03,
        0x4801107C: 0xD2960600,
        0x48011080: 0xF2A08FE3,
        0x48011084: 0xF2A08FE0,
        0x48011088: 0xD2963602,
        0x48011090: 0xF2A08FE2,
        0x48011094: 0xD2940406,
        0x4801109C: 0xF2A08FE6,
        0x480110A0: 0xD2940485,
        0x480110AC: 0xF2A08FE5,
        0x480110A4: 0xD2940504,
        0x480110B4: 0xF2A08FE4,
        0x48011100: 0xD2960002,
        0x48011108: 0xF2A08FE2,
        0x48011174: 0xD2940A00,
        0x4801117C: 0xF2A08FE0,
        0x48011184: 0xD2964A01,
        0x48011188: 0xF2A08FE1,
        0x480115C0: 0xD294A002,
        0x480115C8: 0xF2A08FE2,
        0x480115CC: 0xD2960183,
        0x480115E0: 0xF2A08FE3,
        0x480115E8: 0xD2940101,
        0x480115F0: 0xF2A08FE1,
        0x48011618: 0xD2964A02,
        0x48011620: 0xF2A08FE2,
        0x4801161C: 0xD2960703,
        0x48011624: 0xF2A08FE3,
        0x48011670: 0xD2966403,
        0x48011678: 0xF2A08FE3,
        0x48011674: 0xD2960C04,
        0x4801167C: 0xF2A08FE4,
        0x48011680: 0xD2940282,
        0x48011688: 0xF2A08FE2,
        0x48011684: 0xD2940409,
        0x4801168C: 0xF2A08FE9,
        0x48011694: 0xD2940487,
        0x4801169C: 0xF2A08FE7,
        0x480116A4: 0xD2940505,
        0x480116AC: 0xF2A08FE5,
        0x480116D0: 0xD2966482,
        0x480116D8: 0xF2A08FE2,
        0x480116F8: 0xD2940A00,
        0x48011700: 0xF2A08FE0,
    }
    for address, expected in mmio_address_words.items():
        assert module.WORDS[address] == expected
    assert module.RETENTION_BUFFER_ADDRESS == 0x4801B400
    assert module.RETENTION_BUFFER_BYTES == 0x280
    assert module.RETENTION_BUFFER_END == 0x4801B680
    assert module.RETENTION_WORD_COUNT == 0xA0
    assert module.RETENTION_SEGMENT_BYTES == 0x140
    assert module.RETENTION_SEGMENT_WORDS == 0x50
    assert module.RETENTION_FIXED_DRAM_BASE == 0x40000000
    assert module.RETENTION_SELECTOR_SHIFT == 17
    assert module.RETENTION_BANK_STRIDE_SHIFT == 20
    assert module.WORDS[0x480119EC] == 0x53117C00  # LSR W0, W0, #17
    assert module.WORDS[0x480119F8] == 0x0B005020  # ADD W0, W1, W0, LSL #20
    assert module.retention_midpoint_address(1024) == 0x60000000
    assert module.retention_midpoint_address(2048) == 0x80000000
    for invalid_capacity in (True, 0, -1):
        try:
            module.retention_midpoint_address(invalid_capacity)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid DRAM capacity selector was accepted")
    checksum_config_load_store = {
        0x48001A58: 0xB00000C0, 0x48001A5C: 0x39402000,
        0x48001A60: 0xB900C260, 0x48001A64: 0xB00000C0,
        0x48001A68: 0xB9400000, 0x48001A6C: 0xB900B260,
        0x48001A70: 0xB00000C0, 0x48001A74: 0xB9400400,
        0x48001A78: 0xB900B660,
    }
    for address, expected in checksum_config_load_store.items():
        assert module.WORDS[address] == expected
    assert module.decode_bl_target(0x48001C3C,module.WORDS[0x48001C3C]) == 0x48001A04
    assert module.decode_bl_target(0x48002440,module.WORDS[0x48002440]) == 0x48001B74
    assert module.decode_bl_target(0x48003B94,module.WORDS[0x48003B94]) == 0x480022FC
    assert module.decode_cond_branch_target(0x4800372C,0x54002300) == 0x48003B8C
    assert module.decode_cond_branch_target(0x48003A04,0x54000C40) == 0x48003B8C
    assert module.WORDS[0x480035DC] == 0xAA0103F4
    assert module.WORDS[0x480035EC] == 0xAA0203F5
    assert module.WORDS[0x480035F0] == 0xAA0303E2
    assert module.WORDS[0x48003720] == 0x52800C81
    assert module.WORDS[0x48003724] == 0x72B00001
    assert module.WORDS[0x480039F8] == 0x52800C81
    assert module.WORDS[0x480039FC] == 0x72B80001
    assert module.WORDS[0x48018C98] == 0x48016AD9
    assert module.WORDS[0x48018CA8] == 0x480035D0
    descriptor_writer_words = {
        0x480022FC: 0x900000C3, 0x48002300: 0x39002060,
        0x48002304: 0x900000C0, 0x48002308: 0xB9000001,
        0x4800230C: 0x900000C0, 0x48002310: 0xB9000402,
        0x48002314: 0x52800000, 0x48002318: 0xD65F03C0,
    }
    for address, expected in descriptor_writer_words.items():
        assert module.WORDS[address] == expected
    assert module.decode_bl_target(0x48011928,module.WORDS[0x48011928]) == 0x48011710
    assert module.decode_bl_target(0x48011330,module.WORDS[0x48011330]) == 0x480111A0
    assert module.decode_bl_target(0x48011338,module.WORDS[0x48011338]) == 0x480115C0
    assert module.decode_bl_target(0x48011640,module.WORDS[0x48011640]) == 0x48010F98
    assert module.decode_bl_target(0x4801166C,module.WORDS[0x4801166C]) == 0x48011360
    assert module.decode_bl_target(0x48011370,module.WORDS[0x48011370]) == 0x4800DFE8
    assert module.decode_bl_target(0x48011378,module.WORDS[0x48011378]) == 0x4800C9E8
    assert module.decode_bl_target(0x480113bc,module.WORDS[0x480113bc]) == 0x4800E2E0
    assert module.decode_bl_target(0x480113f0,module.WORDS[0x480113f0]) == 0x4800E500
    assert module.decode_bl_target(0x4801140c,module.WORDS[0x4801140c]) == 0x4800E500
    assert module.decode_bl_target(0x48011438,module.WORDS[0x48011438]) == 0x4800EBA0
    assert module.decode_bl_target(0x48011454,module.WORDS[0x48011454]) == 0x4800EBA0
    assert module.decode_bl_target(0x48011480,module.WORDS[0x48011480]) == 0x4800D500
    assert module.decode_bl_target(0x480114a4,module.WORDS[0x480114a4]) == 0x4800E720
    assert module.decode_bl_target(0x480114f4,module.WORDS[0x480114f4]) == 0x48011320
    assert module.decode_bl_target(0x4801150c,module.WORDS[0x4801150c]) == 0x4800EBA0
    assert module.decode_bl_target(0x48011534,module.WORDS[0x48011534]) == 0x4800E2E0
    assert module.decode_bl_target(0x48011554,module.WORDS[0x48011554]) == 0x4800E500
    assert module.decode_bl_target(0x4801157c,module.WORDS[0x4801157c]) == 0x4800E720
    assert module.decode_bl_target(0x48011974,module.WORDS[0x48011974]) == 0x48011320
    assert module.decode_imm19_branch_target(0x4801197C,module.WORDS[0x4801197C]) == 0x48011A70
    assert module.decode_bl_target(0x48011990,module.WORDS[0x48011990]) == 0x4800C730
    assert module.decode_cond_branch_target(0x480119AC,module.WORDS[0x480119AC]) == 0x48011AD0
    assert module.decode_cond_branch_target(0x480119BC,module.WORDS[0x480119BC]) == 0x48011AD0
    assert module.decode_bl_target(0x48011AE0,module.WORDS[0x48011AE0]) == 0x4800C7A8
    assert module.WORDS[0x48011B30] == 0xD65F03C0
    assert module.WORDS[0x48011B38] == 0xD65F03C0
    assert module.decode_bl_target(0x48011B48,module.WORDS[0x48011B48]) == 0x48011B38
    assert module.decode_b_target(0x48011B50,module.WORDS[0x48011B50]) == 0x48011920
    assert module.decode_bl_target(0x48011B60,module.WORDS[0x48011B60]) == 0x48011B10
    assert module.decode_bl_target(0x48011B64,module.WORDS[0x48011B64]) == 0x48011B30
    retention_expected = {
        0x48001AAC: 0xD2802081, 0x48001AB0: 0xD00000C0,
        0x48001AB4: 0xF2A0E001, 0x48001AB8: 0x91100000,
        0x48001ABC: 0xB9000020,
        0x4800C490: 0x940015AC, 0x4800C658: 0x94001540,
        0x48011710: 0xD2802082, 0x48011714: 0xB9401C01,
        0x48011718: 0xF2A0E002, 0x4801171C: 0xB9400045,
        0x48011720: 0x37000421, 0x48011724: 0x52A80007,
        0x48011728: 0x53117C21, 0x4801172C: 0x2A0703E8,
        0x48011730: 0x128009E3, 0x48011734: 0x0B0150E7,
        0x48011738: 0x52800001, 0x4801173C: 0x1400000D,
        0x48011740: 0xB9400406, 0x48011744: 0x531E7422,
        0x48011748: 0x0B080044, 0x4801174C: 0x0B0200A2,
        0x48011750: 0x710010DF, 0x48011754: 0x54000BE0,
        0x48011758: 0xB9400084, 0x4801175C: 0xB9000044,
        0x48011760: 0x11000421, 0x48011764: 0x11000463,
        0x48011768: 0x7102803F, 0x4801176C: 0x540001C0,
        0x48011770: 0x71013C3F, 0x48011774: 0x54FFFE69,
        0x48011778: 0xB9400404, 0x4801177C: 0x0B0308E2,
        0x48011780: 0x0B0108A6, 0x48011784: 0x7100109F,
        0x48011788: 0x54000B80, 0x4801178C: 0xB9400042,
        0x48011790: 0x11000421, 0x48011794: 0x7102803F,
        0x48011798: 0x11000463, 0x4801179C: 0xB90000C2,
        0x480117A0: 0x54FFFE81, 0x480117A4: 0xD2940405,
        0x480118D0: 0x53037C24, 0x480118D4: 0x531E0829,
        0x480118D8: 0x531B0082, 0x480118DC: 0x0B0108A6,
        0x480118E0: 0x0B041924, 0x480118E4: 0x0B080042,
        0x480118E8: 0x0B020082, 0x480118EC: 0xB9400044,
        0x480118F0: 0xB90000C4, 0x480118F4: 0x17FFFF9B,
        0x480118F8: 0x53037C64, 0x480118FC: 0x531E0822,
        0x48011900: 0x531B0089, 0x48011904: 0x0B070042,
        0x48011908: 0x0B0108A6, 0x4801190C: 0x0B041924,
        0x48011910: 0x0B020082, 0x48011914: 0xB9400044,
        0x48011918: 0xB90000C4, 0x4801191C: 0x17FFFF91,
        0x48011938: 0xD2806203, 0x48011940: 0xF2A0E023,
        0x48011944: 0xAA0103E0, 0x48011954: 0xB9400061,
        0x48011960: 0x32180021, 0x48011964: 0xB9000061,
        0x48011968: 0xB9400041, 0x4801196C: 0x121A6421,
        0x48011970: 0xB9000041, 0x48011974: 0x97FFFE6B,
        0x48011978: 0x52800001, 0x4801197C: 0x340007A0,
        0x48011980: 0xB9401E67, 0x48011984: 0xD35078EA,
        0x48011988: 0x37F80227, 0x48011990: 0x97FFEB68,
        0x480119AC: 0x54000920, 0x480119BC: 0x540008A0,
        0x480119D0: 0x36D80880, 0x480119D4: 0xD2802081,
        0x480119D8: 0xB9401E60, 0x480119DC: 0xF2A0E001,
        0x480119E0: 0xB9400026, 0x480119E4: 0x37000440,
        0x480119E8: 0x52A80001, 0x480119EC: 0x53117C00,
        0x480119F0: 0x2A0103E7, 0x480119F4: 0x128009E4,
        0x480119F8: 0x0B005020, 0x480119FC: 0x52800002,
        0x48011A00: 0x1400000E, 0x48011A08: 0xB9400661,
        0x48011A0C: 0x531E7443, 0x48011A10: 0x0B070065,
        0x48011A14: 0x0B0300C3, 0x48011A18: 0x7100103F,
        0x48011A1C: 0x54000320, 0x48011A20: 0xB9400061,
        0x48011A24: 0xB90000A1, 0x48011A28: 0x11000442,
        0x48011A2C: 0x11000484, 0x48011A30: 0x7102805F,
        0x48011A34: 0x540001C0, 0x48011A38: 0x71013C5F,
        0x48011A3C: 0x54FFFE69, 0x48011A40: 0xB9400661,
        0x48011A44: 0x0B040803, 0x48011A48: 0x0B0208C5,
        0x48011A4C: 0x7100103F, 0x48011A50: 0x540002C0,
        0x48011A54: 0xB94000A1, 0x48011A58: 0x11000442,
        0x48011A5C: 0x7102805F, 0x48011A60: 0x11000484,
        0x48011A64: 0xB9000061, 0x48011A68: 0x54FFFE81,
        0x48011AE0: 0x97FFEB32,
        0x48011B10: 0xA9BF7BFD, 0x48011B14: 0xAA0003E1,
        0x48011B18: 0x52800000, 0x48011B1C: 0x910003FD,
        0x48011B20: 0x97FFFF86, 0x48011B24: 0x52800000,
        0x48011B28: 0xA8C17BFD, 0x48011B2C: 0xD65F03C0,
        0x48011B40: 0xA9BF7BFD, 0x48011B44: 0x910003FD,
        0x48011B4C: 0xA8C17BFD, 0x48011B58: 0xA9BF7BFD,
        0x48011B5C: 0x910003FD, 0x48011B68: 0x52800000,
        0x48011B6C: 0xA8C17BFD,
    }
    for address, expected in retention_expected.items():
        assert module.WORDS[address] == expected
    assert module.decode_bl_target(0x4800C490,module.WORDS[0x4800C490]) == 0x48011B40
    assert module.decode_bl_target(0x48011B48,module.WORDS[0x48011B48]) == 0x48011B38
    assert module.decode_b_target(0x48011B50,module.WORDS[0x48011B50]) == 0x48011920
    assert module.decode_bl_target(0x48011928,module.WORDS[0x48011928]) == 0x48011710
    assert module.decode_bl_target(0x4800C658,module.WORDS[0x4800C658]) == 0x48011B58
    assert module.decode_bl_target(0x48011B60,module.WORDS[0x48011B60]) == 0x48011B10
    assert module.decode_bl_target(0x48011B20,module.WORDS[0x48011B20]) == 0x48011938
    assert module.decode_bl_target(0x48011974,module.WORDS[0x48011974]) == 0x48011320
    assert module.decode_bl_target(0x48011990,module.WORDS[0x48011990]) == 0x4800C730
    assert module.decode_cond_branch_target(0x48011754,module.WORDS[0x48011754]) == 0x480118D0
    assert module.decode_cond_branch_target(0x48011788,module.WORDS[0x48011788]) == 0x480118F8
    assert module.decode_cond_branch_target(0x4801176C,module.WORDS[0x4801176C]) == 0x480117A4
    assert module.decode_cond_branch_target(0x48011774,module.WORDS[0x48011774]) == 0x48011740
    assert module.decode_cond_branch_target(0x480117A0,module.WORDS[0x480117A0]) == 0x48011770
    assert module.decode_imm19_branch_target(0x4801197C,module.WORDS[0x4801197C]) == 0x48011A70
    assert module.decode_cond_branch_target(0x48011A1C,module.WORDS[0x48011A1C]) == 0x48011A80
    assert module.decode_cond_branch_target(0x48011A50,module.WORDS[0x48011A50]) == 0x48011AA8
    assert module.decode_cond_branch_target(0x48011A3C,module.WORDS[0x48011A3C]) == 0x48011A08
    assert module.decode_cond_branch_target(0x48011A68,module.WORDS[0x48011A68]) == 0x48011A38
    suspend_clock_expected = {
        0x48011BB0: 0xF2A06005, 0x48011BC4: 0xB94000A7,
        0x48011BD4: 0x0A0100E1, 0x48011BE0: 0xB9041441,
        0x48011C28: 0x528063E2, 0x48011C2C: 0x72A06002,
        0x48011C54: 0x12067463, 0x48011C5C: 0x32080063,
        0x48011C64: 0xB9000103, 0x48011C68: 0xD2804888,
        0x48011C6C: 0xF2A0E028, 0x48011C70: 0x52B4E003,
        0x48011C90: 0xB94000A1, 0x48011C94: 0x12067421,
        0x48011C98: 0x32080021, 0x48011C9C: 0xB90000A1,
        0x48011CA8: 0x0A040021, 0x48011CAC: 0x120078A5,
        0x48011CB0: 0xB9000045, 0x48011CB4: 0xB9001C01,
        0x48011CBC: 0x12027800, 0x48011CC0: 0xB9000040,
        0x48011CC4: 0xB9400100, 0x48011CC8: 0x12005C00,
        0x48011CCC: 0x2A030000, 0x48011CD0: 0xB9000100,
        0x48011D88: 0xD282A205, 0x48011DA8: 0x12067421,
        0x48011D8C: 0xD2A0E024, 0x48011D90: 0xF2A06005,
        0x48011D94: 0xD2800203, 0x48011D98: 0xF2A0E023,
        0x48011D9C: 0xD2802C02, 0x48011DA0: 0xF2A0E002,
        0x48011DA4: 0xB94000A1, 0x48011DB4: 0xB9400081,
        0x48011DB8: 0x12067421, 0x48011DBC: 0x32070021,
        0x48011DC0: 0xB9000081, 0x48011DC4: 0xB9400061,
        0x48011DC8: 0x12067421, 0x48011DCC: 0x32070021,
        0x48011DD0: 0xB9000061, 0x48011DD4: 0xB9400041,
        0x48011DE0: 0xB9400041,
        0x48011DAC: 0x32070021, 0x48011DB0: 0xB90000A1,
        0x48011DD8: 0x32010021, 0x48011DDC: 0xB9000041,
        0x48011DE4: 0x121E7821, 0x48011DE8: 0xB9000041,
        0x48011DF0: 0x17FFFFC0,
    }
    for address, expected in suspend_clock_expected.items():
        assert module.WORDS[address] == expected
    pll_resume_expected = {
        0x48011E10: 0x9400089A, 0x48011E48: 0x12027884,
        0x48011E54: 0x0A030083, 0x48011E58: 0x2A020062,
        0x48011E5C: 0xB9000002, 0x48011E64: 0x32010042,
        0x48011E68: 0xB9000002, 0x48011E70: 0x32030042,
        0x48011E74: 0xB9000002, 0x48011E78: 0xB9400020,
        0x48011E7C: 0x36E7FFE0, 0x48011E94: 0x52800280,
        0x48011EC0: 0x9400004E,
    }
    for address, expected in pll_resume_expected.items():
        assert module.WORDS[address] == expected
    assert module.decode_bl_target(0x48011D2C,module.WORDS[0x48011D2C]) == 0x48013620
    assert module.decode_bl_target(0x48011D6C,module.WORDS[0x48011D6C]) == 0x48013620
    assert module.decode_bl_target(0x48011E10,module.WORDS[0x48011E10]) == 0x48014078
    assert module.decode_bl_target(0x48011EC0,module.WORDS[0x48011EC0]) == 0x48011FF8
    assert module.WORDS[0x48011C74] == 0xB94000C1
    assert module.WORDS[0x48011C78] == 0x29029007
    assert module.WORDS[0x48011C7C] == 0x529FE064
    assert module.WORDS[0x48011C80] == 0x12067421
    assert module.WORDS[0x48011C84] == 0x72A00064
    assert module.WORDS[0x48011C88] == 0x32080021
    assert module.WORDS[0x48011C8C] == 0xB90000C1
    assert ((0x701 << 16) | 0x244) == 0x07010244
    assert ((0x700 << 16) | 0x160) == 0x07000160
    assert (0x48011C70, module.WORDS[0x48011C70]) == (0x48011C70, 0x52B4E003)
    assert module.WORDS[0x48011DD8] == 0x32010021
    assert module.WORDS[0x48011DDC] == 0xB9000041
    assert module.WORDS[0x48011DE4] == 0x121E7821
    assert module.WORDS[0x48011DE8] == 0xB9000041
    wake_expected = {
        0x48013194: 0xD2824003, 0x4801319C: 0xF2A06043,
        0x480131A0: 0x531E7401, 0x480131A4: 0x52800022,
        0x480131A8: 0x1AC42040, 0x480131AC: 0xB8614861,
        0x480131B0: 0x0A010000, 0x480131B4: 0xD65F03C0,
        0x480131C8: 0xF2A0E089, 0x480131CC: 0xF2A0E086,
        0x480131D8: 0xB9400128, 0x480131DC: 0x12001D05,
        0x480131E0: 0xD3483901, 0x480131E4: 0xB9000125,
        0x48013200: 0xB94000C4, 0x4801320C: 0x39001024,
        0x48013598: 0x51010442, 0x480135A4: 0x5100C060,
        0x480135B4: 0x2A024000, 0x480135D8: 0x53107C01,
        0x480135E0: 0x7100283F, 0x480135F0: 0x72A06002,
        0x480135F8: 0x1A843042, 0x48013600: 0x531E7421,
        0x48013608: 0x0B020021, 0x4801360C: 0xB9400021,
        0x48013610: 0x6A01001F, 0x48013614: 0x1A9F07E0,
        0x48013654: 0x53107C26, 0x48013660: 0x72A06003,
        0x48013668: 0x710028DF, 0x48013674: 0x1A883068,
        0x4801367C: 0x531E7444, 0x480136C4: 0x0A250085,
        0x480136D4: 0xB90000E5, 0x480136DC: 0xB9401007,
        0x480136F4: 0xB9000044, 0x48013714: 0xB90000C2,
        0x48013724: 0xB9000060,
    }
    for address, expected in wake_expected.items():
        assert module.WORDS[address] == expected
    wake_call_targets = {
        0x48013E88: 0x48013620, 0x48013EC8: 0x48013620,
        0x48013F14: 0x480131B8, 0x48013F48: 0x48013588,
        0x48013F54: 0x480135D8, 0x48013F8C: 0x48013588,
        0x48013F94: 0x480135D8, 0x48013FE4: 0x48013190,
        0x48014050: 0x480131B8,
    }
    for call_pc, expected_target in wake_call_targets.items():
        assert module.decode_bl_target(call_pc,module.WORDS[call_pc]) == expected_target
    assert module.WORDS[0x48011FF8] == 0x531E7400
    assert module.WORDS[0x48011FFC] == 0x1400081F
    assert module.WORDS[0x48014078] == 0xF1000400
    assert module.WORDS[0x4801407C] == 0x54FFFFE8
    assert module.WORDS[0x48014080] == 0xD65F03C0
    assert module.decode_b_target(0x48011FFC,0x1400081F) == 0x48014078
    assert module.decode_cond_branch_target(0x4801407C,0x54FFFFE8) == 0x48014078
    assert module.WORDS[0x4800C464] == 0x52800140
    assert module.WORDS[0x4800C688] == 0x52800140
    assert module.WORDS[0x480160A8] == 0xD5390029
    assert module.WORDS[0x48015FB8] == 0xB40003E3
    assert module.WORDS[0x48015FE4] == 0xD51A000A
    assert module.WORDS[0x48015FEC] == 0xD5390001
    assert module.WORDS[0x4801613C] == 0xD2800020
    assert module.WORDS[0x48015FC0] == 0x100003CE
    assert module.WORDS[0x48015FC4] == 0x8B0015CE
    assert module.WORDS[0x48016014] == 0xD5033F9F
    assert module.WORDS[0x48016018] == 0xD61F01C0
    assert module.WORDS[0x4801602C] == 0xD5033F9F
    assert module.WORDS[0x48016030] == 0xD5033FDF
    assert module.WORDS[0x48016040] == 0xD508764B
    assert module.WORDS[0x48016060] == 0xD5087E4B
    assert module.WORDS[0x48016080] == 0xD5087A4B
    assert module.WORDS[0x48002588] == 0x97FFFE50
    assert module.WORDS[0x480025A8] == 0x97FFFE4C
    assert module.WORDS[0x48009688] == 0xF9400021
    assert module.WORDS[0x48009690] == 0xD63F0020
    assert module.WORDS[0x480080F8] == 0xF9400835
    assert module.WORDS[0x48008A84] == 0xF9400C26
    assert module.WORDS[0x4800854C] == 0xF9401003
    assert module.WORDS[0x48008918] == 0xF9401421
    assert module.WORDS[0x4800971C] == 0xF9402000
    assert module.WORDS[0x48009744] == 0xD63F0000
    assert module.decode_bl_target(0x48002588, 0x97FFFE50) == 0x48001EC8
    assert module.decode_bl_target(0x480025A8, 0x97FFFE4C) == 0x48001ED8
    assert module.decode_bl_target(0x4800975C, 0x97FFFD8F) == 0x48008D98
    window_map = {name: (start, size) for name, start, size in module.DISASSEMBLY_WINDOWS}
    assert "ops_slot_0_raw" in window_map
    assert window_map["ops_slot_0_raw"][0] == 0x48002510
    assert window_map["psci_dispatch_cpu_on_primary"][0] <= 0x48008608
    assert window_map["psci_dispatch_cpu_on_secondary"][0] <= 0x480086a0
    assert window_map["psci_suspend_dispatch_tail"][0] <= 0x480087f4 < window_map["psci_suspend_dispatch_tail"][0] + window_map["psci_suspend_dispatch_tail"][1]
    assert window_map["psci_post_suspend_dispatch_and_helpers"][0] == 0x48008CF0
    assert window_map["psci_post_suspend_dispatch_and_helpers"][0] + window_map["psci_post_suspend_dispatch_and_helpers"][1] == 0x48009DC0
    assert window_map["psci_platform_registration"][0] <= 0x48009dec
    assert window_map["power_system_off_helper"][0] == 0x48001ec8
    assert window_map["power_cpu_off_helper"][0] == 0x48001ed8
    assert window_map["legacy_slot0_standby_dispatch"][0] == 0x48009680
    assert window_map["legacy_slot2_off_dispatch"][0] <= 0x48008118
    assert window_map["legacy_slot3_suspend_dispatch"][0] <= 0x48008a90
    assert window_map["legacy_slot4_on_finish_dispatch"][0] <= 0x48008560
    assert window_map["legacy_slot5_suspend_finish_dispatch"][0] <= 0x4800893c
    assert window_map["legacy_slot8_system_suspend_getter_dispatch"][0] <= 0x4800975c
    assert window_map["system_suspend_transition_dispatch"][0] == 0x48008D98
    assert window_map["suspend_afflvl0_wrapper"][0] == 0x48008B84
    assert window_map["suspend_afflvl1_wrapper"][0] == 0x48008AB8
    assert window_map["suspend_afflvl2_wrapper"][0] == 0x48008A00
    assert window_map["system_suspend_power_entry"][0] == 0x48001A04
    assert window_map["system_suspend_power_entry"][1] >= 0x300
    assert window_map["system_suspend_sram_memcpy"][0] == 0x4800AA80
    assert window_map["sram_resume_entry_source"][0] == 0x4800C3D8
    assert window_map["sram_resume_power_and_rtc_source"][0] == 0x4800C418
    assert window_map["sram_resume_stack_setup_source"][0] == 0x480140A0
    assert window_map["sram_resume_return_target"][0] == 0x48015D14
    assert window_map["cpux_axi_clock_transition_helper"][0] == 0x48011FF8
    assert window_map["cpux_axi_wait_target"][0] == 0x48014078
    assert window_map["cpux_axi_wait_target"][1] >= 0x100
    assert window_map["system_suspend_helper_48011b40"][0] == 0x48011B40
    assert window_map["system_suspend_helper_48011ba8"][0] == 0x48011BA8
    assert window_map["system_suspend_helper_48011df8"][0] == 0x48011DF8
    assert window_map["system_suspend_helper_48011b58"][0] == 0x48011B58
    assert window_map["system_suspend_helper_48011b78"][0] == 0x48011B78
    assert window_map["sram_resume_power_and_rtc_source"][0] == 0x4800C418
    assert window_map["system_suspend_helper_48013df0"][0] == 0x48013DF0
    assert window_map["system_suspend_helper_48013ee8"][0] == 0x48013EE8
    assert window_map["system_suspend_helper_48012670"][0] == 0x48012670
    assert window_map["system_suspend_helper_48011ba8_full"][1] >= 0x240
    assert window_map["system_suspend_helper_48011df8_full"][1] >= 0x180
    assert window_map["system_suspend_helper_48013ee8_full"][1] >= 0x180
    assert window_map["system_suspend_helper_48011b38"][0] == 0x48011B38
    assert window_map["system_suspend_helper_48011920"][0] == 0x48011920
    assert window_map["system_suspend_helper_48011b10"][0] == 0x48011B10
    assert window_map["system_suspend_helper_48011b30"][0] == 0x48011B30
    assert window_map["system_suspend_helper_48012070"][0] == 0x48012070
    assert window_map["system_suspend_helper_480126b0"][0] == 0x480126B0
    assert window_map["system_suspend_helper_48012868"][0] == 0x48012868
    assert window_map["system_suspend_helper_48013490"][0] == 0x48013490
    assert window_map["system_suspend_helper_480125d0"][0] == 0x480125D0
    assert window_map["system_suspend_helper_48013620"][0] == 0x48013620
    assert window_map["system_suspend_helper_48013738"][0] == 0x48013738
    assert window_map["system_suspend_helper_480131b8"][0] == 0x480131B8
    assert window_map["system_suspend_helper_48013588"][0] == 0x48013588
    assert window_map["system_suspend_helper_480135d8"][0] == 0x480135D8
    assert window_map["system_suspend_helper_48012510"][0] == 0x48012510
    assert window_map["system_suspend_helper_48013190"][0] == 0x48013190
    assert window_map["system_suspend_helper_48011ba8_complete"][1] >= 0x280
    assert window_map["system_suspend_helper_48011df8_complete"][1] >= 0x240
    assert window_map["system_suspend_helper_48011d80_tail"][0] == 0x48011D80
    assert window_map["system_suspend_helper_48011920_complete"][1] >= 0x220
    assert window_map["system_suspend_helper_48013df0_complete"][1] >= 0x180
    assert window_map["system_suspend_helper_480131b8_ir_capture"][0] == 0x480131B8
    assert window_map["system_suspend_helper_48013588_gpio_name"][0] == 0x48013588
    assert window_map["system_suspend_helper_480135d8_gpio_read"][0] == 0x480135D8
    assert window_map["system_suspend_helper_48013620_gpio_test"][0] == 0x48013620
    assert window_map["system_suspend_helper_480129f0"][0] == 0x480129F0
    assert window_map["system_suspend_helper_48012a08"][0] == 0x48012A08
    assert window_map["system_suspend_helper_48012aa0"][0] == 0x48012AA0
    assert window_map["system_suspend_helper_48013b98"][0] == 0x48013B98
    assert window_map["normal_suspend_powerdown_helper"][0] == 0x48015D70
    assert window_map["system_suspend_cache_teardown_and_trampoline"][0] == 0x48015FB8
    assert window_map["system_suspend_cache_teardown_and_trampoline"][1] >= 0x270
    assert window_map["system_suspend_caller_full"][0] == 0x480096F8
    assert window_map["system_suspend_descriptor_writer"][0] == 0x480022FC
    assert window_map["arm_svc_checksum_descriptor_handler"][0] == 0x480035D0
    assert window_map["system_suspend_setup_caller"][0] == 0x48002400
    assert window_map["system_suspend_descriptor_handoff"][0] == 0x48002284
    assert window_map["bl31_boot_memory_map_setup"][0] == 0x48003374
    assert window_map["bl31_boot_memory_map_setup"][1] == 0xB0
    assert window_map["system_suspend_retention_helper_48011710"][0] == 0x48011710
    assert window_map["system_suspend_retention_helper_48011710"][1] >= 0x210
    assert window_map["retention_bank_selector_helper"][0] == 0x4800C730
    assert window_map["retention_bank_selector_helper"][1] >= 0x70
    assert window_map["retention_msi_ctrl_setup_fallback_helper"][0] == 0x4800C7A8
    assert window_map["retention_msi_ctrl_setup_fallback_helper"][1] == 0x1BC
    assert window_map["retention_dram_ctrl_mode_setup_helper"][0] == 0x4800C9E8
    assert window_map["retention_dram_ctrl_mode_setup_helper"][1] >= 0x514
    assert window_map["retention_dram_phy_mode_setup_helper"][0] == 0x4800DFE8
    assert window_map["retention_dram_phy_mode_setup_helper"][1] >= 0x2F8
    assert module.WORDS[0x480119D0] == 0x36D80880
    assert window_map["retention_restore_gate_helper"][0] == 0x48011320
    assert window_map["retention_restore_gate_helper"][1] >= 0x40
    assert window_map["retention_restore_dram_clock_helper"][0] == 0x480111A0
    assert window_map["retention_restore_dram_clock_helper"][1] >= 0x180
    assert window_map["retention_restore_dram_state_helper"][0] == 0x480115C0
    assert window_map["retention_restore_dram_state_helper"][1] >= 0x150
    assert window_map["retention_restore_lower_helper_48010f98"][0] == 0x48010F98
    assert window_map["retention_restore_lower_helper_48010f98"][1] >= 0x208
    assert window_map["retention_restore_lower_helper_48011360"][0] == 0x48011360
    assert window_map["retention_restore_lower_helper_48011360"][1] >= 0x1D0
    assert window_map["system_suspend_helper_48011920_complete"][0] == 0x48011920
    assert window_map["system_suspend_helper_48011920_complete"][1] >= 0x220
    assert window_map["system_off_callback_and_pm_sequence"][0] == 0x480025A0
    assert window_map["system_reset_callback_and_pm_sequence"][0] == 0x48002574
    assert window_map["system_off_twi_slave_address_global"][0] == 0x48001C50
    assert window_map["pmu0_reg_and_parent_twi_reg_discovery"][0] == 0x48001DB8
    assert window_map["fdt_reg_property_copy_helpers"][0] == 0x48000E60
    assert window_map["twi_controller_context_publish_and_load"][0] == 0x48000FB0
    assert window_map["ccu_save_helper_48001790"][0] == 0x48001790
    assert window_map["system_off_power_controller_helper"][0] == 0x48001ED8
    assert window_map["system_reset_power_controller_helper"][0] == 0x48001EC8
    assert window_map["soc_watchdog_reset_fallback_480072c4"] == (0x480072C4, 0x20)
    assert window_map["el3_reset_handoff"][0] == 0x48015F14
    assert "ops_slot_3_raw" in window_map
    assert window_map["ops_slot_3_raw"][0] <= 0x48002998 < window_map["ops_slot_3_raw"][0] + window_map["ops_slot_3_raw"][1]
    assert window_map["ops_slot_5_raw"][0] <= 0x48002858 < window_map["ops_slot_5_raw"][0] + window_map["ops_slot_5_raw"][1]
    assert window_map["ops_slot_5_raw"][1] >= 0x1b4
    assert window_map["restore_callsite_context"][0] <= 0x48002858
    assert window_map["save_callsite_context"][0] <= 0x48002998
    assert window_map["ccu_save_helper"][0] == 0x48001790
    assert window_map["ccu_restore_helper"][0] == 0x480018d8
    assert module.decode_bl_target(0x48002d8c, 0x97ffffe9) == 0x48002d30
    assert module.decode_bl_target(0x48002d90, 0x97ffffe2) == 0x48002d18
    try:
        module.decode_bl_target(0x1000, 0x14000008)
    except RuntimeError:
        pass
    else:
        raise AssertionError("B instruction was incorrectly accepted as BL")
    print("PASS: PSCI standby integrity checksum, PLL/XO clock restore and wake-source helpers")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
