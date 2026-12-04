/* Host regression for the fixed start-up order. */
#include <stdio.h>
#include <string.h>

#include "../h700_runtime_boot.h"

static char g_log[8];
static unsigned g_log_len;
static int g_newlib_ok;
static int g_vfs_ok;

static void record(char tag)
{
    if (g_log_len + 1u < sizeof(g_log))
        g_log[g_log_len++] = tag;
    g_log[g_log_len] = '\0';
}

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

static bool install_newlib(void *context)
{
    (void)context;
    record('n');
    return g_newlib_ok != 0;
}

static bool install_vfs(void *context)
{
    (void)context;
    record('v');
    return g_vfs_ok != 0;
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
    services->newlib.install = install_newlib;
    services->vfs.abi_version = H700_VFS_SERVICE_ABI_VERSION;
    services->vfs.struct_size = (uint32_t)sizeof(h700_vfs_service_v1_t);
    services->vfs.install = install_vfs;
    g_log_len = 0u;
    g_log[0] = '\0';
    g_newlib_ok = 1;
    g_vfs_ok = 1;
}

int main(void)
{
    h700_runtime_services_v2_t services;

    build(&services);
    check(h700_runtime_boot_services(&services) == H700_RUNTIME_BOOT_READY,
          "a complete descriptor reaches READY");
    check(strcmp(g_log, "nv") == 0, "newlib installs before the VFS");

    build(&services);
    g_newlib_ok = 0;
    check(h700_runtime_boot_services(&services) == H700_RUNTIME_BOOT_NEWLIB_FAILED,
          "a newlib failure stops the sequence");
    check(strcmp(g_log, "n") == 0, "the VFS is not touched after newlib fails");

    build(&services);
    g_vfs_ok = 0;
    check(h700_runtime_boot_services(&services) == H700_RUNTIME_BOOT_VFS_FAILED,
          "a VFS failure is reported");
    check(strcmp(g_log, "nv") == 0, "the VFS was attempted once");

    build(&services);
    services.time.monotonic_ms = 0;
    check(h700_runtime_boot_services(&services) == H700_RUNTIME_BOOT_NOT_ADMITTED,
          "an invalid descriptor is not admitted");
    check(g_log_len == 0u, "no installer runs before admission");

    check(h700_runtime_boot_services(0) == H700_RUNTIME_BOOT_INVALID_ARGUMENT,
          "a missing descriptor is rejected");
    check(strcmp(h700_runtime_boot_result_name(H700_RUNTIME_BOOT_VFS_FAILED),
                 "vfs-failed") == 0, "result names are stable");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: runtime services start-up order\n");
    return 0;
}