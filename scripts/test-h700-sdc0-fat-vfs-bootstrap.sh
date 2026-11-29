#!/bin/sh
set -eux

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-sdc0-fat-vfs-bootstrap-$$"
trap 'sudo umount "$EXFAT_MOUNT" >/dev/null 2>&1 || true; rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"

EXFAT_IMAGE="$OUT/exfat-p7.img"
EXFAT_MOUNT="$OUT/exfat-mount"
mkdir -p "$EXFAT_MOUNT"
if ! command -v mkfs.exfat >/dev/null 2>&1; then
    echo "ERROR: mkfs.exfat is required (install exfatprogs)" >&2
    exit 1
fi
truncate -s $((7167 * 512)) "$EXFAT_IMAGE"
mkfs.exfat -L H700TEST "$EXFAT_IMAGE"
sudo mount -o loop "$EXFAT_IMAGE" "$EXFAT_MOUNT"
sudo mkdir -p "$EXFAT_MOUNT/GAMES/GBA" "$EXFAT_MOUNT/BIOS"
printf 'GAME' | sudo tee "$EXFAT_MOUNT/GAMES/GBA/TITLE.GBA" >/dev/null
printf 'BIOS' | sudo tee "$EXFAT_MOUNT/BIOS/gba_bios.bin" >/dev/null
sync
sudo umount "$EXFAT_MOUNT"

SOURCES="
$ROOT/platform/h700/storage/mmc/h700_fat_vfs_backend.c
$ROOT/platform/h700/storage/mmc/h700_sunxi_mmc_fat.c
$ROOT/platform/h700/storage/mmc/h700_sunxi_mmc_block_device.c
$ROOT/platform/h700/storage/mmc/h700_sunxi_sdc0_readonly_scan.c
$ROOT/platform/h700/storage/mmc/sunxi_h616_sdc0_pins.c
$ROOT/platform/h700/storage/mmc/sunxi_h616_sdc0_platform.c
$ROOT/platform/h700/storage/mmc/sunxi_mmc_clock.c
$ROOT/platform/h700/storage/mmc/sunxi_mmc_module_clock.c
$ROOT/platform/h700/storage/mmc/sunxi_mmc_pio_read.c
$ROOT/platform/h700/storage/mmc/sunxi_sd_card_init.c
$ROOT/platform/h700/storage/mmc/sunxi_sd_csd.c
$ROOT/platform/h700/storage/gpt/h700_gpt_readonly.c
$ROOT/platform/h700/storage/fat/fat_ro.c
$ROOT/platform/h700/storage/fat/fat_exfat.c
$ROOT/platform/h700/storage/mmc/tests/h700_sdc0_fat_vfs_bootstrap_test.c
"

build_variant()
{
    variant="$1"
    if [ "$variant" = "sanitized" ]; then
        flags="-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer"
    else
        flags="-O2"
    fi

    object_dir="$OUT/$variant"
    mkdir -p "$object_dir"
    objects=""

    # Compile each C translation unit separately. Keep the object list explicit
    # at link time instead of relying on a flattened source-list expansion.
    for source in $SOURCES; do
        filename="${source##*/}"
        object="$object_dir/${filename%.c}.o"
        # shellcheck disable=SC2086
        cc -std=c11 $flags -Wall -Wextra -Werror \
            -I"$ROOT/platform/h700/runtime/include" \
            -I"$ROOT/platform/h700/storage/mmc" \
            -I"$ROOT/platform/h700/storage/gpt" \
            -I"$ROOT/platform/h700/storage/fat" \
            -c "$source" -o "$object"
        objects="$objects $object"
    done

    # Verify the two formerly unresolved dependencies are exported from their
    # dedicated objects before attempting the final executable link.
    nm -g "$object_dir/h700_sunxi_sdc0_readonly_scan.o" |
        grep -Eq '[[:space:]]T[[:space:]]h700_sunxi_sdc0_scan_primary_gpt$'
    nm -g "$object_dir/h700_gpt_readonly.o" |
        grep -Eq '[[:space:]]T[[:space:]]h700_gpt_find_unique_name$'

    printf 'Link objects (%s):\n%s\n' "$variant" "$objects"
    # Pass every required object explicitly; no wildcard or positional-list expansion.
    # shellcheck disable=SC2086
    cc $flags \
        "$object_dir/h700_fat_vfs_backend.o" \
        "$object_dir/h700_sunxi_mmc_fat.o" \
        "$object_dir/h700_sunxi_mmc_block_device.o" \
        "$object_dir/h700_sunxi_sdc0_readonly_scan.o" \
        "$object_dir/sunxi_h616_sdc0_pins.o" \
        "$object_dir/sunxi_h616_sdc0_platform.o" \
        "$object_dir/sunxi_mmc_clock.o" \
        "$object_dir/sunxi_mmc_module_clock.o" \
        "$object_dir/sunxi_mmc_pio_read.o" \
        "$object_dir/sunxi_sd_card_init.o" \
        "$object_dir/sunxi_sd_csd.o" \
        "$object_dir/h700_gpt_readonly.o" \
        "$object_dir/fat_ro.o" \
        "$object_dir/fat_exfat.o" \
        "$object_dir/h700_sdc0_fat_vfs_bootstrap_test.o" \
        -o "$object_dir/test-h700-sdc0-fat-vfs-bootstrap"
}

build_variant plain
"$OUT/plain/test-h700-sdc0-fat-vfs-bootstrap"
"$OUT/plain/test-h700-sdc0-fat-vfs-bootstrap" "$EXFAT_IMAGE"

if build_variant sanitized; then
    ASAN_OPTIONS=detect_leaks=0 \
        "$OUT/sanitized/test-h700-sdc0-fat-vfs-bootstrap"
    ASAN_OPTIONS=detect_leaks=0 \
        "$OUT/sanitized/test-h700-sdc0-fat-vfs-bootstrap" "$EXFAT_IMAGE"
else
    echo "SKIP: sanitized build unavailable"
fi
