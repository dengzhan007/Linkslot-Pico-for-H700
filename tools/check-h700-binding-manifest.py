#!/usr/bin/env python3
"""Recompute the direct-SPL build manifest and compare it with the artifact.

T2 of the 2026-12-07 plan: the manifest must be verifiable from the archived
files alone, with no hand-typed hashes. This tool recomputes every SHA-256 and
the TOC package FNV, then cross-checks the item binding.

Exit codes:
  0  every recorded hash/FNV matches, the binding is consistent
  2  the manifest is malformed
  3  a computed value differs from the record
  5  the record is consistent but marked incomplete
"""

import argparse
import hashlib
import json
import os
import sys

REQUIRED = ("schema", "status", "files", "toc_project_fnv", "u_boot_item",
            "same_package_for_both", "produces_image", "installable")
FNV_OFFSET = 2166136261
FNV_PRIME = 16777619


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fnv1a32(data):
    value = FNV_OFFSET
    for byte in data:
        value = ((value ^ byte) * FNV_PRIME) & 0xFFFFFFFF
    return value


def resolve(entry, directory):
    path = entry.get("path") or ""
    if path and os.path.isfile(path):
        return path
    base = os.path.join(directory, os.path.basename(path))
    return base if os.path.isfile(base) else None


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--dir", default=".")
    args = parser.parse_args(argv)

    errors = []
    unproven = False
    try:
        with open(args.manifest, encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (OSError, ValueError) as exc:
        print("error: cannot read manifest: %s" % exc, file=sys.stderr)
        return 2

    for key in REQUIRED:
        if key not in manifest:
            errors.append("missing key %r" % key)
    if errors:
        for message in errors:
            print("error: %s" % message, file=sys.stderr)
        return 2

    if manifest["same_package_for_both"] is not True:
        errors.append("same_package_for_both must be true")
    if manifest["produces_image"] is not False:
        errors.append("produces_image must stay false")
    if manifest["installable"] is not False:
        errors.append("installable must stay false")

    if not isinstance(manifest["toc_project_fnv"], int):
        errors.append("toc_project_fnv must be an integer")

    files = manifest["files"]
    if not isinstance(files, dict) or not files:
        print("error: files map is empty", file=sys.stderr)
        return 2

    computed = {}
    for name in sorted(files):
        entry = files[name]
        expected = str(entry.get("sha256", ""))
        if len(expected) != 64:
            errors.append("%s: recorded sha256 is not 64 hex chars" % name)
            continue
        path = resolve(entry, args.dir)
        if path is None:
            errors.append("%s: file is neither at %r nor under %r"
                          % (name, entry.get("path"), args.dir))
            continue
        actual = sha256_file(path)
        computed[name] = {"path": path, "sha256": actual}
        if actual != expected:
            print("MISMATCH %s\n  recorded %s\n  computed %s"
                  % (name, expected, actual))
            errors.append("%s: sha256 differs" % name)

    toc_name = "toc_project"
    if toc_name in computed and isinstance(manifest["toc_project_fnv"], int):
        with open(computed[toc_name]["path"], "rb") as handle:
            actual_fnv = fnv1a32(handle.read())
        if actual_fnv != manifest["toc_project_fnv"]:
            print("MISMATCH toc_project_fnv recorded 0x%08x computed 0x%08x"
                  % (manifest["toc_project_fnv"], actual_fnv))
            errors.append("toc_project_fnv differs")

    inputs = manifest.get("build_inputs")
    if not isinstance(inputs, dict):
        errors.append("manifest has no build_inputs record")
    else:
        pkg = inputs.get("package") or {}
        files_sha = (files.get("toc_project") or {}).get("sha256")
        if pkg.get("sha256") != files_sha:
            print("MISMATCH build_inputs package sha vs toc_project")
            errors.append("build_inputs package sha256 differs")
        if pkg.get("fnv1a32") != manifest["toc_project_fnv"]:
            print("MISMATCH build_inputs fnv vs manifest fnv")
            errors.append("build_inputs fnv differs")
        elf = inputs.get("elf") or {}
        if elf.get("sha256") != (files.get("spl_elf") or {}).get("sha256"):
            print("MISMATCH build_inputs elf sha vs spl_elf")
            errors.append("build_inputs elf sha256 differs")
        verification = inputs.get("verification")
        if not isinstance(verification, dict):
            print("MISMATCH build_inputs has no toc fnv verification record")
            errors.append("build_inputs verification is missing or differs")
        else:
            compared = [entry.get("value") for entry in
                        (verification.get("object_compared") or [])
                        if isinstance(entry, dict)]
            elf_compared = [entry.get("value") for entry in
                            (verification.get("elf_compared") or [])
                            if isinstance(entry, dict)]
            expected_fnv = manifest["toc_project_fnv"]
            prime = verification.get("fnv_prime")
            preimage = verification.get("preimage")
            inverse_valid = False
            if isinstance(expected_fnv, int) and isinstance(prime, int) and prime == FNV_PRIME:
                expected_preimage = (expected_fnv * pow(prime, -1, 1 << 32)) & 0xffffffff
                inverse_valid = (
                    preimage == expected_preimage
                    and verification.get("preimage_roundtrip") == expected_fnv
                    and verification.get("source_fnv_u32_multiply_proof") is True
                    and preimage in compared and preimage in elf_compared
                )
            object_direct_valid = expected_fnv in compared
            object_inverse_valid = (
                isinstance(expected_fnv, int) and isinstance(prime, int)
                and prime == FNV_PRIME and preimage == (
                    expected_fnv * pow(prime, -1, 1 << 32)) & 0xffffffff
                and verification.get("preimage_roundtrip") == expected_fnv
                and verification.get("source_fnv_u32_multiply_proof") is True
                and preimage in compared
            )
            object_valid = object_direct_valid or object_inverse_valid
            elf_direct_valid = expected_fnv in elf_compared
            elf_inverse_valid = object_inverse_valid and preimage in elf_compared
            elf_valid = elf_direct_valid or elf_inverse_valid
            if not object_valid:
                print("MISMATCH object compares %s, package fnv is %s"
                      % (", ".join("0x%08x" % value for value in compared
                                   if isinstance(value, int)) or "none",
                         "0x%08x" % expected_fnv
                         if isinstance(expected_fnv, int) else expected_fnv))
                errors.append("the object's compared toc fnv differs")
            elif not elf_compared:
                unproven = True
                print("INCOMPLETE: object comparison is consistent, final ELF compare is absent")
            elif not elf_valid:
                print("MISMATCH final ELF compares %s, package fnv is %s"
                      % (", ".join("0x%08x" % value for value in elf_compared
                                   if isinstance(value, int)) or "none",
                         "0x%08x" % expected_fnv
                         if isinstance(expected_fnv, int) else expected_fnv))
                errors.append("the final ELF toc fnv comparison differs")
            elif verification.get("match") is not True:
                errors.append("the build-input verification did not close")
            if verification.get("stale_object") is True:
                print("MISMATCH build reused baseos_vendor_handoff.o "
                      "from before the build")
                errors.append("the object predates the build; stale reuse differs")
        if not elf.get("constant_offsets") and not elf.get("elf_compared_constants"):
            unproven = True
            print("UNPROVEN: the built ELF does not expose the toc fnv comparison")
    item = manifest["u_boot_item"] or {}
    for key in ("offset", "size", "entry", "vector"):
        if key not in item:
            errors.append("u_boot_item.%s is missing" % key)
    replace = manifest.get("toc_replace") or {}
    if replace:
        if replace.get("offset") != item.get("offset"):
            errors.append("toc_replace offset disagrees with u_boot_item")
        if replace.get("new_size") != item.get("size"):
            errors.append("toc_replace new_size disagrees with u_boot_item")

    binding = manifest.get("payload_binding") or {}
    if binding:
        toc = binding.get("toc") or {}
        if toc.get("item_offset") is not None \
                and toc.get("item_offset") != item.get("offset"):
            errors.append("binding item_offset disagrees with u_boot_item")

    if errors:
        for message in errors:
            print("error: %s" % message, file=sys.stderr)
        return 3 if any(("differs" in e) or ("carry" in e) for e in errors) else 2

    print("recomputed %d hashes, toc fnv 0x%08x"
          % (len(computed), manifest["toc_project_fnv"]))

    if unproven:
        print("INCOMPLETE: toc fnv is not evidenced in the built ELF")
        return 5

    if manifest["status"] != "reproducible-host":
        print("INCOMPLETE: %s" % manifest["status"])
        return 5

    print("PASS: manifest reproduces from the archived files")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
