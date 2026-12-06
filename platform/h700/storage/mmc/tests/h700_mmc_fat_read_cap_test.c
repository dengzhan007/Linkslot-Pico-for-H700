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
#include <stdlib.h>
#include <string.h>

#include "h700_sunxi_mmc_fat.h"
#include "fat_ro.h"

#define SECTORS 256u
#define SECTOR_SIZE 512u

static unsigned char g_backing[SECTORS * SECTOR_SIZE];
/* When set, the stubs serve this buffer instead of g_backing. */
static const unsigned char *g_data;
static size_t g_data_bytes;
/* When set, the stubs read straight out of the whole-disk image. */
static FILE *g_disk;

static int disk_read(uint64_t lba, unsigned blocks, void *buffer)
{
    if (fseek(g_disk, (long)(lba * 512u), SEEK_SET) != 0)
        return -1;
    if (fread(buffer, 512u, blocks, g_disk) != blocks)
        return -1;
    return 0;
}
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
    if (buffer_capacity < SECTOR_SIZE)
        return SUNXI_MMC_READ_RANGE;
    if (g_disk != NULL) {
        ++g_sector_calls;
        return disk_read(sector_lba, 1u, buffer) == 0 ? SUNXI_MMC_READ_OK
                                                       : SUNXI_MMC_READ_RANGE;
    }
    if (g_data != 0) {
        if ((size_t)(sector_lba + 1u) * SECTOR_SIZE > g_data_bytes)
            return SUNXI_MMC_READ_RANGE;
        ++g_sector_calls;
        memcpy(buffer, g_data + (size_t)sector_lba * SECTOR_SIZE, SECTOR_SIZE);
        return SUNXI_MMC_READ_OK;
    }
    if (sector_lba >= SECTORS)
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
    if (g_fail_blocks && blocks > 1u)
        return SUNXI_MMC_READ_RANGE; /* CMD18 is what the board rejects */
    if (g_disk != NULL)
        return disk_read(sector_lba, blocks, buffer) == 0 ? SUNXI_MMC_READ_OK
                                                          : SUNXI_MMC_READ_RANGE;
    if (buffer_capacity < (size_t)blocks * SECTOR_SIZE ||
        sector_lba + blocks > SECTORS)
        return SUNXI_MMC_READ_RANGE;
    if (g_data != 0) {
        if ((size_t)(sector_lba + blocks) * SECTOR_SIZE > g_data_bytes)
            return SUNXI_MMC_READ_RANGE;
        memcpy(buffer, g_data + (size_t)sector_lba * SECTOR_SIZE,
               (size_t)blocks * SECTOR_SIZE);
        return SUNXI_MMC_READ_OK;
    }
    memcpy(buffer, g_backing + (size_t)sector_lba * SECTOR_SIZE,
           (size_t)blocks * SECTOR_SIZE);
    return SUNXI_MMC_READ_OK;
}

static int run_case(const char *name, uint32_t cap, int fail_blocks,
                    uint32_t blocks, unsigned expect_commands,
                    unsigned expect_max_blocks, unsigned expect_result)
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
    if (g_sector_calls + g_block_calls != expect_commands) {
        printf("FAIL %s: %u commands, expected %u\n", name,
               g_sector_calls + g_block_calls, expect_commands);
        return 0;
    }
    if (g_block_max_blocks != expect_max_blocks) {
        printf("FAIL %s: max blocks %u, expected %u\n", name, g_block_max_blocks,
               expect_max_blocks);
        return 0;
    }
    return 1;
}

/*
 * Full chain: the real adapter is the FAT read callback, the PIO layer is
 * stubbed from the real partition bytes, and multi-block is pinned to fail the
 * way the board behaves. If this reads the whole payload, then FAT + adapter
 * are not the silicon failure and the remaining suspect is the real CMD17 path.
 */
static int run_partition(const char *path, const char *name)
{
    static unsigned char backing[133117u * 512u];
    struct h700_sunxi_mmc_block_device device;
    fat_vol volume;
    fat_file file;
    static unsigned char payload[8192];
    FILE *image;
    uint32_t offset;
    uint32_t got;

    image = fopen(path, "rb");
    if (image == NULL) {
        perror(path);
        return 1;
    }
    if (fread(backing, 1u, sizeof backing, image) != sizeof backing) {
        printf("FAIL: partition file is shorter than %u bytes\n",
               (unsigned)sizeof backing);
        fclose(image);
        return 1;
    }
    fclose(image);
    g_data = backing;
    g_data_bytes = sizeof backing;

    memset(&device, 0, sizeof device);
    device.host.io = (const struct sunxi_mmc_io *)&device;
    device.host.sector_count = 133117u;
    device.fat_max_blocks = 1u; /* the shim's setting */
    g_fail_blocks = 1;          /* the board's multi-block behaviour */
    g_sector_calls = 0u;
    g_block_calls = 0u;
    g_block_max_blocks = 0u;

    memset(&volume, 0, sizeof volume);
    if (fat_mount_partition(&volume, h700_sunxi_mmc_fat_read, &device, 0u,
                            133117u) != 0) {
        printf("FAIL: mount\n");
        return 1;
    }
    memset(&file, 0, sizeof file);
    if (fat_open(&volume, name, &file) != 0) {
        printf("FAIL: open %s\n", name);
        return 1;
    }
    printf("adapter chain: size=%u first_clus=%u\n", file.size, file.first_clus);

    offset = 0u;
    while (offset < file.size) {
        uint32_t chunk = file.size - offset;
        if (chunk > 4096u)
            chunk = 4096u;
        got = fat_read(&file, offset, payload + offset, chunk);
        if (got != chunk) {
            printf("FAIL: read at +%u asked %u got %u (sector_calls=%u block_calls=%u)\n",
                   offset, chunk, got, g_sector_calls, g_block_calls);
            return 1;
        }
        offset += chunk;
    }
    printf("PASS: adapter chain read %u bytes with device multi-block disabled\n",
           file.size);
    return 0;
}

