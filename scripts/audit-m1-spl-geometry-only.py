#!/usr/bin/env python3
"""Fail-closed audit that the M1 geometry-only SPL has no reachable device path."""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
FUNCTION=re.compile(r"^\s*([0-9a-fA-F]+) <([^>]+)>:\s*$")
INSTRUCTION=re.compile(r"^\s*([0-9a-fA-F]+):\s+[0-9a-fA-F]+\s+([a-zA-Z0-9.]+)\s*(.*?)\s*$")

def audit(manifest, callgraph, nm_text, disassembly):
    if manifest.get("geometry_only") is not True:
        raise ValueError("manifest is not a geometry-only fixture")
    if not str(manifest.get("board_init_f_behavior","")).startswith("non-returning inert loop"):
        raise ValueError("board_init_f is not declared as an inert loop")
    for key in ("candidate_eligible","hardware_qualified","device_io_performed",
                "media_write_performed","firmware_flash_performed","payload_executed",
                "firmware_payload_read_at_runtime"):
        if manifest.get(key) is not False: raise ValueError(f"{key} must remain explicitly false")
    if callgraph.get("root")!="board_init_f": raise ValueError("geometry callgraph root must be board_init_f")
    reachable=callgraph.get("reachable_functions")
    if reachable != ["board_init_f"]: raise ValueError(f"non-root reachable functions: {reachable!r}")
    if callgraph.get("reachable_store_instruction_count")!=0 or callgraph.get("reachable_store_instructions")!=[]:
        raise ValueError("reachable store instructions present")
    if callgraph.get("known_initialization_or_device_io_paths_reachable")!=[]:
        raise ValueError("known initialization/device-I/O path is reachable")
    if callgraph.get("execution_safe") is not False or callgraph.get("execution_authorized") is not False:
        raise ValueError("geometry audit must never authorize execution")
    functions={}; current=None
    for line in disassembly.splitlines():
        m=FUNCTION.match(line)
        if m: current=m.group(2); functions[current]=[]; continue
        if current is not None:
            m=INSTRUCTION.match(line)
            if m: functions[current].append((m.group(2).lower(),m.group(3).strip()))
    ins=functions.get("board_init_f")
    if not ins or any(m!="b" for m,_ in ins): raise ValueError("board_init_f must contain only unconditional branch instructions")
    if any(not re.search(r"<board_init_f(?:\+0x[0-9a-f]+)?>",o) for _,o in ins):
        raise ValueError("board_init_f branch must remain inside its inert loop")
    symbols={line.split()[-1] for line in nm_text.splitlines() if len(line.split())>=3}
    required={"m1_package_scratch","m1_boot_partitions","h700_m1_spl_geometry_anchor","board_init_f"}
    if not required.issubset(symbols):
        raise ValueError("missing linked geometry symbols: "+", ".join(sorted(required-symbols)))
    return {"schema":"m1-spl-geometry-only-contract-v1",
            "result":"PASS_INERT_ENTRY_AND_LINKED_M1_GEOMETRY",
            "root":"board_init_f","reachable_functions":reachable,
            "reachable_store_instruction_count":0,
            "linked_geometry_symbols":sorted(required),
            "execution_authorized":False,"candidate_eligible":False,"hardware_qualified":False}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for arg in ("manifest","callgraph","nm","disassembly","output"): ap.add_argument("--"+arg,type=Path,required=True)
    a=ap.parse_args()
    try:
        result=audit(json.loads(a.manifest.read_text()),json.loads(a.callgraph.read_text()),
                     a.nm.read_text(errors="replace"),a.disassembly.read_text(errors="replace"))
        a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result,indent=2)); return 0
    except (OSError,ValueError,TypeError,KeyError,json.JSONDecodeError) as e:
        raise SystemExit("FAIL CLOSED: "+str(e))
if __name__=="__main__": raise SystemExit(main())
