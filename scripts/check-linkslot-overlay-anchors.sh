#!/bin/sh
# Check the anchors that apply-linkslot-platform-remap.py depends on.
#
# Usage: check-linkslot-overlay-anchors.sh <snapshot-root>
# Exit: 0 = anchors match the pinned 1.0.49 shape
#       3 = anchors exist but their shape drifted (patcher needs updating)
#       2 = a required anchor is missing
set -eu
ROOT="${1:-}"
[ -n "$ROOT" ] || { echo "usage: $0 <snapshot-root>" >&2; exit 1; }
[ -d "$ROOT" ] || { echo "error: not a directory: $ROOT" >&2; exit 1; }

REMAP="$ROOT/crates/slot/src/input/remap.rs"
BINDINGS="$ROOT/crates/slot-store/src/bindings.rs"
SESSION="$ROOT/crates/slot/src/session.rs"
DRIFT=0

for f in "$REMAP" "$BINDINGS" "$SESSION"; do
    [ -f "$f" ] || { echo "error: missing $f" >&2; exit 2; }
done

IMPORT="$(grep -m1 -E '^use slot_store::\{' "$REMAP" || true)"
[ -n "$IMPORT" ] || { echo "error: no slot_store import in remap.rs" >&2; exit 2; }
for sym in ButtonLayout Controls Device GameButton; do
    printf '%s' "$IMPORT" | grep -q "\b$sym\b" || { echo "error: import lacks $sym" >&2; exit 2; }
done
printf '%s' "$IMPORT" | grep -q '\bModifier\b' && DRIFT=1

CONTROLS_MAP="$(grep -m1 -E '^fn controls_map\(' "$REMAP" || true)"
[ -n "$CONTROLS_MAP" ] || { echo "error: no controls_map definition" >&2; exit 2; }
printf '%s' "$CONTROLS_MAP" | grep -q 'held:' && DRIFT=1

grep -q '^    pub fn feed_with(' "$REMAP" || { echo "error: no Remap::feed_with" >&2; exit 2; }
grep -q 'pub struct Controls' "$BINDINGS" || { echo "error: no struct Controls" >&2; exit 2; }
grep -q 'fn feed(' "$SESSION" || { echo "error: no Session::feed" >&2; exit 2; }

echo "remap import : $IMPORT"
echo "controls_map : $CONTROLS_MAP"
if [ "$DRIFT" -eq 1 ]; then
    echo "DRIFT: anchors exist but the pinned patch shape no longer matches"
    exit 3
fi
echo "PASS: anchors match the pinned overlay shape"