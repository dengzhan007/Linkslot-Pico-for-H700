#!/usr/bin/env python3
"""Audit the pinned U-Boot SPL -> BaseOS handoff path for inherited RG34XX UART0 state."""
import argparse
import json
import re
from pathlib import Path

PATTERN = re.compile(r"DEBUG_UART|UART0|uart0|0x05000000|0x5000000|PH0|PH1|SUNXI_UART|serial_sunxi|apb2", re.I)
SUFFIXES = {".c", ".h", ".S", ".dts", ".dtsi", ".defconfig", ".mk", ".yaml", ".txt"}
UBOOT_PIN = "5508406582f6f7120dce0c4b3059819a41788db2"
BASEOS_PIN = "cbe253a43f46cf551cc9a6c79a84015bde3686cf"


def scan(root, paths, limit=300):
    results = []
    for rel in paths:
        base = root / rel
        files = [base] if base.is_file() else sorted(base.rglob("*")) if base.exists() else []
        for path in files:
            if not path.is_file() or (path.suffix not in SUFFIXES and path.name != "Kconfig") or path.stat().st_size > 1_000_000:
                continue
            try:
                lines = path.read_text(errors="replace").splitlines()
            except OSError:
                continue
            hits = [i for i, line in enumerate(lines) if PATTERN.search(line)]
            if not hits:
                continue
            selected = []
            for i in hits:
                selected.append({"line": i + 1, "context": lines[max(0, i - 2):min(len(lines), i + 3)]})
                if len(selected) >= 20:
                    break
            results.append({"path": str(path.relative_to(root)), "hits": len(hits), "matches": selected})
            if len(results) >= limit:
                return results
    return results


