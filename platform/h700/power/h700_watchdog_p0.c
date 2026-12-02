#include "h700_watchdog_p0.h"

#if defined(H700_WATCHDOG_P0_HOST_TEST)
extern void h700_watchdog_p0_host_write32(uint32_t address, uint32_t value);
#endif

int h700_watchdog_p0_restart_once(void)
{
#if defined(H700_WATCHDOG_P0_HOST_TEST)
    h700_watchdog_p0_host_write32(
        H700_WATCHDOG_P0_CTRL_ADDRESS,
        H700_WATCHDOG_P0_RESTART_VALUE
    );
#else
    *(volatile uint32_t *)(uintptr_t)H700_WATCHDOG_P0_CTRL_ADDRESS =
        H700_WATCHDOG_P0_RESTART_VALUE;
#if defined(__arm__) || defined(__aarch64__)
    __asm__ volatile("dsb sy" ::: "memory");
#else
    __asm__ volatile("" ::: "memory");
#endif
#endif

    return 0;
}
