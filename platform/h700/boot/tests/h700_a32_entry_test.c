/*
 * Host test for the EL3 -> AArch32 entry contract.
 *
 * Pins the values a direct-boot stub must program, and the rejection rules
 * that keep a wrong world/EL configuration from looking valid.
 */
#include <stdio.h>

#include "../h700_a32_entry.h"

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

int main(void)
{
    check(H700_A32_SCR_VALUE == 0x31u, "SCR is NS with mandatory RES1[5:4]");
    check(H700_A32_CPU_MIDR == 0x410fd034u, "MIDR is Cortex-A53 r0p4");
    check(h700_a32_scr_valid(H700_A32_SCR_VALUE), "default SCR is valid");
    check(!h700_a32_scr_valid(H700_A32_SCR_NS),
          "SCR without RES1[5:4] is rejected");
    check(!h700_a32_scr_valid(H700_A32_SCR_RES1),
          "secure target (NS=0) is rejected");
    check(!h700_a32_scr_valid(H700_A32_SCR_VALUE | H700_A32_SCR_RW),
          "AArch64 target (RW=1) is rejected");
    check(!h700_a32_scr_valid(H700_A32_SCR_VALUE | H700_A32_SCR_IRQ),
          "unmodelled IRQ routing is rejected");
    check(!h700_a32_scr_valid(H700_A32_SCR_VALUE | H700_A32_SCR_FIQ),
          "unmodelled FIQ routing is rejected");
    check(!h700_a32_scr_valid(H700_A32_SCR_VALUE | H700_A32_SCR_EA),
          "external abort routing is rejected");
    check(!h700_a32_scr_valid(H700_A32_SCR_VALUE | (1u << 12)),
          "bits outside the contract are rejected");

    check(H700_A32_SPSR_VALUE == 0x1d3u, "SPSR is SVC with A/I/F masked");
    check(h700_a32_spsr_valid(H700_A32_SPSR_VALUE), "default SPSR is valid");
    check(!h700_a32_spsr_valid(H700_A32_MODE_SVC), "unmasked SPSR is rejected");
    check(!h700_a32_spsr_valid(0x1f3u & ~H700_A32_MODE_SVC),
          "non-SVC mode is rejected");

    check(h700_a32_entry_valid(0x4a000000u, 0x4a001000u),
          "aligned entry and vector base are valid");
    check(!h700_a32_entry_valid(0x4a000002u, 0x4a001000u),
          "unaligned entry is rejected");
    check(!h700_a32_entry_valid(0x4a000000u, 0x4a001010u),
          "unaligned vector base is rejected");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: AArch32 entry contract\n");
    return 0;
}
