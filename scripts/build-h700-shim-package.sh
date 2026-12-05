#!/bin/sh
# Build one P4 package from an ELF: objcopy -> container -> loader check.
#
# Usage: build-h700-shim-package.sh --elf FILE --load 0xADDR --entry 0xADDR
#                                   --out DIR [--window BYTES]
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
CC="${H700_CC:-clang}"
OBJCOPY="${H700_OBJCOPY:-llvm-objcopy}"
PWSH="${H700_PWSH:-pwsh}"
ELF=""; LOAD=""; ENTRY=""; OUT=""; WINDOW="0x1000"; PART_LBA=""; PART_SECTORS=""
while [ $# -gt 0 ]; do
    case "$1" in
        --elf) ELF="$2"; shift 2 ;;
        --load) LOAD="$2"; shift 2 ;;
        --entry) ENTRY="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        --window) WINDOW="$2"; shift 2 ;;
        --partition-lba) PART_LBA="$2"; shift 2 ;;
        --partition-sectors) PART_SECTORS="$2"; shift 2 ;;
        *) echo "error: unknown argument $1" >&2; exit 2 ;;
    esac
done
[ -n "$ELF" ] && [ -n "$LOAD" ] && [ -n "$ENTRY" ] && [ -n "$OUT" ] || {
    echo "usage: $0 --elf FILE --load 0xADDR --entry 0xADDR --out DIR [--window BYTES]" >&2
    exit 2
}
command -v "$PWSH" >/dev/null 2>&1 || { echo "error: $PWSH not found" >&2; exit 2; }
mkdir -p "$OUT"

# The shim and the packer share one definition of where the payload lives.
# Refuse to package when the caller's declared geometry disagrees with it.
$CC -std=c11 -O2 -Wall -Wextra -Werror -I"$ROOT/platform/h700/boot" \
    "$ROOT/platform/h700/boot/tests/h700_shim_layout_check.c" \
    -o "$OUT/check-layout"
LAYOUT="$("$OUT/check-layout")"
LAYOUT_LBA=${LAYOUT%% *}
LAYOUT_SECTORS=${LAYOUT##* }
if [ -n "$PART_LBA" ] && [ "$PART_LBA" != "$LAYOUT_LBA" ]; then
    echo "error: partition LBA $PART_LBA disagrees with the shim layout $LAYOUT_LBA" >&2
    exit 1
fi
if [ -n "$PART_SECTORS" ] && [ "$PART_SECTORS" != "$LAYOUT_SECTORS" ]; then
    echo "error: partition sectors $PART_SECTORS disagrees with the shim layout $LAYOUT_SECTORS" >&2
    exit 1
fi

$OBJCOPY -O binary "$ELF" "$OUT/payload.bin"
"$PWSH" -NoProfile -File "$ROOT/tools/make-h700-shim-payload.ps1" \
    -InputPath "$OUT/payload.bin" -OutputPath "$OUT/package.bin" \
    -LoadAddress "$LOAD" -EntryAddress "$ENTRY" -Force >/dev/null

$CC -std=c11 -O2 -Wall -Wextra -Werror -I"$ROOT/platform/h700/boot" \
    "$ROOT/platform/h700/boot/h700_shim_payload.c" \
    "$ROOT/platform/h700/boot/tests/h700_shim_container_check.c" \
    -o "$OUT/check-container"
"$OUT/check-container" "$OUT/package.bin" "$LOAD" "$WINDOW"

PAYLOAD=$(wc -c < "$OUT/payload.bin" | tr -d ' ')
PACKAGE=$(wc -c < "$OUT/package.bin" | tr -d ' ')
printf '{"package_bytes":%d,"payload_bytes":%d,"load":"%s","entry":"%s","boot_partition_lba":%s,"boot_partition_sectors":%s}\n' \
    "$PACKAGE" "$PAYLOAD" "$LOAD" "$ENTRY" "$LAYOUT_LBA" "$LAYOUT_SECTORS"