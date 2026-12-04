#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
BOOT="$ROOT/platform/h700/boot"
FAT="$ROOT/platform/h700/storage/fat"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" -I"$FAT" \
    "$BOOT/h700_shim_payload.c" "$FAT/fat_ro.c" "$FAT/fat_wr.c" "$FAT/fat_exfat.c" \
    "$BOOT/tests/h700_shim_large_payload_test.c" \
    -o "$OUT/test-h700-shim-large-payload"
"$OUT/test-h700-shim-large-payload"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -fno-omit-frame-pointer -I"$BOOT" -I"$FAT" \
    "$BOOT/h700_shim_payload.c" "$FAT/fat_ro.c" "$FAT/fat_wr.c" "$FAT/fat_exfat.c" \
    "$BOOT/tests/h700_shim_large_payload_test.c" \
    -o "$OUT/test-h700-shim-large-payload-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-shim-large-payload-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi