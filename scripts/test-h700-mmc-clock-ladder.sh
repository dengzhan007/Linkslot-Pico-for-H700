#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
MMC="$ROOT/platform/h700/storage/mmc"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$MMC" \
    "$MMC/h700_mmc_clock_ladder.c" \
    "$MMC/sunxi_mmc_module_clock.c" \
    "$MMC/tests/h700_mmc_clock_ladder_test.c" \
    -o "$OUT/test-h700-mmc-clock-ladder"
"$OUT/test-h700-mmc-clock-ladder"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -fno-omit-frame-pointer -I"$MMC" \
    "$MMC/h700_mmc_clock_ladder.c" \
    "$MMC/sunxi_mmc_module_clock.c" \
    "$MMC/tests/h700_mmc_clock_ladder_test.c" \
    -o "$OUT/test-h700-mmc-clock-ladder-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-mmc-clock-ladder-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi