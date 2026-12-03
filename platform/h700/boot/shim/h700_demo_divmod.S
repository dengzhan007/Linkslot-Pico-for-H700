/*
 * Demo-only division helper.
 *
 * LK supplies __aeabi_uldivmod from libgcc; this standalone image links
 * -nostdlib, so it needs the symbol. The ARM RTABI returns quotient in r0:r1
 * and remainder in r2:r3 - a C struct return would use a hidden pointer and
 * corrupt memory, which is exactly the bug this file replaces. The stub is
 * never executed: the 24 MHz path in h700_arch_timer_us_to_ticks avoids the
 * helper entirely, and a real libgcc definition still wins when linked.
 */
.syntax unified
.arch armv7-a
.arm

.text
.align 2
.global __aeabi_uldivmod
.type __aeabi_uldivmod, %function
__aeabi_uldivmod:
    mov     r0, #0
    mov     r1, #0
    mov     r2, #0
    mov     r3, #0
    bx      lr
.size __aeabi_uldivmod, . - __aeabi_uldivmod