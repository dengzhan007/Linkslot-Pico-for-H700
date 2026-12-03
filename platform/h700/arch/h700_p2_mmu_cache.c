/*
 * See h700_p2_mmu_cache.h.
 */
#include "h700_p2_mmu_cache.h"

void h700_p2_sctlr_decode(uint32_t sctlr, struct h700_p2_sctlr_state *state)
{
    if (state == 0)
        return;
    state->mmu_enabled = (sctlr & H700_SCTLR_M) != 0u;
    state->dcache_enabled = (sctlr & H700_SCTLR_C) != 0u;
    state->icache_enabled = (sctlr & H700_SCTLR_I) != 0u;
}

enum h700_p2_branch h700_p2_branch_for(const struct h700_p2_sctlr_state *state)
{
    if (state == 0 || !state->mmu_enabled)
        return H700_P2_BRANCH_PHYSICAL_DIRECT;
    return state->dcache_enabled ? H700_P2_BRANCH_CACHED
                                 : H700_P2_BRANCH_MAPPED_UNCACHED;
}

const char *h700_p2_branch_name(enum h700_p2_branch branch)
{
    switch (branch) {
    case H700_P2_BRANCH_PHYSICAL_DIRECT:
        return "physical-direct";
    case H700_P2_BRANCH_MAPPED_UNCACHED:
        return "mapped-uncached";
    case H700_P2_BRANCH_CACHED:
        return "cached";
    }
    return "unknown";
}

const char *h700_p2_branch_next_step(enum h700_p2_branch branch)
{
    switch (branch) {
    case H700_P2_BRANCH_PHYSICAL_DIRECT:
        return "MMU is off: scratch writes were physical; discuss installing a map next, not cache ops";
    case H700_P2_BRANCH_MAPPED_UNCACHED:
        return "mapped but cache off: scratch writes bypass the cache; cache ops only add noise";
    case H700_P2_BRANCH_CACHED:
        return "mapped and cached: clean/invalidate the scratch window and compare readback";
    }
    return "unknown branch";
}

static int window_ok(uint32_t address, uint32_t length)
{
    uint32_t offset;

    if (length == 0u)
        return 0;
    if ((address & (H700_P2_CACHE_LINE - 1u)) != 0u)
        return 0;
    if ((length & (H700_P2_CACHE_LINE - 1u)) != 0u)
        return 0;
    if (address < H700_P2_SCRATCH_BASE)
        return 0;
    offset = address - H700_P2_SCRATCH_BASE;
    if (offset > H700_P2_SCRATCH_SIZE)
        return 0;
    if (length > H700_P2_SCRATCH_SIZE - offset)
        return 0;
    return 1;
}

static int io_ready(const struct h700_p2_cache_io *io)
{
    return io != 0 && io->clean_line != 0 && io->invalidate_line != 0;
}

enum h700_p2_cache_result h700_p2_cache_clean_range(
    const struct h700_p2_cache_io *io, uint32_t address, uint32_t length)
{
    uint32_t offset;

    if (!io_ready(io))
        return H700_P2_CACHE_EINVAL;
    if (!window_ok(address, length))
        return H700_P2_CACHE_ERANGE;
    for (offset = 0u; offset < length; offset += H700_P2_CACHE_LINE)
        io->clean_line(io->context, address + offset);
    return H700_P2_CACHE_OK;
}

enum h700_p2_cache_result h700_p2_cache_invalidate_range(
    const struct h700_p2_cache_io *io, uint32_t address, uint32_t length)
{
    uint32_t offset;

    if (!io_ready(io))
        return H700_P2_CACHE_EINVAL;
    if (!window_ok(address, length))
        return H700_P2_CACHE_ERANGE;
    for (offset = 0u; offset < length; offset += H700_P2_CACHE_LINE)
        io->invalidate_line(io->context, address + offset);
    return H700_P2_CACHE_OK;
}