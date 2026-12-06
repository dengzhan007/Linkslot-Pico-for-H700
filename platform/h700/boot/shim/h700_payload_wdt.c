#include "h700_payload_wdt.h"

/* Overridable so host tests can exercise the stall path without spinning. */
#ifndef H700_PAYLOAD_WDT_SPIN_BAILOUT
#define H700_PAYLOAD_WDT_SPIN_BAILOUT 200000000u
#endif
#define SPIN_BAILOUT H700_PAYLOAD_WDT_SPIN_BAILOUT

uint32_t h700_payload_wdt_run(const struct h700_payload_wdt_io *io, uint32_t ticks,
                              uint32_t half_period)
{
    uint32_t start;
    uint32_t tick;

    if (io == 0 || io->emit == 0 || io->counter == 0 || io->read == 0 ||
        io->write == 0 || half_period == 0u)
        return 0u;

    io->emit(io->ctx, "H700_WDT_CTRL_BEFORE", io->read(io->ctx, H700_WDT_CTRL));
    io->emit(io->ctx, "H700_WDT_CFG_BEFORE", io->read(io->ctx, H700_WDT_CFG));
    io->emit(io->ctx, "H700_WDT_MODE_BEFORE", io->read(io->ctx, H700_WDT_MODE));

    start = io->counter(io->ctx);

    for (tick = 0u; tick < ticks; ++tick) {
        uint32_t spins = 0u;
        uint32_t base;

        /* Reload first: a printed tick then always means "this many reloads
         * have been issued", which is the property the boot capture relies on. */
        io->write(io->ctx, H700_WDT_CTRL, H700_WDT_RELOAD);

        io->emit(io->ctx, "H700_PAYLOAD_TICK", tick);
        io->emit(io->ctx, "H700_PAYLOAD_CT", io->counter(io->ctx) - start);

        if (tick == 0u) {
            io->emit(io->ctx, "H700_WDT_CTRL_AFTER", io->read(io->ctx, H700_WDT_CTRL));
            io->emit(io->ctx, "H700_WDT_CFG_AFTER", io->read(io->ctx, H700_WDT_CFG));
        }

        /* Pace each tick against its own baseline. An absolute target would
         * overflow 32 bits after ~179 s at 24 MHz, which a 5-minute window
         * exceeds; a per-tick delta cannot. The bailout keeps a frozen counter
         * from hanging the board. */
        base = io->counter(io->ctx);
        while ((uint32_t)(io->counter(io->ctx) - base) < half_period) {
            if (++spins > SPIN_BAILOUT) {
                io->emit(io->ctx, "H700_PAYLOAD_STALL", tick);
                return tick;
            }
        }
    }

    io->emit(io->ctx, "H700_WDT_CTRL_END", io->read(io->ctx, H700_WDT_CTRL));
    return tick;
}
