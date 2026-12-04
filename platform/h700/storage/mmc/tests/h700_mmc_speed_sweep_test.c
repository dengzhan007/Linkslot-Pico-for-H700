/* Host regression for the descent policy. */
#include <stdio.h>

#include "../h700_mmc_speed_sweep.h"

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
    struct h700_speed_sweep sweep;

    h700_speed_sweep_start(&sweep, 4u);
    check(sweep.index == 3 && sweep.best == -1, "starts at the top step");

    check(h700_speed_sweep_report(&sweep, 0) == H700_SPEED_SWEEP_TRY, "first failure drops one step");
    check(sweep.index == 2, "index moved to the next step");
    check(h700_speed_sweep_report(&sweep, 1) == H700_SPEED_SWEEP_DONE_OK, "success ends the sweep");
    check(sweep.best == 2, "the working step is remembered");

    h700_speed_sweep_start(&sweep, 2u);
    check(h700_speed_sweep_report(&sweep, 0) == H700_SPEED_SWEEP_TRY, "one failure still has a fallback");
    check(h700_speed_sweep_report(&sweep, 0) == H700_SPEED_SWEEP_DONE_NONE, "exhausting the ladder fails closed");
    check(sweep.best == -1, "no step is reported as good");

    h700_speed_sweep_start(&sweep, 0u);
    check(h700_speed_sweep_report(&sweep, 1) == H700_SPEED_SWEEP_DONE_NONE, "an empty ladder fails closed");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: MMC speed sweep policy\n");
    return 0;
}