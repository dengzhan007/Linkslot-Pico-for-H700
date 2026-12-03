#!/bin/sh
# Vector wiring checks: IRQ entry, fault entries, and the C bridges behind them.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT="${TMPDIR:-/tmp}/h700-irq-vector-$$"
CC="${H700_CC:-clang}"
NM="${H700_NM:-llvm-nm}"
OBJDUMP="${H700_OBJDUMP:-llvm-objdump}"
mkdir -p "$OUT"
trap 'rm -rf "$OUT"' EXIT HUP INT TERM

INC="-I$ROOT/platform/h700/arch"

# IRQ bridge host regression.
cc -std=c11 -O2 -Wall -Wextra -Werror $INC \
    "$ROOT/platform/h700/arch/h700_irq_bridge.c" \
    "$ROOT/platform/h700/arch/tests/h700_irq_bridge_test.c" \
    -o "$OUT/test-h700-irq-bridge"
"$OUT/test-h700-irq-bridge"

# Fault bridge host regression (classification + one-line formatting).
cc -std=c11 -O2 -Wall -Wextra -Werror $INC \
    "$ROOT/platform/h700/arch/h700_fault_bridge.c" \
    "$ROOT/platform/h700/arch/h700_fault_report.c" \
    "$ROOT/platform/h700/arch/tests/h700_fault_bridge_test.c" \
    -o "$OUT/test-h700-fault-bridge"
"$OUT/test-h700-fault-bridge"

$CC --target=arm-none-eabi -marm -c \
    "$ROOT/platform/h700/arch/h700_irq_entry.S" -o "$OUT/irq_entry.o"

SYMBOLS="$($NM "$OUT/irq_entry.o")"
for symbol in h700_irq_entry h700_fault_data h700_fault_prefetch h700_fault_undefined h700_fault_halt; do
    printf '%s\n' "$SYMBOLS" | grep -q " T $symbol$" || {
        echo "error: $symbol is not exported" >&2
        printf '%s\n' "$SYMBOLS" >&2
        exit 1
    }
done

DISASM="$($OBJDUMP -dr "$OUT/irq_entry.o")"

printf '%s\n' "$DISASM" | grep -Eq 'subs[[:space:]]+pc, lr, #0' || {
    echo "error: IRQ entry does not return through SPSR" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}

# Data abort must read DFSR/DFAR; prefetch abort must read IFSR.
printf '%s\n' "$DISASM" | grep -Eq 'mrc[[:space:]]+p15, #0x?0, r1, c5, c0, #0x?0' || {
    echo "error: data abort entry does not read DFSR" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}
printf '%s\n' "$DISASM" | grep -Eq 'mrc[[:space:]]+p15, #0x?0, r2, c6, c0, #0x?0' || {
    echo "error: data abort entry does not read DFAR" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}
printf '%s\n' "$DISASM" | grep -Eq 'mrc[[:space:]]+p15, #0x?0, r1, c5, c0, #0x?1' || {
    echo "error: prefetch abort entry does not read IFSR" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}

# Calls stay unresolved in a relocatable object: assert on the relocations.
printf '%s\n' "$DISASM" | grep -Eq 'R_ARM_(CALL|JUMP24|THM_CALL).*h700_irq_bridge_dispatch' || {
    echo "error: IRQ entry does not call the C bridge" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}
COUNT=$(printf '%s\n' "$DISASM" | grep -Ec 'R_ARM_(CALL|JUMP24|THM_CALL).*h700_fault_bridge_report')
[ "$COUNT" -ge 3 ] || {
    echo "error: fault entries do not all call the fault bridge (found $COUNT)" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}

printf '%s\n' "$DISASM" | grep -Eiq '(push|stmdb)[[:space:]].*r0.*r1.*r2.*r3.*r12.*lr' || {
    echo "error: entries do not preserve caller-saved registers" >&2
    printf '%s\n' "$DISASM" >&2
    exit 1
}

echo "PASS: AArch32 IRQ and fault vectors with bridges"