/*
 * P4 payload v2: proves the verified load transferred control, then takes over
 * the watchdog explicitly.
 *
 * Why: the previous payload (v1) printed ticks 0x0..0xb and the SoC restarted
 * into stock BOOT0. v1 never touched the watchdog, and the BL33 path inherits
 * one that is already armed, so "the watchdog reset us" was consistent with the
 * capture but never observed directly.
 *
 * This version answers three questions in one boot, without another image:
 *   1. what the watchdog registers look like when the payload starts,
 *   2. whether the keyed reload strobe actually extends the window (the P0
 *      experiment saw 47 heartbeats across ~176 s, so it should),
 *   3. how long the payload then runs, measured against CNTPCT rather than a
 *      busy-loop count.
 */
#include <stdint.h>

#include "uart0_inherited.h"

#define WDT_BASE   0x03009000u
#define WDT_CTRL   (WDT_BASE + 0xb0u) /* keyed restart strobe */
#define WDT_CFG    (WDT_BASE + 0xb4u)
#define WDT_MODE   (WDT_BASE + 0xb8u)
#define WDT_RELOAD 0x000014afu

#define PAYLOAD_TICKS 120u /* 0.5 s apart -> ~60 s observation window */
#define FALLBACK_FREQ 24000000u

static void payload_puts(const char *text)
{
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
    payload_puts(line);
}

static void payload_emit(const char *tag, uint32_t value)
{
    payload_puts(tag);
    payload_puts("=");
    payload_put_u32(value);
    payload_puts("\n");
}

static uint32_t payload_read32(uint32_t address)
{
    return *(volatile uint32_t *)(uintptr_t)address;
}

static void payload_write32(uint32_t address, uint32_t value)
{
    *(volatile uint32_t *)(uintptr_t)address = value;
    __asm__ volatile("dsb sy" ::: "memory");
}

/* CNTPCT low word: enough for a 60 s window at any realistic counter rate. */
static uint32_t payload_counter(void)
{
    uint32_t low;
    uint32_t high;

    __asm__ volatile("mrrc p15, 0, %0, %1, c14" : "=r"(low), "=r"(high));
    (void)high;
    return low;
}

static uint32_t payload_frequency(void)
{
    uint32_t frequency;

    __asm__ volatile("mrc p15, 0, %0, c14, c0, 0" : "=r"(frequency));
    if (frequency == 0u)
        frequency = FALLBACK_FREQ;
    return frequency;
}

void h700_shim_main(void)
{
    uint32_t frequency = payload_frequency();
    uint32_t half = frequency / 2u;
    uint32_t tick;
    uint32_t start;

    payload_puts("H700_PAYLOAD_V2\n");
    payload_emit("H700_PAYLOAD_FREQ", frequency);

    /* 1. State as inherited: armed or not, and with what configuration. */
    payload_emit("H700_WDT_CTRL_BEFORE", payload_read32(WDT_CTRL));
    payload_emit("H700_WDT_CFG_BEFORE", payload_read32(WDT_CFG));
    payload_emit("H700_WDT_MODE_BEFORE", payload_read32(WDT_MODE));

    start = payload_counter();

    for (tick = 0u; tick < PAYLOAD_TICKS; ++tick) {
        /* 2. Reload first, report second: the reported tick therefore means
         * "these many reloads have been issued", not "the loop got this far". */
        payload_write32(WDT_CTRL, WDT_RELOAD);

        payload_puts("H700_PAYLOAD_TICK=");
        payload_put_u32(tick);
        payload_puts(" CT=");
        payload_put_u32(payload_counter() - start);
        payload_puts("\n");

        if (tick == 0u) {
            payload_emit("H700_WDT_CTRL_AFTER", payload_read32(WDT_CTRL));
            payload_emit("H700_WDT_CFG_AFTER", payload_read32(WDT_CFG));
        }

        /* 3. Pace on the counter, not on a loop count. The bailout matters: if
         * CNTPCT did not advance here the loop would hang and the capture
         * would end at tick 0 with no explanation. */
        {
            uint32_t spins = 0u;

            while ((uint32_t)(payload_counter() - start) <
                   (uint32_t)((tick + 1u) * half)) {
                if (++spins > 200000000u) {
                    payload_emit("H700_PAYLOAD_STALL", tick);
                    payload_emit("H700_PAYLOAD_CT_NOW", payload_counter() - start);
                    for (;;)
                        __asm__ volatile("wfi");
                }
            }
        }
    }

    payload_emit("H700_PAYLOAD_SURVIVED", tick);
    payload_emit("H700_WDT_CTRL_END", payload_read32(WDT_CTRL));

    for (;;)
        __asm__ volatile("wfi");
}
