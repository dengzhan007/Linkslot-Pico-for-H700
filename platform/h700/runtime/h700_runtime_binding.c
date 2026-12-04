#include "h700_runtime_binding.h"

enum h700_runtime_bind_result h700_runtime_bind_validate(
    const h700_runtime_services_v2_t *services)
{
    if (services == 0)
        return H700_RUNTIME_BIND_INVALID_ARGUMENT;

    if (services->abi_version != H700_RUNTIME_SERVICES_ABI_VERSION ||
        services->struct_size != (uint32_t)sizeof(h700_runtime_services_v2_t))
        return H700_RUNTIME_BIND_BAD_AGGREGATE;

    if (services->time.abi_version != H700_TIME_ABI_VERSION ||
        services->time.struct_size != (uint32_t)sizeof(h700_time_service_v1_t) ||
        services->time.monotonic_ms == 0)
        return H700_RUNTIME_BIND_BAD_TIME;

    if (services->input.abi_version != H700_INPUT_ABI_VERSION ||
        services->input.struct_size != (uint32_t)sizeof(h700_input_service_v1_t) ||
        services->input.drain == 0)
        return H700_RUNTIME_BIND_BAD_INPUT;

    if (services->newlib.abi_version != H700_NEWLIB_SERVICE_ABI_VERSION ||
        services->newlib.struct_size != (uint32_t)sizeof(h700_newlib_service_v1_t) ||
        services->newlib.install == 0)
        return H700_RUNTIME_BIND_BAD_NEWLIB;

    if (services->vfs.abi_version != H700_VFS_SERVICE_ABI_VERSION ||
        services->vfs.struct_size != (uint32_t)sizeof(h700_vfs_service_v1_t) ||
        services->vfs.install == 0)
        return H700_RUNTIME_BIND_BAD_VFS;

    return H700_RUNTIME_BIND_OK;
}

const char *h700_runtime_bind_result_name(enum h700_runtime_bind_result result)
{
    switch (result) {
    case H700_RUNTIME_BIND_OK:
        return "ok";
    case H700_RUNTIME_BIND_INVALID_ARGUMENT:
        return "invalid-argument";
    case H700_RUNTIME_BIND_BAD_AGGREGATE:
        return "bad-aggregate";
    case H700_RUNTIME_BIND_BAD_TIME:
        return "bad-time";
    case H700_RUNTIME_BIND_BAD_INPUT:
        return "bad-input";
    case H700_RUNTIME_BIND_BAD_NEWLIB:
        return "bad-newlib";
    case H700_RUNTIME_BIND_BAD_VFS:
        return "bad-vfs";
    }
    return "unknown";
}