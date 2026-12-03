#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-fault-report-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
cc -std=c11 -O2 -Wall -Wextra -Werror \
    -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_fault_report.c" \
    "$ROOT/platform/h700/arch/tests/h700_fault_report_test.c" \
    -o "$OUT/test-h700-fault-report"
"$OUT/test-h700-fault-report"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_fault_report.c" \
    "$ROOT/platform/h700/arch/tests/h700_fault_report_test.c" \
    -o "$OUT/test-h700-fault-report-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-fault-report-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi