#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
BOOT="$ROOT/platform/h700/boot"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" \
    "$BOOT/h700_shim_ab.c" "$BOOT/tests/h700_shim_ab_test.c" \
    -o "$OUT/test-h700-shim-ab"
"$OUT/test-h700-shim-ab"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -fno-omit-frame-pointer -I"$BOOT" \
    "$BOOT/h700_shim_ab.c" "$BOOT/tests/h700_shim_ab_test.c" \
    -o "$OUT/test-h700-shim-ab-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-shim-ab-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi
# A/B boot fallback needs the loader and the container parser as well.
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" \
    "$BOOT/h700_shim_ab.c" "$BOOT/h700_shim_boot.c" "$BOOT/h700_shim_payload.c" \
    "$BOOT/tests/h700_shim_ab_boot_test.c" \
    -o "$OUT/test-h700-shim-ab-boot"
"$OUT/test-h700-shim-ab-boot"
