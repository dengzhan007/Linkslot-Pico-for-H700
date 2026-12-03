#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-fault-uart-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
INC="-I$ROOT/platform/h700 -I$ROOT/platform/h700/runtime -I$ROOT/platform/h700/arch"
DEFS="-DH700_UART0_DEBUG_ENABLE=1 -DH700_UART0_HOST_TEST=1"
SRC="$ROOT/platform/h700/runtime/h700_fault_uart.c $ROOT/platform/h700/arch/h700_fault_bridge.c $ROOT/platform/h700/arch/h700_fault_report.c $ROOT/platform/h700/uart0_inherited.c"
TEST="$ROOT/platform/h700/runtime/tests/h700_fault_uart_test.c"
cc -std=c11 -O2 -Wall -Wextra -Werror $DEFS $INC $SRC "$TEST" -o "$OUT/test-h700-fault-uart"
"$OUT/test-h700-fault-uart"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer $DEFS $INC $SRC "$TEST" \
    -o "$OUT/test-h700-fault-uart-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-fault-uart-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi