/*
 * P4 payload v4: the product loop skeleton.
 *
 * The verified load has handed control here. From this point the image runs
 * indefinitely: the service loop reloads the inherited watchdog every 0.5 s,
 * drains commands from UART0, and emits a heartbeat every 30 s. A five-minute
 * marker stays so the earlier milestone is still observable.
 *
 * Protocol and scheduling live in h700_service.c and are host-tested; this file
 * only supplies MMIO and the UART byte source.
 */
#include <stdint.h>

#include "h700_payload_wdt.h"
#include "h700_service.h"
#include "uart0_inherited.h"

#define FALLBACK_FREQ 24000000u
#define BEAT_TICKS 60u     /* 30 s at 0.5 s per reload */
#define FIVE_MIN_TICKS 600u

static void payload_puts(void *context, const char *text)
{
    (void)context;
    while (*text != '\0') {
        if (h700_uart0_putc_inherited((uint8_t)*text) != 0)
            return;
        ++text;
    }
}

static void payload_put_u32(uint32_t value)
{
    static const char hex[] = "0123456789abcdef";
    char line[11];
    int index;

    line[0] = '0';
    line[1] = 'x';
    for (index = 0; index < 8; ++index)
        line[2 + index] = hex[(value >> (28 - 4 * index)) & 0xfu];
    line[10] = '\0';
    payload_puts(0, line);
}

static void payload_emit(void *context, const char *tag, uint32_t value)
{
    (void)context;
    payload_puts(0, tag);
    payload_puts(0, "=");
    payload_put_u32(value);
    payload_puts(0, "\n");
}

static uint32_t payload_counter(void *context)
{
    uint32_t low;
    uint32_t high;

    (void)context;
    __asm__ volatile("mrrc p15, 0, %0, %1, c14" : "=r"(low), "=r"(high));
    (void)high;
    return low;
}

static uint32_t payload_tick_period(void *context)
{
    uint32_t frequency;

    (void)context;
    __asm__ volatile("mrc p15, 0, %0, c14, c0, 0" : "=r"(frequency));
    if (frequency == 0u)
        frequency = FALLBACK_FREQ;
    return frequency / 2u;
}

static uint32_t payload_read(void *context, uint32_t address)
{
    (void)context;
    return *(volatile uint32_t *)(uintptr_t)address;
}

static void payload_write(void *context, uint32_t address, uint32_t value)
{
    (void)context;
    *(volatile uint32_t *)(uintptr_t)address = value;
    __asm__ volatile("dsb sy" ::: "memory");
}

static void payload_tx(void *context, uint8_t byte)
{
    (void)context;
    (void)h700_uart0_putc_inherited(byte);
}

static int payload_rx(void *context, uint8_t *byte)
{
    (void)context;
    return h700_uart0_getc_inherited(byte);
}

void h700_shim_main(void)
{
    struct h700_service_io io;
    static struct h700_service service;
    uint32_t frequency;
    uint32_t five_min_announced = 0u;

    __asm__ volatile("mrc p15, 0, %0, c14, c0, 0" : "=r"(frequency));

    io.ctx = 0;
    io.tx = payload_tx;
    io.now = payload_counter;
    io.tick_period = payload_tick_period;
    io.read32 = payload_read;
    io.write32 = payload_write;

    h700_service_init(&service, io.now(io.ctx));

    payload_puts(0, "H700_PAYLOAD_V4\n");
    payload_emit(0, "H700_PAYLOAD_FREQ", frequency);
    {
        uint32_t per_ms = frequency / 1000u;

        payload_emit(0, "H700_PAYLOAD_TICK_MS",
                     per_ms == 0u ? 0u : (frequency / 2u) / per_ms);
    }

    for (;;) {
        if (h700_service_step(&service, &io, payload_rx, 0, BEAT_TICKS) != 0) {
            payload_emit(0, "H700_PAYLOAD_HEARTBEAT", service.feeds);
            if (five_min_announced == 0u && service.feeds >= FIVE_MIN_TICKS) {
                five_min_announced = 1u;
                payload_emit(0, "H700_PAYLOAD_OK_5MIN", service.feeds);
            }
        }
    }
}
