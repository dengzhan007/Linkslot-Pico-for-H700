/*
 * Host regression for the DMA guard and cache sequencing.
 *
 * No descriptor format is modelled: this covers the admission rules and the
 * order of cache operations, which are the parts that must hold before any
 * transfer is allowed to start.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_mmc_dma_guard.h"

static char g_log[64];
static unsigned int g_log_len;

static void record(char tag)
{
    if (g_log_len + 1u < sizeof(g_log))
        g_log[g_log_len++] = tag;
    g_log[g_log_len] = '\0';
}

static void fake_invalidate(void *context, uint32_t address, uint32_t length)
{
    (void)context; (void)address; (void)length;
    record('i');
}

static void fake_barrier(void *context)
{
    (void)context;
    record('b');
}

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

int main(void)
{
    struct h700_mmc_dma_policy policy;
    struct h700_mmc_dma_cache_ops ops;
    const uint32_t window = 0x7f000000u;
    const uint32_t slot_base = 0x4a000000u;
    const uint32_t slot_end = 0x4a008000u;

    policy.allowed.base = window;
    policy.allowed.size = 0x00100000u;   /* 1 MiB test window */
    policy.slot_base = slot_base;
    policy.slot_end = slot_end;

    check(h700_mmc_dma_policy_check(&policy) == H700_MMC_DMA_OK, "policy accepted");
    check(h700_mmc_dma_check_target(&policy, window, 4096u) == H700_MMC_DMA_OK,
          "aligned block range inside the window");
    check(h700_mmc_dma_check_target(&policy, window, 0u) == H700_MMC_DMA_LENGTH_INVALID,
          "zero length");
    check(h700_mmc_dma_check_target(&policy, window, 100u) == H700_MMC_DMA_LENGTH_INVALID,
          "length not block sized");
    check(h700_mmc_dma_check_target(&policy, window + 8u, 512u) == H700_MMC_DMA_UNALIGNED,
          "unaligned address");
    check(h700_mmc_dma_check_target(&policy, window - 512u, 512u) == H700_MMC_DMA_OUTSIDE_WINDOW,
          "below the window");
    check(h700_mmc_dma_check_target(&policy, window + 0x00100000u, 512u) == H700_MMC_DMA_OUTSIDE_WINDOW,
          "past the window");
    check(h700_mmc_dma_check_target(&policy, slot_base, 512u) == H700_MMC_DMA_OVERLAPS_SLOT,
          "slot address rejected even if the window were wider");

    policy.allowed.base = 0xfffff000u;
    policy.allowed.size = 0x00002000u;
    check(h700_mmc_dma_policy_check(&policy) == H700_MMC_DMA_WINDOW_INVALID,
          "window wrapping 32-bit space");

    policy.allowed.base = 0x4a000000u;
    policy.allowed.size = 0x00010000u;
    check(h700_mmc_dma_check_target(&policy, slot_base, 512u) == H700_MMC_DMA_OVERLAPS_SLOT,
          "window covering the slot still rejects the slot itself");

    policy.allowed.base = window;
    policy.allowed.size = 0x00100000u;
    ops.context = 0;
    ops.invalidate = fake_invalidate;
    ops.barrier = fake_barrier;

    g_log_len = 0u;
    g_log[0] = '\0';
    check(h700_mmc_dma_begin(&policy, &ops, window, 512u) == H700_MMC_DMA_OK,
          "begin accepts a valid range");
    check(strcmp(g_log, "ib") == 0, "begin invalidates then barriers");

    g_log_len = 0u;
    g_log[0] = '\0';
    check(h700_mmc_dma_end(&ops, window, 512u) == H700_MMC_DMA_OK,
          "end accepts a valid range");
    check(strcmp(g_log, "ib") == 0, "end invalidates then barriers");

    ops.invalidate = 0;
    check(h700_mmc_dma_begin(&policy, &ops, window, 512u) == H700_MMC_DMA_INVALID_ARGUMENT,
          "missing cache callback fails closed");

    check(strcmp(h700_mmc_dma_result_name(H700_MMC_DMA_OVERLAPS_SLOT), "overlaps-slot") == 0,
          "result name");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: DMA guard and cache sequencing\n");
    return 0;
}