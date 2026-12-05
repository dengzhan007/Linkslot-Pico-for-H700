/*
 * Host test for the shim's single-sector cap inside h700_sunxi_mmc_fat_read.
 *
 * On silicon the capped build still ended in H700_SHIM_LOAD read-failed, while
 * the FAT layer alone (host reproduction) read the same payload correctly when
 * multi-sector requests were served one sector at a time. That points at the
 * adapter, not at fat_ro.c: clamping the chunk inside the request must still
 * return the full count, otherwise fat_read treats it as a short read.
 *
 * This test links the real adapter and replaces the two PIO entry points with
 * stubs, so the behaviour is observable without a card or a board.
 */
#include <stdio.h>
#include <string.h>

#include "h700_sunxi_mmc_fat.h"

#define SECTORS 256u
#define SECTOR_SIZE 512u

static unsigned char g_backing[SECTORS * SECTOR_SIZE];
static unsigned g_sector_calls;
static unsigned g_block_calls;
static unsigned g_block_max_blocks;
static int g_fail_blocks;

enum sunxi_mmc_read_result sunxi_mmc_read_sector(
    const struct sunxi_mmc_readonly_host *host, uint64_t sector_lba,
    void *buffer, size_t buffer_capacity, uint32_t *response)
{
    (void)host;
    (void)response;
    if (buffer_capacity < SECTOR_SIZE || sector_lba >= SECTORS)
        return SUNXI_MMC_READ_RANGE;
    ++g_sector_calls;
    memcpy(buffer, g_backing + (size_t)sector_lba * SECTOR_SIZE, SECTOR_SIZE);
    return SUNXI_MMC_READ_OK;
}

enum sunxi_mmc_read_result sunxi_mmc_read_blocks(
    const struct sunxi_mmc_readonly_host *host, uint64_t sector_lba,
    uint32_t blocks, void *buffer, size_t buffer_capacity, uint32_t *response)
{
    (void)host;
    (void)response;
    if (blocks > g_block_max_blocks)
        g_block_max_blocks = blocks;
    ++g_block_calls;
    if (g_fail_blocks)
        return SUNXI_MMC_READ_RANGE; /* what the board looks like */
    if (buffer_capacity < (size_t)blocks * SECTOR_SIZE ||
        sector_lba + blocks > SECTORS)
        return SUNXI_MMC_READ_RANGE;
    memcpy(buffer, g_backing + (size_t)sector_lba * SECTOR_SIZE,
           (size_t)blocks * SECTOR_SIZE);
    return SUNXI_MMC_READ_OK;
}

static int run_case(const char *name, uint32_t cap, int fail_blocks,
                    uint32_t blocks, unsigned expect_sector_calls,
                    unsigned expect_block_calls, unsigned expect_max_blocks,
                    unsigned expect_result)
{
    struct h700_sunxi_mmc_block_device device;
    static unsigned char buffer[4096];
    unsigned result;

    memset(&device, 0, sizeof device);
    device.host.io = (const struct sunxi_mmc_io *)&device; /* non-null only */
    device.host.sector_count = SECTORS;
    device.fat_max_blocks = cap;

    g_sector_calls = 0u;
    g_block_calls = 0u;
    g_block_max_blocks = 0u;
    g_fail_blocks = fail_blocks;

    result = h700_sunxi_mmc_fat_read(&device, 4u, blocks, buffer);

    printf("%s: result=%u sectors=%u blocks=%u max_blocks=%u\n", name, result,
           g_sector_calls, g_block_calls, g_block_max_blocks);
    if (result != expect_result) {
        printf("FAIL %s: result %u, expected %u\n", name, result, expect_result);
        return 0;
    }
    if (g_sector_calls != expect_sector_calls) {
        printf("FAIL %s: %u sector calls, expected %u\n", name, g_sector_calls,
               expect_sector_calls);
        return 0;
    }
    if (g_block_calls != expect_block_calls) {
        printf("FAIL %s: %u block calls, expected %u\n", name, g_block_calls,
               expect_block_calls);
        return 0;
    }
    if (g_block_max_blocks != expect_max_blocks) {
        printf("FAIL %s: max blocks %u, expected %u\n", name, g_block_max_blocks,
               expect_max_blocks);
        return 0;
    }
    return 1;
}

int main(void)
{
    unsigned i;

    for (i = 0u; i < sizeof g_backing; ++i)
        g_backing[i] = (unsigned char)(i & 0xffu);

    /* 1. No cap: the seven-sector request goes out as one multi-block command. */
    if (!run_case("uncapped-7", 0u, 0, 7u, 0u, 1u, 7u, 7u))
        return 1;

    /* 2. Cap=1 must still satisfy the whole request, using CMD17 only. */
    if (!run_case("capped-7", 1u, 0, 7u, 7u, 0u, 0u, 7u))
        return 1;

    /* 3. Cap=1 with the board's multi-block failure pinned on: if any
     * multi-block command were issued this would return less than 7. */
    if (!run_case("capped-7-board-fails", 1u, 1, 7u, 7u, 0u, 0u, 7u))
        return 1;

    /* 4. Single sector request stays on CMD17 with or without a cap. */
    if (!run_case("capped-1", 1u, 0, 1u, 1u, 0u, 0u, 1u))
        return 1;

    printf("PASS: cap=1 satisfies the full count on single-sector commands only\n");
    return 0;
}
