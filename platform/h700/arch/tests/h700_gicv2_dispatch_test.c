/*
 * Host regression for the GICv2 interrupt-service round.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_gicv2.h"
#include "../h700_gicv2_dispatch.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 0; } \
} while (0)

#define DIST_BASE 0x03021000u
#define CPU_BASE  0x03022000u
#define DIST_WORDS (0x1000u / 4u)
#define CPU_WORDS  (0x100u / 4u)

static uint32_t g_dist[DIST_WORDS];
static uint32_t g_cpu[CPU_WORDS];
static unsigned g_bad_access;
static unsigned g_handler_calls;
static uint32_t g_handler_irq;
static int g_eoi_before_handler;
static int g_handler_saw_eoi;

static uint32_t fake_read(void *context, uint32_t address)
{
    (void)context;
    if (address >= DIST_BASE && address < DIST_BASE + 0x1000u)
        return g_dist[(address - DIST_BASE) / 4u];
    if (address >= CPU_BASE && address < CPU_BASE + 0x100u)
        return g_cpu[(address - CPU_BASE) / 4u];
    g_bad_access++;
    return 0u;
}

static void fake_write(void *context, uint32_t address, uint32_t value)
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

static uint32_t cpu_eoi(void)
{
    return g_cpu[0x010u / 4u];
}

static void handler(void *context, uint32_t irq)
{
    (void)context;
    g_handler_calls++;
    g_handler_irq = irq;
    g_handler_saw_eoi = g_cpu[0x010u / 4u] != 0u;
}

static struct h700_gicv2 make_gic(void)
{
    struct h700_gicv2 gic;
    struct h700_gicv2_io io;

    memset(g_dist, 0, sizeof(g_dist));
    memset(g_cpu, 0, sizeof(g_cpu));
    g_bad_access = 0;
    g_handler_calls = 0;
    g_handler_irq = 0;
    g_handler_saw_eoi = 0;
    io.context = 0;
    io.read32 = fake_read;
    io.write32 = fake_write;
    g_dist[0x004u / 4u] = 0x0000FC65u;
    (void)h700_gicv2_init(&io, DIST_BASE, CPU_BASE, &gic);
    return gic;
}

static int test_served_interrupt(void)
{
    struct h700_gicv2 gic = make_gic();
    uint32_t last = 0u;

    g_cpu[0x00Cu / 4u] = 48u;
    CHECK(h700_gicv2_dispatch_once(&gic, handler, 0, 1024u, &last) == H700_GICV2_DISPATCH_OK,
          "dispatch returns OK");
    CHECK(g_handler_calls == 1u && g_handler_irq == 48u, "handler called with IRQ 48");
    CHECK(cpu_eoi() == 48u, "EOI written after handling");
    CHECK(g_handler_saw_eoi == 0, "EOI happens after the handler");
    CHECK(last == 48u, "last IRQ reported");
    CHECK(g_bad_access == 0u, "no stray access");
    return 1;
}

static int test_spurious(void)
{
    struct h700_gicv2 gic = make_gic();
    uint32_t last = 0u;

    g_cpu[0x00Cu / 4u] = 1023u;
    CHECK(h700_gicv2_dispatch_once(&gic, handler, 0, 1024u, &last) ==
          H700_GICV2_DISPATCH_SPURIOUS, "spurious ID ends the round");
    CHECK(g_handler_calls == 0u, "no handler for spurious");
    CHECK(g_cpu[0x010u / 4u] == 0u, "no EOI for spurious");
    return 1;
}

static int test_unhandled_still_eois(void)
{
    struct h700_gicv2 gic = make_gic();

    g_cpu[0x00Cu / 4u] = 48u;
    CHECK(h700_gicv2_dispatch_once(&gic, 0, 0, 1024u, 0) == H700_GICV2_DISPATCH_UNHANDLED,
          "NULL handler is unhandled");
    CHECK(g_cpu[0x010u / 4u] == 48u, "unhandled IRQ is still EOIed");

    gic = make_gic();
    g_cpu[0x00Cu / 4u] = 48u;
    CHECK(h700_gicv2_dispatch_once(&gic, handler, 0, 32u, 0) == H700_GICV2_DISPATCH_UNHANDLED,
          "IRQ beyond the handler limit is unhandled");
    CHECK(g_handler_calls == 0u, "handler not called beyond the limit");
    CHECK(g_cpu[0x010u / 4u] == 48u, "limited IRQ still EOIed");
    return 1;
}

static int test_invalid_argument(void)
{
    CHECK(h700_gicv2_dispatch_once(0, handler, 0, 1024u, 0) == H700_GICV2_DISPATCH_ERROR,
          "NULL controller is an error");
    return 1;
}


int main(void)
{
    struct {
        const char *name;
        int (*run)(void);
    } tests[] = {
        { "served_interrupt", test_served_interrupt },
        { "spurious", test_spurious },
        { "unhandled_still_eois", test_unhandled_still_eois },
        { "invalid_argument", test_invalid_argument },
    };
    size_t index;

    for (index = 0; index < sizeof(tests) / sizeof(tests[0]); ++index) {
        if (!tests[index].run()) {
            fprintf(stderr, "case: %s\n", tests[index].name);
            return 1;
        }
        printf("ok %s\n", tests[index].name);
    }
    printf("PASS: %u GICv2 dispatch cases\n", (unsigned)(sizeof(tests) / sizeof(tests[0])));
    return 0;
}