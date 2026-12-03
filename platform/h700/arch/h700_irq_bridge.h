/*
 * C side of the IRQ entry: one registered handler, called from assembly.
 *
 * Deliberately single-handler: the GIC dispatch (h700_gicv2_dispatch_once)
 * already owns acknowledge/dispatch/EOI, so the bridge only has to be a
 * callable, no-argument, allocation-free target.
 */
#ifndef H700_IRQ_BRIDGE_H
#define H700_IRQ_BRIDGE_H

typedef void (*h700_irq_bridge_fn)(void);

/* Installs (or clears with 0) the handler run for every IRQ. */
void h700_irq_bridge_set_handler(h700_irq_bridge_fn handler);

/* Called from h700_irq_entry; a missing handler is a no-op. */
void h700_irq_bridge_dispatch(void);

#endif /* H700_IRQ_BRIDGE_H */