#include "h700_mmc_dma_guard.h"

static int add_overflows(uint32_t a, uint32_t b)
{
    return b > 0xffffffffu - a;
}

enum h700_mmc_dma_result h700_mmc_dma_policy_check(
    const struct h700_mmc_dma_policy *policy)
{
    if (policy == 0)
        return H700_MMC_DMA_INVALID_ARGUMENT;
    if (policy->allowed.size == 0u)
        return H700_MMC_DMA_WINDOW_INVALID;
    if ((policy->allowed.base & (H700_MMC_DMA_ALIGNMENT - 1u)) != 0u)
        return H700_MMC_DMA_WINDOW_INVALID;
    if (add_overflows(policy->allowed.base, policy->allowed.size))
        return H700_MMC_DMA_WINDOW_INVALID;
    if (policy->slot_base >= policy->slot_end)
        return H700_MMC_DMA_INVALID_ARGUMENT;
    return H700_MMC_DMA_OK;
}

enum h700_mmc_dma_result h700_mmc_dma_check_target(
    const struct h700_mmc_dma_policy *policy, uint32_t address, uint32_t length)
{
    enum h700_mmc_dma_result result = h700_mmc_dma_policy_check(policy);
    uint32_t end;
    uint32_t window_end;

    if (result != H700_MMC_DMA_OK)
        return result;
    if (length == 0u)
        return H700_MMC_DMA_LENGTH_INVALID;
    if ((length % H700_MMC_DMA_BLOCK_BYTES) != 0u)
        return H700_MMC_DMA_LENGTH_INVALID;
    if ((address & (H700_MMC_DMA_ALIGNMENT - 1u)) != 0u)
        return H700_MMC_DMA_UNALIGNED;
    if (add_overflows(address, length))
        return H700_MMC_DMA_RANGE_OVERFLOW;

    end = address + length;
    window_end = policy->allowed.base + policy->allowed.size;
    /* Name the more specific hazard first: the slot must never be a target,
     * even when a caller passes a window that happens to cover it. */
    if (address < policy->slot_end && end > policy->slot_base)
        return H700_MMC_DMA_OVERLAPS_SLOT;
    if (address < policy->allowed.base || end > window_end)
        return H700_MMC_DMA_OUTSIDE_WINDOW;
    return H700_MMC_DMA_OK;
}

static int ops_valid(const struct h700_mmc_dma_cache_ops *ops)
{
    return ops != 0 && ops->invalidate != 0 && ops->barrier != 0;
}

enum h700_mmc_dma_result h700_mmc_dma_begin(
    const struct h700_mmc_dma_policy *policy,
    const struct h700_mmc_dma_cache_ops *ops,
    uint32_t address, uint32_t length)
{
    enum h700_mmc_dma_result result =
        h700_mmc_dma_check_target(policy, address, length);

    if (result != H700_MMC_DMA_OK)
        return result;
    if (!ops_valid(ops))
        return H700_MMC_DMA_INVALID_ARGUMENT;
    /* Device-to-memory: drop stale lines first, then make the drop visible. */
    ops->invalidate(ops->context, address, length);
    ops->barrier(ops->context);
    return H700_MMC_DMA_OK;
}

enum h700_mmc_dma_result h700_mmc_dma_end(
    const struct h700_mmc_dma_cache_ops *ops,
    uint32_t address, uint32_t length)
{
    if (!ops_valid(ops))
        return H700_MMC_DMA_INVALID_ARGUMENT;
    if (length == 0u || (length % H700_MMC_DMA_BLOCK_BYTES) != 0u)
        return H700_MMC_DMA_LENGTH_INVALID;
    ops->invalidate(ops->context, address, length);
    ops->barrier(ops->context);
    return H700_MMC_DMA_OK;
}

const char *h700_mmc_dma_result_name(enum h700_mmc_dma_result result)
{
    switch (result) {
    case H700_MMC_DMA_OK:
        return "ok";
    case H700_MMC_DMA_INVALID_ARGUMENT:
        return "invalid-argument";
    case H700_MMC_DMA_WINDOW_INVALID:
        return "window-invalid";
    case H700_MMC_DMA_OUTSIDE_WINDOW:
        return "outside-window";
    case H700_MMC_DMA_OVERLAPS_SLOT:
        return "overlaps-slot";
    case H700_MMC_DMA_UNALIGNED:
        return "unaligned";
    case H700_MMC_DMA_LENGTH_INVALID:
        return "length-invalid";
    case H700_MMC_DMA_RANGE_OVERFLOW:
        return "range-overflow";
    }
    return "unknown";
}