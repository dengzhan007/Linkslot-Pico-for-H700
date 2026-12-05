/*
 * Host reproduction for the shim's FAT open path.
 *
 * Runs the same fat_ro.c the shim links, against the real partition bytes
 * extracted from a candidate image, and prints every step the target would
 * take: mount, open "lk-payload.bin", then a raw directory listing.
 *
 * Usage: fat_partition_host_repro <partition.bin> <payload-name>
 *
 * The partition image starts at sector 0 of <partition.bin>, so the mount is
 * asked for lba 0 with the real sector count.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fat_ro.h"

#define PARTITION_SECTORS 133117u

static FILE *g_image;

static unsigned read_sector(void *context, uint32_t lba, uint32_t count, void *buffer)
{
    size_t want = (size_t)count * 512u;
    size_t got;

    (void)context;
    if (g_image == NULL || count == 0u)
        return 0u;
    if (fseek(g_image, (long)((unsigned long)lba * 512ul), SEEK_SET) != 0)
        return 0u;
    got = fread(buffer, 1u, want, g_image);
    return (unsigned)(got / 512u);
}

int main(int argc, char **argv)
{
    fat_vol volume;
    fat_file file;
    fat_dir dir;
    fat_dirent entry;
    int result;
    int shown = 0;

    if (argc < 3) {
        fprintf(stderr, "usage: %s <partition.bin> <file-name>\n", argv[0]);
        return 2;
    }
    g_image = fopen(argv[1], "rb");
    if (g_image == NULL) {
        perror(argv[1]);
        return 2;
    }

    memset(&volume, 0, sizeof volume);
    result = fat_mount_partition(&volume, read_sector, NULL, 0u, PARTITION_SECTORS);
    printf("mount rc=%d mounted=%d is_fat32=%d root_cluster=%u total_clusters=%u "
           "data_start=%u sec_per_clus=%u\n",
           result, volume.mounted, volume.is_fat32, volume.root_cluster,
           volume.total_clusters, volume.data_start, volume.sec_per_clus);
    if (result != 0)
        return 1;

    memset(&file, 0, sizeof file);
    result = fat_open(&volume, argv[2], &file);
    printf("open('%s') rc=%d size=%u first_clus=%u\n",
           argv[2], result, file.size, file.first_clus);

    if (fat_opendir(&volume, "/", &dir) == 0) {
        while (shown < 8 && fat_readdir(&dir, &entry)) {
            printf("entry '%s' size=%u clus=%u dir=%d\n", entry.name,
                   entry.size, entry.first_clus, entry.is_dir);
            ++shown;
        }
        printf("entries shown=%d\n", shown);
    } else {
        printf("opendir('/') failed\n");
    }

    fclose(g_image);
    return result != 0;
}
