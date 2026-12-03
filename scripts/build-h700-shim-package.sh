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
ELF=""; LOAD=""; ENTRY=""; OUT=""; WINDOW="0x1000"
while [ $# -gt 0 ]; do
    case "$1" in
        --elf) ELF="$2"; shift 2 ;;
        --load) LOAD="$2"; shift 2 ;;
        --entry) ENTRY="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        --window) WINDOW="$2"; shift 2 ;;
        *) echo "error: unknown argument $1" >&2; exit 2 ;;
    esac
done
[ -n "$ELF" ] && [ -n "$LOAD" ] && [ -n "$ENTRY" ] && [ -n "$OUT" ] || {
    echo "usage: $0 --elf FILE --load 0xADDR --entry 0xADDR --out DIR [--window BYTES]" >&2
    exit 2
}
command -v "$PWSH" >/dev/null 2>&1 || { echo "error: $PWSH not found" >&2; exit 2; }
mkdir -p "$OUT"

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
printf '{"package_bytes":%d,"payload_bytes":%d,"load":"%s","entry":"%s"}\n' \
    "$PACKAGE" "$PAYLOAD" "$LOAD" "$ENTRY"