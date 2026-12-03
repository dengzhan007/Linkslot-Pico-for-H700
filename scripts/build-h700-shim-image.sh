#!/bin/sh
# Build the standalone P4 shim image (vectors + CRT0 + UART + load path).
#
# The image must start at 0x4a000000 (BL31 ERET target) and its _end,
# including the 4 KiB stack, must stay inside the 32 KiB BL33 slot.
# Usage: build-h700-shim-image.sh [--out DIR] [--demo]
#   --demo links the synthetic payload source used by the Unicorn model.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT=""
DEMO=no
while [ $# -gt 0 ]; do
    case "$1" in
        --out) OUT="$2"; shift 2 ;;
        --demo) DEMO=yes; shift ;;
        *) echo "error: unknown argument $1" >&2; exit 2 ;;
    esac
done
if [ -z "$OUT" ]; then
    OUT="${TMPDIR:-/tmp}/h700-shim-image-$$"
    CLEAN_TARGET="$OUT"
else
    CLEAN_TARGET=""
fi
CC="${H700_CC:-clang}"
NM="${H700_NM:-llvm-nm}"
READELF="${H700_READELF:-llvm-readelf}"
OBJCOPY="${H700_OBJCOPY:-llvm-objcopy}"
mkdir -p "$OUT"
trap '[ -z "$CLEAN_TARGET" ] || rm -rf "$CLEAN_TARGET"' EXIT HUP INT TERM

# The inherited-state UART writer is inert unless this opt-in is defined.
CFLAGS="--target=arm-none-eabi -marm -mcpu=cortex-a53 -mfloat-abi=soft -O2 \
-ffunction-sections -fdata-sections -fno-unwind-tables -std=c11 -ffreestanding \
-DH700_UART0_DEBUG_ENABLE=1 -Wall -Wextra -Werror"

$CC $CFLAGS -I"$ROOT/platform/h700" -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/shim/h700_shim_start.S" -o "$OUT/start.o"
$CC $CFLAGS -I"$ROOT/platform/h700" -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/shim/h700_shim_main.c" -o "$OUT/main.o"
$CC $CFLAGS -I"$ROOT/platform/h700" -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_shim_payload.c" -o "$OUT/payload.o"
$CC $CFLAGS -I"$ROOT/platform/h700" -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_shim_boot.c" -o "$OUT/boot.o"
$CC $CFLAGS -I"$ROOT/platform/h700" \
    -c "$ROOT/platform/h700/uart0_inherited.c" -o "$OUT/uart.o"

OBJECTS="$OUT/start.o $OUT/main.o $OUT/payload.o $OUT/boot.o $OUT/uart.o"
if [ "$DEMO" = yes ]; then
    $CC $CFLAGS -I"$ROOT/platform/h700" -I"$ROOT/platform/h700/boot" \
        -c "$ROOT/platform/h700/boot/shim/h700_shim_demo_source.c" -o "$OUT/demo.o"
    OBJECTS="$OBJECTS $OUT/demo.o"
fi

$CC --target=arm-none-eabi -nostdlib -fuse-ld=lld \
    -Wl,-T,"$ROOT/platform/h700/boot/shim/h700_shim_image.ld" \
    -Wl,--gc-sections -Wl,-e,h700_shim_vectors \
    $OBJECTS -o "$OUT/shim.elf"

$OBJCOPY -O binary "$OUT/shim.elf" "$OUT/shim.bin"

$READELF -h "$OUT/shim.elf" | grep -qi 'Entry point address: *0x4a000000' || {
    echo "error: shim entry point is not 0x4a000000" >&2
    $READELF -h "$OUT/shim.elf" >&2
    exit 1
}

END_HEX="$($NM "$OUT/shim.elf" | awk '$3=="_end"{print $1}')"
[ -n "$END_HEX" ] || { echo "error: _end not found" >&2; exit 2; }
END=$((0x$END_HEX))
USED=$((END - 0x4a000000))
BUDGET=$((0x4a008000 - 0x4a000000))
RAW_BYTES=$(wc -c < "$OUT/shim.bin" | tr -d ' ')

printf 'P4 shim image (%s): _end=0x%x, slot use %d of %d bytes, raw %d bytes\n' \
    "$DEMO" "$END" "$USED" "$BUDGET" "$RAW_BYTES"
printf '{"variant":"%s","entry":"0x4a000000","used_bytes":%d,"budget_bytes":%d,"raw_bytes":%d,"out":"%s"}\n' \
    "$DEMO" "$USED" "$BUDGET" "$RAW_BYTES" "$OUT"

if [ "$USED" -gt "$BUDGET" ]; then
    echo "error: P4 shim image does not fit the 32 KiB BL33 slot" >&2
    exit 1
fi