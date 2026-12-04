/*
 * Host regression for the card-clock ladder.
 *
 * The numbers come from the documented divisor encoding of
 * sunxi_mmc_module_clock.c: N encodes power-of-two factors, M the remainder.
 */
#include <stdio.h>
#include <string.h>

#include "../h700_mmc_clock_ladder.h"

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
    static const uint32_t targets[] = { 400000u, 24000000u, 25000000u, 50000000u };
    struct h700_mmc_clock_step steps[H700_MMC_CLOCK_LADDER_MAX_STEPS];
    unsigned count;

    memset(steps, 0, sizeof(steps));
    count = h700_mmc_clock_ladder_build(24000000u, 1200000000u, targets, 4u,
                                        steps, H700_MMC_CLOCK_LADDER_MAX_STEPS);
    check(count == 4u, "four steps built");
    check(steps[0].valid && steps[0].actual_hz == 400000u, "400 kHz from osc");
    check(steps[1].valid && steps[1].actual_hz == 24000000u, "24 MHz from osc");
    check(steps[2].valid && steps[2].actual_hz == 25000000u, "25 MHz from parent");
    check(steps[3].valid && steps[3].actual_hz == 50000000u, "50 MHz from parent");
    check(steps[3].m_divider == 12u && steps[3].n_exponent == 1u,
          "50 MHz encodes M=12, N=1");

    check(h700_mmc_clock_ladder_pick(steps, count, 3u) == 3,
          "highest step is picked");
    steps[3].valid = 0u;
    check(h700_mmc_clock_ladder_pick(steps, count, 3u) == 2,
          "an invalid top step falls back one");
    steps[2].valid = 0u;
    steps[1].valid = 0u;
    check(h700_mmc_clock_ladder_pick(steps, count, 3u) == 0,
          "the ladder falls back to 400 kHz");

    count = h700_mmc_clock_ladder_build(24000000u, 0u, targets, 4u,
                                        steps, H700_MMC_CLOCK_LADDER_MAX_STEPS);
    check(steps[2].valid == 0u && steps[3].valid == 0u,
          "no parent means the high steps are invalid");
    check(h700_mmc_clock_ladder_pick(steps, count, 3u) == 1,
          "picking skips the unrepresentable high steps");

    memset(steps, 0, sizeof(steps));
    check(h700_mmc_clock_ladder_pick(steps, 4u, 3u) == -1,
          "an all-invalid ladder fails closed");
    check(h700_mmc_clock_ladder_build(24000000u, 1200000000u, 0, 0u, steps, 4u) == 0u,
          "no targets builds nothing");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: MMC clock ladder\n");
    return 0;
}