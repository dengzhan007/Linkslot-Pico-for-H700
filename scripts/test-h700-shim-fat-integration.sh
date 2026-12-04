#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-shim-fat-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
cc -std=c11 -O2 -Wall -Wextra -Werror \
    -I"$ROOT/platform/h700/boot" \
    -I"$ROOT/platform/h700/storage/fat" \
    "$ROOT/platform/h700/boot/h700_shim_payload.c" \
    "$ROOT/platform/h700/boot/h700_shim_fat_source.c" \
    "$ROOT/platform/h700/storage/fat/fat_ro.c" \
    "$ROOT/platform/h700/storage/fat/fat_exfat.c" \
    "$ROOT/platform/h700/boot/tests/h700_shim_fat_integration_test.c" \
    -o "$OUT/test-h700-shim-fat"
"$OUT/test-h700-shim-fat"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$ROOT/platform/h700/boot" \
    -I"$ROOT/platform/h700/storage/fat" \
    "$ROOT/platform/h700/boot/h700_shim_payload.c" \
    "$ROOT/platform/h700/boot/h700_shim_fat_source.c" \
    "$ROOT/platform/h700/storage/fat/fat_ro.c" \
    "$ROOT/platform/h700/storage/fat/fat_exfat.c" \
    "$ROOT/platform/h700/boot/tests/h700_shim_fat_integration_test.c" \
    -o "$OUT/test-h700-shim-fat-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-shim-fat-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi