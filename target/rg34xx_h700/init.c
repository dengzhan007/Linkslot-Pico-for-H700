#include "../../platform/h700/power/h700_rg34xx_power_led.h"
#include "../../platform/h700/runtime/lk_heap_service.h"

/* LK ABI declarations; keep this board file freestanding in host compile checks. */
extern int _dputs(const char *str);
extern void platform_halt(void);

/*
 * RG34XX H700 target lifecycle hooks.
 *
 * GammaOS LK kernel/main.c calls both hooks unconditionally:
 *   - target_early_init() before heap/timer initialization;
 *   - target_init() after platform_init() and before apps_init().
 *
 * The generic MTK target/init.c is excluded. The H700 arch MMU hook maps
 * the PIO peripheral window as device memory before target_early_init().
 * Physical PI12 MMIO stays disabled by default until BL33 APB1/PIO access is
 * qualified; a separate build may explicitly opt in after that review.
 * No MTK fastboot/eMMC services are imported or enabled.
 */
/*
 * Compile-time-only Milestone A entry. This bypasses normal LK platform,
 * heap, scheduler, timer and application initialization. _dputs() is routed
 * through the H700 debug backend; it is intentionally silent until a
 * separately qualified observation provider replaces that backend.
 */
void h700_minimal_boot(void)
{
#if defined(H700_RG34XX_PI12_EARLY_ACCESS_ENABLE) && H700_RG34XX_PI12_EARLY_ACCESS_ENABLE
    /* Optional visible proof-of-entry: active-high PI12 power LED on.
     * This path is compile-time disabled by default and is not hardware-approved. */
    (void)h700_rg34xx_power_led_early_init();
#endif
    _dputs("H700_MINIMAL_LK_ENTRY\n");
    platform_halt();
}

void target_early_init(void)
{
#if defined(H700_RG34XX_PI12_EARLY_ACCESS_ENABLE) && H700_RG34XX_PI12_EARLY_ACCESS_ENABLE
    (void)h700_rg34xx_power_led_early_init();
#endif
}

void target_init(void)
{
#if defined(H700_RG34XX_PI12_EARLY_ACCESS_ENABLE) && H700_RG34XX_PI12_EARLY_ACCESS_ENABLE
    if (!h700_rg34xx_power_led_is_ready())
        (void)h700_rg34xx_power_led_early_init();
#endif

    /* The NAND-write bootstrap bypasses heap_init(); never qualify that path. */
#if !defined(ENABLE_NANDWRITE) || !(ENABLE_NANDWRITE)
    /* Normal pinned-LK path reaches target_init() after heap_init() and timer_init(). */
    h700_lk_heap_service_mark_target_init_complete();
#endif
}
