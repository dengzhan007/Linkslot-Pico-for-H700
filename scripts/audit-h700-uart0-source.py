#!/usr/bin/env python3
"""Collect pinned U-Boot/BaseOS source evidence for inherited RG34XX UART0 state."""
import argparse, json, re
from pathlib import Path

PATTERN = re.compile(r"DEBUG_UART|UART0|uart0|0x05000000|0x5000000|PH0|PH1|SUNXI_UART|serial_sunxi|apb2", re.I)
SUFFIXES = {".c", ".h", ".S", ".dts", ".dtsi", ".defconfig", ".mk", ".yaml", ".txt"}
SEARCH_DIRS = ["configs", "drivers/serial", "drivers/pinctrl/sunxi", "drivers/clk/sunxi", "arch/arm/mach-sunxi", "arch/arm/dts", "include/configs", "include"]

def scan(root, paths, limit=300):
    results=[]
    for rel in paths:
        base=root/rel
        files=[base] if base.is_file() else sorted(base.rglob("*")) if base.exists() else []
        for path in files:
            if not path.is_file() or (path.suffix not in SUFFIXES and path.name != "Kconfig") or path.stat().st_size > 1_000_000: continue
            try: lines=path.read_text(errors="replace").splitlines()
            except OSError: continue
            hits=[i for i,line in enumerate(lines) if PATTERN.search(line)]
            if not hits: continue
            selected=[]
            for i in hits:
                lo=max(0,i-2); hi=min(len(lines),i+3)
                selected.append({"line":i+1,"context":lines[lo:hi]})
                if len(selected)>=20: break
            results.append({"path":str(path.relative_to(root)),"hits":len(hits),"matches":selected})
            if len(results)>=limit: return results
    return results

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--uboot-root",type=Path,required=True)
    ap.add_argument("--baseos-root",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    a=ap.parse_args()
    uboot=a.uboot_root.resolve(); baseos=a.baseos_root.resolve()
    defconfig=uboot/"configs/anbernic_rg35xx_h700_defconfig"
    builder=baseos/"experiments/h700-boot-speed/spl/build-early-mmc.py"
    assert defconfig.is_file(), f"pinned H700 defconfig missing: {defconfig}"
    assert builder.is_file(), f"pinned BaseOS builder missing: {builder}"
    builder_text=builder.read_text(errors="replace")
    assert "anbernic_rg35xx_h700_defconfig" in builder_text, "BaseOS builder no longer pins expected H700 defconfig"
    cfg=defconfig.read_text(errors="replace").splitlines()
    config_lines=[x for x in cfg if re.search(r"UART|SERIAL|SUNXI|DEBUG",x,re.I)]
    generated=uboot/".config"
    generated_lines=[]
    if generated.is_file():
        generated_lines=[x for x in generated.read_text(errors="replace").splitlines()
                         if re.search(r"^(CONFIG_(DEBUG_UART|DEBUG_UART_BASE|DEBUG_UART_CLOCK|BAUDRATE|CONS_INDEX|UART0_PORT_F|SPL_SERIAL|SPL_DM_SERIAL|DM_SERIAL|SERIAL|SYS_NS16550)|# CONFIG_(DEBUG_UART|UART0_PORT_F|SPL_SERIAL|SPL_DM_SERIAL|DM_SERIAL|SERIAL))",x)]
    generated_map={}
    for line in generated_lines:
        if line.startswith("CONFIG_") and "=" in line:
            key,value=line.split("=",1); generated_map[key]=value
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            generated_map[line[2:-11]]="n"
    expected_config={
        "CONFIG_SPL_SERIAL":"y",
        "CONFIG_BAUDRATE":"115200",
        "CONFIG_CONS_INDEX":"1",
        "CONFIG_SYS_NS16550":"y",
        "CONFIG_UART0_PORT_F":"n",
        "CONFIG_DEBUG_UART":"n",
    }
    mismatches={key:{"expected":value,"observed":generated_map.get(key)}
                for key,value in expected_config.items()
                if generated_map.get(key)!=value}
    assert not mismatches, f"generated H700 serial config mismatch: {mismatches}"
    focused_files=[
        "arch/arm/mach-sunxi/board.c",
        "arch/arm/mach-sunxi/clock.c",
        "drivers/pinctrl/sunxi/pinctrl-sunxi.c",
        "drivers/pinctrl/sunxi/Kconfig",
        "drivers/clk/sunxi/clk_h616.c",
        "drivers/serial/ns16550.c",
        "drivers/serial/Kconfig",
        "include/configs/sunxi-common.h",
    ]
    uboot_matches=scan(uboot,focused_files)
    baseos_matches=scan(baseos,["experiments/h700-boot-speed/spl/native-boot.c","experiments/h700-boot-speed/spl/build-early-mmc.py","experiments/h700-boot-speed/spl/native-cache-off.S"])
    report={
      "result":"PASS",
      "source_pins":{"uboot":"5508406582f6f7120dce0c4b3059819a41788db2","baseos":"cbe253a43f46cf551cc9a6c79a84015bde3686cf"},
      "builder":{"path":str(builder.relative_to(baseos)),"uses_h700_defconfig":True},
      "defconfig":{"path":"configs/anbernic_rg35xx_h700_defconfig","uart_related_lines":config_lines},
      "generated_config":{"available":generated.is_file(),"uart_related_lines":generated_lines,"asserted_values":expected_config},
      "uboot_source_matches":uboot_matches,
      "baseos_source_matches":baseos_matches,
      "conclusion":"Source inventory only. Do not infer BL33-entry baud divisor, clock gate, or PH0/PH1 pad mux unless the matching initialization path and ordering are explicitly established.",
      "limits":["This does not emulate U-Boot SPL or Boot0 execution","It does not read physical MMIO","It does not prove that UART0 clock/pinmux survives BL31 to BL33 ERET"]
    }
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2)+"\\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__": main()