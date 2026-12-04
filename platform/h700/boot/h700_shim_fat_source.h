/*
 * FAT-backed source for the P4 shim payload contract.
 *
 * The shim itself never mounts a file system: it consumes a bounded
 * size/read_at pair. This module is the production-shaped glue between a
 * read-only FAT volume and that contract, so the target path and the host tests
 * use one implementation instead of each keeping its own adapter.
 *
 * Mounting is split from opening on purpose: the block reader is a platform
 * callback (SDC0 PIO today), while the volume and file objects stay caller
 * owned, so nothing here allocates.
 */
#ifndef H700_SHIM_FAT_SOURCE_H
#define H700_SHIM_FAT_SOURCE_H

#include "fat_ro.h"

#include "h700_shim_payload.h"

struct h700_shim_fat_volume {
    fat_vol volume;
};

struct h700_shim_fat_source {
    /* First member: &source->source is the interface the loader expects. */
    struct h700_shim_source source;
    fat_file file;
};

/* Probe the device (MBR or bare VBR) and parse the first FAT16/32 volume. */
int h700_shim_fat_volume_mount(struct h700_shim_fat_volume *volume,
                               fat_read_fn read, void *read_context);

/* Mount a known GPT/MBR partition without probing outside its declared range. */
int h700_shim_fat_volume_mount_partition(struct h700_shim_fat_volume *volume,
                                         fat_read_fn read, void *read_context,
                                         uint32_t partition_lba,
                                         uint32_t partition_sectors);

/*
 * Open `path` inside the mounted volume and prepare the source. The file is
 * only readable; no directory change, allocation or write happens here.
 */
int h700_shim_fat_source_open(struct h700_shim_fat_source *source,
                              struct h700_shim_fat_volume *volume,
                              const char *path);

#endif /* H700_SHIM_FAT_SOURCE_H */