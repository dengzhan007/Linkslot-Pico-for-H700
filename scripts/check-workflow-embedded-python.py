#!/usr/bin/env python3
"""Compile the inline Python that the workflows embed in `python3 - <<'PY'` blocks.

YAML block scalars happily accept text that is not valid Python, so a broken
heredoc only shows up when the job runs — after the checkout, the downloads and
the long builds.  Two pipeline runs were spent on exactly that.  This check
parses every workflow, pulls out each `<<'PY'` heredoc, and compiles it.

Host-only: reads YAML and compiles text, executes nothing.
"""
from __future__ import annotations

import pathlib
import re
import sys

import yaml

WORKFLOWS = pathlib.Path(__file__).resolve().parents[1] / ".github" / "workflows"
HEREDOC = re.compile(r"<<'PY'\n(.*?)\n\s*PY\s*$", re.DOTALL | re.MULTILINE)


def blocks(workflow: pathlib.Path):
    document = yaml.safe_load(workflow.read_text(encoding="utf-8")) or {}
    for job in (document.get("jobs") or {}).values():
        for step in job.get("steps") or []:
            script = step.get("run")
            if not script:
                continue
            for match in HEREDOC.finditer(script):
                body = match.group(1)
                # A YAML block scalar keeps the indentation of the step; the real
                # script is dedented, so do the same before judging the syntax.
                lines = body.splitlines()
                indent = min((len(line) - len(line.lstrip()) for line in lines if line.strip()),
                             default=0)
                yield step.get("name") or "<unnamed step>", "\n".join(
                    line[indent:] for line in lines)


def main() -> int:
    failures = 0
    checked = 0
    for workflow in sorted(WORKFLOWS.glob("*.yml")):
        for name, body in blocks(workflow):
            checked += 1
            try:
                compile(body, f"{workflow.name}:{name}", "exec")
            except SyntaxError as error:
                failures += 1
                print(f"FAIL {workflow.name} / {name}: line {error.lineno}: {error.msg}",
                      file=sys.stderr)
                print(f"     {(error.text or '').rstrip()}", file=sys.stderr)
    print(f"{checked} embedded python block(s) checked, {failures} broken")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
