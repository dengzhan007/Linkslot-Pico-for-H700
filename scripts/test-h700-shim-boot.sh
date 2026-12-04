#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-shim-boot-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
cc -std=c11 -O2 -Wall -Wextra -Werror \
    -I"$ROOT/platform/h700/boot" \
    "$ROOT/platform/h700/boot/h700_shim_payload.c" \
    "$ROOT/platform/h700/boot/h700_shim_boot.c" \
    "$ROOT/platform/h700/boot/h700_shim_ab.c" \
    "$ROOT/platform/h700/boot/tests/h700_shim_boot_test.c" \
    -o "$OUT/test-h700-shim-boot"
"$OUT/test-h700-shim-boot"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$ROOT/platform/h700/boot" \
    "$ROOT/platform/h700/boot/h700_shim_payload.c" \
    "$ROOT/platform/h700/boot/h700_shim_boot.c" \
    "$ROOT/platform/h700/boot/h700_shim_ab.c" \
    "$ROOT/platform/h700/boot/tests/h700_shim_boot_test.c" \
    -o "$OUT/test-h700-shim-boot-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-shim-boot-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi