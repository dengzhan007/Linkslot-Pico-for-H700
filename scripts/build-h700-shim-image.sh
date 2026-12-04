#!/bin/sh
# Build the standalone P4 shim image (vectors + CRT0 + UART + load path).
#
# Usage: build-h700-shim-image.sh [--out DIR] [--demo | --b-demo]
#   --demo    links the synthetic payload source (P4 load path demo)
#   --b-demo  links the B-stage demo main (Timer + GICv2 integration)
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT=""
VARIANT="entry"
while [ $# -gt 0 ]; do
    case "$1" in
        --out) OUT="$2"; shift 2 ;;
        --demo) VARIANT="demo"; shift ;;
        --b-demo) VARIANT="b-demo"; shift ;;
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

CFLAGS="--target=arm-none-eabi -marm -mcpu=cortex-a53 -mfloat-abi=soft -O2 \
-ffunction-sections -fdata-sections -fno-unwind-tables -std=c11 -ffreestanding \
-DH700_UART0_DEBUG_ENABLE=1 -Wall -Wextra -Werror"
INC="-I$ROOT/platform/h700 -I$ROOT/platform/h700/boot -I$ROOT/platform/h700/runtime -I$ROOT/platform/h700/arch"

$CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_shim_start.S" -o "$OUT/start.o"
$CC $CFLAGS $INC -c "$ROOT/platform/h700/uart0_inherited.c" -o "$OUT/uart.o"

if [ "$VARIANT" = "b-demo" ]; then
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_b_demo_main.c" -o "$OUT/main.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/runtime/h700_arch_timer_deadline.c" -o "$OUT/timer.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/arch/h700_gicv2.c" -o "$OUT/gic.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/arch/h700_gicv2_dispatch.c" -o "$OUT/dispatch.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/arch/h700_p2_mmu_cache.c" -o "$OUT/mmu.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/arch/h700_ppi_profile.c" -o "$OUT/ppi.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_demo_divmod.S" -o "$OUT/divmod.o"
    OBJECTS="$OUT/start.o $OUT/main.o $OUT/timer.o $OUT/gic.o $OUT/dispatch.o $OUT/mmu.o $OUT/ppi.o $OUT/divmod.o $OUT/uart.o"
else
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_shim_main.c" -o "$OUT/main.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/h700_shim_payload.c" -o "$OUT/payload.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/h700_shim_boot.c" -o "$OUT/boot.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/h700_shim_ab.c" -o "$OUT/ab.o"
    OBJECTS="$OUT/start.o $OUT/main.o $OUT/payload.o $OUT/boot.o $OUT/ab.o $OUT/uart.o"
    if [ "$VARIANT" = "demo" ]; then
        $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_shim_demo_source.c" -o "$OUT/demo.o"
        OBJECTS="$OBJECTS $OUT/demo.o"
    fi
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
    "$VARIANT" "$END" "$USED" "$BUDGET" "$RAW_BYTES"
printf '{"variant":"%s","entry":"0x4a000000","used_bytes":%d,"budget_bytes":%d,"raw_bytes":%d,"out":"%s"}\n' \
    "$VARIANT" "$USED" "$BUDGET" "$RAW_BYTES" "$OUT"

if [ "$USED" -gt "$BUDGET" ]; then
    echo "error: image does not fit the 32 KiB BL33 slot" >&2
    exit 1
fi
