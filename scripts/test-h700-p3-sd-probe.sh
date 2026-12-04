#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-p3-sd-probe-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
MMC="$ROOT/platform/h700/storage/mmc"
SRC="$MMC/h700_p3_sd_probe.c $MMC/sunxi_sd_card_init.c $MMC/sunxi_sd_cid.c $MMC/sunxi_sd_csd.c $MMC/sunxi_h616_sdc0_platform.c $MMC/sunxi_h616_sdc0_pins.c $MMC/sunxi_mmc_clock.c $MMC/sunxi_mmc_module_clock.c $MMC/tests/h700_p3_sd_probe_test.c"
# shellcheck disable=SC2086
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$MMC" $SRC -o "$OUT/test-h700-p3-sd-probe"
"$OUT/test-h700-p3-sd-probe"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -fno-omit-frame-pointer -I"$MMC" $SRC -o "$OUT/test-h700-p3-sd-probe-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-p3-sd-probe-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi