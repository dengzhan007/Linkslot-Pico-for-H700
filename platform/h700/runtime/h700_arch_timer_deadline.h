/*
 * Generic Timer deadline support for the H700 B stage.
 *
 * The read-only counter service already exists (h700_arch_timer.c). This module
 * only adds what a scheduler needs: microsecond/ticks conversion, deadline
 * arithmetic that survives one 64-bit wrap, and programming CNTV_CVAL through
 * caller-supplied callbacks.
 *
 * No system registers are touched here: the AArch32 "mcr p15, 0, %0, c14,
 * c3, 0" write stays in board code, so the sequencing and arithmetic are
 * host-testable without guessing trap state.
 */
#ifndef H700_ARCH_TIMER_DEADLINE_H
#define H700_ARCH_TIMER_DEADLINE_H

#include <stdint.h>

struct h700_arch_timer_deadline_io {
    void *context;
    uint64_t (*read_counter)(void *context);
    void (*write_compare)(void *context, uint64_t value);
};

enum h700_arch_timer_deadline_result {
    H700_ARCH_TIMER_DEADLINE_OK = 0,
    H700_ARCH_TIMER_DEADLINE_EINVAL = -1,
    H700_ARCH_TIMER_DEADLINE_ERANGE = -2
};

#define H700_ARCH_TIMER_DEADLINE_NEVER UINT64_MAX

/* Conversions saturate instead of wrapping. */
uint64_t h700_arch_timer_us_to_ticks(uint64_t microseconds, uint32_t frequency_hz);
uint64_t h700_arch_timer_ticks_to_us(uint64_t ticks, uint32_t frequency_hz);

/* True once now has reached or passed deadline, tolerating a single wrap. */
int h700_arch_timer_deadline_reached(uint64_t now, uint64_t deadline);

/*
 * Reads the counter, adds the requested microsecond delay and programs the
 * compare register. *deadline (optional) receives the absolute tick value.
 * Returns ERANGE without writing when the sum would overflow.
 */
enum h700_arch_timer_deadline_result h700_arch_timer_program_after_us(
    const struct h700_arch_timer_deadline_io *io,
    uint32_t frequency_hz,
    uint64_t microseconds,
    uint64_t *deadline);

/* Programs the "never" value so no compare event fires. */
enum h700_arch_timer_deadline_result h700_arch_timer_disarm_compare(
    const struct h700_arch_timer_deadline_io *io);

#endif /* H700_ARCH_TIMER_DEADLINE_H */