#include "h700_sunxi_mmc_fat.h"

#include "sunxi_mmc_pio_read.h"

static void copy_bytes(uint8_t *destination,
                       const uint8_t *source,
                       uint32_t length)
{
    uint32_t i;
    for (i = 0u; i < length; ++i)
        destination[i] = source[i];
}

__attribute__((weak)) void h700_mmc_read_probe(uint32_t lba, uint32_t count, int ok)
{
    (void)lba;
    (void)count;
    (void)ok;
}

unsigned h700_sunxi_mmc_fat_read(
    void *context,
    uint32_t lba,
    uint32_t count,
    void *buffer)
{
    struct h700_sunxi_mmc_block_device *device =
        (struct h700_sunxi_mmc_block_device *)context;
    uint8_t *destination = (uint8_t *)buffer;
    uint32_t completed = 0u;

    if (count == 0u)
        return 0u;
    if (device == 0 || buffer == 0 || device->host.io == 0 ||
        device->host.sector_count == 0u)
        return 0u;

    /* lba/count are 32-bit in fat_read_fn; reject wrap and capacity overrun. */
    if ((uint64_t)lba + count > device->host.sector_count ||
        (uint64_t)lba + count > 0x100000000ull)
        return 0u;

    while (completed < count) {
        uint8_t *target = destination + completed * SUNXI_MMC_PIO_SECTOR_SIZE;
        uint32_t chunk = count - completed;
        enum sunxi_mmc_read_result result;

        /*
         * Multi-block needs a 4-byte aligned destination and more than one
         * sector; anything else keeps the CMD17 path. Clamping below 2 is a
         * routing decision, not just a size cap: a 1-block call must not go
         * through the multi-block entry point, because that path is what fails
         * on this board.
         */
        if (device->fat_max_blocks != 0u && chunk > device->fat_max_blocks)
            chunk = device->fat_max_blocks;
        if (chunk > SUNXI_MMC_PIO_MAX_BLOCKS)
            chunk = SUNXI_MMC_PIO_MAX_BLOCKS;

        if (chunk > 1u && (((uintptr_t)target & 3u) == 0u)) {
            result = sunxi_mmc_read_blocks(
                &device->host, (uint64_t)lba + completed, chunk,
                target, (size_t)chunk * SUNXI_MMC_PIO_SECTOR_SIZE, 0);
            h700_mmc_read_probe((uint32_t)(lba + completed), chunk,
                                result == SUNXI_MMC_READ_OK);
            if (result != SUNXI_MMC_READ_OK)
                break;
            completed += chunk;
            continue;
        }

        {
            _Alignas(4) uint8_t sector[SUNXI_MMC_PIO_SECTOR_SIZE];

            result = sunxi_mmc_read_sector(
                &device->host, (uint64_t)lba + completed,
                sector, sizeof(sector), 0);
            h700_mmc_read_probe((uint32_t)(lba + completed), 1u,
                                result == SUNXI_MMC_READ_OK);
            if (result != SUNXI_MMC_READ_OK)
                break;
            copy_bytes(target, sector, SUNXI_MMC_PIO_SECTOR_SIZE);
        }
        ++completed;
    }

    return completed;
}

int h700_sunxi_mmc_fat_mount_gpt_partition(
    struct h700_sunxi_mmc_block_device *device,
    fat_vol *volume,
    const struct h700_gpt_partition *partition)
{
    uint64_t partition_sectors;

    if (device == 0 || volume == 0 || partition == 0 ||
        device->host.sector_count == 0u ||
        partition->first_lba > 0xffffffffull ||
        partition->last_lba > 0xffffffffull ||
        partition->last_lba < partition->first_lba ||
        partition->last_lba >= device->host.sector_count)
        return -1;

    partition_sectors = partition->last_lba - partition->first_lba + 1u;
    if (partition_sectors == 0u || partition_sectors > 0xffffffffull)
        return -1;

    return fat_mount_partition(
        volume, h700_sunxi_mmc_fat_read, device,
        (uint32_t)partition->first_lba, (uint32_t)partition_sectors);
}
