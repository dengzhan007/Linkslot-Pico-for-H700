#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
BOOT="$ROOT/platform/h700/boot"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" \
    "$BOOT/h700_shim_installer.c" "$BOOT/h700_shim_ab.c" \
    "$BOOT/tests/h700_shim_installer_test.c" \
    -o "$OUT/test-h700-shim-installer"
"$OUT/test-h700-shim-installer"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -fno-omit-frame-pointer -I"$BOOT" \
    "$BOOT/h700_shim_installer.c" "$BOOT/h700_shim_ab.c" \
    "$BOOT/tests/h700_shim_installer_test.c" \
    -o "$OUT/test-h700-shim-installer-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-shim-installer-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi