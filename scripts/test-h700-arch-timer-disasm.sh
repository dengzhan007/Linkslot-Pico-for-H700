#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CC="${H700_CC:-clang}"
OBJDUMP="${LLVM_OBJDUMP:-llvm-objdump}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
for tool in "$CC" "$OBJDUMP"; do
    command -v "$tool" >/dev/null 2>&1 || { echo "missing required tool: $tool" >&2; exit 1; }
done
SRC="$ROOT/platform/h700/runtime/h700_arch_timer.c"
INC="$ROOT/platform/h700/runtime"
COMMON=(-std=c11 -O2 -ffreestanding -fno-builtin -fno-stack-protector -Wall -Wextra -Werror -I"$INC")
"$CC" --target=armv7a-none-eabi -mcpu=cortex-a53 -marm -mfpu=neon-vfpv4 -mfloat-abi=softfp "${COMMON[@]}" -c "$SRC" -o "$TMP/timer-a32.o"
"$CC" --target=aarch64-none-elf -mcpu=cortex-a53 -mgeneral-regs-only "${COMMON[@]}" -c "$SRC" -o "$TMP/timer-a64.o"
"$OBJDUMP" -d "$TMP/timer-a32.o" > "$TMP/timer-a32.dis"
"$OBJDUMP" -d "$TMP/timer-a64.o" > "$TMP/timer-a64.dis"
grep -Eiq 'mrrc[[:space:]]+p15.*c14' "$TMP/timer-a32.dis" || { echo "AArch32 CNTVCT MRRC read missing" >&2; exit 1; }
grep -Eiq 'mrc[[:space:]]+p15.*c14.*c0' "$TMP/timer-a32.dis" || { echo "AArch32 CNTFRQ MRC read missing" >&2; exit 1; }
grep -Eiq 'mrs[[:space:]].*cntvct_el0' "$TMP/timer-a64.dis" || { echo "AArch64 CNTVCT_EL0 read missing" >&2; exit 1; }
grep -Eiq 'mrs[[:space:]].*cntfrq_el0' "$TMP/timer-a64.dis" || { echo "AArch64 CNTFRQ_EL0 read missing" >&2; exit 1; }
echo "PASS: AArch32 read-only CNTVCT/CNTFRQ CP15 instructions"
echo "PASS: AArch64 read-only CNTVCT_EL0/CNTFRQ_EL0 instructions"
