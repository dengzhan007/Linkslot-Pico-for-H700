#ifndef H700_PAYLOAD_WDT_H
#define H700_PAYLOAD_WDT_H

#include <stdint.h>

/* T507/H700 watchdog: CTRL is a keyed reload, the rest is read-only status. */
#define H700_WDT_BASE 0x03009000u
#define H700_WDT_CTRL (H700_WDT_BASE + 0xb0u)
#define H700_WDT_CFG (H700_WDT_BASE + 0xb4u)
#define H700_WDT_MODE (H700_WDT_BASE + 0xb8u)
#define H700_WDT_RELOAD 0x000014afu

/*
 * The payload's watchdog policy and pacing, kept free of MMIO and UART so the
 * same code runs on the host against fakes. One reload per tick, printed after
 * the reload so a reported tick always means "that many reloads were issued".
 */
struct h700_payload_wdt_io {
    void *ctx;
    void (*puts)(void *ctx, const char *text);
    void (*emit)(void *ctx, const char *tag, uint32_t value);
    uint32_t (*counter)(void *ctx);
    uint32_t (*read)(void *ctx, uint32_t address);
    void (*write)(void *ctx, uint32_t address, uint32_t value);
};

/* Runs `ticks` iterations paced at `half_period` counter units each.
 * Returns the number of ticks actually completed. */
uint32_t h700_payload_wdt_run(const struct h700_payload_wdt_io *io, uint32_t ticks,
                              uint32_t half_period);

#endif /* H700_PAYLOAD_WDT_H */
