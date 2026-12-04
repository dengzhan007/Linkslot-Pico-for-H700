/* Host regression for the runtime services admission check. */
#include <stdio.h>
#include <string.h>

#include "../h700_runtime_binding.h"

static uint64_t fake_ms(void *context)
{
    (void)context;
    return 0u;
}

static size_t fake_drain(void *context, h700_input_event_t *out, size_t capacity)
{
    (void)context;
    (void)out;
    (void)capacity;
    return 0u;
}

static bool fake_install(void *context)
{
    (void)context;
    return true;
}

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

static void build(h700_runtime_services_v2_t *services)
{
    memset(services, 0, sizeof(*services));
    services->abi_version = H700_RUNTIME_SERVICES_ABI_VERSION;
    services->struct_size = (uint32_t)sizeof(*services);
    services->time.abi_version = H700_TIME_ABI_VERSION;
    services->time.struct_size = (uint32_t)sizeof(h700_time_service_v1_t);
    services->time.monotonic_ms = fake_ms;
    services->input.abi_version = H700_INPUT_ABI_VERSION;
    services->input.struct_size = (uint32_t)sizeof(h700_input_service_v1_t);
    services->input.drain = fake_drain;
    services->newlib.abi_version = H700_NEWLIB_SERVICE_ABI_VERSION;
    services->newlib.struct_size = (uint32_t)sizeof(h700_newlib_service_v1_t);
    services->newlib.install = fake_install;
    services->vfs.abi_version = H700_VFS_SERVICE_ABI_VERSION;
    services->vfs.struct_size = (uint32_t)sizeof(h700_vfs_service_v1_t);
    services->vfs.install = fake_install;
}

int main(void)
{
    h700_runtime_services_v2_t services;

    build(&services);
    check(h700_runtime_bind_validate(&services) == H700_RUNTIME_BIND_OK,
          "a complete descriptor is accepted");

    services.abi_version = 1u;
    check(h700_runtime_bind_validate(&services) == H700_RUNTIME_BIND_BAD_AGGREGATE,
          "a wrong aggregate ABI is rejected");
    build(&services);

    services.struct_size = 8u;
    check(h700_runtime_bind_validate(&services) == H700_RUNTIME_BIND_BAD_AGGREGATE,
          "a short aggregate is rejected");
    build(&services);

    services.time.monotonic_ms = 0;
    check(h700_runtime_bind_validate(&services) == H700_RUNTIME_BIND_BAD_TIME,
          "a missing clock is rejected");
    build(&services);

    services.input.drain = 0;
    check(h700_runtime_bind_validate(&services) == H700_RUNTIME_BIND_BAD_INPUT,
          "a missing input drain is rejected");
    build(&services);

    services.newlib.install = 0;
    check(h700_runtime_bind_validate(&services) == H700_RUNTIME_BIND_BAD_NEWLIB,
          "a missing newlib installer is rejected");
    build(&services);

    services.vfs.install = 0;
    check(h700_runtime_bind_validate(&services) == H700_RUNTIME_BIND_BAD_VFS,
          "a missing VFS installer is rejected");

    check(h700_runtime_bind_validate(0) == H700_RUNTIME_BIND_INVALID_ARGUMENT,
          "a missing descriptor is rejected");
    check(strcmp(h700_runtime_bind_result_name(H700_RUNTIME_BIND_BAD_TIME), "bad-time") == 0,
          "result names are stable");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: runtime services admission\n");
    return 0;
}