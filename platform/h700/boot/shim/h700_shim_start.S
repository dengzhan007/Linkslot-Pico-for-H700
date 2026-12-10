/*
 * P4 shim image entry: exception vectors and a minimal CRT0.
 *
 * The shim is a standalone BL33 image at 0x4a000000, not a set of objects
 * inside LK. Reset installs a stack inside the slot, clears .bss, and enters C.
 * Any synchronous fault parks the core instead of running through an
 * uninitialised image; a later revision can print the fault class.
 */
.syntax unified
.arch armv7-a
.arm

.section .vectors, "ax"
.align 2
.global h700_shim_vectors
.type h700_shim_vectors, %object
h700_shim_vectors:
    b   h700_shim_reset
    b   h700_shim_fault
    b   h700_shim_fault
    b   h700_shim_fault
    b   h700_shim_fault
    b   h700_shim_fault
    b   h700_shim_fault
    b   h700_shim_fault
.size h700_shim_vectors, . - h700_shim_vectors

.text
.align 2
.global h700_shim_reset
.type h700_shim_reset, %function
h700_shim_reset:
    /* Establish a private stack and exception vector before reading the
     * architectural counter: a counter-access trap must not use an unknown
     * inherited vector table. */
    ldr     sp, =h700_shim_stack_top
    /* The direct EL3 -> AArch32 handoff sets VBAR/SCR/SPSR/ELR but does not
     * program SCTLR_EL1 or install translation tables. Initial MMU/cache state
     * is inherited; do not assume it matches the former BL31 route. The 'E'
     * marker above was attempted under that inherited state; a full TX FIFO now skips the marker rather than blocking handoff.
     * Clear SCTLR.M and SCTLR.C here before subsequent physical-address MMIO.
     * This does not clean/invalidate caches or establish a memory permission
     * map; those properties remain separate handoff requirements. */
    mrc     p15, 0, r0, c1, c0, 0
    bic     r0, r0, #0x00000005   /* SCTLR.M | SCTLR.C */
    mcr     p15, 0, r0, c1, c0, 0
    isb
    mov     r0, #77          /* 'M' */
    bl      h700_shim_early_putc
    /* Point VBAR at this image's own table: the slot layout moves it to
     * +0x1000, and nothing upstream guarantees the register still matches. */
    ldr     r3, =h700_shim_vectors
    mcr     p15, 0, r3, c12, c0, 0
    /* Capture the earliest safe entry timestamp after installing our own
     * vectors. r4/r5 are callee-saved; early_putc and the BSS loop use r0-r3. */
    mrrc    p15, 0, r4, r5, c14
    /* Best-effort inherited-UART entry marker; never gate the handoff on TX. */
    ldr     r1, =0x05000000
    movw    r3, #0xffff
7:
    ldr     r2, [r1, #0x07c]
    tst     r2, #0x02
    bne     8f
    subs    r3, r3, #1
    bne     7b
    b       9f
8:
    mov     r0, #69          /* 'E' */
    str     r0, [r1, #0x00]
9:
    mov     r0, #86          /* 'V' */
    bl      h700_shim_early_putc
    ldr     r0, =__bss_start
    ldr     r1, =__bss_end
    mov     r2, #0
2:
    cmp     r0, r1
    strlo   r2, [r0], #4
    blo     2b
    mov     r0, #66          /* 'B' */
    bl      h700_shim_early_putc
    mov     r0, r4
    mov     r1, r5
    bl      h700_shim_main
3:
    wfi
    b       3b

.global h700_shim_early_putc
.type h700_shim_early_putc, %function
h700_shim_early_putc:
    ldr     r1, =0x05000000
    /* Best-effort output only; skip a byte if UART never becomes ready. */
    movw    r3, #0xffff
1:
    ldr     r2, [r1, #0x07c]
    tst     r2, #0x02
    bne     6f
    subs    r3, r3, #1
    bne     1b
    bx      lr
6:
    str     r0, [r1, #0x00]
    bx      lr
.size h700_shim_early_putc, . - h700_shim_early_putc
.size h700_shim_reset, . - h700_shim_reset

.global h700_shim_fault
.type h700_shim_fault, %function
h700_shim_fault:
    wfi
    b       h700_shim_fault
.size h700_shim_fault, . - h700_shim_fault