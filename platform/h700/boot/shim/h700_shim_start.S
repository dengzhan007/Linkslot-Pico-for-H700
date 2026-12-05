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
    ldr     sp, =h700_shim_stack_top
    /* Point VBAR at this image's own table: the slot layout moves it to
     * +0x1000, and nothing upstream guarantees the register still matches. */
    ldr     r3, =h700_shim_vectors
    mcr     p15, 0, r3, c12, c0, 0
    ldr     r0, =__bss_start
    ldr     r1, =__bss_end
    mov     r2, #0
1:
    cmp     r0, r1
    strlo   r2, [r0], #4
    blo     1b
    bl      h700_shim_main
2:
    wfi
    b       2b
.size h700_shim_reset, . - h700_shim_reset

.global h700_shim_fault
.type h700_shim_fault, %function
h700_shim_fault:
    wfi
    b       h700_shim_fault
.size h700_shim_fault, . - h700_shim_fault