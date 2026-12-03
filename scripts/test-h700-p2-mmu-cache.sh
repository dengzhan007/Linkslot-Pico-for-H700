#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-p2-mmu-cache-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
cc -std=c11 -O2 -Wall -Wextra -Werror \
    -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_p2_mmu_cache.c" \
    "$ROOT/platform/h700/arch/tests/h700_p2_mmu_cache_test.c" \
    -o "$OUT/test-h700-p2-mmu-cache"
"$OUT/test-h700-p2-mmu-cache"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_p2_mmu_cache.c" \
    "$ROOT/platform/h700/arch/tests/h700_p2_mmu_cache_test.c" \
    -o "$OUT/test-h700-p2-mmu-cache-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-p2-mmu-cache-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi