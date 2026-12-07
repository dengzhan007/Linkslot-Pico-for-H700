#!/usr/bin/env python3
"""Check that a BaseOS generation manifest still matches its sources.

The capsule build refuses to run when a pinned source changed, but nothing
checks the artifact after the fact. This tool does that from the manifest
alone:

  * every path in `persistent_source_hashes` exists and hashes to its pin
  * the generation number matches the expected one (optional)
  * the capsule is still 131072 bytes and its SHA matches when recorded
  * stock/native sizes are the documented 65536 / 49152 bytes

A mismatch is a stop: regenerating the lock is a product-identity change, not
a way to make a build pass.
"""

import argparse
import hashlib
import json
import os
import sys

CAPSULE_BYTES = 131072
STOCK_BYTES = 65536
NATIVE_BYTES = 49152


class LockError(Exception):
    pass


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check(manifest, source_dir, expect_generation, capsule):
    errors = []

    def add(kind, message):
        errors.append((kind, message))

    generation = manifest.get("generation")
    if generation is None:
        add("generation", "manifest has no generation")
    elif expect_generation is not None and str(generation) != str(expect_generation):
        add("generation", "generation %s is not the expected %s"
            % (generation, expect_generation))

    pins = manifest.get("persistent_source_hashes")
    if not isinstance(pins, dict) or not pins:
        add("missing", "manifest has no persistent_source_hashes")
        pins = {}

    for name, expected in sorted(pins.items()):
        path = os.path.join(source_dir, name)
        if not os.path.isfile(path):
            add("missing", "pinned source is missing: %s" % name)
            continue
        actual = sha256_file(path)
        if actual != expected:
            add("source", "pinned source changed: %s (%s != %s)"
                % (name, actual[:12], str(expected)[:12]))

    sizes = manifest.get("sizes") or {}
    if sizes:
        if sizes.get("stock") not in (None, STOCK_BYTES):
            add("size", "stock size is %r, expected %d"
                % (sizes.get("stock"), STOCK_BYTES))
        if sizes.get("native") not in (None, NATIVE_BYTES):
            add("size", "native size is %r, expected %d"
                % (sizes.get("native"), NATIVE_BYTES))

    if capsule:
        if not os.path.isfile(capsule):
            add("missing", "capsule file is missing: %s" % capsule)
        else:
            actual_size = os.path.getsize(capsule)
            if actual_size != CAPSULE_BYTES:
                add("capsule", "capsule is %d bytes, expected %d"
                    % (actual_size, CAPSULE_BYTES))
            recorded = manifest.get("capsule_sha256")
            if recorded and sha256_file(capsule) != recorded:
                add("capsule", "capsule SHA-256 does not match the manifest")

    return errors


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--source-dir", required=True)
    parser.add_argument("--capsule")
    parser.add_argument("--expect-generation")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    try:
        manifest = json.load(open(args.manifest, encoding="utf-8"))
        errors = check(manifest, args.source_dir, args.expect_generation,
                       args.capsule)
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    code = 0
    kinds = {kind for kind, _ in errors}
    if "generation" in kinds:
        code = 6
    elif "capsule" in kinds:
        code = 5
    elif "missing" in kinds:
        code = 4
    elif errors:
        code = 3

    result = {
        "schema": "h700-generation-lock/v1",
        "generation": manifest.get("generation"),
        "pinned_sources": len(manifest.get("persistent_source_hashes") or {}),
        "capsule_checked": bool(args.capsule),
        "errors": [message for _, message in errors],
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, sort_keys=True)
            handle.write("\n")
    if errors:
        for _, message in errors:
            print("FAIL: %s" % message, file=sys.stderr)
    else:
        print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
