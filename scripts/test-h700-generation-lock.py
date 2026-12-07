#!/usr/bin/env python3
"""Unit tests for tools/check-h700-generation-lock.py."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.normpath(os.path.join(HERE, "..", "tools",
                                     "check-h700-generation-lock.py"))

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def make_tree(capsule_size=131072):
    root = tempfile.mkdtemp()
    sources = os.path.join(root, "src")
    os.makedirs(sources)
    for name, text in (("capsule.c", "capsule"), ("build.py", "build")):
        with open(os.path.join(sources, name), "w", encoding="utf-8") as handle:
            handle.write(text)
    capsule = os.path.join(root, "generation.bin")
    with open(capsule, "wb") as handle:
        handle.write(b"\x00" * capsule_size)
    manifest = {
        "generation": 7,
        "persistent_source_hashes": {
            name: sha(os.path.join(sources, name))
            for name in ("capsule.c", "build.py")
        },
        "sizes": {"stock": 65536, "native": 49152},
        "capsule_sha256": sha(capsule),
    }
    path = os.path.join(root, "manifest.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle)
    return root, sources, capsule, path, manifest


def run(manifest_path, sources, capsule=None, extra=()):
    cmd = [sys.executable, TOOL, "--manifest", manifest_path,
           "--source-dir", sources]
    if capsule:
        cmd += ["--capsule", capsule]
    cmd += list(extra)
    return subprocess.run(cmd, capture_output=True, text=True)


def main():
    root, sources, capsule, manifest_path, manifest = make_tree()

    proc = run(manifest_path, sources, capsule, ["--expect-generation", "7"])
    check(proc.returncode == 0, "matching lock accepted (rc=%d)" % proc.returncode)

    with open(os.path.join(sources, "capsule.c"), "a", encoding="utf-8") as handle:
        handle.write(" // drift")
    proc = run(manifest_path, sources)
    check(proc.returncode == 3, "changed source exits 3 (rc=%d)" % proc.returncode)
    with open(os.path.join(sources, "capsule.c"), "w", encoding="utf-8") as handle:
        handle.write("capsule")

    os.remove(os.path.join(sources, "build.py"))
    proc = run(manifest_path, sources)
    check(proc.returncode == 4, "missing source exits 4 (rc=%d)" % proc.returncode)
    with open(os.path.join(sources, "build.py"), "w", encoding="utf-8") as handle:
        handle.write("build")

    small_root, small_sources, small_capsule, small_manifest, _ = make_tree(1024)
    proc = run(small_manifest, small_sources, small_capsule)
    check(proc.returncode == 5, "wrong capsule size exits 5 (rc=%d)"
          % proc.returncode)

    proc = run(manifest_path, sources, capsule, ["--expect-generation", "8"])
    check(proc.returncode == 6, "generation mismatch exits 6 (rc=%d)"
          % proc.returncode)

    broken = os.path.join(root, "broken.json")
    with open(broken, "w", encoding="utf-8") as handle:
        handle.write("{not json")
    proc = run(broken, sources)
    check(proc.returncode == 2, "broken manifest exits 2 (rc=%d)" % proc.returncode)

    if failures:
        print("%d check(s) failed" % len(failures))
        return 1
    print("PASS: generation lock checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
