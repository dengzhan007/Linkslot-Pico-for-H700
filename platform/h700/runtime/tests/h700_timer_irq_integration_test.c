/*
 * Integration regression: timer expiry -> interrupt -> dispatch -> EOI.
 *
 * This is the B-stage "scheduler tick" contract exercised with a fake GIC and a
 * fake counter. It proves the modules compose in the right order; it is not
 * evidence about the silicon, the vector table or the GIC's group policy.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_arch_timer_deadline.h"
#include "h700_gicv2.h"
#include "h700_gicv2_dispatch.h"
#include "h700_ppi_profile.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 0; } \
} while (0)

#define DIST_BASE   0x03021000u
#define CPU_BASE    0x03022000u
#define DIST_WORDS  (0x1000u / 4u)
#define CPU_WORDS   (0x100u / 4u)
#define FREQ_24MHZ  24000000u
static uint32_t g_timer_irq; /* derived from the RG34XX PPI profile */

static uint32_t g_dist[DIST_WORDS];
static uint32_t g_cpu[CPU_WORDS];
static uint64_t g_counter;
static uint64_t g_compare;
static unsigned g_ticks;
static unsigned g_bad_access;
static int g_eoi_before_handler;

static uint32_t gic_read(void *context, uint32_t address)
{
    (void)context;
    if (address >= DIST_BASE && address < DIST_BASE + 0x1000u)
        return g_dist[(address - DIST_BASE) / 4u];
    if (address >= CPU_BASE && address < CPU_BASE + 0x100u)
        return g_cpu[(address - CPU_BASE) / 4u];
    g_bad_access++;
    return 0u;
}

static void gic_write(void *context, uint32_t address, uint32_t value)
{
    (void)context;
    if (address >= DIST_BASE && address < DIST_BASE + 0x1000u) {
        g_dist[(address - DIST_BASE) / 4u] = value;
        return;
    }
    if (address >= CPU_BASE && address < CPU_BASE + 0x100u) {
        g_cpu[(address - CPU_BASE) / 4u] = value;
        return;
    }
    g_bad_access++;
}

static uint64_t timer_read(void *context)
{
    (void)context;
    return g_counter;
}

static void timer_write(void *context, uint64_t value)
{
    (void)context;
    g_compare = value;
}

/* Runs inside dispatch, i.e. before EOI: reprogram the next tick. */
static void tick_handler(void *context, uint32_t irq)
{
    struct h700_arch_timer_deadline_io *io = (struct h700_arch_timer_deadline_io *)context;

    (void)irq;
    g_ticks++;
    g_eoi_before_handler = g_cpu[0x010u / 4u] == 0u ? 0 : 1;
    (void)h700_arch_timer_program_after_us(io, FREQ_24MHZ, 1000u, 0);
}

static int setup(struct h700_gicv2 *gic, struct h700_arch_timer_deadline_io *io)
{
    struct h700_gicv2_io gic_io;

    memset(g_dist, 0, sizeof(g_dist));
    memset(g_cpu, 0, sizeof(g_cpu));
    g_counter = 0u;
    g_compare = 0u;
    g_ticks = 0u;
    g_bad_access = 0u;
    g_eoi_before_handler = -1;

    {
        const struct h700_ppi_profile *profile = h700_ppi_profile_rg34xx();
        uint32_t ids[H700_PPI_ROLE_COUNT];

        if (!h700_ppi_profile_validate(profile, ids))
            return 0;
        g_timer_irq = ids[H700_PPI_NON_SECURE_PHYSICAL];
        if (g_timer_irq != 30u)
            return 0;
    }

    g_dist[0x004u / 4u] = 0x0000FC65u;
    gic_io.context = 0;
    gic_io.read32 = gic_read;
    gic_io.write32 = gic_write;
    if (h700_gicv2_init(&gic_io, DIST_BASE, CPU_BASE, gic) != H700_GICV2_OK)
        return 0;
    if (h700_gicv2_enable_distributor(gic) != H700_GICV2_OK)
        return 0;
    if (h700_gicv2_enable_cpu_interface(gic) != H700_GICV2_OK)
        return 0;
    if (h700_gicv2_enable_irq(gic, g_timer_irq) != H700_GICV2_OK)
        return 0;

    io->context = 0;
    io->read_counter = timer_read;
    io->write_compare = timer_write;
    return 1;
}

int main(void)
{
    struct h700_gicv2 gic;
    struct h700_arch_timer_deadline_io io;
    uint64_t deadline = 0u;
    uint32_t irq = 0u;

    CHECK(setup(&gic, &io), "setup");
    CHECK(h700_arch_timer_program_after_us(&io, FREQ_24MHZ, 1000u, &deadline) ==
          H700_ARCH_TIMER_DEADLINE_OK, "program first tick");
    CHECK(deadline == 24000u && g_compare == 24000u, "first deadline at 1 ms");

    /* Before expiry the handler must not run. */
    g_counter = 23999u;
    CHECK(h700_arch_timer_deadline_reached(g_counter, deadline) == 0, "not yet due");
    CHECK(g_ticks == 0u, "no tick before the deadline");

    /* The timer raises its PPI: dispatch runs the handler, which reprograms. */
    g_counter = 24000u;
    CHECK(h700_arch_timer_deadline_reached(g_counter, deadline) == 1, "due at 1 ms");
    g_cpu[0x00Cu / 4u] = g_timer_irq;
    CHECK(h700_gicv2_dispatch_once(&gic, tick_handler, &io, 1024u, &irq) ==
          H700_GICV2_DISPATCH_OK, "dispatch tick");
    CHECK(irq == g_timer_irq, "served the timer PPI");
    CHECK(g_ticks == 1u, "handler ran once");
    CHECK(g_cpu[0x010u / 4u] == g_timer_irq, "EOI written");
    CHECK(g_eoi_before_handler == 0, "EOI happens after the handler");
    CHECK(g_compare == 48000u, "handler programmed the next tick");

    /* Second round: the loop keeps a 1 ms cadence. */
    g_counter = 48000u;
    g_cpu[0x00Cu / 4u] = g_timer_irq;
    CHECK(h700_gicv2_dispatch_once(&gic, tick_handler, &io, 1024u, &irq) ==
          H700_GICV2_DISPATCH_OK, "dispatch second tick");
    CHECK(g_ticks == 2u && g_compare == 72000u, "second tick programmed 3 ms");

    /* Spurious must not fabricate a tick. */
    g_cpu[0x00Cu / 4u] = 1023u;
    CHECK(h700_gicv2_dispatch_once(&gic, tick_handler, &io, 1024u, &irq) ==
          H700_GICV2_DISPATCH_SPURIOUS, "spurious round");
    CHECK(g_ticks == 2u, "spurious did not tick");
    CHECK(g_bad_access == 0u, "no stray access");

    printf("PASS: timer -> IRQ -> dispatch -> EOI integration\n");
    return 0;
}