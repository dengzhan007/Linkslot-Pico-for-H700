/*
 * Small, freestanding global-deadline state machine shared by the P4 backend
 * and host tests. This contains policy only; it does not read architectural
 * registers or establish a hardware timer source.
 */
#ifndef H700_SHIM_DEADLINE_H
#define H700_SHIM_DEADLINE_H

#include <stdint.h>

#define H700_SHIM_DEADLINE_MIN_HZ 1000000u
#define H700_SHIM_DEADLINE_MAX_HZ 100000000u
#define H700_SHIM_DEADLINE_STAGNANT_LIMIT 65536u

struct h700_shim_deadline {
    uint64_t entry_ticks;
    uint64_t last_ticks;
    uint32_t frequency_hz;
    uint32_t stagnant_reads;
    uint32_t valid;
};

/*
 * A valid timer must have a plausible architectural CNTFRQ and advance both
 * during the initialization probe and since the earlier shim-entry sample.
 */
static inline int h700_shim_deadline_init(
    struct h700_shim_deadline *state,
    uint64_t entry_ticks,
    uint64_t probe_before,
    uint64_t probe_after,
    uint32_t frequency_hz)
{
    if (state == 0)
        return -1;

    state->entry_ticks = entry_ticks;
    state->last_ticks = probe_after;
    state->frequency_hz = frequency_hz;
    state->stagnant_reads = 0u;
    state->valid =
        (frequency_hz >= H700_SHIM_DEADLINE_MIN_HZ &&
         frequency_hz <= H700_SHIM_DEADLINE_MAX_HZ &&
         probe_after != probe_before &&
         probe_after != entry_ticks) ? 1u : 0u;
    return state->valid != 0u ? 0 : -1;
}

/*
 * Unsigned subtraction handles counter wrap. Repeated identical samples are
 * tolerated briefly (the architectural counter may tick slower than one
 * function call), but a sustained stall permanently invalidates the source.
 */
static inline int h700_shim_deadline_expired(
    struct h700_shim_deadline *state,
    uint64_t now_ticks,
    uint32_t budget_seconds)
{
    if (state == 0 || state->valid == 0u ||
        state->frequency_hz == 0u || budget_seconds == 0u)
        return 1;

    if (now_ticks == state->last_ticks) {
        if (state->stagnant_reads < H700_SHIM_DEADLINE_STAGNANT_LIMIT)
            ++state->stagnant_reads;
        if (state->stagnant_reads >= H700_SHIM_DEADLINE_STAGNANT_LIMIT) {
            state->valid = 0u;
            return 1;
        }
    } else {
        state->last_ticks = now_ticks;
        state->stagnant_reads = 0u;
    }

    return (now_ticks - state->entry_ticks) >=
           (uint64_t)state->frequency_hz * budget_seconds;
}

#endif /* H700_SHIM_DEADLINE_H */
