#!/usr/bin/env python3
"""Mutation tests for the H700 MMC identity contract."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "tools/check-h700-mmc-identity.py"
MANIFEST = ROOT / "config/h700-mmc-identity.json"


def run(data):
    fd, name = tempfile.mkstemp(prefix="mmc-id-", suffix=".json")
    os.close(fd)
    path = Path(name)
    path.write_text(json.dumps(data))
    result = subprocess.run(
        [sys.executable, str(CHECK), "--manifest", str(path)],
        capture_output=True, text=True)
    path.unlink()
    return result


def main():
    base = json.loads(MANIFEST.read_text())
    failures = []

    def expect(name, condition, detail=""):
        if condition:
            print("PASS: %s" % name)
        else:
            print("FAIL: %s %s" % (name, detail))
            failures.append(name)

    expect("an unmatched or candidate source is incomplete", run(base).returncode == 5)

    matched = json.loads(json.dumps(base))
    matched["source"] = {
        "status": "matched",
        "commit": "a" * 40,
        "evidence": "reports/example.json",
    }
    expect("matched source passes", run(matched).returncode == 0)

    dma = json.loads(json.dumps(base))
    dma["policy"]["dma_allowed"] = True
    expect("DMA enable is rejected", run(dma).returncode == 3)

    badid = json.loads(json.dumps(base))
    badid["kernel"]["build_id"] = "xyz"
    expect("bad build id is rejected", run(badid).returncode == 3)

    version = json.loads(json.dumps(base))
    version["driver"]["version"] = "v3.34"
    expect("version mismatch is rejected", run(version).returncode == 3)

    baseaddr = json.loads(json.dumps(base))
    baseaddr["driver"]["controller_base"] = "0x04021000"
    expect("controller base mismatch is rejected", run(baseaddr).returncode == 3)

    nocommit = json.loads(json.dumps(matched))
    nocommit["source"]["commit"] = None
    expect("matched without commit is rejected", run(nocommit).returncode == 3)

    wrong_literal = json.loads(json.dumps(base))
    wrong_literal["source"]["candidate"]["literal"] = "v3.35"
    expect("a candidate literal must match the driver version",
           run(wrong_literal).returncode == 3)

    no_blob = json.loads(json.dumps(base))
    del no_blob["source"]["candidate"]["blob"]
    expect("a candidate needs a blob hash", run(no_blob).returncode == 3)
    status = json.loads(json.dumps(base))
    status["source"]["status"] = "probably"
    expect("unknown source status is rejected", run(status).returncode == 3)

    if failures:
        print("FAILED: %s" % ", ".join(failures))
        return 1
    print("PASS: H700 MMC identity mutations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
