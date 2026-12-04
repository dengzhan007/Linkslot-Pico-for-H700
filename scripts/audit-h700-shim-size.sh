#!/bin/sh
# P4 shim footprint audit.
#
# Links two variants of the code the shim needs at the BL33 loader base:
#   full     - payload contract + FAT16/32 + exFAT
#   fat32    - payload contract + FAT16/32, exFAT replaced by weak stubs
# (the boot partition is FAT32, so the shim does not need exFAT at all).
# Report mode always exits 0; --gate fails when the fat32 variant overflows.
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

compile() {
    $CC $CFLAGS $INCLUDES -c "$1" -o "$OUT/$2"
}

compile "$ROOT/platform/h700/boot/h700_shim_payload.c" shim.o
compile "$ROOT/platform/h700/boot/h700_shim_boot.c" boot.o
compile "$ROOT/platform/h700/boot/h700_shim_ab.c" ab.o
compile "$ROOT/platform/h700/storage/fat/fat_ro.c" fat_ro.o
compile "$ROOT/platform/h700/storage/fat/fat_exfat.c" fat_exfat.o
compile "$ROOT/platform/h700/boot/tests/h700_shim_noexfat_stubs.c" stubs.o
compile "$ROOT/platform/h700/boot/tests/h700_shim_size_audit.c" audit.o

# Prints: <used> <end-hex>
measure() {
    name=$1
    shift
    elf="$OUT/$name.elf"
    objs=""
    for obj in "$@"; do objs="$objs $OUT/$obj"; done
    $CC --target=arm-none-eabi -nostdlib -fuse-ld=lld \
        -Wl,-T,"$ROOT/platform/h700/boot/tests/h700_shim_size_audit.ld" \
        -Wl,--gc-sections -Wl,-e,h700_shim_size_audit -Wl,-u,h700_shim_size_audit \
        $objs -o "$elf"
    end_hex="$($NM "$elf" | awk '$3=="_end_audit"{print $1}')"
    [ -n "$end_hex" ] || { echo "error: _end_audit missing in $name" >&2; exit 2; }
    printf '%s %s\n' "$((0x$end_hex - 0x4a000000))" "$end_hex"
}

FULL="$(measure full shim.o boot.o ab.o fat_ro.o fat_exfat.o audit.o)"
FAT32="$(measure fat32 shim.o boot.o ab.o fat_ro.o stubs.o audit.o)"

BUDGET=$((0x4a008000 - 0x4a000000))
set -- $FULL;  FULL_USED=$1; FULL_END=$2
set -- $FAT32; FAT32_USED=$1; FAT32_END=$2

printf 'P4 shim (full, with exFAT):   %6d bytes of %d, end 0x%08x\n' "$FULL_USED" "$BUDGET" "$((0x$FULL_END))"
printf 'P4 shim (fat32-only variant): %6d bytes of %d, end 0x%08x\n' "$FAT32_USED" "$BUDGET" "$((0x$FAT32_END))"
printf 'exFAT removal saves %d bytes\n' "$((FULL_USED - FAT32_USED))"
if [ "$FAT32_USED" -gt "$BUDGET" ]; then
    printf 'fat32 variant is OVER BUDGET by %d bytes\n' "$((FAT32_USED - BUDGET))"
else
    printf 'fat32 variant margin: %d bytes\n' "$((BUDGET - FAT32_USED))"
fi
printf '{"full_used_bytes":%d,"fat32_used_bytes":%d,"budget_bytes":%d}\n' "$FULL_USED" "$FAT32_USED" "$BUDGET"

if [ "$GATE" = yes ] && [ "$FAT32_USED" -gt "$BUDGET" ]; then
    echo "error: P4 shim (fat32) does not fit the 32 KiB BL33 slot" >&2
    exit 1
fi
