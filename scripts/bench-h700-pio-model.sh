#!/bin/sh
# Host model for the PIO changes. CPU copy cost and command counts only; the SD
# bus is not modelled, so the MB/s here are not device throughput.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
cc -std=c11 -O2 -Wall -Wextra -Werror \
    "$ROOT/tools/bench-h700-pio-copy.c" -o "$OUT/bench-h700-pio-copy"
"$OUT/bench-h700-pio-copy"