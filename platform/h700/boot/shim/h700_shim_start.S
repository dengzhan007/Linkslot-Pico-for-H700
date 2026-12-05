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
    /* Earliest possible marker: one character on the inherited UART0, before
     * the stack exists. It only needs r0-r2, so it cannot fault on a bad SP.
     * 'E' proves this image was entered at all, independently of everything
     * that follows. */
    ldr     r1, =0x05000000
1:
    ldr     r2, [r1, #0x07c]
    tst     r2, #0x02
    beq     1b
    mov     r0, #69          /* 'E' */
    str     r0, [r1, #0x00]

    ldr     sp, =h700_shim_stack_top
    /* Point VBAR at this image's own table: the slot layout moves it to
     * +0x1000, and nothing upstream guarantees the register still matches. */
    ldr     r3, =h700_shim_vectors
    mcr     p15, 0, r3, c12, c0, 0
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
    bl      h700_shim_main
3:
    wfi
    b       3b

.global h700_shim_early_putc
.type h700_shim_early_putc, %function
h700_shim_early_putc:
    ldr     r1, =0x05000000
1:
    ldr     r2, [r1, #0x07c]
    tst     r2, #0x02
    beq     1b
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