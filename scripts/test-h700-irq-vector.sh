#!/bin/sh
# Vector wiring checks: the AArch32 IRQ entry must exist, save/restore around
# the C bridge, and return through SPSR; the bridge itself runs the handler.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="${TMPDIR:-/tmp}/h700-irq-vector-$$"
CC="${H700_CC:-clang}"
NM="${H700_NM:-llvm-nm}"
OBJDUMP="${H700_OBJDUMP:-llvm-objdump}"
mkdir -p "$OUT"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM

cc -std=c11 -O2 -Wall -Wextra -Werror \
    -I"$ROOT/platform/h700/arch" \
    "$ROOT/platform/h700/arch/h700_irq_bridge.c" \
    "$ROOT/platform/h700/arch/tests/h700_irq_bridge_test.c" \
    -o "$OUT/test-h700-irq-bridge"
"$OUT/test-h700-irq-bridge"

$CC --target=arm-none-eabi -marm -c \
    "$ROOT/platform/h700/arch/h700_irq_entry.S" -o "$OUT/irq_entry.o"

$NM "$OUT/irq_entry.o" | grep -q ' T h700_irq_entry$' || {
    echo "error: h700_irq_entry is not exported" >&2
    $NM "$OUT/irq_entry.o" >&2
    exit 1
}

DISASM="$($OBJDUMP -dr "$OUT/irq_entry.o")"

printf '%s\n' "$DISASM" | grep -Eq 'subs[[:space:]]+pc, lr, #0' || {
    echo "error: IRQ entry does not return through SPSR" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}

# The call is unresolved in a relocatable object, so assert on the relocation.
printf '%s\n' "$DISASM" | grep -Eq 'R_ARM_(CALL|JUMP24|THM_CALL).*h700_irq_bridge_dispatch' || {
    echo "error: IRQ entry does not call the C bridge" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}

printf '%s\n' "$DISASM" | grep -Eiq '(push|stmdb)[[:space:]].*r0.*r1.*r2.*r3.*r12.*lr' || {
    echo "error: IRQ entry does not preserve caller-saved registers" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}

echo "PASS: AArch32 IRQ entry and bridge"