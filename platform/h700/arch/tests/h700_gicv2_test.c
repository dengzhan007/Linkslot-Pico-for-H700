/*
 * Host regression for the minimal GICv2 model.
 *
 * The register file is a fake address space: every access must land inside the
 * caller-supplied distributor or CPU-interface window, so an offset typo or a
 * stray base shows up as a failure instead of quietly "working".
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_gicv2.h"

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
static unsigned g_writes;

static uint32_t fake_read(void *context, uint32_t address)
{
    (void)context;
    if ((address & 3u) != 0u) {
        g_bad_access++;
        return 0u;
    }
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
    if ((address & 3u) == 0u && address >= DIST_BASE && address < DIST_BASE + 0x1000u) {
        g_dist[(address - DIST_BASE) / 4u] = value;
        g_writes++;
        return;
    }
    if ((address & 3u) == 0u && address >= CPU_BASE && address < CPU_BASE + 0x100u) {
        g_cpu[(address - CPU_BASE) / 4u] = value;
        g_writes++;
        return;
    }
    g_bad_access++;
}

static uint32_t dist_word(uint32_t offset) { return g_dist[offset / 4u]; }
static uint32_t cpu_word(uint32_t offset) { return g_cpu[offset / 4u]; }

static struct h700_gicv2 make_gic(void)
{
    struct h700_gicv2 gic;
    struct h700_gicv2_io io;

    memset(g_dist, 0, sizeof(g_dist));
    memset(g_cpu, 0, sizeof(g_cpu));
    g_bad_access = 0;
    g_writes = 0;
    io.context = 0;
    io.read32 = fake_read;
    io.write32 = fake_write;
    g_dist[0x004u / 4u] = 0x0000FC65u; /* observed RG34XX GICD_TYPER */
    (void)h700_gicv2_init(&io, DIST_BASE, CPU_BASE, &gic);
    return gic;
}

static int test_init_reads_typer(void)
{
    struct h700_gicv2 gic = make_gic();
    CHECK(gic.lines == 1024u, "line count from TYPER");
    CHECK(gic.distributor_base == DIST_BASE && gic.cpu_base == CPU_BASE, "bases stored");
    CHECK(g_bad_access == 0u, "no stray access");
    return 1;
}

static int test_init_rejects_bad_input(void)
{
    struct h700_gicv2 gic;
    struct h700_gicv2_io io;

    io.context = 0;
    io.read32 = fake_read;
    io.write32 = fake_write;
    CHECK(h700_gicv2_init(0, DIST_BASE, CPU_BASE, &gic) == H700_GICV2_INVALID_ARGUMENT,
          "NULL io");
    CHECK(h700_gicv2_init(&io, DIST_BASE + 4u, CPU_BASE, &gic) == H700_GICV2_INVALID_ARGUMENT,
          "unaligned distributor base");
    CHECK(h700_gicv2_init(&io, DIST_BASE, CPU_BASE + 0x100u, &gic) == H700_GICV2_INVALID_ARGUMENT,
          "unaligned CPU base");
    return 1;
}

static int test_enable_sequences(void)
{
    struct h700_gicv2 gic = make_gic();

    CHECK(h700_gicv2_enable_distributor(&gic) == H700_GICV2_OK, "enable distributor");
    CHECK(dist_word(0x000u) == 1u, "GICD_CTLR=1");

    CHECK(h700_gicv2_enable_cpu_interface(&gic) == H700_GICV2_OK, "enable CPU interface");
    CHECK(cpu_word(0x004u) == 0xF0u, "GICC_PMR accepts all");
    CHECK(cpu_word(0x000u) == 1u, "GICC_CTLR=1");
    return 1;
}

static int test_irq_enable_disable(void)
{
    struct h700_gicv2 gic = make_gic();

    CHECK(h700_gicv2_enable_irq(&gic, 48u) == H700_GICV2_OK, "enable SPI 48");
    CHECK(dist_word(0x104u) == (1u << 16), "ISENABLER1 bit 16");
    CHECK(h700_gicv2_enable_irq(&gic, 3u) == H700_GICV2_OK, "enable SGI 3");
    CHECK(dist_word(0x100u) == (1u << 3), "ISENABLER0 bit 3");
    CHECK(h700_gicv2_disable_irq(&gic, 48u) == H700_GICV2_OK, "disable SPI 48");
    CHECK(dist_word(0x184u) == (1u << 16), "ICENABLER1 bit 16");
    return 1;
}

