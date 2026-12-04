#include "h700_shim_fat_source.h"

static uint32_t shim_fat_size(void *context)
{
    return ((const fat_file *)context)->size;
}

static int shim_fat_read_at(void *context, uint32_t offset, void *destination,
                            uint32_t length)
{
    fat_file *file = (fat_file *)context;

    if (length == 0u)
        return 0;
    /* fat_read may return less at EOF; the loader requires exactly length. */
    return fat_read(file, offset, destination, length) == length ? 0 : -1;
}

int h700_shim_fat_volume_mount(struct h700_shim_fat_volume *volume,
                               fat_read_fn read, void *read_context)
{
    if (volume == 0 || read == 0)
        return -1;
    return fat_mount(&volume->volume, read, read_context);
}

int h700_shim_fat_volume_mount_partition(struct h700_shim_fat_volume *volume,
                                         fat_read_fn read, void *read_context,
                                         uint32_t partition_lba,
                                         uint32_t partition_sectors)
{
    if (volume == 0 || read == 0 || partition_sectors == 0u)
        return -1;
    return fat_mount_partition(&volume->volume, read, read_context,
                               partition_lba, partition_sectors);
}

int h700_shim_fat_source_open(struct h700_shim_fat_source *source,
                              struct h700_shim_fat_volume *volume,
                              const char *path)
{
    if (source == 0 || volume == 0 || path == 0 || path[0] == '\0')
        return -1;
    if (fat_open(&volume->volume, path, &source->file) != 0)
        return -1;
    if (source->file.size == 0u)
        return -1;
    source->source.context = &source->file;
    source->source.size = shim_fat_size;
    source->source.read_at = shim_fat_read_at;
    return 0;
}