#!/bin/sh
# VBAR contract: alignment validation on the host, real mcr/mrc on AArch32.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="${TMPDIR:-/tmp}/h700-vector-base-$$"
CC="${H700_CC:-clang}"
OBJDUMP="${H700_OBJDUMP:-llvm-objdump}"
mkdir -p "$OUT"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM

cc -std=c11 -O2 -Wall -Wextra -Werror -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_vector_base.c" \
    "$ROOT/platform/h700/arch/tests/h700_vector_base_test.c" \
    -o "$OUT/test-h700-vector-base"
"$OUT/test-h700-vector-base"

$CC --target=arm-none-eabi -marm -O2 -std=c11 -Wall -Wextra -Werror \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_vector_base.c" -o "$OUT/vector_base.o"

DISASM="$($OBJDUMP -d "$OUT/vector_base.o")"
printf '%s\n' "$DISASM" | grep -Eq 'mcr[[:space:]]+p15, #0x?0, r[0-9]+, c12, c0, #0x?0' || {
    echo "error: VBAR write is not an mcr p15 c12,c0,0" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}
printf '%s\n' "$DISASM" | grep -Eq 'mrc[[:space:]]+p15, #0x?0, r[0-9]+, c12, c0, #0x?0' || {
    echo "error: VBAR read is not an mrc p15 c12,c0,0" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}

echo "PASS: VBAR contract and AArch32 mcr/mrc"