/*
 * H700 EL3 -> AArch32 payload entry contract.
 *
 * Option B (SPL starts the payload directly, BL31 never runs) has to replace
 * the monitor's exception-level transition. This header fixes the values that
 * transition must use, so the stub and its host tests cannot drift apart.
 *
 * The chosen target matches what BL31 currently hands to BL33:
 *   - AArch32, non-secure (SCR_EL3.NS = 1, SCR_EL3.RW = 0)
 *   - SVC mode at AArch32 EL1, A/I/F masked
 *   - ELR_EL3 = payload entry, VBAR_EL1 = AArch32 vector base
 *
 * Running the payload at AArch32 EL3 (secure) was rejected: it changes the
 * exception and memory-protection model for no product benefit, and every
 * existing BL33 observation was made in the non-secure world.
 *
 * This is a host-side contract only. Nothing here enters the payload, enables
 * DMA, or approves the payload window.
 *
 * CPU identity (archived RG34XX /proc/cpuinfo, all four CPUs):
 *   implementer 0x41, variant 0x0, part 0xd03, revision 4
 *   -> MIDR_EL1 = 0x410fd034, Cortex-A53 r0p4.
 * Cortex-A53 MPCore TRM (DDI 0500E) SCR_EL3 Table 4-82 marks bits [5:4] RES1
 * and bit [3] EA. A value of 0x1 therefore omitted mandatory RES1 bits; the
 * contract value below is 0x31 for the chosen NS=1, RW=0, EA/IRQ/FIQ=0 policy.
 */
#ifndef H700_A32_ENTRY_H
#define H700_A32_ENTRY_H

#include <stdint.h>

#define H700_A32_CPU_MIDR      0x410fd034u  /* A53 r0p4, see header note */

/* SCR_EL3 bits used by the transition. */
#define H700_A32_SCR_NS        (1u << 0)   /* 1 = non-secure */
#define H700_A32_SCR_IRQ       (1u << 1)
#define H700_A32_SCR_FIQ       (1u << 2)
#define H700_A32_SCR_EA        (1u << 3)
#define H700_A32_SCR_RES1      (0x30u)     /* bits [5:4] are RES1 on A53 */
#define H700_A32_SCR_RW        (1u << 10)  /* 0 = AArch32 at the target EL */

/* NS=1, RW=0, EA/IRQ/FIQ=0, RES1[5:4]=1: the same world BL31 hands to BL33
 * today, expressed with the RES1 bits the architecture requires. */
#define H700_A32_SCR_VALUE     (H700_A32_SCR_NS | H700_A32_SCR_RES1)

/* Bits this contract deliberately leaves at zero; anything outside this set
 * is rejected rather than carried into the payload. */
#define H700_A32_SCR_ALLOWED   (H700_A32_SCR_NS | H700_A32_SCR_IRQ | \
                                H700_A32_SCR_FIQ | H700_A32_SCR_EA | \
                                H700_A32_SCR_RES1)

/* AArch32 CPSR/SPSR fields for the payload entry. */
#define H700_A32_MODE_SVC      0x13u
#define H700_A32_PSR_A         0x100u
#define H700_A32_PSR_I         0x080u
#define H700_A32_PSR_F         0x040u
#define H700_A32_SPSR_VALUE    (H700_A32_MODE_SVC | H700_A32_PSR_A | \
                                H700_A32_PSR_I | H700_A32_PSR_F)

/* ELR_EL3 must be a valid A32 instruction address; VBAR has 32-byte alignment. */
#define H700_A32_ENTRY_ALIGN   4u
#define H700_A32_VBAR_ALIGN    32u

static inline int h700_a32_scr_valid(uint32_t scr)
{
    /* Fail closed on every bit this contract does not model: mandatory RES1
     * bits must be present, and RW/EA/IRQ/FIQ must stay clear. */
    if ((scr & H700_A32_SCR_RES1) != H700_A32_SCR_RES1)
        return 0;
    if ((scr & ~H700_A32_SCR_ALLOWED) != 0u)
        return 0;
    if ((scr & H700_A32_SCR_RW) != 0u)
        return 0;
    if ((scr & H700_A32_SCR_NS) == 0u)
        return 0;
    if ((scr & (H700_A32_SCR_IRQ | H700_A32_SCR_FIQ | H700_A32_SCR_EA)) != 0u)
        return 0;
    return 1;
}

static inline int h700_a32_spsr_valid(uint32_t spsr)
{
    if ((spsr & 0x1fu) != H700_A32_MODE_SVC)
        return 0;
    if ((spsr & (H700_A32_PSR_A | H700_A32_PSR_I | H700_A32_PSR_F)) !=
        (H700_A32_PSR_A | H700_A32_PSR_I | H700_A32_PSR_F))
        return 0;
    return 1;
}

static inline int h700_a32_entry_valid(uint32_t entry, uint32_t vbar)
{
    if ((entry & (H700_A32_ENTRY_ALIGN - 1u)) != 0u)
        return 0;
    if ((vbar & (H700_A32_VBAR_ALIGN - 1u)) != 0u)
        return 0;
    return 1;
}

#endif /* H700_A32_ENTRY_H */
