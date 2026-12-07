#!/bin/sh
# Build the two H700 boot products separately and check both manifests.
#
#   1. BL33 shim: 32 KiB slot at 0x4a000000, entry h700_shim_bl33_entry
#   2. Second stage: payload window at 0x50000000, 2 MiB, entry h700_shim_vectors
#
# They are different products with different contracts. Nothing here enlarges
# the BL33 slot or marks the DRAM window as approved: the manifest carries
# memory_layout_approved=false on purpose.
#
# Usage: build-h700-second-stage.sh [--out DIR]
set -eu

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="${TMPDIR:-/tmp}/h700-second-stage-$$"
KEEP=0
while [ $# -gt 0 ]; do
    case "$1" in
        --out) OUT="$2"; KEEP=1; shift 2 ;;
        *) echo "error: unknown argument $1" >&2; exit 2 ;;
    esac
done

PY="${H700_PYTHON:-python3}"
PIN="$ROOT/integration/linkslot/upstream-snapshot.sha"
MANIFEST="$ROOT/tools/h700-second-stage-manifest.py"

command -v "$PY" >/dev/null 2>&1 || { echo "error: $PY not found" >&2; exit 2; }
[ -f "$PIN" ] || { echo "error: missing $PIN" >&2; exit 2; }

cleanup() { [ "$KEEP" -eq 1 ] || rm -rf "$OUT"; }
trap cleanup EXIT HUP INT TERM
mkdir -p "$OUT"

echo "--- BL33 shim (32 KiB slot) ---"
"$ROOT/scripts/build-h700-shim-image.sh" --bl33 --out "$OUT/bl33"
"$PY" "$MANIFEST" --elf "$OUT/bl33/shim.elf" --bl33 \
    --pin-file "$PIN" --json-out "$OUT/bl33-manifest.json" >/dev/null

echo "--- second stage (0x50000000 window) ---"
"$ROOT/scripts/build-h700-shim-image.sh" --payload --out "$OUT/stage"
"$PY" "$MANIFEST" --elf "$OUT/stage/shim.elf" \
    --window-base 0x50000000 --window-bytes 0x200000 \
    --expect-entry 0x50000000 \
    --pin-file "$PIN" --json-out "$OUT/stage-manifest.json" >/dev/null

# The BL33 product must occupy exactly the slot the loader owns; the padded
# binary is what gets written, so its length is part of the contract.
BL33_RAW=$(wc -c < "$OUT/bl33/shim.bin" | tr -d ' ')
if [ "$BL33_RAW" -ne 32768 ]; then
    echo "error: BL33 image is $BL33_RAW bytes, expected 32768" >&2
    exit 1
fi

# The second stage must not touch the BL33 extent. The manifest checks this
# too; repeating it here makes the script's own output unambiguous.
STAGE_BASE=$(sed -n 's/.*"base": "\(0x[0-9a-f]*\)".*/\1/p' "$OUT/stage-manifest.json" | head -1)
if [ -z "$STAGE_BASE" ]; then
    echo "error: cannot read the second-stage load base" >&2
    exit 1
fi

"$PY" - "$OUT" "$BL33_RAW" <<'PY'
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
bl33_raw = int(sys.argv[2])
bl33 = json.loads((out / "bl33-manifest.json").read_text())
stage = json.loads((out / "stage-manifest.json").read_text())

if bl33["errors"] or stage["errors"]:
    for name, manifest in (("bl33", bl33), ("stage", stage)):
        for message in manifest["errors"]:
            print("FAIL %s: %s" % (name, message), file=sys.stderr)
    sys.exit(1)

if bl33["entry"] != "0x4a000000" or stage["entry"] != "0x50000000":
    print("FAIL: unexpected entry points", file=sys.stderr)
    sys.exit(1)
if int(stage["load"]["base"], 16) < 0x4a008000:
    print("FAIL: second stage starts inside the BL33 extent", file=sys.stderr)
    sys.exit(1)
if bl33["memory_layout_approved"] or stage["memory_layout_approved"]:
    print("FAIL: a manifest claims the memory layout is approved", file=sys.stderr)
    sys.exit(1)

combined = {
    "schema": "h700-boot-products/v1",
    "bl33": {
        "entry": bl33["entry"],
        "load": bl33["load"],
        "raw_bytes": bl33_raw,
        "slot_bytes": 32768,
    },
    "second_stage": {
        "entry": stage["entry"],
        "load": stage["load"],
        "bss": stage["bss"],
        "stack_top": stage["stack_top"],
        "window": stage["window"],
    },
    "pin": stage["pin"],
    "memory_layout_approved": False,
}
(out / "manifest.json").write_text(json.dumps(combined, indent=2, sort_keys=True) + "\n")
print(json.dumps(combined, sort_keys=True))
PY

echo "PASS: BL33 (32 KiB) and second stage are separate, contained builds"
echo "manifest: $OUT/manifest.json"
