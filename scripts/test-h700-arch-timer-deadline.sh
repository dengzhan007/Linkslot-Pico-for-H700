#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-timer-deadline-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
cc -std=c11 -O2 -Wall -Wextra -Werror \
    -I"$ROOT/platform/h700/runtime" \
    "$ROOT/platform/h700/runtime/h700_arch_timer_deadline.c" \
    "$ROOT/platform/h700/runtime/tests/arch_timer_deadline_host_test.c" \
    -o "$OUT/test-h700-timer-deadline"
"$OUT/test-h700-timer-deadline"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$ROOT/platform/h700/runtime" \
    "$ROOT/platform/h700/runtime/h700_arch_timer_deadline.c" \
    "$ROOT/platform/h700/runtime/tests/arch_timer_deadline_host_test.c" \
    -o "$OUT/test-h700-timer-deadline-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-timer-deadline-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi