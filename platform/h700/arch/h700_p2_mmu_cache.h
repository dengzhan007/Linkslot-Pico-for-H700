/*
 * P2 decision helpers: what the entry SCTLR says, and how the approved scratch
 * window may be touched once that is known.
 *
 * Nothing here reads CP15 or executes cache maintenance. The SCTLR value comes
 * from the hardware probe; the cache calls go through caller callbacks, so the
 * decision table, the bounds and the line walk are host-testable.
 */
#ifndef H700_P2_MMU_CACHE_H
#define H700_P2_MMU_CACHE_H

#include <stdint.h>

#define H700_SCTLR_M (1u << 0)
#define H700_SCTLR_C (1u << 2)
#define H700_SCTLR_I (1u << 12)

struct h700_p2_sctlr_state {
    int mmu_enabled;
    int dcache_enabled;
    int icache_enabled;
};

enum h700_p2_branch {
    H700_P2_BRANCH_PHYSICAL_DIRECT = 0, /* M=0: no mapping, cache off */
    H700_P2_BRANCH_MAPPED_UNCACHED = 1, /* M=1, C=0 */
    H700_P2_BRANCH_CACHED = 2           /* M=1, C=1 */
};

void h700_p2_sctlr_decode(uint32_t sctlr, struct h700_p2_sctlr_state *state);
enum h700_p2_branch h700_p2_branch_for(const struct h700_p2_sctlr_state *state);
const char *h700_p2_branch_name(enum h700_p2_branch branch);
/* One sentence describing the next step this branch allows. */
const char *h700_p2_branch_next_step(enum h700_p2_branch branch);

/*
 * The only window P1 approved for scratch experiments: 4 KiB at 0x7f000000.
 * Cache maintenance outside it is refused.
 */
#define H700_P2_SCRATCH_BASE 0x7f000000u
#define H700_P2_SCRATCH_SIZE 0x00001000u
#define H700_P2_CACHE_LINE 64u

struct h700_p2_cache_io {
    void *context;
    void (*clean_line)(void *context, uint32_t address);
    void (*invalidate_line)(void *context, uint32_t address);
};

enum h700_p2_cache_result {
    H700_P2_CACHE_OK = 0,
    H700_P2_CACHE_EINVAL = -1,
    H700_P2_CACHE_ERANGE = -2
};

/* address and length must be cache-line sized and inside the scratch window. */
enum h700_p2_cache_result h700_p2_cache_clean_range(
    const struct h700_p2_cache_io *io, uint32_t address, uint32_t length);
enum h700_p2_cache_result h700_p2_cache_invalidate_range(
    const struct h700_p2_cache_io *io, uint32_t address, uint32_t length);

#endif /* H700_P2_MMU_CACHE_H */