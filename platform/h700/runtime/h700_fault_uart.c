/*
 * See h700_fault_uart.h.
 */
#include "h700_fault_uart.h"

#include <stdint.h>

#include "h700_fault_bridge.h"
#include "uart0_inherited.h"

static void uart_reporter(void *context, const char *line)
{
    (void)context;
    while (*line != '\0') {
        if (h700_uart0_putc_inherited((uint8_t)*line) != 0)
            return;
        ++line;
    }
}

int h700_fault_uart_install(void)
{
    h700_fault_bridge_set_reporter(uart_reporter, 0);
    return 0;
}

void h700_fault_uart_uninstall(void)
{
    h700_fault_bridge_set_reporter(0, 0);
}