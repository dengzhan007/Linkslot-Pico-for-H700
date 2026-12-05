/*
 * P4 shim board backend (stage 1: SD identify only).
 *
 * This is the strong definition of h700_shim_platform_open() that the shim main
 * asks for. Stage 1 deliberately stops after identifying the card: it proves
 * the SD stack links inside the 32 KiB slot and prints the capacity, before any
 * GPT/FAT code is added on top. Returning non-zero keeps the shim's existing
 * "no source" path intact, so a failed identify can never jump anywhere.
 *
 * Timing uses CNTPCT at 24 MHz (measured 0x016e3600 on this unit). The shim
 * image runs with the MMU off, so every register access below is physical.
 */
#include <stdint.h>

#include "h700_shim_boot.h"
#include "sunxi_h616_sdc0_pins.h"
#include "sunxi_h616_sdc0_platform.h"
#include "sunxi_sd_card_init.h"
#include "uart0_inherited.h"

#define H700_SHIM_SDC0_BASE 0x04020000u
#define H700_SHIM_CCU_BASE 0x03001000u
#define H700_SHIM_PIO_BASE 0x0300b000u
#define H700_SHIM_CNTFRQ_HZ 24000000u

static void sd_puts(const char *text)
{
    while (*text != '\0') {
        if (h700_uart0_putc_inherited((uint8_t)*text) != 0)
            return;
        ++text;
    }
}

static void sd_put_u32(uint32_t value)
{
    static const char hex[] = "0123456789abcdef";
    char line[11];
    int index;

    line[0] = '0';
    line[1] = 'x';
    for (index = 0; index < 8; ++index)
        line[2 + index] = hex[(value >> (28 - 4 * index)) & 0xfu];
    line[10] = '\0';
    sd_puts(line);
}

static uint32_t sd_read32(void *context, uint32_t address)
{
    (void)context;
    return *(volatile uint32_t *)(uintptr_t)address;
}

static void sd_write32(void *context, uint32_t address, uint32_t value)
{
    (void)context;
    *(volatile uint32_t *)(uintptr_t)address = value;
}

static uint64_t sd_time_ms(void *context)
{
    uint32_t low;
    uint32_t high;

    (void)context;
    __asm__ volatile("mrrc p15, 0, %0, %1, c14" : "=r"(low), "=r"(high));
    return (((uint64_t)high << 32) | low) / (H700_SHIM_CNTFRQ_HZ / 1000u);
}

static void sd_delay_us(void *context, uint32_t microseconds)
{
    uint64_t start = sd_time_ms(context);
    uint64_t target = (uint64_t)microseconds / 1000u + 1u;

    while (sd_time_ms(context) - start < target)
        ;
}

static void sd_barrier(void *context)
{
    (void)context;
    __asm__ volatile("dsb sy" ::: "memory");
}

static void sd_emit(void *context, const char *tag, uint32_t value)
{
    (void)context;
    sd_puts(tag);
    sd_puts("=");
    sd_put_u32(value);
    sd_puts("\n");
}

int h700_shim_platform_open(struct h700_shim_window *window,
                            struct h700_shim_source *source)
{
    struct sunxi_mmc_io mmc_io;
    struct sunxi_h616_ccu_io ccu_io;
    struct sunxi_h616_pio_io pio_io;
    struct sunxi_h616_sdc0_platform platform;
    struct sunxi_sd_init_host host;
    struct sunxi_sd_card_info card;
    int result;

    (void)window;
    (void)source;

    mmc_io.context = 0;
    mmc_io.read32 = sd_read32;
    mmc_io.write32 = sd_write32;
    ccu_io.context = 0;
    ccu_io.read32 = sd_read32;
    ccu_io.write32 = sd_write32;
    pio_io.context = 0;
    pio_io.read32 = sd_read32;
    pio_io.write32 = sd_write32;

    platform.mmc_io = &mmc_io;
    platform.ccu.context = ccu_io.context;
    platform.ccu.read32 = ccu_io.read32;
    platform.ccu.write32 = ccu_io.write32;
    platform.osc24m_hz = 24000000u;
    platform.pll6_effective_hz = 0u;

    sd_puts("H700_SHIM_SD_BEGIN\n");
    sd_emit(0, "SHIM_SDC0_BASE", H700_SHIM_SDC0_BASE);
    if (sunxi_h616_pio_enable_apb1_24m(&platform) != 0) {
        sd_puts("H700_SHIM_SD_PIO_CLOCK_FAIL\n");
        return -1;
    }
    if (sunxi_h616_sdc0_enable_bus(&platform) != 0) {
        sd_puts("H700_SHIM_SD_BUS_FAIL\n");
        return -1;
    }
    if (sunxi_h616_sdc0_configure_pins(&pio_io) != 0) {
        sd_puts("H700_SHIM_SD_PINS_FAIL\n");
        return -1;
    }

    host.io = &mmc_io;
    host.clock_context = &platform;
    host.set_clock_hz = sunxi_h616_sdc0_set_clock_hz;
    host.controller_reset_timeout_ms = 100u;
    host.command_timeout_ms = 500u;
    host.ocr_timeout_ms = 3000u;
    host.busy_timeout_ms = 2000u;
    host.clock_update_timeout_ms = 100u;
    host.delay_us = sd_delay_us;
    host.read_barrier = sd_barrier;
    host.emit = sd_emit;
    host.puts = sd_puts;
    result = (int)sunxi_sd_card_identify(&host, &card);
    sd_emit(0, "SHIM_SD_IDENTIFY", (uint32_t)result);
    if (result != 0) {
        sd_puts("H700_SHIM_SD_IDENTIFY_FAIL\n");
        return -1;
    }

    sd_emit(0, "SHIM_SD_SECTORS_HI", (uint32_t)(card.capacity.sector_count >> 32));
    sd_emit(0, "SHIM_SD_SECTORS_LO", (uint32_t)(card.capacity.sector_count));
    sd_puts("H700_SHIM_SD_IDENTIFIED\n");

    /* Stage 1 stops here on purpose: GPT and FAT come next, and only once the
     * size of this stack inside the 32 KiB slot is known from CI. */
    return -1;
}