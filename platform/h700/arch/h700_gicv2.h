/*
 * Minimal GICv2 distributor + CPU-interface model for the H700 B stage.
 *
 * Address policy: the caller supplies both bases. 0x03021000 is the only GIC
 * base this project has independently derived (from the matched BL31 PSCI
 * GICD reinitialisation audit); the CPU-interface base has NOT been confirmed
 * for RG34XX, so it must never be defaulted here.
 *
 * This module performs no MMIO of its own: every access goes through the
 * caller's 32-bit read/write callbacks, which keeps the sequencing testable on
 * the host and leaves mapping/permissions to the board.
 */
#ifndef H700_GICV2_H
#define H700_GICV2_H

#include <stdint.h>

#define H700_GICV2_MAX_LINES 1024u
#define H700_GICV2_MAX_IRQ   1019u   /* 1020..1023 are special IDs */
#define H700_GICV2_SPURIOUS_ID 1023u

/*
 * RG34XX GIC regions from the hash-pinned inventory DTB (2026-11-29 audit,
 * test_rg34xx_gicv2_and_architected_timer_topology). These are descriptive
 * constants only: the DT describing a region is not authorization to
 * initialise it from LK, and B-stage bring-up still needs its own approval.
 */
#define H700_GICV2_RG34XX_DIST_BASE 0x03021000u
#define H700_GICV2_RG34XX_DIST_SIZE 0x1000u
#define H700_GICV2_RG34XX_CPU_BASE  0x03022000u
#define H700_GICV2_RG34XX_CPU_SIZE  0x2000u

struct h700_gicv2_io {
    void *context;
    uint32_t (*read32)(void *context, uint32_t address);
    void (*write32)(void *context, uint32_t address, uint32_t value);
};

struct h700_gicv2 {
    struct h700_gicv2_io io;
    uint32_t distributor_base;
    uint32_t cpu_base;
    uint32_t lines; /* 32..1024, from GICD_TYPER */
};

enum h700_gicv2_result {
    H700_GICV2_OK = 0,
    H700_GICV2_INVALID_ARGUMENT = -1,
    H700_GICV2_IRQ_OUT_OF_RANGE = -2,
    H700_GICV2_NOT_SHARED_IRQ = -3,
    H700_GICV2_SPURIOUS = -4
};

/*
 * Reads GICD_TYPER and derives the implemented line count. Both bases must be
 * 4 KiB aligned; nothing is written.
 */
enum h700_gicv2_result h700_gicv2_init(const struct h700_gicv2_io *io,
                                       uint32_t distributor_base,
                                       uint32_t cpu_base,
                                       struct h700_gicv2 *gic);

/* GICD_CTLR = 1: enable the distributor with Group 0 forwarding. */
enum h700_gicv2_result h700_gicv2_enable_distributor(struct h700_gicv2 *gic);

/* GICC_PMR = 0xF0, GICC_CTLR = 1: accept all priorities, Group 0 enabled. */
enum h700_gicv2_result h700_gicv2_enable_cpu_interface(struct h700_gicv2 *gic);

/* Shared and private interrupts: irq < gic->lines and irq <= 1019. */
enum h700_gicv2_result h700_gicv2_enable_irq(struct h700_gicv2 *gic, uint32_t irq);
enum h700_gicv2_result h700_gicv2_disable_irq(struct h700_gicv2 *gic, uint32_t irq);

/* Byte-granular registers are read-modify-written around the caller's words. */
enum h700_gicv2_result h700_gicv2_set_priority(struct h700_gicv2 *gic,
                                               uint32_t irq, uint8_t priority);

/* SPIs only (irq >= 32): SGI/PPI targets are banked per CPU and read-only. */
enum h700_gicv2_result h700_gicv2_set_target(struct h700_gicv2 *gic,
                                             uint32_t irq, uint8_t cpu_mask);

/* GICC_IAR; returns H700_GICV2_SPURIOUS when the ID is 1023. */
enum h700_gicv2_result h700_gicv2_acknowledge(struct h700_gicv2 *gic, uint32_t *irq);

/* GICC_EOIR. */
enum h700_gicv2_result h700_gicv2_end_of_interrupt(struct h700_gicv2 *gic, uint32_t irq);

#endif /* H700_GICV2_H */