def require(text, patterns, label):
    missing = [pattern for pattern in patterns if re.search(pattern, text, re.S) is None]
    assert not missing, f"{label}: required source contract missing: {missing}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uboot-root", type=Path, required=True)
    ap.add_argument("--baseos-root", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args()
    uboot = a.uboot_root.resolve()
    baseos = a.baseos_root.resolve()

    defconfig = uboot / "configs/anbernic_rg35xx_h700_defconfig"
    builder = baseos / "experiments/h700-boot-speed/spl/build-early-mmc.py"
    assert defconfig.is_file(), f"pinned H700 defconfig missing: {defconfig}"
    assert builder.is_file(), f"pinned BaseOS builder missing: {builder}"
    builder_text = builder.read_text(errors="replace")
    assert "anbernic_rg35xx_h700_defconfig" in builder_text, "BaseOS builder no longer pins expected H700 defconfig"
    assert f'PIN = "{ "f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739" }"' in builder_text, "BaseOS U-Boot archive SHA pin changed"

    cfg = defconfig.read_text(errors="replace").splitlines()
    config_lines = [x for x in cfg if re.search(r"UART|SERIAL|SUNXI|DEBUG", x, re.I)]
    generated = uboot / ".config"
    generated_lines = []
    if generated.is_file():
        generated_lines = [
            x for x in generated.read_text(errors="replace").splitlines()
            if re.search(r"^(CONFIG_(DEBUG_UART|DEBUG_UART_BASE|DEBUG_UART_CLOCK|BAUDRATE|CONS_INDEX|UART0_PORT_F|SPL_SERIAL|SPL_DM_SERIAL|DM_SERIAL|SERIAL|SYS_NS16550)|# CONFIG_(DEBUG_UART|UART0_PORT_F|SPL_SERIAL|SPL_DM_SERIAL|DM_SERIAL|SERIAL))", x)
        ]
    generated_map = {}
    for line in generated_lines:
        if line.startswith("CONFIG_") and "=" in line:
            key, value = line.split("=", 1)
            generated_map[key] = value
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            generated_map[line[2:-11]] = "n"
    expected_config = {
        "CONFIG_SPL_SERIAL": "y",
        "CONFIG_BAUDRATE": "115200",
        "CONFIG_CONS_INDEX": "1",
        "CONFIG_SYS_NS16550": "y",
        "CONFIG_UART0_PORT_F": "n",
        "CONFIG_DEBUG_UART": "n",
    }
    mismatches = {
        key: {"expected": value, "observed": generated_map.get(key)}
        for key, value in expected_config.items()
        if generated_map.get(key) != value
    }
    assert not mismatches, f"generated H700 serial config mismatch: {mismatches}"

    board = (uboot / "arch/arm/mach-sunxi/board.c").read_text(errors="replace")
    clock = (uboot / "arch/arm/mach-sunxi/clock.c").read_text(errors="replace")
    h6_clock = (uboot / "arch/arm/mach-sunxi/clock_sun50i_h6.c").read_text(errors="replace")
    common = (uboot / "include/configs/sunxi-common.h").read_text(errors="replace")
    serial = (uboot / "drivers/serial/serial_ns16550.c").read_text(errors="replace")
    ns16550 = (uboot / "drivers/serial/ns16550.c").read_text(errors="replace")
    sunxi_board = (uboot / "board/sunxi/board.c").read_text(errors="replace")
    native = (baseos / "experiments/h700-boot-speed/spl/native-boot.c").read_text(errors="replace")
    early_mmc = (baseos / "experiments/h700-boot-speed/spl/early-mmc.c").read_text(errors="replace")

    # The H700 defconfig selects the H616-compatible pinmux branch.
    require(defconfig.read_text(errors="replace"), [r"CONFIG_MACH_SUN50I_H616=y"], "H700 defconfig")
    require(board, [
        r"#elif CONFIG_CONS_INDEX == 1 && defined\(CONFIG_MACH_SUN50I_H616\)",
        r"sunxi_gpio_set_cfgpin\(SUNXI_GPH\(0\),\s*SUN50I_H616_GPH_UART0\)",
        r"sunxi_gpio_set_cfgpin\(SUNXI_GPH\(1\),\s*SUN50I_H616_GPH_UART0\)",
        r"sunxi_gpio_set_pull\(SUNXI_GPH\(1\),\s*SUNXI_GPIO_PULL_UP\)",
        r"clock_init\(\);\s*gpio_init\(\);\s*spl_init\(\);\s*preloader_console_init\(\);",
    ], "U-Boot SPL board initialization")
    require(clock, [r"int clock_init\(void\).*?clock_init_uart\(\);"], "U-Boot clock_init")
    require(h6_clock, [
        r"void clock_init_uart\(void\).*?APB2_CLK_SRC_OSC24M",
        r"APB2_CLK_RATE_N_1",
        r"APB2_CLK_RATE_M\(1\)",
        r"CCU_H6_UART_GATE_RESET.*?CONFIG_CONS_INDEX - 1",
        r"RESET_SHIFT \+ CONFIG_CONS_INDEX - 1",
    ], "H616 UART clock/gate/reset setup")
    require(common, [r"#define CFG_SYS_NS16550_CLK\s+24000000"], "sunxi NS16550 input clock")
    require(serial, [
        r"ns16550_calc_divisor\(serial_ports\[port-1\],\s*\\\s*CFG_SYS_NS16550_CLK,\s*gd->baudrate\)",
        r"ns16550_init\(serial_ports\[port - 1\],\s*clock_divisor\)",
    ], "SPL NS16550 serial initialization")
    require(ns16550, [
        r"int ns16550_calc_divisor\(.*?DIV_ROUND_CLOSEST\(clock, mode_x_div \* baudrate\)",
        r"ns16550_setbrg\(com_port, baud_divisor\)",
        r"serial_out\(baud_divisor & 0xff, &com_port->dll\)",
    ], "NS16550 baud divisor programming")
    require(builder_text, [
        r"make CROSS_COMPILE=aarch64-linux-gnu- anbernic_rg35xx_h700_defconfig",
        r"baseos_early_mmc\(\);\\n\\t?sunxi_board_init\(\)",
    ], "BaseOS native SPL build and handoff insertion")
    require(early_mmc, [
        r"baseos_vendor_handoff\(card,result,NULL\);",
        r"baseos_vendor_handoff\(card, result, stock\);",
    ], "BaseOS early-MMC native handoff")
    # The native handoff calls sunxi_board_init after board_init_f has already
    # initialized clock, pins and SPL serial; the monitor is entered afterward.
    require(native, [
        r"baseos_native_cache_off\(\);",
        r"writel\(0x48000000, \(void \*\)rvbar\);",
        r"msr rmr_el3",
    ], "BaseOS native handoff")
    board_fn = sunxi_board[sunxi_board.find("void sunxi_board_init(void)"):]
    board_fn = board_fn[:board_fn.find("\n}\n") + 3]
    assert not re.search(r"clock_init_uart|CCU_H6_UART_GATE_RESET|SUNXI_GPH\([01]\)", board_fn), "sunxi_board_init unexpectedly changes UART clock or PH0/PH1"

    divisor = round(24_000_000 / (16 * 115_200))
    assert divisor == 13
    focused_files = [
        "arch/arm/mach-sunxi/board.c", "arch/arm/mach-sunxi/clock.c",
        "arch/arm/mach-sunxi/clock_sun50i_h6.c", "board/sunxi/board.c",
        "drivers/serial/ns16550.c", "drivers/serial/serial_ns16550.c",
        "include/configs/sunxi-common.h",
    ]
    uboot_matches = scan(uboot, focused_files)
    baseos_matches = scan(baseos, [
        "experiments/h700-boot-speed/spl/native-boot.c",
        "experiments/h700-boot-speed/spl/build-early-mmc.py",
        "experiments/h700-boot-speed/spl/early-mmc.c",
        "experiments/h700-boot-speed/spl/native-cache-off.S",
    ])
    report = {
        "result": "PASS",
        "source_pins": {"uboot": UBOOT_PIN, "baseos": BASEOS_PIN},
        "builder": {"path": str(builder.relative_to(baseos)), "uses_h700_defconfig": True,
                    "archive_sha256": "f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739"},
        "generated_config": {"available": generated.is_file(), "uart_related_lines": generated_lines,
                             "asserted_values": expected_config},
        "source_chain": {
            "pinmux": "SPL gpio_init configures GPH0/GPH1 as H616 UART0 and pulls GPH1 up",
            "clock": "clock_init calls clock_init_uart; APB2 is selected from OSC24M; UART0 gate and reset are enabled/deasserted",
            "baud": "NS16550 uses 24 MHz and CONFIG_BAUDRATE=115200; rounded divisor is 13",
            "ordering": "clock_init -> gpio_init -> spl_init -> preloader_console_init -> BaseOS early-MMC/native handoff -> BL31 reset",
            "sunxi_board_init": "does not contain a UART clock/gate or PH0/PH1 pinmux write in the matched source body",
            "divisor": divisor,
        },
        "uboot_source_matches": uboot_matches,
        "baseos_source_matches": baseos_matches,
        "conclusion": "The exact pinned source/config path programs the H616 UART0 PH0/PH1 mux, APB2 OSC24M clock, UART0 gate/reset and NS16550 divisor before the BaseOS handoff. The monitor's seeded reuse-path emulator trace is consistent with this source contract. This is not a physical readback or proof of an accessible board test point.",
        "limits": [
            "This does not emulate U-Boot SPL or Boot0 execution",
            "It does not read physical MMIO or prove actual runtime register values",
            "It does not identify a labelled PH0/PH1 pad or connector on the non-SP board",
            "It does not qualify SPC/fuse access permissions or electrical signal quality",
            "It does not prove physical UART output at BL33 entry",
        ],
    }
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2) + "\\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
