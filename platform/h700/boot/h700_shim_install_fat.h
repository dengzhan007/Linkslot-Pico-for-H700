/*
 * Binds the payload installer to a read/write FAT volume.
 *
 * Everything lives under /linkSlot except the package itself, which sits at the
 * card root (/update.pkg). Names are passed through unchanged; fat_wr_put
 * creates the long-name entries.
 */
#ifndef H700_SHIM_INSTALL_FAT_H
#define H700_SHIM_INSTALL_FAT_H

#include "fat_ro.h"

#include "h700_shim_installer.h"

struct h700_shim_install_fat {
    fat_vol *volume;
};

/* Deletes the package so a rejected one is not retried. */
int h700_shim_install_fat_reject_package(void *context);

void h700_shim_install_fat_bind(const struct h700_shim_install_fat *fat,
                                struct h700_shim_install_host *host);

#endif /* H700_SHIM_INSTALL_FAT_H */
