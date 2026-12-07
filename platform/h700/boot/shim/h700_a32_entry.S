/*
 * EL3 -> AArch32 payload entry, per h700_a32_entry.h.
 *
 * Called with:
 *   x0 = AArch32 payload entry address (4-byte aligned)
 *   x1 = AArch32 vector base (32-byte aligned)
 *
 * Programs the non-secure AArch32 SVC contract and drops through ERET.
 * Nothing here enables DMA or approves the payload window.
 */
    .text
    .arch armv8-a

    .global h700_el3_enter_a32
    .type h700_el3_enter_a32, %function
h700_el3_enter_a32:
    /* AArch32 VBAR is the low half of VBAR_EL1 when SCR_EL3.RW = 0. */
    msr     vbar_el1, x1

    /* SCR_EL3: RES1[5:4]=1, NS=1, RW=0, EA/IRQ/FIQ routing clear -> 0x31. */
    mov     x2, #0x31
    msr     scr_el3, x2

    /* SPSR_EL3: SVC mode, A/I/F masked (0x1d3). */
    mov     x2, #0x1d3
    msr     spsr_el3, x2

    /* Return address is the payload entry. */
    msr     elr_el3, x0

    dsb     sy
    isb
    eret

    .size h700_el3_enter_a32, . - h700_el3_enter_a32
