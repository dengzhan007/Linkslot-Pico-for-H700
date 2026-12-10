#!/bin/sh
# Build the standalone P4 shim image (vectors + CRT0 + UART + load path).
#
# Usage: build-h700-shim-image.sh [--out DIR] [--demo | --b-demo | --sd | --payload | --bl33]
#   --demo    links the synthetic payload source (P4 load path demo)
#   --b-demo  links the B-stage demo main (Timer + GICv2 integration)
#   --bl33    the same SD shim in the deployed BL33 slot layout (+0 branch,
#             zero vendor header window, vectors at +0x1000, 512-byte padded)
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT=""
VARIANT="entry"
while [ $# -gt 0 ]; do
    case "$1" in
        --out) OUT="$2"; shift 2 ;;
        --demo) VARIANT="demo"; shift ;;
        --b-demo) VARIANT="b-demo"; shift ;;
        --sd) VARIANT="sd"; shift ;;
        --bl33) VARIANT="bl33"; shift ;;
        --payload) VARIANT="payload"; shift ;;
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

# CMD18 stays an experiment: the default is the CMD17 path already proven on
# the board, and multi-block only comes back through an explicit opt-in.
if [ -n "${SHIM_FAT_MULTIBLOCK_SECTORS:-}" ]; then
    CFLAGS="$CFLAGS -DSHIM_FAT_MULTIBLOCK_SECTORS=$SHIM_FAT_MULTIBLOCK_SECTORS"
fi
# The deployed BL33 slot build excludes the bench-only observations so the
# 32 KiB extent keeps its margin; bench builds stay available elsewhere.
if [ "$VARIANT" = "bl33" ]; then
    # The deployed 32 KiB product is size-constrained: optimize every C
    # translation unit for size and allow LTO across the common shim code.
    # Bench/demo variants retain their normal debug-friendly optimization.
    CFLAGS="$CFLAGS -Oz -flto -DSHIM_MINIMAL_BL33=1"
fi
INC="-I$ROOT/platform/h700 -I$ROOT/platform/h700/boot -I$ROOT/platform/h700/runtime -I$ROOT/platform/h700/arch"

$CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_shim_start.S" -o "$OUT/start.o"
$CC $CFLAGS $INC -c "$ROOT/platform/h700/uart0_inherited.c" -o "$OUT/uart.o"

if [ "$VARIANT" = "payload" ]; then
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_payload_demo_main.c" -o "$OUT/main.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_payload_wdt.c" -o "$OUT/payload_wdt.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_service.c" -o "$OUT/service.o"
    OBJECTS="$OUT/start.o $OUT/main.o $OUT/payload_wdt.o $OUT/service.o $OUT/uart.o"
elif [ "$VARIANT" = "b-demo" ]; then
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_b_demo_main.c" -o "$OUT/main.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/runtime/h700_arch_timer_deadline.c" -o "$OUT/timer.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/arch/h700_gicv2.c" -o "$OUT/gic.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/arch/h700_gicv2_dispatch.c" -o "$OUT/dispatch.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/arch/h700_p2_mmu_cache.c" -o "$OUT/mmu.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/arch/h700_ppi_profile.c" -o "$OUT/ppi.o"
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_arm_divmod.S" -o "$OUT/divmod.o"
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
    if [ "$VARIANT" = "sd" ] || [ "$VARIANT" = "bl33" ]; then
        # Real board backend: SDC0 identify inside the shim image. The SD
        # sources need their own include dir and the freestanding memory
        # primitives the LK link also uses.
        # The SD sources include <string.h>; the repository ships a freestanding
        # one next to the GPT tests. No LK reference headers are on this path.
        SDFLAGS="$CFLAGS -Oz -flto"
        SDINC="-I$ROOT/platform/h700/storage/mmc -I$ROOT/platform/h700/storage/gpt -I$ROOT/platform/h700/storage/fat -I$ROOT/platform/h700/storage/gpt/tests/freestanding_include"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/boot/shim/h700_shim_sd_backend.c" -o "$OUT/sd_backend.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/sunxi_sd_card_init.c" -o "$OUT/sd_init.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/sunxi_sd_cid.c" -o "$OUT/sd_cid.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/sunxi_sd_csd.c" -o "$OUT/sd_csd.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/sunxi_h616_sdc0_platform.c" -o "$OUT/sd_platform.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/sunxi_h616_sdc0_pins.c" -o "$OUT/sd_pins.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/sunxi_mmc_clock.c" -o "$OUT/sd_clock.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/sunxi_mmc_module_clock.c" -o "$OUT/sd_module_clock.o"
        # The compiler lowers struct copies to __aeabi_memcpy/__aeabi_memclr.
        # With -nostdlib those must be provided here or the copy silently does
        # nothing on the target (that is what broke fat_opendir on silicon).
        # Keep ABI helper definitions in a native object: LTO may otherwise
        # internalize/drop symbols referenced only by compiler-generated calls.
        $CC $CFLAGS -fno-lto $INC $SDINC -c "$ROOT/platform/h700/boot/shim/h700_shim_runtime.c" -o "$OUT/sd_runtime.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/runtime/h700_freestanding_mem.c" -o "$OUT/sd_mem.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/boot/shim/h700_shim_memcmp.c" -o "$OUT/sd_memcmp.o"
        # 64-bit division in the CNTPCT millisecond conversion needs the same
        # compiler-rt helper the b-demo variant already ships.
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/boot/shim/h700_arm_divmod.S" -o "$OUT/sd_divmod.o"
        # GPT + FAT + PIO read: the shim reads its payload from the card.
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/h700_sunxi_mmc_block_device.c" -o "$OUT/sd_block.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/h700_sunxi_mmc_fat.c" -o "$OUT/sd_fat_glue.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/mmc/sunxi_mmc_pio_read.c" -o "$OUT/sd_pio.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/storage/fat/fat_ro.c" -o "$OUT/sd_fat_ro.o"
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/boot/h700_shim_fat_source.c" -o "$OUT/sd_shim_fat.o"
        # FAT32-only: the shim image does not carry exFAT, so the exFAT entry
        # points are stubbed the same way the host tests stub them.
        $CC $SDFLAGS $INC $SDINC -c "$ROOT/platform/h700/boot/tests/h700_shim_noexfat_stubs.c" -o "$OUT/sd_noexfat.o"
        OBJECTS="$OBJECTS $OUT/sd_backend.o $OUT/sd_init.o $OUT/sd_cid.o $OUT/sd_csd.o $OUT/sd_platform.o $OUT/sd_pins.o $OUT/sd_clock.o $OUT/sd_module_clock.o $OUT/sd_runtime.o $OUT/sd_mem.o $OUT/sd_memcmp.o $OUT/sd_divmod.o $OUT/sd_block.o $OUT/sd_fat_glue.o $OUT/sd_pio.o $OUT/sd_fat_ro.o $OUT/sd_shim_fat.o $OUT/sd_noexfat.o"
    fi
