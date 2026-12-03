/*
 * P4 shim image main.
 *
 * This is the entry proof for the standalone shim: it emits one marker over
 * the already-qualified inherited-state UART0 writer and then parks. The
 * payload/FAT loader path is measured separately (scripts/audit-h700-shim-size.sh)
 * and is wired here once a qualified block source exists.
 */
#include <stdint.h>

#include "uart0_inherited.h"

static void shim_puts(const char *text)
{
    while (*text != '\0') {
        if (h700_uart0_putc_inherited((uint8_t)*text) != 0)
            return;
        ++text;
    }
}

void h700_shim_main(void)
{
    shim_puts("H700_SHIM_ENTRY\n");
    for (;;) {
        __asm__ volatile ("wfi");
    }
}