/*
 * See h700_arch_timer_deadline.h.
 */
#include "h700_arch_timer_deadline.h"

static int deadline_io_ready(const struct h700_arch_timer_deadline_io *io)
{
    return io != 0 && io->read_counter != 0 && io->write_compare != 0;
}

uint64_t h700_arch_timer_us_to_ticks(uint64_t microseconds, uint32_t frequency_hz)
{
    uint64_t whole_seconds;
    uint64_t remainder;
    uint64_t ticks;

    if (frequency_hz == 0u)
        return 0u;

    /*
     * Common case (24 MHz HOSC, 48 MHz and friends): the frequency is a whole
     * number of MHz, so the microsecond scale cancels exactly and no 64-bit
     * division or ABI helper is needed.
     */
    if ((frequency_hz % 1000000u) == 0u) {
        uint64_t per_us = (uint64_t)(frequency_hz / 1000000u);
        if (microseconds > (UINT64_MAX / per_us))
            return UINT64_MAX;
        return microseconds * per_us;
    }

    whole_seconds = microseconds / 1000000u;
    remainder = microseconds % 1000000u;

    if (whole_seconds > (UINT64_MAX / (uint64_t)frequency_hz))
        return UINT64_MAX;
    ticks = whole_seconds * (uint64_t)frequency_hz;

    /* remainder < 1e6, frequency < 2^32: the product fits in 64 bits. */
    ticks += (remainder * (uint64_t)frequency_hz) / 1000000u;
    return ticks;
}

uint64_t h700_arch_timer_ticks_to_us(uint64_t ticks, uint32_t frequency_hz)
{
    uint64_t whole_seconds;
    uint64_t remainder;

    if (frequency_hz == 0u)
        return 0u;

    whole_seconds = ticks / (uint64_t)frequency_hz;
    remainder = ticks % (uint64_t)frequency_hz;

    if (whole_seconds > (UINT64_MAX / 1000000u))
        return UINT64_MAX;
    return whole_seconds * 1000000u +
           (remainder * 1000000u) / (uint64_t)frequency_hz;
}

int h700_arch_timer_deadline_reached(uint64_t now, uint64_t deadline)
{
    /* Signed difference collapses a single 64-bit wrap into "already passed". */
    return (int64_t)(now - deadline) >= 0;
}

enum h700_arch_timer_deadline_result h700_arch_timer_program_after_us(
    const struct h700_arch_timer_deadline_io *io,
    uint32_t frequency_hz,
    uint64_t microseconds,
    uint64_t *deadline)
{
    uint64_t ticks;
    uint64_t now;
    uint64_t target;

    if (!deadline_io_ready(io) || frequency_hz == 0u)
        return H700_ARCH_TIMER_DEADLINE_EINVAL;

    ticks = h700_arch_timer_us_to_ticks(microseconds, frequency_hz);
    now = io->read_counter(io->context);
    if (ticks > (UINT64_MAX - now))
        return H700_ARCH_TIMER_DEADLINE_ERANGE;

    target = now + ticks;
    io->write_compare(io->context, target);
    if (deadline != 0)
        *deadline = target;
    return H700_ARCH_TIMER_DEADLINE_OK;
}

enum h700_arch_timer_deadline_result h700_arch_timer_disarm_compare(
    const struct h700_arch_timer_deadline_io *io)
{
    if (!deadline_io_ready(io))
        return H700_ARCH_TIMER_DEADLINE_EINVAL;
    io->write_compare(io->context, H700_ARCH_TIMER_DEADLINE_NEVER);
    return H700_ARCH_TIMER_DEADLINE_OK;
}