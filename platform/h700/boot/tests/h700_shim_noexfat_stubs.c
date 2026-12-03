/*
 * FAT32-only shim variant: weak exFAT entries.
 *
 * fat_ro.c keeps its exFAT branches behind v->is_exfat, so the calls stay
 * reachable even when no exFAT volume can ever mount. These weak definitions
 * satisfy them without linking fat_exfat.c; if the real implementation is
 * linked, its strong definitions win and nothing here is used.
 */
#include <stdint.h>

#include "fat_ro.h"
#include "fat_exfat.h"

__attribute__((weak)) int exfat_mount(fat_vol *volume, uint32_t part_lba,
                                      const uint8_t *vbr, uint32_t partition_sectors)
{
    (void)volume;
    (void)part_lba;
    (void)vbr;
    (void)partition_sectors;
    return -1;
}

__attribute__((weak)) int exfat_opendir(fat_vol *volume, const char *path, fat_dir *dir)
{
    (void)volume;
    (void)path;
    (void)dir;
    return -1;
}

__attribute__((weak)) int exfat_readdir(fat_dir *dir, fat_dirent *entry)
{
    (void)dir;
    (void)entry;
    return 0;
}

__attribute__((weak)) void exfat_dir_at(fat_vol *volume, fat_dir *dir, const fat_dirent *entry)
{
    (void)volume;
    (void)dir;
    (void)entry;
}

__attribute__((weak)) int exfat_open(fat_vol *volume, const char *path, fat_file *file)
{
    (void)volume;
    (void)path;
    (void)file;
    return -1;
}

__attribute__((weak)) uint32_t exfat_read(fat_file *file, uint32_t offset, void *buffer, uint32_t length)
{
    (void)file;
    (void)offset;
    (void)buffer;
    (void)length;
    return 0u;
}