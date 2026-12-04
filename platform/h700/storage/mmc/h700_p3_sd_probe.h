/*
 * P3 step 1: read-only SD card identification from the BL33 hardware variant.
 *
 * This module owns the ordering, not the register semantics. It binds the
 * already-tested pieces - PIO pinmux, CCU bus gate, the exact 400 kHz
 * identification clock and sunxi_sd_card_identify() - behind one call that
 * announces every stage before performing it. If the machine faults, resets or
 * hangs, the last announced stage names the responsible step.
 *
 * Only identification commands are issued (CMD0/CMD8/CMD55/ACMD41/CMD2/CMD3/
 * CMD9/CMD7, plus CMD16 for byte-addressed SDSC). No block read, no write, no
 * filesystem access, no DMA and no PIO transfer is requested here.
 *
 * The caller supplies absolute-address MMIO callbacks and the three block
 * bases. The base values below are the documented RG34XX sun50iw9p1 ones; they
 * are defaults for the target glue, not a hardware claim.
 */
#ifndef H700_P3_SD_PROBE_H
#define H700_P3_SD_PROBE_H

#include <stdint.h>

#define H700_P3_SDC0_BASE 0x04020000u
#define H700_P3_CCU_BASE  0x03001000u
#define H700_P3_PIO_BASE  0x0300b000u

struct h700_p3_sd_probe_io {
    void *context;
    uint32_t (*read32)(void *context, uint32_t address);
    void (*write32)(void *context, uint32_t address, uint32_t value);
    uint64_t (*time_ms)(void *context);
    void (*delay_us)(void *context, uint32_t microseconds);
    void (*read_barrier)(void *context);
    void (*emit)(void *context, const char *tag, uint32_t value);
    void (*puts)(void *context, const char *text);
};

struct h700_p3_sd_probe {
    struct h700_p3_sd_probe_io io;
    uint32_t mmc_base;
    uint32_t ccu_base;
    uint32_t pio_base;
};

enum h700_p3_sd_stage {
    H700_P3_SD_OK = 0,
    H700_P3_SD_INVALID_ARGUMENT = 1,
    H700_P3_SD_PIO_CLOCK = 2,
    H700_P3_SD_BUS_ENABLE = 3,
    H700_P3_SD_PINS = 4,
    H700_P3_SD_IDENTIFY = 5,
    H700_P3_SD_CID = 6
};

/* Runs the sequence; returns the stage that failed, or H700_P3_SD_OK. */
enum h700_p3_sd_stage h700_p3_sd_probe_run(const struct h700_p3_sd_probe *probe);

/* Stable diagnostic names, used verbatim in the capture. */
const char *h700_p3_sd_stage_name(enum h700_p3_sd_stage stage);

#endif /* H700_P3_SD_PROBE_H */