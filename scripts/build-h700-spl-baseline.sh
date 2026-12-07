#!/usr/bin/env bash
# Reproducible baseline build of the pinned U-Boot SPL for audit.
#
# This builds the *upstream* anbernic_rg35xx_h700_defconfig SPL from the exact
# archive BaseOS pins. It produces an ELF and map for the audit tool only; no
# capsule, no boot0 container, no flashable image and no BaseOS handoff patch.
# The BaseOS overlay build needs generation inputs that are not in git; see
# docs/h700-spl-elf-audit-20261207.md.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=${1:-"$ROOT/build/spl-elf-audit"}
ARCHIVE=${UBOOT_ARCHIVE:-"$WORK/u-boot-v2026.10.tar.gz"}
URL=${UBOOT_URL:-"https://github.com/u-boot/u-boot/archive/refs/tags/v2026.10.tar.gz"}
PIN=f943a88389c8fd70a6b0d061a88267465e143c7ca6ea2b75837ab20f5b60c739

mkdir -p "$WORK"

if [ ! -f "$ARCHIVE" ]; then
    echo "fetching $URL"
    curl --fail --location --silent --show-error -o "$ARCHIVE.part" "$URL"
    mv "$ARCHIVE.part" "$ARCHIVE"
fi

echo "$PIN  $ARCHIVE" | sha256sum -c -

rm -rf "$WORK/u-boot-2026.10"
tar -xzf "$ARCHIVE" -C "$WORK"
cd "$WORK/u-boot-2026.10"

make anbernic_rg35xx_h700_defconfig
# Match the BaseOS SPL layout so the 0x2c000/0x34000 gates describe this build.
scripts/config --set-val SPL_BSS_START_ADDR 0x30000 \
               --set-val SPL_BSS_MAX_SIZE 0x4000 \
               --enable SPL_MMC_WRITE
make CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
make CROSS_COMPILE=aarch64-linux-gnu- -j"$(nproc)" spl/u-boot-spl

test -f spl/u-boot-spl
test -f spl/u-boot-spl.map
echo "built $(stat -c %s spl/u-boot-spl) bytes: $WORK/u-boot-2026.10/spl/u-boot-spl"
