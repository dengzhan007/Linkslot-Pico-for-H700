/*
 * Card-clock ladder for the read-only SD path.
 *
 * The module-clock calculator already accepts an arbitrary parent rate, so the
 * ladder is pure arithmetic: it builds a descending table of candidate rates
 * and picks the highest usable one. No new register field is invented here;
 * the H700 parent (pll_periph1x2) still has to be passed in by the caller once
 * its semantics are validated.
 *
 * The intended driver policy is "try the highest valid step, drop one step on
 * a data error, remember the last good rate" - the ladder only supplies the
 * table and the ordering.
 */
#ifndef H700_MMC_CLOCK_LADDER_H
#define H700_MMC_CLOCK_LADDER_H

#include <stdint.h>

#include "sunxi_mmc_module_clock.h"

#define H700_MMC_CLOCK_LADDER_MAX_STEPS 8u

struct h700_mmc_clock_step {
    uint32_t target_hz;
    uint32_t actual_hz;
    uint32_t register_value;
    uint8_t source;
    uint8_t m_divider;
    uint8_t n_exponent;
    uint8_t valid;
};

/* Fills up to max_steps entries; returns how many were written. */
unsigned h700_mmc_clock_ladder_build(
    uint32_t osc24m_hz,
    uint32_t parent_hz,
    const uint32_t *targets,
    unsigned target_count,
    struct h700_mmc_clock_step *steps,
    unsigned max_steps);

/*
 * Index of the highest valid step at or below `highest_index`.
 * Returns -1 when nothing is usable (fail closed).
 */
int h700_mmc_clock_ladder_pick(
    const struct h700_mmc_clock_step *steps,
    unsigned count,
    unsigned highest_index);

#endif /* H700_MMC_CLOCK_LADDER_H */