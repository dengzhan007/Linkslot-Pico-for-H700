/*
 * Minimal GICv2 model. See h700_gicv2.h for the address policy.
 */
#include "h700_gicv2.h"

#define GICD_CTLR        0x000u
#define GICD_TYPER       0x004u
#define GICD_ISENABLER   0x100u
#define GICD_ICENABLER   0x180u
#define GICD_IPRIORITYR  0x400u
#define GICD_ITARGETSR   0x800u

#define GICC_CTLR        0x000u
#define GICC_PMR         0x004u
#define GICC_IAR         0x00Cu
#define GICC_EOIR        0x010u

#define GICC_PMR_ACCEPT_ALL 0xF0u

static int gic_ready(const struct h700_gicv2 *gic)
{
    return gic != 0 && gic->io.read32 != 0 && gic->io.write32 != 0 &&
           gic->lines >= 32u && gic->lines <= H700_GICV2_MAX_LINES;
}

static uint32_t gic_dist(const struct h700_gicv2 *gic, uint32_t offset)
{
    return gic->distributor_base + offset;
}

static uint32_t gic_cpu(const struct h700_gicv2 *gic, uint32_t offset)
{
    return gic->cpu_base + offset;
}

static enum h700_gicv2_result gic_check_irq(const struct h700_gicv2 *gic, uint32_t irq)
{
    if (!gic_ready(gic))
        return H700_GICV2_INVALID_ARGUMENT;
    if (irq > H700_GICV2_MAX_IRQ || irq >= gic->lines)
        return H700_GICV2_IRQ_OUT_OF_RANGE;
    return H700_GICV2_OK;
}

static void gic_write_byte_field(struct h700_gicv2 *gic, uint32_t offset,
                                 uint32_t irq, uint8_t value)
{
    uint32_t address = gic_dist(gic, offset + (irq & ~3u));
    uint32_t shift = (irq & 3u) * 8u;
    uint32_t word = gic->io.read32(gic->io.context, address);

    word &= ~(0xFFu << shift);
    word |= ((uint32_t)value) << shift;
    gic->io.write32(gic->io.context, address, word);
}

enum h700_gicv2_result h700_gicv2_init(const struct h700_gicv2_io *io,
                                       uint32_t distributor_base,
                                       uint32_t cpu_base,
                                       struct h700_gicv2 *gic)
{
    uint32_t typer;
    uint32_t lines;

    if (io == 0 || io->read32 == 0 || io->write32 == 0 || gic == 0)
        return H700_GICV2_INVALID_ARGUMENT;
    if ((distributor_base & 0xFFFu) != 0u || (cpu_base & 0xFFFu) != 0u)
        return H700_GICV2_INVALID_ARGUMENT;

    gic->io = *io;
    gic->distributor_base = distributor_base;
    gic->cpu_base = cpu_base;

    typer = gic->io.read32(gic->io.context, gic_dist(gic, GICD_TYPER));
    lines = (((typer >> 11) & 0x1Fu) + 1u) * 32u;
    if (lines > H700_GICV2_MAX_LINES)
        lines = H700_GICV2_MAX_LINES;
    gic->lines = lines;
    return H700_GICV2_OK;
}

enum h700_gicv2_result h700_gicv2_enable_distributor(struct h700_gicv2 *gic)
{
    if (!gic_ready(gic))
        return H700_GICV2_INVALID_ARGUMENT;
    gic->io.write32(gic->io.context, gic_dist(gic, GICD_CTLR), 1u);
    return H700_GICV2_OK;
}

enum h700_gicv2_result h700_gicv2_enable_cpu_interface(struct h700_gicv2 *gic)
{
    if (!gic_ready(gic))
        return H700_GICV2_INVALID_ARGUMENT;
    gic->io.write32(gic->io.context, gic_cpu(gic, GICC_PMR), GICC_PMR_ACCEPT_ALL);
    gic->io.write32(gic->io.context, gic_cpu(gic, GICC_CTLR), 1u);
    return H700_GICV2_OK;
}

enum h700_gicv2_result h700_gicv2_enable_irq(struct h700_gicv2 *gic, uint32_t irq)
{
    enum h700_gicv2_result result = gic_check_irq(gic, irq);
    if (result != H700_GICV2_OK)
        return result;
    gic->io.write32(gic->io.context, gic_dist(gic, GICD_ISENABLER + (irq >> 5) * 4u),
                    1u << (irq & 31u));
    return H700_GICV2_OK;
}

enum h700_gicv2_result h700_gicv2_disable_irq(struct h700_gicv2 *gic, uint32_t irq)
{
    enum h700_gicv2_result result = gic_check_irq(gic, irq);
    if (result != H700_GICV2_OK)
        return result;
    gic->io.write32(gic->io.context, gic_dist(gic, GICD_ICENABLER + (irq >> 5) * 4u),
                    1u << (irq & 31u));
    return H700_GICV2_OK;
}

enum h700_gicv2_result h700_gicv2_set_priority(struct h700_gicv2 *gic,
                                               uint32_t irq, uint8_t priority)
{
    enum h700_gicv2_result result = gic_check_irq(gic, irq);
    if (result != H700_GICV2_OK)
        return result;
    gic_write_byte_field(gic, GICD_IPRIORITYR, irq, priority);
    return H700_GICV2_OK;
}

enum h700_gicv2_result h700_gicv2_set_target(struct h700_gicv2 *gic,
                                             uint32_t irq, uint8_t cpu_mask)
{
    enum h700_gicv2_result result = gic_check_irq(gic, irq);
    if (result != H700_GICV2_OK)
        return result;
    if (irq < 32u)
        return H700_GICV2_NOT_SHARED_IRQ;
    gic_write_byte_field(gic, GICD_ITARGETSR, irq, cpu_mask);
    return H700_GICV2_OK;
}

enum h700_gicv2_result h700_gicv2_acknowledge(struct h700_gicv2 *gic, uint32_t *irq)
{
    uint32_t value;

    if (!gic_ready(gic) || irq == 0)
        return H700_GICV2_INVALID_ARGUMENT;
    value = gic->io.read32(gic->io.context, gic_cpu(gic, GICC_IAR)) & 0x3FFu;
    if (value == H700_GICV2_SPURIOUS_ID)
        return H700_GICV2_SPURIOUS;
    *irq = value;
    return H700_GICV2_OK;
}

enum h700_gicv2_result h700_gicv2_end_of_interrupt(struct h700_gicv2 *gic, uint32_t irq)
{
    enum h700_gicv2_result result = gic_check_irq(gic, irq);
    if (result != H700_GICV2_OK)
        return result;
    gic->io.write32(gic->io.context, gic_cpu(gic, GICC_EOIR), irq);
    return H700_GICV2_OK;
}