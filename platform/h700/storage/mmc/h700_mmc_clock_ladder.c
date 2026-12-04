#include "h700_mmc_clock_ladder.h"

unsigned h700_mmc_clock_ladder_build(
    uint32_t osc24m_hz,
    uint32_t parent_hz,
    const uint32_t *targets,
    unsigned target_count,
    struct h700_mmc_clock_step *steps,
    unsigned max_steps)
{
    unsigned written = 0u;
    unsigned index;

    if (targets == 0 || steps == 0 || max_steps == 0u)
        return 0u;

    for (index = 0u; index < target_count && written < max_steps; ++index) {
        struct sunxi_mmc_module_clock_config config;
        struct h700_mmc_clock_step *step = &steps[written];
        int result = sunxi_mmc_calculate_module_clock(
            targets[index], osc24m_hz, parent_hz, &config);

        step->target_hz = targets[index];
        step->valid = (uint8_t)(result == SUNXI_MMC_MODULE_CLOCK_OK);
        if (step->valid) {
            step->actual_hz = config.actual_hz;
            step->register_value = config.register_value;
            step->source = config.source;
            step->m_divider = config.m_divider;
            step->n_exponent = config.n_exponent;
        } else {
            step->actual_hz = 0u;
            step->register_value = 0u;
            step->source = 0u;
            step->m_divider = 0u;
            step->n_exponent = 0u;
        }
        ++written;
    }

    return written;
}

int h700_mmc_clock_ladder_pick(
    const struct h700_mmc_clock_step *steps,
    unsigned count,
    unsigned highest_index)
{
    unsigned index;

    if (steps == 0 || count == 0u)
        return -1;
    if (highest_index >= count)
        highest_index = count - 1u;

    for (index = highest_index + 1u; index > 0u; --index) {
        if (steps[index - 1u].valid)
            return (int)(index - 1u);
    }
    return -1;
}