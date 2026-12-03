/*
 * Host regression for the P2 decision table and scratch-only cache walk.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_p2_mmu_cache.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 1; } \
} while (0)

static uint32_t g_ops[64];
static unsigned g_count;

static void clean(void *context, uint32_t address)
{
    (void)context;
    if (g_count < 64u) g_ops[g_count] = address;
    g_count++;
}

static void invalidate(void *context, uint32_t address)
{
    (void)context;
    if (g_count < 64u) g_ops[g_count] = address;
    g_count++;
}

int main(void)
{
    struct h700_p2_sctlr_state state;
    struct h700_p2_cache_io io;

    /* Decode + branch table. */
    h700_p2_sctlr_decode(H700_SCTLR_M | H700_SCTLR_C | H700_SCTLR_I, &state);
    CHECK(state.mmu_enabled && state.dcache_enabled && state.icache_enabled, "decode all set");
    CHECK(h700_p2_branch_for(&state) == H700_P2_BRANCH_CACHED, "M=1 C=1 is cached");

    h700_p2_sctlr_decode(H700_SCTLR_M, &state);
    CHECK(state.mmu_enabled && !state.dcache_enabled, "decode M only");
    CHECK(h700_p2_branch_for(&state) == H700_P2_BRANCH_MAPPED_UNCACHED, "M=1 C=0 uncached");

    h700_p2_sctlr_decode(0u, &state);
    CHECK(!state.mmu_enabled, "decode zero");
    CHECK(h700_p2_branch_for(&state) == H700_P2_BRANCH_PHYSICAL_DIRECT, "M=0 physical");
    CHECK(h700_p2_branch_for(0) == H700_P2_BRANCH_PHYSICAL_DIRECT, "NULL state is physical");

    CHECK(strcmp(h700_p2_branch_name(H700_P2_BRANCH_CACHED), "cached") == 0, "name cached");
    CHECK(strcmp(h700_p2_branch_name((enum h700_p2_branch)99), "unknown") == 0, "name unknown");
    CHECK(h700_p2_branch_next_step(H700_P2_BRANCH_PHYSICAL_DIRECT)[0] != '\0', "next step text");

    /* Cache walk over the approved window. */
    io.context = 0;
    io.clean_line = clean;
    io.invalidate_line = invalidate;

    g_count = 0;
    CHECK(h700_p2_cache_clean_range(&io, H700_P2_SCRATCH_BASE, 128u) == H700_P2_CACHE_OK,
          "clean two lines");
    CHECK(g_count == 2u, "two clean calls");
    CHECK(g_ops[0] == H700_P2_SCRATCH_BASE && g_ops[1] == H700_P2_SCRATCH_BASE + 64u,
          "line addresses");

    g_count = 0;
    CHECK(h700_p2_cache_invalidate_range(&io, H700_P2_SCRATCH_BASE + 64u, 64u) ==
          H700_P2_CACHE_OK, "invalidate one line");
    CHECK(g_count == 1u && g_ops[0] == H700_P2_SCRATCH_BASE + 64u, "invalidate address");

    /* Full window is allowed: 4096 / 64 lines. */
    g_count = 0;
    CHECK(h700_p2_cache_clean_range(&io, H700_P2_SCRATCH_BASE, H700_P2_SCRATCH_SIZE) ==
          H700_P2_CACHE_OK, "clean whole window");
    CHECK(g_count == 64u, "64 lines in the window");

    /* Rejections keep the callback count untouched. */
    g_count = 0;
    CHECK(h700_p2_cache_clean_range(&io, H700_P2_SCRATCH_BASE + 8u, 64u) ==
          H700_P2_CACHE_ERANGE, "unaligned address");
    CHECK(h700_p2_cache_clean_range(&io, H700_P2_SCRATCH_BASE, 100u) ==
          H700_P2_CACHE_ERANGE, "unaligned length");
    CHECK(h700_p2_cache_clean_range(&io, H700_P2_SCRATCH_BASE, 0u) ==
          H700_P2_CACHE_ERANGE, "zero length");
    CHECK(h700_p2_cache_clean_range(&io, H700_P2_SCRATCH_BASE - 64u, 64u) ==
          H700_P2_CACHE_ERANGE, "before the window");
    CHECK(h700_p2_cache_clean_range(&io, H700_P2_SCRATCH_BASE + H700_P2_SCRATCH_SIZE, 64u) ==
          H700_P2_CACHE_ERANGE, "at the window end");
    CHECK(h700_p2_cache_clean_range(&io, H700_P2_SCRATCH_BASE, H700_P2_SCRATCH_SIZE + 64u) ==
          H700_P2_CACHE_ERANGE, "past the window end");
    CHECK(h700_p2_cache_clean_range(0, H700_P2_SCRATCH_BASE, 64u) ==
          H700_P2_CACHE_EINVAL, "NULL io");
    io.invalidate_line = 0;
    CHECK(h700_p2_cache_invalidate_range(&io, H700_P2_SCRATCH_BASE, 64u) ==
          H700_P2_CACHE_EINVAL, "missing callback");
    CHECK(g_count == 0u, "rejections never call the callback");

    printf("PASS: P2 decision table and scratch cache walk\n");
    return 0;
}