fi

if [ "$VARIANT" = "bl33" ]; then
    $CC $CFLAGS $INC -c "$ROOT/platform/h700/boot/shim/h700_shim_bl33_entry.S" -o "$OUT/bl33_entry.o"
    OBJECTS="$OUT/bl33_entry.o $OBJECTS"
fi
# The bl33 variant is the same shim content in the deployed slot layout:
# a branch at +0, the vendor header window left zero, vectors at +0x1000.
case "$VARIANT" in
    payload) LINKER_LD=h700_payload_image.ld; LINKER_ENTRY=h700_shim_vectors ;;
    bl33)    LINKER_LD=h700_shim_bl33_image.ld; LINKER_ENTRY=h700_shim_bl33_entry ;;
    *)       LINKER_LD=h700_shim_image.ld; LINKER_ENTRY=h700_shim_vectors ;;
esac

$CC --target=arm-none-eabi -nostdlib -fuse-ld=lld \
    -Wl,-Map,"$OUT/shim.map" \
    -Wl,-T,"$ROOT/platform/h700/boot/shim/$LINKER_LD" \
    -Wl,--gc-sections -Wl,--icf=all -flto -Wl,--noinhibit-exec -Wl,-e,"$LINKER_ENTRY" \
    $OBJECTS -o "$OUT/shim.elf"

# Fail the build on undefined symbols: --noinhibit-exec otherwise lets a
# missing runtime helper reach the image and only show up on the target.
UNDEF="$($NM -u "$OUT/shim.elf" | awk '{print $2}' | grep -v '^$' || true)"
if [ -n "$UNDEF" ]; then
    echo "error: undefined symbols in the shim image:" >&2
    echo "$UNDEF" >&2
    exit 1
fi

$OBJCOPY -O binary "$OUT/shim.elf" "$OUT/shim.bin"

if [ "$VARIANT" = "bl33" ]; then
    # Occupy the whole 32 KiB loader extent: the deployed slot is sized for it
    # and a short image leaves the rest to whatever the packager fills in.
    python3 - "$OUT/shim.bin" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
raw = p.read_bytes()
assert len(raw) <= 0x8000, len(raw)
p.write_bytes(raw + b"\0" * (0x8000 - len(raw)))
print("bl33 image padded to %d bytes" % p.stat().st_size)
PY
fi

if [ "$VARIANT" = "payload" ]; then EXPECT_ENTRY=0x50000000; else EXPECT_ENTRY=0x4a000000; fi
$READELF -h "$OUT/shim.elf" | grep -qi "Entry point address: *$EXPECT_ENTRY" || {
    echo "error: entry point is not $EXPECT_ENTRY ()" >&2
    $READELF -h "$OUT/shim.elf" >&2
    exit 1
}

END_HEX="$($NM "$OUT/shim.elf" | awk '$3=="_end"{print $1}')"
[ -n "$END_HEX" ] || { echo "error: _end not found" >&2; exit 2; }
END=$((0x$END_HEX))
# The payload variant lives in the 2 MiB shim window, not the 32 KiB slot.
if [ "$VARIANT" = "payload" ]; then
    USED=$((END - 0x50000000))
    BUDGET=$((0x50200000 - 0x50000000))
else
    USED=$((END - 0x4a000000))
    BUDGET=$((0x4a008000 - 0x4a000000))
fi
RAW_BYTES=$(wc -c < "$OUT/shim.bin" | tr -d ' ')

if [ "$VARIANT" = "sd" ] && [ -f "$OUT/shim.map" ]; then
    echo "--- largest inputs (sd) ---"
    awk '/^ \./{obj=$0} /^ +0x[0-9a-f]+ +0x[0-9a-f]+/{ }' "$OUT/shim.map" >/dev/null 2>&1 || true
    grep -oE '0x[0-9a-f]{4,} +[A-Za-z0-9_.-]+\.o' "$OUT/shim.map" | sort -k1 -r | head -8 || true
fi
printf 'P4 shim image (%s): _end=0x%x, slot use %d of %d bytes, raw %d bytes
' \
    "$VARIANT" "$END" "$USED" "$BUDGET" "$RAW_BYTES"
printf '{"variant":"%s","entry":"%s","used_bytes":%d,"budget_bytes":%d,"raw_bytes":%d,"out":"%s"}
' \
    "$VARIANT" "$EXPECT_ENTRY" "$USED" "$BUDGET" "$RAW_BYTES" "$OUT"

if [ "$USED" -gt "$BUDGET" ]; then
    echo "error: image does not fit its window ($VARIANT)" >&2
    exit 1
fi
