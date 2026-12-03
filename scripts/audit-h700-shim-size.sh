#!/bin/sh
# P4 shim footprint audit.
#
# Links the code the shim needs (payload contract + read-only FAT stack) at the
# BL33 loader base and reports how much of the 32 KiB slot it consumes.
# Report mode always exits 0; --gate exits 1 when the image does not fit.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="${TMPDIR:-/tmp}/h700-shim-size-$$"
CC="${H700_CC:-clang}"
NM="${H700_NM:-llvm-nm}"
GATE=no
[ "${1:-}" = "--gate" ] && GATE=yes
mkdir -p "$OUT"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM

CFLAGS="--target=arm-none-eabi -marm -mcpu=cortex-a53 -mfloat-abi=soft -O2 \
-ffunction-sections -fdata-sections -std=c11 -ffreestanding -Wall -Wextra -Werror"
INCLUDES="-I$ROOT/platform/h700/boot -I$ROOT/platform/h700/storage/fat"

$CC $CFLAGS $INCLUDES -c "$ROOT/platform/h700/boot/h700_shim_payload.c" -o "$OUT/shim.o"
$CC $CFLAGS $INCLUDES -c "$ROOT/platform/h700/storage/fat/fat_ro.c" -o "$OUT/fat_ro.o"
$CC $CFLAGS $INCLUDES -c "$ROOT/platform/h700/storage/fat/fat_exfat.c" -o "$OUT/fat_exfat.o"
$CC $CFLAGS $INCLUDES -c "$ROOT/platform/h700/boot/tests/h700_shim_size_audit.c" -o "$OUT/audit.o"

$CC --target=arm-none-eabi -nostdlib -fuse-ld=lld \
    -Wl,-T,"$ROOT/platform/h700/boot/tests/h700_shim_size_audit.ld" \
    -Wl,--gc-sections -Wl,-e,h700_shim_size_audit -Wl,-u,h700_shim_size_audit \
    "$OUT/shim.o" "$OUT/fat_ro.o" "$OUT/fat_exfat.o" "$OUT/audit.o" -o "$OUT/audit.elf"

END_HEX="$($NM "$OUT/audit.elf" | awk '$3=="_end_audit"{print $1}')"
[ -n "$END_HEX" ] || { echo "error: _end_audit not found" >&2; exit 2; }
END=$((0x$END_HEX))
BASE=$((0x4a000000))
LIMIT=$((0x4a008000))
USED=$((END - BASE))
BUDGET=$((LIMIT - BASE))
printf 'P4 shim stack: %d bytes of %d (0x%x .. 0x%x)\n' "$USED" "$BUDGET" "$BASE" "$END"
if [ "$USED" -gt "$BUDGET" ]; then
    printf 'OVER BUDGET by %d bytes\n' "$((USED - BUDGET))"
else
    printf 'margin %d bytes\n' "$((BUDGET - USED))"
fi
printf '{"used_bytes":%d,"budget_bytes":%d,"end":"0x%x"}\n' "$USED" "$BUDGET" "$END"
if [ "$GATE" = yes ] && [ "$USED" -gt "$BUDGET" ]; then
    echo "error: P4 shim stack does not fit the 32 KiB BL33 slot" >&2
    exit 1
fi