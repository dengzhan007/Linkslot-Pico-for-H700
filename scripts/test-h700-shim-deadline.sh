#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-shim-deadline-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
    -I"$ROOT/platform/h700/boot" \
    "$ROOT/platform/h700/boot/tests/h700_shim_deadline_test.c" \
    -o "$OUT/test-h700-shim-deadline"
"$OUT/test-h700-shim-deadline"
