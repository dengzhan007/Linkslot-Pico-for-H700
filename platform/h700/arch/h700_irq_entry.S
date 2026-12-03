/*
 * AArch32 vector table, IRQ entry and fault entries for the H700 B stage.
 *
 * Slots: reset/svc/hyp/fiq park immediately; undef, prefetch abort and data
 * abort read the status/address registers and hand them to the C bridge, which
 * formats one diagnostic line; IRQ enters the C bridge for the GIC round.
 *
 * Faults are fatal here on purpose: there is no recovery policy yet, so after
 * reporting the core parks instead of returning to a possibly corrupted frame.
 * Nothing installs VBAR or touches the GIC.
 */
.syntax unified
.arch armv7-a
.arm

.section .vectors, "ax"
.align 5
.global h700_irq_vectors
.type h700_irq_vectors, %object
h700_irq_vectors:
    b   h700_fault_reset
    b   h700_fault_undefined
    b   h700_fault_unhandled
    b   h700_fault_prefetch
    b   h700_fault_data
    b   h700_fault_unhandled
    b   h700_irq_entry
    b   h700_fault_unhandled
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

.global h700_fault_data
.type h700_fault_data, %function
h700_fault_data:
    push    {r0-r3, r12, lr}
    mrc     p15, 0, r1, c5, c0, 0     /* DFSR */
    mrc     p15, 0, r2, c6, c0, 0     /* DFAR */
    mov     r0, #0                    /* H700_FAULT_BRIDGE_DATA */
    bl      h700_fault_bridge_report
    pop     {r0-r3, r12, lr}
    b       h700_fault_halt
.size h700_fault_data, . - h700_fault_data

.global h700_fault_prefetch
.type h700_fault_prefetch, %function
h700_fault_prefetch:
    push    {r0-r3, r12, lr}
    mrc     p15, 0, r1, c5, c0, 1     /* IFSR */
    mrc     p15, 0, r2, c6, c0, 2     /* IFAR */
    mov     r0, #1                    /* H700_FAULT_BRIDGE_PREFETCH */
    bl      h700_fault_bridge_report
    pop     {r0-r3, r12, lr}
    b       h700_fault_halt
.size h700_fault_prefetch, . - h700_fault_prefetch

.global h700_fault_undefined
.type h700_fault_undefined, %function
h700_fault_undefined:
    push    {r0-r3, r12, lr}
    mov     r1, #0
    mov     r2, #0
    mov     r0, #2                    /* H700_FAULT_BRIDGE_UNDEFINED */
    bl      h700_fault_bridge_report
    pop     {r0-r3, r12, lr}
    b       h700_fault_halt
.size h700_fault_undefined, . - h700_fault_undefined

.global h700_fault_reset
.type h700_fault_reset, %function
h700_fault_reset:
    b       h700_fault_halt
.size h700_fault_reset, . - h700_fault_reset

.global h700_fault_halt
.type h700_fault_halt, %function
h700_fault_halt:
    wfi
    b       h700_fault_halt
.size h700_fault_halt, . - h700_fault_halt

.global h700_fault_unhandled
.type h700_fault_unhandled, %function
h700_fault_unhandled:
    b       h700_fault_halt
.size h700_fault_unhandled, . - h700_fault_unhandled