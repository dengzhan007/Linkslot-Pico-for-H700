/*
 * B-stage integration demo image.
 *
 * Runs inside the standalone image: programs a Generic Timer deadline against a
 * memory-mapped synthetic counter, waits for it, then serves one interrupt
 * round through the GICv2 model (acknowledge -> handler -> EOI) and reports
 * each step over the inherited UART. The "hardware" here is Unicorn memory:
 * counter/compare at 0x05001000/0x05001004, GIC distributor/CPU pages at
 * 0x03021000/0x03022000.
 *
 * This proves the software path composes in a real ARM image; it is not
 * silicon evidence and it does not raise a real IRQ exception.
 */
#include <stdint.h>

#include "h700_arch_timer_deadline.h"
#include "h700_gicv2.h"
#include "h700_gicv2_dispatch.h"
#include "h700_p2_mmu_cache.h"
#include "h700_ppi_profile.h"
#include "uart0_inherited.h"

#define DEMO_COUNTER_ADDR 0x05001000u
#define DEMO_COMPARE_ADDR 0x05001004u
#define DEMO_GICD_BASE    0x03021000u
#define DEMO_GICC_BASE    0x03022000u
#define DEMO_TIMER_IRQ    14u
#define DEMO_FREQ_HZ      24000000u
#define DEMO_SPURIOUS_ID  1023u
#define DEMO_SCTLR_ADDR   0x05001008u /* synthetic value, supplied by the model */
static uint32_t demo_timer_irq(void)
{
    const struct h700_ppi_profile *profile = h700_ppi_profile_rg34xx();
    uint32_t ids[H700_PPI_ROLE_COUNT];

    if (h700_ppi_profile_validate(profile, ids))
        return ids[H700_PPI_NON_SECURE_PHYSICAL];
    return DEMO_TIMER_IRQ;
}

static void demo_puts(const char *text)
{
    while (*text != '\0') {
        if (h700_uart0_putc_inherited((uint8_t)*text) != 0)
            return;
        ++text;
    }
}

static uint64_t counter_read(void *context)
{
    (void)context;
    return (uint64_t)(*(volatile uint32_t *)(uintptr_t)DEMO_COUNTER_ADDR);
}

static void compare_write(void *context, uint64_t value)
{
    (void)context;
    *(volatile uint32_t *)(uintptr_t)DEMO_COMPARE_ADDR = (uint32_t)value;
}

static uint32_t gic_read(void *context, uint32_t address)
{
    (void)context;
    return *(volatile uint32_t *)(uintptr_t)address;
}

static void gic_write(void *context, uint32_t address, uint32_t value)
{
    (void)context;
    *(volatile uint32_t *)(uintptr_t)address = value;
}

static void tick_handler(void *context, uint32_t irq)
{
    struct h700_arch_timer_deadline_io *io =
        (struct h700_arch_timer_deadline_io *)context;

    (void)irq;
    demo_puts("H700_B_TICK\n");
    /* Model "no further pending": the next acknowledge must be spurious. */
    gic_write(0, DEMO_GICC_BASE + 0x00Cu, DEMO_SPURIOUS_ID);
    (void)h700_arch_timer_program_after_us(io, DEMO_FREQ_HZ, 1000u, 0);
}

void h700_shim_main(void)
{
    struct h700_arch_timer_deadline_io timer_io;
    struct h700_gicv2_io gic_io;
    struct h700_gicv2 gic;
    struct h700_p2_sctlr_state sctlr_state;
    uint32_t sctlr;
    uint64_t deadline = 0u;
    uint32_t irq = 0u;

    demo_puts("H700_B_ENTRY\n");

    /* P2 decision table: decode the entry SCTLR and name the branch. */
    sctlr = *(volatile uint32_t *)(uintptr_t)DEMO_SCTLR_ADDR;
    h700_p2_sctlr_decode(sctlr, &sctlr_state);
    demo_puts("H700_B_MMU ");
    demo_puts(h700_p2_branch_name(h700_p2_branch_for(&sctlr_state)));
    demo_puts("\n");

    gic_io.context = 0;
    gic_io.read32 = gic_read;
    gic_io.write32 = gic_write;
    timer_io.context = 0;
    timer_io.read_counter = counter_read;
    timer_io.write_compare = compare_write;

    if (h700_gicv2_init(&gic_io, DEMO_GICD_BASE, DEMO_GICC_BASE, &gic) != H700_GICV2_OK) {
        demo_puts("H700_B_GIC_FAIL\n");
        goto halt;
    }
    if (h700_gicv2_enable_distributor(&gic) != H700_GICV2_OK ||
        h700_gicv2_enable_cpu_interface(&gic) != H700_GICV2_OK ||
        h700_gicv2_enable_irq(&gic, demo_timer_irq()) != H700_GICV2_OK) {
        demo_puts("H700_B_GIC_FAIL\n");
        goto halt;
    }

    if (h700_arch_timer_program_after_us(&timer_io, DEMO_FREQ_HZ, 1000u, &deadline) !=
        H700_ARCH_TIMER_DEADLINE_OK) {
        demo_puts("H700_B_TIMER_FAIL\n");
        goto halt;
    }

    /* Drive the synthetic counter until the deadline is reached. */
    for (;;) {
        uint32_t now = (uint32_t)counter_read(0);
        if (h700_arch_timer_deadline_reached(now, deadline))
            break;
        *(volatile uint32_t *)(uintptr_t)DEMO_COUNTER_ADDR = now + 1000u;
    }
    demo_puts("H700_B_DUE\n");

    if (h700_gicv2_dispatch_once(&gic, tick_handler, &timer_io, 1024u, &irq) !=
        H700_GICV2_DISPATCH_OK) {
        demo_puts("H700_B_SERVICE_FAIL\n");
        goto halt;
    }
    demo_puts("H700_B_SERVED\n");

    if (h700_gicv2_dispatch_once(&gic, tick_handler, &timer_io, 1024u, &irq) ==
        H700_GICV2_DISPATCH_SPURIOUS)
        demo_puts("H700_B_SPURIOUS\n");
    demo_puts("H700_B_DONE\n");

halt:
    for (;;) {
        __asm__ volatile ("wfi");
    }
}