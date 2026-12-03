#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-timer-irq-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
INC="-I$ROOT/platform/h700/runtime -I$ROOT/platform/h700/arch"
SRC="$ROOT/platform/h700/runtime/h700_arch_timer_deadline.c $ROOT/platform/h700/arch/h700_gicv2.c $ROOT/platform/h700/arch/h700_gicv2_dispatch.c $ROOT/platform/h700/arch/h700_ppi_profile.c"
TEST="$ROOT/platform/h700/runtime/tests/h700_timer_irq_integration_test.c"
cc -std=c11 -O2 -Wall -Wextra -Werror $INC $SRC "$TEST" -o "$OUT/test-h700-timer-irq"
"$OUT/test-h700-timer-irq"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer $INC $SRC "$TEST" \
    -o "$OUT/test-h700-timer-irq-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-timer-irq-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi