/*
 * See h700_irq_bridge.h.
 */
#include "h700_irq_bridge.h"

static h700_irq_bridge_fn g_handler;

void h700_irq_bridge_set_handler(h700_irq_bridge_fn handler)
{
    g_handler = handler;
}

void h700_irq_bridge_dispatch(void)
{
    if (g_handler != 0)
        g_handler();
}