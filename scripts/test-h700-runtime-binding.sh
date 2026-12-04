#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
RT="$ROOT/platform/h700/runtime"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$RT" \
    "$RT/h700_runtime_binding.c" "$RT/tests/h700_runtime_binding_test.c" \
    -o "$OUT/test-h700-runtime-binding"
"$OUT/test-h700-runtime-binding"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -fno-omit-frame-pointer -I"$RT" \
    "$RT/h700_runtime_binding.c" "$RT/tests/h700_runtime_binding_test.c" \
    -o "$OUT/test-h700-runtime-binding-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-runtime-binding-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi