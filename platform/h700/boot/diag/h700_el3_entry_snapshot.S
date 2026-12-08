/*
 * Host-only pre-BL33 state-capture ABI specimen.
 *
 * IMPORTANT:
 *   - This file is NOT part of the production SPL or P4 shim.
 *   - It performs no memory loads/stores and no MMIO.
 *   - It only samples EL1 translation/control registers at EL3, then uses
 *     x4-x12 as a register-only transport across ERET to AArch32 SVC.
 *
 * Inputs:
 *   x0 = AArch32 entry
 *   x1 = AArch32 vector base
 *
 * AArch32 SVC receives the nine low words as:
 *   r4 = SCTLR_EL1[31:0]
 *   r5/r6 = TTBR0_EL1[31:0] / [63:32]
 *   r7/r8 = TTBR1_EL1[31:0] / [63:32]
 *   r9/r10 = TCR_EL1[31:0] / [63:32]
 *   r11/r12 = MAIR_EL1[31:0] / [63:32]
 *
 * The caller must store these values only after its chosen safe point. This
 * specimen intentionally does not decide where/how to log them.
 */
    .text
    .arch armv8-a

    .global h700_el3_capture_a32_entry_state
    .type h700_el3_capture_a32_entry_state, %function
h700_el3_capture_a32_entry_state:
    /* Preserve the existing handoff vector contract. */
    msr     vbar_el1, x1

    /* Preserve the existing NS AArch32 SVC return contract. */
    mov     x2, #0x31
    msr     scr_el3, x2
    isb

    /* Read the EL1&0 translation/control state; no register is modified. */
    mrs     x4, sctlr_el1
    mrs     x5, ttbr0_el1
    lsr     x6, x5, #32
    mrs     x7, ttbr1_el1
    lsr     x8, x7, #32
    mrs     x9, tcr_el1
    lsr     x10, x9, #32
    mrs     x11, mair_el1
    lsr     x12, x11, #32

    mov     x2, #0x1d3
    msr     spsr_el3, x2
    msr     elr_el3, x0
    dsb     sy
    isb
    eret

    .size h700_el3_capture_a32_entry_state, . - h700_el3_capture_a32_entry_state
