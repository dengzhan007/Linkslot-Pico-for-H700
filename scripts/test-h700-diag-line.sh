#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
BOOT="$ROOT/platform/h700/boot"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" \
    "$BOOT/h700_diag_line.c" "$BOOT/tests/h700_diag_line_test.c" \
    -o "$OUT/test-h700-diag-line"
"$OUT/test-h700-diag-line"