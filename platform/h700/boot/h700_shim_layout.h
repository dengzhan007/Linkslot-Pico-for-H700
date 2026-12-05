/*
 * P4 shim storage layout: where the shim looks for its payload.
 *
 * Corrected 2026-12-05 by reading each partition's first sector instead of
 * trusting partition names:
 *   entry 7 "primary"  LBA 2,793,472  sectors 133,117  OEM "mkfs.fat", "FAT32"
 * The names mislead: entry 4 "boot" starts with "ANDROID!" (an Android boot
 * image) and entry 2 "boot-resource" carries no FAT type. Both an earlier
 * GPT "first basic-data entry" guess (73,728) and a name-based guess (303,104)
 * were wrong, and mtools said "non DOS media" for each.
 *
 * One header so the shim and the host packers cannot drift apart.
 */
#ifndef H700_SHIM_LAYOUT_H
#define H700_SHIM_LAYOUT_H

#define H700_SHIM_BOOT_PARTITION_LBA 2793472u
#define H700_SHIM_BOOT_PARTITION_SECTORS 133117u

#endif /* H700_SHIM_LAYOUT_H */