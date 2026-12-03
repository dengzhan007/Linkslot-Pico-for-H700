#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-gicv2-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
INC="-I$ROOT/platform/h700/arch"
cc -std=c11 -O2 -Wall -Wextra -Werror $INC \
    "$ROOT/platform/h700/arch/h700_gicv2.c" \
    "$ROOT/platform/h700/arch/tests/h700_gicv2_test.c" \
    -o "$OUT/test-h700-gicv2"
"$OUT/test-h700-gicv2"
cc -std=c11 -O2 -Wall -Wextra -Werror $INC \
    "$ROOT/platform/h700/arch/h700_gicv2.c" \
    "$ROOT/platform/h700/arch/h700_gicv2_dispatch.c" \
    "$ROOT/platform/h700/arch/tests/h700_gicv2_dispatch_test.c" \
    -o "$OUT/test-h700-gicv2-dispatch"
"$OUT/test-h700-gicv2-dispatch"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer $INC \
    "$ROOT/platform/h700/arch/h700_gicv2.c" \
    "$ROOT/platform/h700/arch/h700_gicv2_dispatch.c" \
    "$ROOT/platform/h700/arch/tests/h700_gicv2_dispatch_test.c" \
    -o "$OUT/test-h700-gicv2-dispatch-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-gicv2-dispatch-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi