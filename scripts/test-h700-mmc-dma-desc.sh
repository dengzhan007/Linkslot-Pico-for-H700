#!/bin/sh
set -eu

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-mmc-dma-desc-test-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"

CC=cc
"$CC" -std=c11 -Wall -Wextra -Werror \
    -I"$ROOT/platform/h700/storage/mmc" \
    "$ROOT/platform/h700/storage/mmc/tests/h700_mmc_dma_desc_test.c" \
    -o "$OUT/test-h700-mmc-dma-desc"

"$OUT/test-h700-mmc-dma-desc"
