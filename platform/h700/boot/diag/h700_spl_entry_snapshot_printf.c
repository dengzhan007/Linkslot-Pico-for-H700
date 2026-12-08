/*
 * Host-only candidate logger for the H700 direct-SPL EL1 entry snapshot.
 *
 * This function is deliberately not linked into the production SPL/P4 image.
 * It is intended to be called by the SPL handoff adapter after
 * preloader_console_init() and immediately before the direct ERET.
 *
 * The five MRS instructions sample the EL1&0 control/translation registers.
 * Values are passed to the already-linked SPL printf() through the normal
 * AArch64 procedure-call ABI. No data-memory scratch or extra stack frame is
 * required by this helper when built with the audited -Os configuration.
 */
typedef unsigned long long h700_u64;

extern int printf(const char *format, ...);

__attribute__((noinline, used)) void h700_spl_print_el1_entry_snapshot(void)
{
    h700_u64 sctlr;
    h700_u64 ttbr0;
    h700_u64 ttbr1;
    h700_u64 tcr;
    h700_u64 mair;

    __asm__ volatile (
        "mrs %0, sctlr_el1\n"
        "mrs %1, ttbr0_el1\n"
        "mrs %2, ttbr1_el1\n"
        "mrs %3, tcr_el1\n"
        "mrs %4, mair_el1\n"
        : "=r" (sctlr), "=r" (ttbr0), "=r" (ttbr1),
          "=r" (tcr), "=r" (mair)
        :
        : "memory"
    );

    (void)printf(
        "EL1ENTRY SCTLR=%016llx TTBR0=%016llx TTBR1=%016llx TCR=%016llx MAIR=%016llx\r\n",
        sctlr, ttbr0, ttbr1, tcr, mair
    );
}
