#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="/tmp/h700-ppi-profile-$$"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
mkdir -p "$OUT"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_ppi_profile.c" \
    "$ROOT/platform/h700/arch/tests/h700_ppi_profile_test.c" \
    -o "$OUT/test-h700-ppi-profile"
"$OUT/test-h700-ppi-profile"
if cc -std=c11 -O1 -g -Wall -Wextra -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_ppi_profile.c" \
    "$ROOT/platform/h700/arch/tests/h700_ppi_profile_test.c" \
    -o "$OUT/test-h700-ppi-profile-sanitized" >/dev/null 2>&1; then
    ASAN_OPTIONS=detect_leaks=0 "$OUT/test-h700-ppi-profile-sanitized"
else
    echo "SKIP: compiler does not provide AddressSanitizer/UndefinedBehaviorSanitizer"
fi