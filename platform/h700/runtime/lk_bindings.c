/*
 * Bind the H700 newlib adapter to the pinned LK heap API.
 *
 * Platform callbacks below intentionally remain external: H700 must supply
 * verified heap-init, secondary-core, console, RTC and fatal/panic services.
 * This file contains no MMIO addresses and does not start/park any CPU.
 */
#include "newlib_syscalls.h"
#include "newlib_service.h"
#include "lk_heap_service.h"

#include <lib/heap.h>
#include <errno.h>

extern bool h700_platform_single_cpu_active(void);
extern int h700_platform_console_read(char *buffer, size_t length);
extern int h700_platform_console_write(const char *buffer, size_t length);
extern int h700_platform_rtc_gettimeofday(struct timeval *tv);
extern void h700_platform_fatal(int reason_or_status);

int h700_newlib_install_lk_bindings(void)
{
    /* Refuse to publish the adapter until both allocator invariants hold. */
    if (!h700_platform_heap_ready() || !h700_platform_single_cpu_active()) {
        errno = EBUSY;
        return -1;
    }
    static const struct h700_newlib_ops ops = {
        .heap_alloc = heap_alloc,
        .heap_free = heap_free,
        .heap_ready = h700_platform_heap_ready,
        .single_cpu_active = h700_platform_single_cpu_active,
        .console_read = h700_platform_console_read,
        .console_write = h700_platform_console_write,
        .rtc_gettimeofday = h700_platform_rtc_gettimeofday,
        .fatal = h700_platform_fatal,
    };

    return h700_newlib_install(&ops);
}


/* C ABI bridge used by the Rust pre-core bootstrap descriptor. */
bool h700_newlib_service_install(void *context)
{
    (void)context;
    return h700_newlib_install_lk_bindings() == 0;
}
