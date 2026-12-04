#include "h700_runtime_boot.h"

enum h700_runtime_boot_result h700_runtime_boot_services(
    h700_runtime_services_v2_t *services)
{
    enum h700_runtime_bind_result admitted;

    if (services == 0)
        return H700_RUNTIME_BOOT_INVALID_ARGUMENT;

    admitted = h700_runtime_bind_validate(services);
    if (admitted != H700_RUNTIME_BIND_OK)
        return H700_RUNTIME_BOOT_NOT_ADMITTED;

    /* newlib must exist before any core allocates through it. */
    if (!services->newlib.install(services->newlib.context))
        return H700_RUNTIME_BOOT_NEWLIB_FAILED;

    /* The VFS backend must be idempotent; a second call after a core restart
     * is expected to succeed without re-initializing. */
    if (!services->vfs.install(services->vfs.context))
        return H700_RUNTIME_BOOT_VFS_FAILED;

    return H700_RUNTIME_BOOT_READY;
}

const char *h700_runtime_boot_result_name(enum h700_runtime_boot_result result)
{
    switch (result) {
    case H700_RUNTIME_BOOT_READY:
        return "ready";
    case H700_RUNTIME_BOOT_INVALID_ARGUMENT:
        return "invalid-argument";
    case H700_RUNTIME_BOOT_NOT_ADMITTED:
        return "not-admitted";
    case H700_RUNTIME_BOOT_NEWLIB_FAILED:
        return "newlib-failed";
    case H700_RUNTIME_BOOT_VFS_FAILED:
        return "vfs-failed";
    }
    return "unknown";
}