#!/usr/bin/env python3
"""Build the direct-handoff SPL on a plain Linux runner (no Docker).

BaseOS' build-early-mmc.py prepares the U-Boot tree and then runs one shell
command through `docker exec`. This driver keeps the preparation code and
replaces only that execution step with a local shell, so the same source
transformations are used.

The vendor-handoff source is patched first: the monitor copy is removed and
baseos_direct_handoff() is called after the payload has been copied.
"""

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseos", required=True)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--boot0", required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    baseos = Path(args.baseos).resolve()
    spl_dir = baseos / "experiments/h700-boot-speed/spl"
    archive = Path(args.archive).resolve()
    out = Path(args.out).resolve()
    if out.exists():
        raise SystemExit("output directory must be fresh")

    # Patch vendor-handoff.c in place so build-early-mmc copies the direct path.
    work = out.parent / (out.name + "-patch")
    arch = work / "arch/arm/mach-sunxi"
    arch.mkdir(parents=True)
    (arch / "Makefile").write_text("# synthetic\n", encoding="utf-8")
    source = arch / "baseos_vendor_handoff.c"
    source.write_bytes((spl_dir / "vendor-handoff.c").read_bytes())
    subprocess.run([sys.executable, str(REPO / "scripts/patch-h700-spl-direct.py"),
                    "--uboot", str(work), "--repo", str(REPO)], check=True)
    patched = source.read_text(encoding="utf-8")
    if ("(found & 1) != 1" not in patched
            or "baseos_direct_handoff(0x4a000000ul" not in patched):
        raise SystemExit("unsupported handoff path: TOC vendor anchor not patched")
    (spl_dir / "vendor-handoff.c").write_text(
        "#define BASEOS_DIRECT_HANDOFF 1\n" + patched, encoding="utf-8")
    for extra in ("h700_direct_handoff.c", "h700_direct_entry.S"):
        shutil.copyfile(arch / extra, spl_dir / extra)

    builder = load("spl_build", spl_dir / "build-early-mmc.py")
    builder.PARENT = out.parent
    original = subprocess.run
    original_copy = builder.shutil.copyfile

    def copy(src, dst):
        original_copy(src, dst)
        dst = Path(dst)
        if dst.name == "baseos_vendor_handoff.c":
            for extra in ("h700_direct_handoff.c", "h700_direct_entry.S"):
                original_copy(spl_dir / extra, dst.with_name(extra))
            makefile = dst.with_name("Makefile")
            body = makefile.read_text(encoding="utf-8")
            if "h700_direct_handoff.o" not in body:
                makefile.write_text(
                    body + "\nifdef CONFIG_XPL_BUILD\n"
                    "obj-y += h700_direct_handoff.o h700_direct_entry.o\n"
                    "endif\n", encoding="utf-8")

    def run(command, **kwargs):
        if isinstance(command, list) and command[:3] == [
                "docker", "exec", "baseos-h700-mainline"]:
            payload = command[3:]
            if payload[0] == "aarch64-linux-gnu-nm":
                return original(["aarch64-linux-gnu-nm", *payload[1:]], **kwargs)
            return original(["bash", "-euc", payload[2]], **kwargs)
        return original(command, **kwargs)

    builder.subprocess.run = run
    builder.shutil.copyfile = copy
    builder.main(out, Path(args.boot0), True, Path(args.package), False, None)

    elf = out / "u-boot-2026.10/spl/u-boot-spl"
    mapping = out / "u-boot-2026.10/spl/u-boot-spl.map"
    print("elf=%s map=%s" % (elf, mapping))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as exc:
        import traceback
        lines = traceback.format_exc().splitlines()
        traceback.print_exc()
        frames = traceback.extract_tb(exc.__traceback__)
        if frames:
            last = frames[-1]
            print("::error::at %s:%d in %s" %
                  (last.filename, last.lineno, last.name))
        for log in (out.parent / "build.log", out.parent / "configure.log"):
            if log.exists():
                lines = log.read_text(errors="replace").splitlines()
                hits = [l for l in lines if "error" in l.lower()
                        or "undefined" in l.lower()]
                for line in (hits or lines)[-8:]:
                    print("::error::" + line)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        built = (out / "u-boot-2026.10/arch/arm/mach-sunxi"
                 / "baseos_vendor_handoff.c")
        if built.exists():
            for number, line in enumerate(
                    built.read_text(errors="replace").splitlines()[24:40], 25):
                print("::error::SRC%d: %s" % (number, line))
        if summary:
            log = out.parent / "build.log"
            tail = (log.read_text(errors="replace").splitlines()[-40:]
                    if log.exists() else ["build.log missing"])
            with open(summary, "a", encoding="utf-8") as handle:
                handle.write("### build log tail\n```\n")
                handle.write("\n".join(tail))
                handle.write("\n```\n")
        for line in lines[-12:]:
            print("::error::" + line)
        print("::error::direct SPL build failed: %s" % exc)
        sys.exit(1)
