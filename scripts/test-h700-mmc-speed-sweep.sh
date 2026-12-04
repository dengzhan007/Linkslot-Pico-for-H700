#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
MMC="$ROOT/platform/h700/storage/mmc"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$MMC" \
    "$MMC/h700_mmc_speed_sweep.c" \
    "$MMC/tests/h700_mmc_speed_sweep_test.c" \
    -o "$OUT/test-h700-mmc-speed-sweep"
"$OUT/test-h700-mmc-speed-sweep"