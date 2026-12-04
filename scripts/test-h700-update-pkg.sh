#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
BOOT="$ROOT/platform/h700/boot"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" \
    "$BOOT/h700_sha256.c" "$BOOT/h700_update_pkg.c" "$BOOT/tests/h700_update_pkg_test.c" \
    -o "$OUT/test-h700-update-pkg"
"$OUT/test-h700-update-pkg"