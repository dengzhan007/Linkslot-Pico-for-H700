/*
 * Clock-ladder descent policy for the read-speed probe.
 *
 * The ladder supplies the steps; this module decides what to try next and what
 * to remember. It is deliberately free of MMIO so the policy can be tested on
 * the host and reused by any probe implementation.
 */
#ifndef H700_MMC_SPEED_SWEEP_H
#define H700_MMC_SPEED_SWEEP_H

#include <stdint.h>

#include "h700_mmc_clock_ladder.h"

enum h700_speed_sweep_action {
    H700_SPEED_SWEEP_TRY = 0,
    H700_SPEED_SWEEP_DONE_OK = 1,
    H700_SPEED_SWEEP_DONE_NONE = 2
};

struct h700_speed_sweep {
    unsigned steps;
    int index;
    int best;
};

void h700_speed_sweep_start(struct h700_speed_sweep *sweep, unsigned steps);

/* Reports the outcome of the current step; returns the next action. */
enum h700_speed_sweep_action h700_speed_sweep_report(
    struct h700_speed_sweep *sweep, int step_ok);

#endif /* H700_MMC_SPEED_SWEEP_H */