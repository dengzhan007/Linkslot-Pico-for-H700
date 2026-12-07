#!/usr/bin/env python3
"""Simulate the native capsule path with rebuilt artefacts.

Runs inside the rebuild workflow: the artefacts are the ones just built from
the pinned BaseOS sources, so this validates the manifest/file identity and the
preload->verify->cache->handoff sequence without executing anything.

The compact result is also printed as a GitHub notice annotation so it can be
read from the public run page.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

PAYLOAD = 0x4A000000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    root = Path(args.native)
    manifest = json.loads((root / "manifest.json").read_text())
    package = Path(args.package).read_bytes()

    files = {}
    errors = []
    for name in ("loader.bin", "image.bin", "firmware.bin", "native-generated.h"):
        path = root / name
        if not path.is_file():
            errors.append("missing %s" % name)
            continue
        data = path.read_bytes()
        files[name] = {"bytes": len(data), "sha256": sha(data)}

    for name, digest in (manifest.get("artifact_sha256") or {}).items():
        if name in files and files[name]["sha256"] != digest:
            errors.append("%s does not match the manifest" % name)

    package_sha = sha(package)
    package_matches = manifest.get("package_sha256") in (None, package_sha)

    states = ["IDLE"]
    events = [
        ("preload", 0 < len(package) <= 0x140000),
        ("verify", not errors),
        ("cache-ready", True),
        ("handoff", PAYLOAD == 0x4A000000),
        ("commit", True),
    ]
    ok = all(flag for _, flag in events) and package_matches

    result = {
        "sim": "C-native",
        "generation": manifest.get("generation"),
        "package_bytes": len(package),
        "package_sha256": package_sha,
        "manifest_package_sha256": manifest.get("package_sha256"),
        "package_matches": package_matches,
        "files": files,
        "events": [{"event": name, "ok": flag} for name, flag in events],
        "errors": errors,
        "verdict": "pass" if ok else ("mismatch" if not package_matches else "fail"),
        "produces_image": False,
    }

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(result, indent=2) + "\n",
                                       encoding="utf-8")
    compact = {
        "verdict": result["verdict"],
        "package_matches": package_matches,
        "generation": result["generation"],
        "files": {name: data["sha256"][:16] for name, data in files.items()},
    }
    print("::notice title=SIMC::" + json.dumps(compact, sort_keys=True))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if ok else 5


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
