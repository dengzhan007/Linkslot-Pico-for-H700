#include "h700_mmc_speed_sweep.h"

void h700_speed_sweep_start(struct h700_speed_sweep *sweep, unsigned steps)
{
    if (sweep == 0)
        return;
    sweep->steps = steps;
    sweep->index = steps > 0u ? (int)(steps - 1u) : -1;
    sweep->best = -1;
}

enum h700_speed_sweep_action h700_speed_sweep_report(
    struct h700_speed_sweep *sweep, int step_ok)
{
    if (sweep == 0 || sweep->index < 0)
        return H700_SPEED_SWEEP_DONE_NONE;

    if (step_ok) {
        sweep->best = sweep->index;
        return H700_SPEED_SWEEP_DONE_OK;
    }

    sweep->index -= 1;
    if (sweep->index < 0) {
        sweep->index = -1;
        return H700_SPEED_SWEEP_DONE_NONE;
    }
    return H700_SPEED_SWEEP_TRY;
}