/*
 * Direct-boot AArch32 prologue (candidate).
 *
 * SPL hands control here at non-secure AArch32 EL1/SVC with SCR_EL3=0x31 and
 * SPSR_EL3=0x1d3. Unlike the BL31 path, no earlier stage has established the
 * EL1 MMU/cache/VBAR state, so this prologue builds a deterministic state
 * before it touches anything that depends on it:
 *
 *   1. mask IRQ/FIQ regardless of the inherited CPSR
 *   2. install a stack inside the image slot
 *   3. invalidate I-cache, turn MMU/D-cache/I-cache off
 *   4. install the image's own AArch32 vector table
 *   5. clear .bss
 *   6. enter C
 *
 * It performs no UART or other MMIO access. The first character is printed by
 * C after the state above exists; a fault before that parks in the vector
 * table instead of depending on an inherited handler.
 *
 * This file is not linked into any production image. See
 * config/h700-direct-boot-candidate.json and docs/h700-a32-entry-state-ledger-20261207.md.
 */
.syntax unified
.arch armv7-a
.arm

.section .vectors, "ax"
.align 5
.global h700_a32_vectors
.type h700_a32_vectors, %object
h700_a32_vectors:
    b   h700_a32_fault
    b   h700_a32_fault
    b   h700_a32_fault
    b   h700_a32_fault
    b   h700_a32_fault
    b   h700_a32_fault
    b   h700_a32_fault
    b   h700_a32_fault
.size h700_a32_vectors, . - h700_a32_vectors

.text
.align 2
.global h700_a32_prologue
.type h700_a32_prologue, %function
h700_a32_prologue:
    cpsid   if

    ldr     sp, =h700_a32_stack_top

    /* Drop stale instruction lines before turning I-cache off. */
    mov     r0, #0
    mcr     p15, 0, r0, c7, c5, 0      /* ICIALLU */
    dsb
    isb

    /* SCTLR: MMU off (M), D-cache off (C), I-cache off (I). */
    mrc     p15, 0, r0, c1, c0, 0
    bic     r0, r0, #0x00000005      /* M | C */
    bic     r0, r0, #0x00001000      /* I */
    mcr     p15, 0, r0, c1, c0, 0
    dsb
    isb

    /* VBAR_EL1 low half is the AArch32 vector base when SCR_EL3.RW=0. */
    ldr     r3, =h700_a32_vectors
    mcr     p15, 0, r3, c12, c0, 0
    isb

    /* Clear .bss on physical addresses with translation off. */
    ldr     r0, =__bss_start
    ldr     r1, =__bss_end
    mov     r2, #0
1:
    cmp     r0, r1
    strlo   r2, [r0], #4
    blo     1b

    dsb
    isb
    bl      h700_shim_main

2:
    wfi
    b       2b
.size h700_a32_prologue, . - h700_a32_prologue

.global h700_a32_fault
.type h700_a32_fault, %function
h700_a32_fault:
    wfi
    b       h700_a32_fault
.size h700_a32_fault, . - h700_a32_fault
