#ifndef H700_NEWLIB_SERVICE_H
#define H700_NEWLIB_SERVICE_H

#include <stdbool.h>
#include <stdint.h>

#define H700_NEWLIB_SERVICE_ABI_VERSION 1u

/*
 * Install the H700 newlib/LK-heap adapter exactly once before opening a
 * Libretro core. The provider must reject installation until heap_init has
 * completed and CPU0-only allocator ownership is established.
 */
typedef bool (*h700_newlib_install_fn)(void *context);

typedef struct h700_newlib_service_v1 {
    uint32_t abi_version;
    uint32_t struct_size;
    void *context;
    h700_newlib_install_fn install;
} h700_newlib_service_v1_t;

bool h700_newlib_service_install(void *context);

#endif /* H700_NEWLIB_SERVICE_H */
