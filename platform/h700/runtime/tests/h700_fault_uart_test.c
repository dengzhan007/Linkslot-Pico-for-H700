/*
 * Host regression: a fault line must reach the UART0 THR unchanged.
 *
 * uart0_inherited.c is compiled with H700_UART0_HOST_TEST so its MMIO becomes
 * these two hooks; USR always reports TFNF and every THR write is captured.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "h700_fault_bridge.h"
#include "../h700_fault_uart.h"

#define UART0_THR 0x05000000u
#define UART0_USR 0x0500007Cu
#define UART0_USR_TFNF (1u << 1)

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 1; } \
} while (0)

static char g_written[160];
static unsigned g_written_len;

uint32_t h700_uart0_test_read32(uintptr_t address)
{
    (void)address;
    return UART0_USR_TFNF;
}

void h700_uart0_test_write32(uintptr_t address, uint32_t value)
{
    if (address != UART0_THR)
        return;
    if (g_written_len + 1u < sizeof(g_written)) {
        g_written[g_written_len++] = (char)(value & 0xFFu);
        g_written[g_written_len] = '\0';
    }
}

int main(void)
{
    static const char expected[] =
        "H700_FAULT data translation-page write fsr=0x00000807 far=0x40001000\n";

    CHECK(h700_fault_uart_install() == 0, "install reporter");

    h700_fault_bridge_report(H700_FAULT_BRIDGE_DATA, 0x00000807u, 0x40001000u);
    CHECK(g_written_len == strlen(expected), "line length through UART");
    if (strcmp(g_written, expected) != 0) {
        fprintf(stderr, "FAIL: captured '%s'\n", g_written);
        return 1;
    }

    g_written[0] = '\0';
    g_written_len = 0;
    h700_fault_uart_uninstall();
    h700_fault_bridge_report(H700_FAULT_BRIDGE_DATA, 0x00000807u, 0x40001000u);
    CHECK(g_written_len == 0u, "uninstalled reporter writes nothing");

    printf("PASS: fault line reaches UART0\n");
    return 0;
}