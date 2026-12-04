#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-dma-guard-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
MMC="$ROOT/platform/h700/storage/mmc"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$MMC" \
    "$MMC/h700_mmc_dma_guard.c" \
    "$MMC/tests/h700_mmc_dma_guard_test.c" \
    -o "$OUT/test-h700-mmc-dma-guard"
"$OUT/test-h700-mmc-dma-guard"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -fno-omit-frame-pointer -I"$MMC" \
    "$MMC/h700_mmc_dma_guard.c" \
    "$MMC/tests/h700_mmc_dma_guard_test.c" \
    -o "$OUT/test-h700-mmc-dma-guard-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-mmc-dma-guard-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi