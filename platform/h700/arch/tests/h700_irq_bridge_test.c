/*
 * Host regression for the IRQ bridge glue.
 */
#include <stdio.h>
#include <stdint.h>

#include "../h700_irq_bridge.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 0; } \
} while (0)

static unsigned g_calls;

static void handler(void)
{
    g_calls++;
}

int main(void)
{
    h700_irq_bridge_set_handler(0);
    h700_irq_bridge_dispatch();
    CHECK(g_calls == 0u, "no handler is a no-op");

    h700_irq_bridge_set_handler(handler);
    h700_irq_bridge_dispatch();
    CHECK(g_calls == 1u, "registered handler runs once");

    h700_irq_bridge_dispatch();
    CHECK(g_calls == 2u, "handler stays installed");

    h700_irq_bridge_set_handler(0);
    h700_irq_bridge_dispatch();
    CHECK(g_calls == 2u, "cleared handler is not called");

    printf("PASS: IRQ bridge glue\n");
    return 0;
}