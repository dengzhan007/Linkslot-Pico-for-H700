/*
 * 64-bit unsigned division for the standalone shim image.
 *
 * ARM RTABI: __aeabi_uldivmod takes the dividend in r0:r1 and the divisor in
 * r2:r3, and returns the quotient in r0:r1 with the remainder in r2:r3.
 *
 * This used to be a stub returning zero. Its comment claimed nothing reached
 * it, and that was true until the FAT path arrived: fat_ro.c divides a
 * 64-bit difference by the sectors-per-cluster byte, so the compiler emits a
 * call to this helper. With the stub in place every cluster count came out as
 * zero, parse_bpb rejected the volume with "dataclus == 0", and the mount
 * failed with -1 while the same arithmetic in 32-bit C returned 16,344.
 *
 * Restoring division, 64 iterations, no tables and no recursion.
 */
.syntax unified
.arch armv7-a
.arm

.text
.align 2
.global __aeabi_uldivmod
.type __aeabi_uldivmod, %function
__aeabi_uldivmod:
    push    {r4-r9, lr}

    mov     r8, r2              /* divisor low  */
    mov     r9, r3              /* divisor high */

    mov     r4, #0              /* quotient low  */
    mov     r5, #0              /* quotient high */
    mov     r6, #0              /* remainder low  */
    mov     r7, #0              /* remainder high */
    mov     r12, #64

1:
    /* dividend <<= 1; the bit shifted out becomes the remainder's low bit */
    adds    r0, r0, r0
    adcs    r1, r1, r1
    adcs    r6, r6, r6
    adcs    r7, r7, r7

    /* quotient <<= 1 */
    adds    r4, r4, r4
    adcs    r5, r5, r5

    /* if (remainder >= divisor) { remainder -= divisor; quotient |= 1 } */
    subs    r2, r6, r8
    sbcs    r3, r7, r9
    blo     2f
    mov     r6, r2
    mov     r7, r3
    orr     r4, r4, #1

2:
    subs    r12, r12, #1
    bne     1b

    mov     r0, r4
    mov     r1, r5
    mov     r2, r6
    mov     r3, r7
    pop     {r4-r9, lr}
    bx      lr
.size __aeabi_uldivmod, . - __aeabi_uldivmod
