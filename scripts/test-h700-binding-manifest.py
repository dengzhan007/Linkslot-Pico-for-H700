#!/usr/bin/env python3
"""Unit tests for tools/check-h700-binding-manifest.py (T2)."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
TOOL = os.path.join(ROOT, "tools", "check-h700-binding-manifest.py")

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def fnv1a32(data):
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def make_tree():
    root = tempfile.mkdtemp()
    toc = os.path.join(root, "toc-project.bin")
    boot0 = os.path.join(root, "boot0-primary.bin")
    with open(toc, "wb") as handle:
        handle.write(b"\x01\x02\x03\x04" * 64)
    with open(boot0, "wb") as handle:
        handle.write(b"\x00" * 128)
    toc_fnv = fnv1a32(open(toc, "rb").read())
    manifest = {
        "schema": "h700-spl-build-manifest/v2",
        "status": "reproducible-host",
        "produces_image": False,
        "installable": False,
        "same_package_for_both": True,
        "files": {
            "toc_project": {"path": toc, "sha256": hashlib.sha256(open(toc, "rb").read()).hexdigest()},
            "boot0_primary": {"path": boot0, "sha256": hashlib.sha256(open(boot0, "rb").read()).hexdigest()},
        },
        "toc_project_fnv": toc_fnv,
        "u_boot_item": {"offset": 2048, "size": 32768, "entry": "0x4a000000", "vector": "0x4a001000"},
        "toc_replace": {"offset": 2048, "new_size": 32768},
        "build_inputs": {
            "package": {"sha256": hashlib.sha256(open(toc, "rb").read()).hexdigest(),
                        "fnv1a32": toc_fnv},
            "elf": {"sha256": None, "constant_offsets": [16],
                    "elf_compared_constants": [
                        {"offset": 4096, "register": "w2", "value": toc_fnv}]},
            "verification": {
                "match": True,
                "stale_object": False,
                "object_compared": [
                    {"offset": 232, "register": "w2", "value": toc_fnv}],
                "elf_compared": [
                    {"offset": 4096, "register": "w2", "value": toc_fnv}],
            },
        },
    }
    return root, manifest


def run(manifest, directory):
    fd, path = tempfile.mkstemp(prefix="manifest-", suffix=".json")
    os.close(fd)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle)
    try:
        return subprocess.run([sys.executable, TOOL, "--manifest", path,
                               "--dir", directory], capture_output=True, text=True)
    finally:
        os.unlink(path)


def main():
    root, base = make_tree()

    check(run(base, root).returncode == 0, "a consistent manifest passes")

    missing = json.loads(json.dumps(base))
    del missing["toc_project_fnv"]
    check(run(missing, root).returncode == 2, "a missing field exits 2")

    bad_sha = json.loads(json.dumps(base))
    bad_sha["files"]["boot0_primary"]["sha256"] = "0" * 64
    check(run(bad_sha, root).returncode == 3, "a wrong sha256 exits 3")

    bad_fnv = json.loads(json.dumps(base))
    bad_fnv["toc_project_fnv"] = 0
    check(run(bad_fnv, root).returncode == 3, "a wrong fnv exits 3")

    installable = json.loads(json.dumps(base))
    installable["installable"] = True
    check(run(installable, root).returncode == 2, "installable=true exits 2")

    image = json.loads(json.dumps(base))
    image["produces_image"] = True
    check(run(image, root).returncode == 2, "produces_image=true exits 2")

    inconsistent = json.loads(json.dumps(base))
    inconsistent["toc_replace"]["offset"] = 4096
    check(run(inconsistent, root).returncode == 2,
          "an item offset disagreement exits 2")

    incomplete = json.loads(json.dumps(base))
    incomplete["status"] = "reproducible-host-partial"
    check(run(incomplete, root).returncode == 5, "an incomplete status exits 5")

    absent = json.loads(json.dumps(base))
    absent["files"]["toc_project"]["path"] = "/nonexistent/toc-project.bin"
    absent["files"]["toc_project"]["sha256"] = "0" * 64
    check(run(absent, root).returncode == 3,
          "a missing file is reported, not silently skipped")

    no_constant = json.loads(json.dumps(base))
    no_constant["build_inputs"]["elf"]["constant_offsets"] = []
    no_constant["build_inputs"]["elf"]["elf_compared_constants"] = []
    no_constant["build_inputs"]["verification"]["elf_compared"] = []
    check(run(no_constant, root).returncode == 5,
          "an ELF without the toc constant is reported unproven")

    wrong_constant = json.loads(json.dumps(base))
    wrong_constant["build_inputs"]["verification"]["object_compared"] = [
        {"offset": 232, "register": "w2", "value": 0x787689EC}]
    wrong_constant["build_inputs"]["verification"]["elf_compared"] = [
        {"offset": 4096, "register": "w2", "value": 0x787689EC}]
    wrong_constant["build_inputs"]["verification"]["match"] = False
    check(run(wrong_constant, root).returncode == 3,
          "an object comparing a different constant exits 3")

    inverse = json.loads(json.dumps(base))
    prime = 16777619
    preimage = (inverse["toc_project_fnv"] * pow(prime, -1, 1 << 32)) & 0xffffffff
    inverse["build_inputs"]["elf"]["elf_compared_constants"] = [
        {"offset": 4096, "register": "w2", "value": preimage}]
    inverse["build_inputs"]["verification"].update({
        "match": True,
        "comparison_mode": "pre-multiply-modular-inverse",
        "fnv_prime": prime,
        "preimage": preimage,
        "preimage_roundtrip": (preimage * prime) & 0xffffffff,
        "source_fnv_u32_multiply_proof": True,
        "elf_compared": [
            {"offset": 4096, "register": "w2", "value": preimage}],
        "object_compared": [
            {"offset": 232, "register": "w2", "value": preimage}],
    })
    check(run(inverse, root).returncode == 0,
          "a mathematically equivalent modular-inverse compare passes")

    missing_verification = json.loads(json.dumps(base))
    del missing_verification["build_inputs"]["verification"]
    check(run(missing_verification, root).returncode == 3,
          "a missing toc fnv verification exits 3")

    stale_object = json.loads(json.dumps(base))
    stale_object["build_inputs"]["verification"]["stale_object"] = True
    check(run(stale_object, root).returncode == 3,
          "a stale handoff object exits 3")

    if failures:
        print("%d failure(s)" % len(failures))
        return 1
    print("h700-binding-manifest: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
