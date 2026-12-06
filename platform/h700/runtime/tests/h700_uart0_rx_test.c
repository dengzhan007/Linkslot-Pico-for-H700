/*
 * Host test for the non-blocking UART0 receive path.
 *
 * Compiles uart0_inherited.c with H700_UART0_HOST_TEST so the register reads go
 * through this file's fake map. Checks the three-way contract the service loop
 * depends on: 1 = byte, 0 = empty, -1/-2 = caller error / build disabled.
 */
#include <stdio.h>

#include "uart0_inherited.h"

static unsigned g_lsr;
static unsigned g_rbr;

uint32_t h700_uart0_test_read32(uintptr_t address)
{
    if (address == H700_UART0_BASE + H700_UART0_LSR)
        return g_lsr;
    if (address == H700_UART0_BASE + H700_UART0_RBR)
        return g_rbr;
    return 0u;
}

void h700_uart0_test_write32(uintptr_t address, uint32_t value)
{
    (void)address;
    (void)value;
}

int main(void)
{
    uint8_t byte = 0u;

    /* Empty FIFO. */
    g_lsr = 0u;
    g_rbr = 0u;
    if (h700_uart0_getc_inherited(&byte) != 0) {
        printf("FAIL: empty FIFO reported a byte\n");
        return 1;
    }

    /* Data ready: one byte, then the model clears DR like the hardware does. */
    g_lsr = H700_UART0_LSR_DR;
    g_rbr = 0x5au;
    if (h700_uart0_getc_inherited(&byte) != 1 || byte != 0x5au) {
        printf("FAIL: data-ready byte not returned\n");
        return 1;
    }
    g_lsr = 0u;
    if (h700_uart0_getc_inherited(&byte) != 0) {
        printf("FAIL: FIFO did not report empty after the read\n");
        return 1;
    }

    /* Overrun set alongside data must still yield the byte. */
    g_lsr = H700_UART0_LSR_DR | H700_UART0_LSR_OE;
    g_rbr = 0xa5u;
    if (h700_uart0_getc_inherited(&byte) != 1 || byte != 0xa5u) {
        printf("FAIL: overrun byte not returned\n");
        return 1;
    }

    /* Null pointer is a caller error, not a hang. */
    if (h700_uart0_getc_inherited(0) != -1) {
        printf("FAIL: null byte pointer accepted\n");
        return 1;
    }

    printf("PASS: uart0 rx reports byte / empty / caller error\n");
    return 0;
}
