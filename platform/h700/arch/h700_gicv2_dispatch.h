/*
 * One interrupt-service round: acknowledge, dispatch, end-of-interrupt.
 *
 * Kept separate from the register model so the ordering contract is testable
 * without inventing a threading or priority policy.
 */
#ifndef H700_GICV2_DISPATCH_H
#define H700_GICV2_DISPATCH_H

#include "h700_gicv2.h"

typedef void (*h700_irq_handler_fn)(void *context, uint32_t irq);

enum h700_gicv2_dispatch_result {
    H700_GICV2_DISPATCH_OK = 0,
    H700_GICV2_DISPATCH_SPURIOUS = 1,
    H700_GICV2_DISPATCH_UNHANDLED = 2,
    H700_GICV2_DISPATCH_ERROR = -1
};

/*
 * Acknowledges one interrupt. A spurious ID ends the round without an EOI.
 * Otherwise the handler is called when it exists and irq < handler_irq_limit;
 * an unhandled IRQ is still acknowledged and ended, so a single stray source
 * cannot wedge the controller. *last_irq (optional) receives the ID.
 */
enum h700_gicv2_dispatch_result h700_gicv2_dispatch_once(
    struct h700_gicv2 *gic,
    h700_irq_handler_fn handler,
    void *context,
    uint32_t handler_irq_limit,
    uint32_t *last_irq);

#endif /* H700_GICV2_DISPATCH_H */