/*
 * AArch32 IRQ entry and vector table for the H700 B stage.
 *
 * The table is a plain 8-entry ARM vector block; the IRQ slot is the only one
 * wired. IRQ entry adjusts LR by 4, saves the caller-saved registers the C
 * bridge may clobber, calls h700_irq_bridge_dispatch(), restores, and returns
 * with "subs pc, lr, #0" so the CPSR is restored from SPSR.
 *
 * Nothing here installs VBAR or touches the GIC: the board must map the table
 * and set VBAR once the B-stage bring-up is approved.
 */
.syntax unified
.arch armv7-a
.arm

.section .vectors, "ax"
.align 5
.global h700_irq_vectors
.type h700_irq_vectors, %object
h700_irq_vectors:
    b   h700_irq_unhandled
    b   h700_irq_unhandled
    b   h700_irq_unhandled
    b   h700_irq_unhandled
    b   h700_irq_unhandled
    b   h700_irq_unhandled
    b   h700_irq_entry
    b   h700_irq_unhandled
.size h700_irq_vectors, . - h700_irq_vectors

.text
.align 2
.global h700_irq_entry
.type h700_irq_entry, %function
h700_irq_entry:
    sub     lr, lr, #4
    push    {r0-r3, r12, lr}
    bl      h700_irq_bridge_dispatch
    pop     {r0-r3, r12, lr}
    subs    pc, lr, #0
.size h700_irq_entry, . - h700_irq_entry

.global h700_irq_unhandled
.type h700_irq_unhandled, %function
h700_irq_unhandled:
    wfi
    b       h700_irq_unhandled
.size h700_irq_unhandled, . - h700_irq_unhandled