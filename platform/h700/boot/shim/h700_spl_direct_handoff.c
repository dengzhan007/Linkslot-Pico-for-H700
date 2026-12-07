/*
 * SPL-side direct handoff adapter (candidate).
 *
 * The BaseOS SPL runs at EL3. Instead of loading the vendor monitor and
 * starting it through RVBAR/RMR, the direct-boot variant calls this adapter
 * after the payload has been preloaded and verified:
 *
 *   baseos_direct_handoff(payload_entry, a32_vector_base)
 *
 * The adapter is a thin wrapper around the checked AArch64 stub
 * (h700_el3_enter_a32), which programs SCR_EL3/SPSR_EL3/ELR_EL3 and executes
 * ERET into non-secure AArch32 EL1/SVC.
 *
 * Nothing here performs MMIO, enables DMA, or approves a DRAM window.
 */
#include <stdint.h>

extern void h700_el3_enter_a32(uint64_t entry, uint64_t vbar);

void baseos_direct_handoff(uint64_t entry, uint64_t vbar)
{
    h700_el3_enter_a32(entry, vbar);
}
