/*
 * P4 shim image main.
 *
 * Prints the entry marker, asks the board hook for a payload window + source,
 * and either runs the verified load-and-jump path or reports that no source
 * exists yet (P3 has not qualified SDC0 read-only access). The board hook is
 * weak here and strong in a board/demo variant, so the same image logic works
 * for the synthetic Unicorn model and for the future real backend.
 */
#include <stdint.h>

#include "h700_shim_boot.h"
#include "uart0_inherited.h"

static void shim_puts(const char *text)
{
    while (*text != '\0') {
        if (h700_uart0_putc_inherited((uint8_t)*text) != 0)
            return;
        ++text;
    }
}

/* Board hook: preserve the pre-CNTPCT entry sample for the board timer. */
__attribute__((weak)) void h700_shim_platform_set_entry_ticks(uint64_t ticks)
{
    (void)ticks;
}

/* Board hook: fill the window and the source. Weak default: no source. */
__attribute__((weak)) int h700_shim_platform_open(struct h700_shim_window *window,
                                                  struct h700_shim_source *source)
{
    (void)window;
    (void)source;
    return -1;
}

static void shim_jump(void *context, uint32_t entry)
{
    (void)context;
    ((void (*)(void))(uintptr_t)entry)();
}

static void shim_report(void *context, const char *reason)
{
    (void)context;
    shim_puts("H700_SHIM_LOAD ");
    shim_puts(reason);
    shim_puts("\n");
}

void h700_shim_main(uint64_t entry_ticks)
{
    struct h700_shim_window window;
    struct h700_shim_source source;
    struct h700_shim_target target;

    h700_shim_platform_set_entry_ticks(entry_ticks);
    shim_puts("H700_SHIM_ENTRY\n");

    if (h700_shim_platform_open(&window, &source) != 0) {
        shim_puts("H700_SHIM_NO_SOURCE\n");
    } else {
        target.context = 0;
        target.jump = shim_jump;
        (void)h700_shim_boot(&target, &window, &source, shim_report, 0);
    }

    for (;;) {
        __asm__ volatile ("wfi");
    }
}