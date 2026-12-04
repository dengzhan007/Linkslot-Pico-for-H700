#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
BOOT="$ROOT/platform/h700/boot"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" \
    "$BOOT/h700_shim_installer.c" "$BOOT/h700_shim_ab.c" \
    "$BOOT/tests/h700_shim_installer_test.c" \
    -o "$OUT/test-h700-shim-installer"
"$OUT/test-h700-shim-installer"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -fno-omit-frame-pointer -I"$BOOT" \
    "$BOOT/h700_shim_installer.c" "$BOOT/h700_shim_ab.c" \
    "$BOOT/tests/h700_shim_installer_test.c" \
    -o "$OUT/test-h700-shim-installer-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-shim-installer-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi
# End-to-end through the real read/write FAT layer.
FAT="$ROOT/platform/h700/storage/fat"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" -I"$FAT" \
    "$BOOT/h700_shim_install_fat.c" "$BOOT/h700_shim_installer.c" "$BOOT/h700_shim_ab.c" \
    "$BOOT/h700_update_flow.c" "$BOOT/h700_update_pkg.c" "$BOOT/h700_sha256.c" \
    "$FAT/fat_ro.c" "$FAT/fat_wr.c" "$FAT/fat_exfat.c" \
    "$BOOT/tests/h700_shim_install_fat_test.c" \
    -o "$OUT/test-h700-shim-install-fat"
"$OUT/test-h700-shim-install-fat"
# Payload-side flow: package -> verify -> install -> reboot.
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" \
    "$BOOT/h700_update_flow.c" "$BOOT/h700_update_pkg.c" "$BOOT/h700_sha256.c" \
    "$BOOT/h700_shim_installer.c" "$BOOT/h700_shim_ab.c" \
    "$BOOT/tests/h700_update_flow_test.c" \
    -o "$OUT/test-h700-update-flow"
"$OUT/test-h700-update-flow"
# Result screen and its persisted marker.
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$BOOT" \
    "$BOOT/h700_update_result.c" "$BOOT/h700_update_flow.c" "$BOOT/h700_update_pkg.c" \
    "$BOOT/h700_sha256.c" "$BOOT/h700_shim_installer.c" "$BOOT/h700_shim_ab.c" \
    "$BOOT/tests/h700_update_result_test.c" \
    -o "$OUT/test-h700-update-result"
"$OUT/test-h700-update-result"
