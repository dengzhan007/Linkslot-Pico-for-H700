/*
 * Fixed start-up order for the aggregate services (B-side seam).
 *
 * slot-lk-runtime requires: validate descriptors, install newlib, install VFS,
 * then open a static core. This module owns the first three steps and stops at
 * the first failure; opening a core is the caller's job and is not attempted
 * here.
 *
 * Nothing is called before admission succeeds, so a half-filled descriptor can
 * never reach a service installer.
 */
#ifndef H700_RUNTIME_BOOT_H
#define H700_RUNTIME_BOOT_H

#include "h700_runtime_binding.h"

enum h700_runtime_boot_result {
    H700_RUNTIME_BOOT_READY = 0,
    H700_RUNTIME_BOOT_INVALID_ARGUMENT = -1,
    H700_RUNTIME_BOOT_NOT_ADMITTED = -2,
    H700_RUNTIME_BOOT_NEWLIB_FAILED = -3,
    H700_RUNTIME_BOOT_VFS_FAILED = -4
};

/* Runs validate -> newlib -> VFS; the caller opens a core only on READY. */
enum h700_runtime_boot_result h700_runtime_boot_services(
    h700_runtime_services_v2_t *services);

const char *h700_runtime_boot_result_name(enum h700_runtime_boot_result result);

#endif /* H700_RUNTIME_BOOT_H */
