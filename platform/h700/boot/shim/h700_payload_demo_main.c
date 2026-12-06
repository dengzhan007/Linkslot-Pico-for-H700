/*
 * P4 payload v3: verified load has handed control here. This image runs for
 * five minutes while reloading the inherited watchdog once per 0.5 s tick, and
 * timestamps every tick from CNTPCT so the capture measures real time rather
 * than a loop count.
 *
 * The policy and pacing live in h700_payload_wdt.c so the host can run the same
 * code against fakes; this file only supplies MMIO and UART.
 */
#include <stdint.h>

#include "h700_payload_wdt.h"
#include "uart0_inherited.h"

#define PAYLOAD_TICKS 600u /* 0.5 s each -> a five-minute window */
#define FALLBACK_FREQ 24000000u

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

void h700_shim_main(void)
{
    struct h700_payload_wdt_io io;
    uint32_t frequency;

    __asm__ volatile("mrc p15, 0, %0, c14, c0, 0" : "=r"(frequency));
    if (frequency == 0u)
        frequency = FALLBACK_FREQ;

    io.ctx = 0;
    io.puts = payload_puts;
    io.emit = payload_emit;
    io.counter = payload_counter;
    io.read = payload_read;
    io.write = payload_write;

    payload_puts(0, "H700_PAYLOAD_V3\n");
    payload_emit(0, "H700_PAYLOAD_FREQ", frequency);
    payload_emit(0, "H700_PAYLOAD_TICKS", PAYLOAD_TICKS);

    if (h700_payload_wdt_run(&io, PAYLOAD_TICKS, frequency / 2u) == PAYLOAD_TICKS)
        payload_emit(0, "H700_PAYLOAD_SURVIVED", PAYLOAD_TICKS);

    for (;;)
        __asm__ volatile("wfi");
}
