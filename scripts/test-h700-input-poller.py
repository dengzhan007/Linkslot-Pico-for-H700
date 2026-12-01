#!/usr/bin/env python3
"""Build and run the caller-driven RG34XX input poller host regression."""
from __future__ import annotations
import argparse, os, subprocess
from pathlib import Path
def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument("--cc",default=os.environ.get("CC","cc"))
    p.add_argument("--out",type=Path,default=Path("build/h700-input-poller"))
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    rt=root/"platform/h700/runtime"
    a.out.mkdir(parents=True,exist_ok=True)
    binary=(a.out/"test-h700-input-poller").resolve()
    cmd=[a.cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-pedantic",f"-I{rt}",
      str(rt/"input_queue.c"),str(rt/"h700_rg34xx_input_map.c"),
      str(rt/"h700_rg34xx_input_scan.c"),str(rt/"h700_rg34xx_input_poller.c"),
      str(rt/"tests/rg34xx_input_poller_host_test.c"),"-o",str(binary)]
    print("+"," ".join(cmd),flush=True)
    subprocess.run(cmd,check=True); subprocess.run([str(binary)],check=True)
if __name__=="__main__": main()
