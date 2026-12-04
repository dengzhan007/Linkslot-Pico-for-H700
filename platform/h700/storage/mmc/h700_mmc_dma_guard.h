/*
 * DMA guard and cache-sequencing seam for the read-only SD path.
 *
 * This module deliberately does not describe the sunxi IDMAC descriptor
 * format: that layout has not been verified against the vendor driver here, and
 * inventing it would be worse than leaving it out. What it does define is the
 * part that must be right before any transfer starts:
 *
 *   - the destination must lie inside a caller-approved window;
 *   - it must never overlap the active 32 KiB BL33 extent;
 *   - it must be cache-line aligned and block sized;
 *   - the CPU cache must be made consistent in a fixed order.
 *
 * The window is a parameter, not a constant: no address is baked in until the
 * board-level ownership evidence exists.
 */
#ifndef H700_MMC_DMA_GUARD_H
#define H700_MMC_DMA_GUARD_H

#include <stdint.h>

#define H700_MMC_DMA_ALIGNMENT 64u      /* A53 cache line */
#define H700_MMC_DMA_BLOCK_BYTES 512u

struct h700_mmc_dma_window {
    uint32_t base;
    uint32_t size;
};

struct h700_mmc_dma_policy {
    struct h700_mmc_dma_window allowed;
    uint32_t slot_base;
    uint32_t slot_end;
};

struct h700_mmc_dma_cache_ops {
    void *context;
    /* Drop stale lines so the device's writes are not overwritten later. */
    void (*invalidate)(void *context, uint32_t address, uint32_t length);
    void (*barrier)(void *context);
};

enum h700_mmc_dma_result {
    H700_MMC_DMA_OK = 0,
    H700_MMC_DMA_INVALID_ARGUMENT = -1,
    H700_MMC_DMA_WINDOW_INVALID = -2,
    H700_MMC_DMA_OUTSIDE_WINDOW = -3,
    H700_MMC_DMA_OVERLAPS_SLOT = -4,
    H700_MMC_DMA_UNALIGNED = -5,
    H700_MMC_DMA_LENGTH_INVALID = -6,
    H700_MMC_DMA_RANGE_OVERFLOW = -7
};

/* Check the policy itself: non-empty, inside 32-bit space, slot ordered. */
enum h700_mmc_dma_result h700_mmc_dma_policy_check(
    const struct h700_mmc_dma_policy *policy);

/* Check one destination range against the policy. */
enum h700_mmc_dma_result h700_mmc_dma_check_target(
    const struct h700_mmc_dma_policy *policy, uint32_t address, uint32_t length);

/* Validate, then invalidate + barrier before the device writes the buffer. */
enum h700_mmc_dma_result h700_mmc_dma_begin(
    const struct h700_mmc_dma_policy *policy,
    const struct h700_mmc_dma_cache_ops *ops,
    uint32_t address, uint32_t length);

/* Invalidate + barrier after the transfer so the CPU sees DRAM contents. */
enum h700_mmc_dma_result h700_mmc_dma_end(
    const struct h700_mmc_dma_cache_ops *ops,
    uint32_t address, uint32_t length);

const char *h700_mmc_dma_result_name(enum h700_mmc_dma_result result);

#endif /* H700_MMC_DMA_GUARD_H */