static int test_priority_and_target_bytes(void)
{
    struct h700_gicv2 gic = make_gic();

    CHECK(h700_gicv2_set_priority(&gic, 48u, 0xA5u) == H700_GICV2_OK, "priority 48");
    CHECK(dist_word(0x430u) == 0x000000A5u, "priority byte 0");
    CHECK(h700_gicv2_set_priority(&gic, 49u, 0x5Au) == H700_GICV2_OK, "priority 49");
    CHECK(dist_word(0x430u) == 0x00005AA5u, "priority byte 1 preserved neighbours");

    CHECK(h700_gicv2_set_target(&gic, 48u, 0x02u) == H700_GICV2_OK, "target SPI 48");
    CHECK(dist_word(0x830u) == 0x00000002u, "target byte 0");
    CHECK(h700_gicv2_set_target(&gic, 15u, 0x01u) == H700_GICV2_NOT_SHARED_IRQ,
          "PPI target rejected");
    CHECK(dist_word(0x830u) == 0x00000002u, "rejected target wrote nothing");
    return 1;
}

static int test_range_checks(void)
{
    struct h700_gicv2 gic = make_gic();

    CHECK(h700_gicv2_enable_irq(&gic, 1020u) == H700_GICV2_IRQ_OUT_OF_RANGE, "special ID");
    CHECK(h700_gicv2_enable_irq(&gic, 1024u) == H700_GICV2_IRQ_OUT_OF_RANGE, "above table");
    CHECK(h700_gicv2_enable_irq(&gic, 1019u) == H700_GICV2_OK, "last valid ID");
    gic.lines = 32u;
    CHECK(h700_gicv2_enable_irq(&gic, 32u) == H700_GICV2_IRQ_OUT_OF_RANGE, "beyond lines");
    gic.lines = 0u;
    CHECK(h700_gicv2_enable_irq(&gic, 16u) == H700_GICV2_INVALID_ARGUMENT, "uninitialised");
    CHECK(g_bad_access == 0u, "no stray access");
    return 1;
}

static int test_acknowledge_and_eoi(void)
{
    struct h700_gicv2 gic = make_gic();
    uint32_t irq = 0u;

    g_cpu[0x00Cu / 4u] = 1023u;
    CHECK(h700_gicv2_acknowledge(&gic, &irq) == H700_GICV2_SPURIOUS, "spurious 1023");
    g_cpu[0x00Cu / 4u] = 48u;
    CHECK(h700_gicv2_acknowledge(&gic, &irq) == H700_GICV2_OK && irq == 48u, "ack SPI 48");
    CHECK(h700_gicv2_end_of_interrupt(&gic, 48u) == H700_GICV2_OK, "EOI");
    CHECK(cpu_word(0x010u) == 48u, "EOIR value");
    CHECK(h700_gicv2_acknowledge(&gic, 0) == H700_GICV2_INVALID_ARGUMENT, "NULL out");
    return 1;
}

int main(void)
{
    struct {
        const char *name;
        int (*run)(void);
    } tests[] = {
        { "init_reads_typer", test_init_reads_typer },
        { "init_rejects_bad_input", test_init_rejects_bad_input },
        { "enable_sequences", test_enable_sequences },
        { "irq_enable_disable", test_irq_enable_disable },
        { "priority_and_target_bytes", test_priority_and_target_bytes },
        { "range_checks", test_range_checks },
        { "acknowledge_and_eoi", test_acknowledge_and_eoi },
    };
    size_t index;

    for (index = 0; index < sizeof(tests) / sizeof(tests[0]); ++index) {
        if (!tests[index].run()) {
            fprintf(stderr, "case: %s\n", tests[index].name);
            return 1;
        }
        printf("ok %s\n", tests[index].name);
    }
    printf("PASS: %u GICv2 model cases\n", (unsigned)(sizeof(tests) / sizeof(tests[0])));
    return 0;
}