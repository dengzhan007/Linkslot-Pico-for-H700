#!/usr/bin/env python3
"""Rebuild the BaseOS native loader artefacts from prepared inputs.

Inputs (none of them are committed binaries):
  * boot-prefix.img from the official prepared bundle (SHA pinned by BaseOS);
  * the TOC1 package captured from the device (same layout as boot-package.bin).

Outputs: loader.bin, image.bin, firmware.bin, manifest.json,
native-generated.h and inventory.json, for audit only. No card is written and
no payload is executed.
"""

import argparse
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseos", required=True)
    parser.add_argument("--target", default="rg34xx")
    parser.add_argument("--boot-prefix", required=True)
    parser.add_argument("--package", help="stock TOC1 package; omit to derive from boot-prefix.img")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    root = Path(args.baseos).resolve()
    boot_prefix = Path(args.boot_prefix).resolve()
    package = Path(args.package).resolve() if args.package else None
    output_root = Path(args.out).resolve()
    os.chdir(root)  # BaseOS tools resolve helpers relative to the checkout
    sys.path.insert(0, str(root / "tools"))
    target = args.target
    work = root / "work" / target
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(boot_prefix, work / "boot-prefix.img")
    boot_gzip = work / "boot-gzip"
    boot_gzip.mkdir(exist_ok=True)
    if package:
        shutil.copyfile(package, boot_gzip / "boot-package.bin")
    else:
        kernel_gzip = load("rebuild_kernel_gzip", root / "tools/kernel_gzip.py")
        kernel_gzip.prepare(target, work / "boot-prefix.img", boot_gzip)

    compatibility = root / "experiments/h700-boot-speed/evidence/compatibility.json"
    contract = json.loads(compatibility.read_text())["targets"][target]

    fleet = load("rebuild_fleet",
                 root / "experiments/h700-boot-speed/native/verify-fleet.py")
    provenance, data = fleet.prepared_inputs(target, contract)

    inventory = output_root / "inventory"
    inventory.mkdir(parents=True, exist_ok=True)
    for name, blob in data.items():
        (inventory / name).write_bytes(blob)
    (inventory / "inventory.json").write_text(
        json.dumps({"target": target, "kind": "prepared-source", **provenance},
                   indent=2) + "\n", encoding="utf-8")

    native = load("rebuild_native",
                  root / "experiments/h700-boot-speed/native/build.py")
    output = output_root / "native"
    native.build(target, inventory, output)

    print("native artefacts:")
    for name in ("loader.bin", "image.bin", "firmware.bin", "manifest.json",
                 "native-generated.h"):
        path = output / name
        if path.is_file():
            import hashlib
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            print("  %-22s %8d B  %s" % (name, path.stat().st_size, digest))
        else:
            print("  %-22s MISSING" % name)
            return 5
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as exc:  # expose the reason on the Actions run page
        import traceback
        traceback.print_exc()
        print("::error::native rebuild failed: %s" % exc)
        sys.exit(1)
