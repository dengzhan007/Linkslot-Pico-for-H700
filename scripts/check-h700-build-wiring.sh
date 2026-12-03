#!/bin/sh
# Self-check for the H700 build wiring.
#
# Two mistakes have been made by hand more than once: adding an object to the
# freestanding list without a compile rule (or with a second "-o" target), and
# adding a test script that no workflow triggers. This script turns both into
# mechanical checks.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
BUILD="$ROOT/scripts/build-h700-objects.sh"
WF_DIR="$ROOT/.github/workflows"
FAIL=0

fail() {
    echo "FAIL: $*"
    FAIL=$((FAIL + 1))
}

# --- 1. build-h700-objects.sh structure -----------------------------------
OBJECT_LINE="$(grep -n 'for object in' "$BUILD" | head -n 1 | cut -d: -f1)"
[ -n "$OBJECT_LINE" ] || { fail "build script has no object list"; OBJECT_LINE=0; }

if [ "$OBJECT_LINE" -gt 0 ]; then
    OBJECTS="$(sed -n "${OBJECT_LINE}p" "$BUILD" | grep -o '\$OUT_DIR/[A-Za-z0-9_.-]*\.o' | sed 's|\$OUT_DIR/||' | sort -u)"
    for obj in $OBJECTS; do
        count="$(grep -c -- "-o \"\$OUT_DIR/$obj\"" "$BUILD" || true)"
        [ "$count" -eq 1 ] || fail "object $obj has $count compile targets (expected 1)"
    done
fi

# No -o line may carry two quoted output paths.
if grep -Eq -- '-o "[^"]+\.o" "[^"]+\.o"' "$BUILD"; then
    fail "a compile rule passes two output paths to -o"
fi

# --- 2. every test script is reachable from a workflow --------------------
ALL_WF="$(
    for f in "$WF_DIR"/*.yml; do cat "$f"; done
)"
for script in "$ROOT"/scripts/test-h700-*.sh; do
    name="$(basename "$script")"
    printf '%s' "$ALL_WF" | grep -Fq -- "$name" || fail "workflow paths never mention $name"
    if ! printf '%s' "$ALL_WF" | grep -Fq -- "sh scripts/$name"; then
        # It may be invoked by another test script instead.
        grep -Rqs -- "scripts/$name" "$ROOT/scripts" || fail "$name is never executed by a workflow or sibling"
    fi
done

# --- 3. referenced scripts exist -----------------------------------------
printf '%s' "$ALL_WF" | grep -o 'sh scripts/[A-Za-z0-9_.-]*\.sh' | sed 's|sh scripts/||' | sort -u | while read -r name; do
    [ -f "$ROOT/scripts/$name" ] || echo "FAIL: workflow references missing scripts/$name"
done | { misses="$(cat)"; [ -z "$misses" ] || { printf '%s\n' "$misses"; FAIL=$((FAIL + 1)); } }

if [ "$FAIL" -ne 0 ]; then
    echo "build wiring check failed: $FAIL problem(s)"
    exit 1
fi
echo "PASS: H700 build wiring (object list, single -o, workflow reachability)"