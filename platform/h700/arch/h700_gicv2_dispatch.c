/*
 * See h700_gicv2_dispatch.h.
 */
#include "h700_gicv2_dispatch.h"

enum h700_gicv2_dispatch_result h700_gicv2_dispatch_once(
    struct h700_gicv2 *gic,
    h700_irq_handler_fn handler,
    void *context,
    uint32_t handler_irq_limit,
    uint32_t *last_irq)
{
    uint32_t irq = 0u;
    enum h700_gicv2_result result;
    enum h700_gicv2_dispatch_result outcome = H700_GICV2_DISPATCH_OK;

    result = h700_gicv2_acknowledge(gic, &irq);
    if (result == H700_GICV2_SPURIOUS)
        return H700_GICV2_DISPATCH_SPURIOUS;
    if (result != H700_GICV2_OK)
        return H700_GICV2_DISPATCH_ERROR;

    if (handler == 0 || irq >= handler_irq_limit) {
        outcome = H700_GICV2_DISPATCH_UNHANDLED;
    } else {
        handler(context, irq);
    }

    if (h700_gicv2_end_of_interrupt(gic, irq) != H700_GICV2_OK)
        return H700_GICV2_DISPATCH_ERROR;

    if (last_irq != 0)
        *last_irq = irq;
    return outcome;
}