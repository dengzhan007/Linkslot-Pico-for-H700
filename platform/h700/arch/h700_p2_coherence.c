/*
 * See h700_p2_coherence.h.
 */
#include "h700_p2_coherence.h"

#include <stdint.h>

uint32_t h700_p2_coherence_pattern(uint32_t index)
{
    return 0x5a5a0000u | (index & 0xffffu);
}

static uint32_t window_is_valid(uintptr_t base, uint32_t bytes)
{
    if (base == 0u || bytes == 0u)
        return 0u;
    if ((base & (H700_P2_COHERENCE_LINE - 1u)) != 0u)
        return 0u;
    if ((bytes & (H700_P2_COHERENCE_LINE - 1u)) != 0u)
        return 0u;
    return 1u;
}

uint32_t h700_p2_coherence_check(void *base, uint32_t bytes,
                                 const struct h700_p2_cache_ops *ops)
{
    uintptr_t start = (uintptr_t)base;
    volatile uint32_t *window = (volatile uint32_t *)base;
    uint32_t words;
    uint32_t lines;
    uint32_t index;
    uint32_t line;
    uint32_t mismatches = 0u;

    if (ops == 0 || ops->clean_line == 0 || ops->invalidate_line == 0)
        return 0xffffffffu;
    if (!window_is_valid(start, bytes))
        return 0xffffffffu;

    words = bytes / 4u;
    lines = bytes / H700_P2_COHERENCE_LINE;

    for (index = 0u; index < words; ++index)
        window[index] = h700_p2_coherence_pattern(index);

    for (line = 0u; line < lines; ++line)
        ops->clean_line(ops->context, (uint32_t)(start + line * H700_P2_COHERENCE_LINE));
    if (ops->barrier != 0)
        ops->barrier(ops->context);

    for (line = 0u; line < lines; ++line)
        ops->invalidate_line(ops->context, (uint32_t)(start + line * H700_P2_COHERENCE_LINE));
    if (ops->barrier != 0)
        ops->barrier(ops->context);

    for (index = 0u; index < words; ++index) {
        if (window[index] != h700_p2_coherence_pattern(index))
            ++mismatches;
    }
    return mismatches;
}

#if defined(__arm__) && !defined(__aarch64__)

void h700_p2_cache_clean_line(void *context, uint32_t address)
{
    (void)context;
    __asm__ volatile("mcr p15, 0, %0, c7, c10, 1" :: "r"(address) : "memory");
}

void h700_p2_cache_invalidate_line(void *context, uint32_t address)
{
    (void)context;
    __asm__ volatile("mcr p15, 0, %0, c7, c6, 1" :: "r"(address) : "memory");
}

void h700_p2_cache_barrier(void *context)
{
    (void)context;
    __asm__ volatile("dsb sy" ::: "memory");
}

#endif /* __arm__ */