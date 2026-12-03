#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
cc -std=c11 -O2 -Wall -Wextra -Werror \
    -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_p2_mmu.c" \
    "$ROOT/platform/h700/arch/tests/h700_p2_mmu_test.c" \
    -o "$OUT/test-h700-p2-mmu"
"$OUT/test-h700-p2-mmu"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_p2_mmu.c" \
    "$ROOT/platform/h700/arch/tests/h700_p2_mmu_test.c" \
    -o "$OUT/test-h700-p2-mmu-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-p2-mmu-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi