#ifndef H700_P2_COHERENCE_H
#define H700_P2_COHERENCE_H

#include <stdint.h>

/*
 * P2 step 3: does a scratch write actually reach DRAM once caches are on?
 *
 * The MMU/cache step showed that read-back matches right after a write, but with
 * a write-back data cache that alone cannot distinguish "the word is in DRAM"
 * from "the word is only in the cache". This module performs the discriminating
 * sequence inside one 4 KiB window:
 *
 *   write pattern -> clean every line to PoC -> invalidate every line -> re-read
 *
 * After the invalidate, any read must come from DRAM. A mismatch therefore means
 * the clean did not cover the window, the mapping is not what we think it is, or
 * the cache line size assumption is wrong - each of which is worth knowing.
 *
 * `base` is a real buffer: the target passes its physical scratch page, host\n * tests pass an aligned 4 KiB array, so the same code is exercised on both.\n *\n * The cache operations are injected as callbacks so the ordering and the
 * line walk are host-testable; only the CP15 primitives themselves are target-
 * only. Nothing outside [base, base+bytes) is touched and no MVA outside the
 * window is ever passed to a callback.
 */

#define H700_P2_COHERENCE_LINE 64u

struct h700_p2_cache_ops {
    void *context;
    void (*clean_line)(void *context, uint32_t address);      /* clean by MVA to PoC */
    void (*invalidate_line)(void *context, uint32_t address); /* invalidate by MVA */
    void (*barrier)(void *context);                            /* DSB between phases */
};

/* Address-derived so an unchanged value cannot be a pre-existing pattern. */
uint32_t h700_p2_coherence_pattern(uint32_t index);

/* Returns the number of mismatching words, or UINT32_MAX on invalid arguments
 * (including a window that is not a whole number of 64-byte lines). */
uint32_t h700_p2_coherence_check(void *base, uint32_t bytes,
                                 const struct h700_p2_cache_ops *ops);

#if defined(__arm__) && !defined(__aarch64__)
/* Target-side CP15 primitives for the callbacks above. */
void h700_p2_cache_clean_line(void *context, uint32_t address);
void h700_p2_cache_invalidate_line(void *context, uint32_t address);
void h700_p2_cache_barrier(void *context);
#endif

#endif /* H700_P2_COHERENCE_H */