/*
 * Whole-disk mode: the same chain with an absolute partition LBA, which is what
 * the board does. The partition must live at `part_lba` inside the image.
 */
static int run_disk(const char *path, const char *name, uint32_t part_lba,
                    uint32_t sectors)
{
    struct h700_sunxi_mmc_block_device device;
    fat_vol volume;
    fat_file file;
    static unsigned char payload[8192];
    uint32_t offset;

    g_disk = fopen(path, "rb");
    if (g_disk == NULL) {
        perror(path);
        return 1;
    }

    memset(&device, 0, sizeof device);
    device.host.io = (const struct sunxi_mmc_io *)&device;
    device.host.sector_count = (uint64_t)part_lba + sectors;
    device.fat_max_blocks = 1u;
    g_fail_blocks = 1;
    g_sector_calls = 0u;
    g_block_calls = 0u;
    g_block_max_blocks = 0u;

    memset(&volume, 0, sizeof volume);
    if (fat_mount_partition(&volume, h700_sunxi_mmc_fat_read, &device, part_lba,
                            sectors) != 0) {
        printf("FAIL: mount at lba %u\n", part_lba);
        fclose(g_disk);
        return 1;
    }
    printf("disk chain: part_lba=%u data_start=%u root=%u\n", part_lba,
           volume.data_start, volume.root_cluster);
    memset(&file, 0, sizeof file);
    if (fat_open(&volume, name, &file) != 0) {
        printf("FAIL: open %s\n", name);
        fclose(g_disk);
        return 1;
    }
    printf("disk chain: size=%u first_clus=%u\n", file.size, file.first_clus);

    /* Exactly the loader's pattern: 64-byte header first, then 4096-byte
     * payload chunks. Reading from offset 0 instead takes fat_ro's
     * whole-cluster fast path and never exercises the partial-cluster branch
     * that the board actually fails in. */
    {
        uint32_t header[16];

        if (fat_read(&file, 0u, header, 64u) != 64u) {
            printf("FAIL: header read\n");
            fclose(g_disk);
            return 1;
        }
        printf("disk chain: header magic=0x%08x\n", header[0]);
    }

    for (offset = 64u; offset < file.size;) {
        uint32_t chunk = file.size - offset;
        uint32_t got;

        if (chunk > 4096u)
            chunk = 4096u;
        got = fat_read(&file, offset, payload + (offset - 64u), chunk);
        printf("disk chain: read +%u len=%u got=%u\n", offset, chunk, got);
        if (got != chunk) {
            printf("FAIL: read at +%u asked %u got %u (sectors=%u blocks=%u)\n",
                   offset, chunk, got, g_sector_calls, g_block_calls);
            fclose(g_disk);
            return 1;
        }
        offset += chunk;
    }
    printf("PASS: disk chain read %u bytes at absolute lba %u, single-sector only\n",
           file.size, part_lba);
    fclose(g_disk);
    return 0;
}

int main(int argc, char **argv)
{
    unsigned i;

    if (argc >= 4)
        return run_disk(argv[1], argv[2], (uint32_t)strtoul(argv[3], NULL, 0),
                        133117u);
    if (argc >= 3)
        return run_partition(argv[1], argv[2]);

    for (i = 0u; i < sizeof g_backing; ++i)
        g_backing[i] = (unsigned char)(i & 0xffu);

    /* 1. No cap: the seven-sector request goes out as one multi-block command. */
    if (!run_case("uncapped-7", 0u, 0, 7u, 1u, 7u, 7u))
        return 1;

    /* 2. Cap=1 must still satisfy the whole request, and route every command
     * through the single-sector entry point (no multi-block call at all). */
    if (!run_case("capped-7", 1u, 0, 7u, 7u, 0u, 7u))
        return 1;

    /* 3. Cap=1 with multi-block rejected the way the board does: the read must
     * still complete, which is only possible if no CMD18 is issued. */
    if (!run_case("capped-7-board-fails", 1u, 1, 7u, 7u, 0u, 7u))
        return 1;

    /* 4. Single sector request stays on one command with or without a cap. */
    if (!run_case("capped-1", 1u, 0, 1u, 1u, 0u, 1u))
        return 1;

    printf("PASS: cap=1 satisfies the full count on single-sector commands only\n");
    return 0;
}
