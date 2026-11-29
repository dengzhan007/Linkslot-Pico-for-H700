/*
 * H700 early LK debug backend.
 *
 * This deliberately provides no console output or input until a separately
 * qualified external observation channel exists. Fatal halt remains real and
 * non-returning; it must never degrade into a returning stub.
 */
#include <debug.h>
#include <platform/debug.h>
#include <arch/ops.h>

#if defined(H700_UART0_DEBUG_ENABLE) && H700_UART0_DEBUG_ENABLE
#include "uart0_inherited.h"
void _dputc(char c)
{
    (void)h700_uart0_putc_inherited((uint8_t)c);
}
#else
void _dputc(char c)
{
    (void)c;
}
#endif

int dgetc(char *c, bool wait)
{
    (void)c;
    (void)wait;
    return -1;
}

void platform_halt(void)
{
    arch_disable_ints();
    for (;;) {
        __asm__ volatile("wfi" ::: "memory");
    }
}
