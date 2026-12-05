/*
 * Minimal P4 payload: prove the shim's verified load actually transferred
 * control. It prints one stable banner and then keeps printing a counter, so a
 * capture shows both "jumped" and "still running" without any further image.
 */
#include <stdint.h>

#include "uart0_inherited.h"

static void payload_puts(const char *text)
{
    while (*text != '\0') {
        if (h700_uart0_putc_inherited((uint8_t)*text) != 0)
            return;
        ++text;
    }
}

static void payload_put_u32(uint32_t value)
{
    static const char hex[] = "0123456789abcdef";
    char line[11];
    int index;

    line[0] = '0';
    line[1] = 'x';
    for (index = 0; index < 8; ++index)
        line[2 + index] = hex[(value >> (28 - 4 * index)) & 0xfu];
    line[10] = '\0';
    payload_puts(line);
}

void h700_shim_main(void)
{
    uint32_t tick = 0u;
    volatile uint32_t spin;

    payload_puts("H700_PAYLOAD_V1\n");

    for (;;) {
        payload_puts("H700_PAYLOAD_TICK=");
        payload_put_u32(tick);
        payload_puts("\n");
        ++tick;
        /* Crude pacing: enough iterations that the UART line rate, not the CPU,
         * decides the interval. This is an observability aid, not a timer. */
        for (spin = 0u; spin < 2000000u; ++spin)
            __asm__ volatile("nop" ::: "memory");
    }
}