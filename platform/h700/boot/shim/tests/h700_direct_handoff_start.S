/*
 * Fixture entry for the direct-handoff link test only.
 *
 * It stands in for the SPL call site: set a candidate payload entry and A32
 * vector base, then call baseos_direct_handoff(). The stub must never return;
 * the trailing loop exists so a failed ERET is visible as a hang instead of a
 * fall-through.
 */
    .text
    .arch armv8-a

    .global _start
    .type _start, %function
_start:
    ldr     x0, =0x4a000000
    ldr     x1, =0x4a001000
    bl      baseos_direct_handoff
1:
    b       1b
    .size _start, . - _start
