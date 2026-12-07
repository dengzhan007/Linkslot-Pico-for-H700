#!/usr/bin/env python3
"""Unit tests for scripts/check-h700-direct-boot-candidate.py."""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "check-h700-direct-boot-candidate.py")

COMPONENTS = ["boot/entry.S", "boot/entry.h", "tools/check.py"]
SCRIPTS = ["scripts/build.sh"]


def make_tree(linked=False, workflow_ok=True):
    root = tempfile.mkdtemp()
    for name in COMPONENTS:
        path = os.path.join(root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf-8").write("x")
    os.makedirs(os.path.join(root, "scripts"), exist_ok=True)
    build = "entry.S\n" if linked else "cc -c other.c\n"
    open(os.path.join(root, "scripts", "build.sh"), "w",
         encoding="utf-8").write(build)
    workflow = "entry.S entry.h check.py\n" if workflow_ok else "nothing\n"
    os.makedirs(os.path.join(root, ".github", "workflows"), exist_ok=True)
    open(os.path.join(root, ".github", "workflows", "ci.yml"), "w",
         encoding="utf-8").write(workflow)
    config = {
        "schema": "h700-direct-boot-candidate/v1",
        "status": "candidate",
        "components": COMPONENTS,
        "production_build_scripts": SCRIPTS,
        "ci_workflow": ".github/workflows/ci.yml",
        "memory_layout_approved": False,
    }
    config_path = os.path.join(root, "candidate.json")
    with open(config_path, "w", encoding="utf-8") as handle:
        json.dump(config, handle)
    return root, config_path


def run(root, config_path):
    return subprocess.run([sys.executable, TOOL, "--root", root,
                           "--config", config_path],
                          capture_output=True, text=True)


def main():
    failures = []

    def check(condition, message):
        if not condition:
            failures.append(message)
            print("FAIL: %s" % message)

    root, config = make_tree()
    proc = run(root, config)
    check(proc.returncode == 0, "scoped candidate is accepted (rc=%d)"
          % proc.returncode)

    root, config = make_tree(linked=True)
    proc = run(root, config)
    check(proc.returncode == 1, "production linkage exits 1 (rc=%d)"
          % proc.returncode)
    check("linked from production script" in proc.stderr,
          "production linkage is named")

    root, config = make_tree(workflow_ok=False)
    proc = run(root, config)
    check(proc.returncode == 1, "missing CI mention exits 1 (rc=%d)"
          % proc.returncode)

    root, config = make_tree()
    os.remove(os.path.join(root, "boot", "entry.S"))
    proc = run(root, config)
    check(proc.returncode == 1, "missing component exits 1 (rc=%d)"
          % proc.returncode)

    root, _ = make_tree()
    proc = run(root, os.path.join(root, "missing.json"))
    check(proc.returncode == 2, "missing config exits 2 (rc=%d)"
          % proc.returncode)

    if failures:
        print("%d check(s) failed" % len(failures))
        return 1
    print("PASS: direct-boot candidate guard")
    return 0


if __name__ == "__main__":
    sys.exit(main())
