/*
 * Host test for the payload's watchdog policy (h700_payload_wdt.c).
 *
 * Runs the same code the BL33 payload runs, with a fake counter, fake UART and
 * fake watchdog registers, so the properties the boot capture depends on are
 * checked without a board:
 *
 *   1. one reload per tick, always to the keyed CTRL address with 0x14af,
 *   2. the reload happens *before* the tick is reported,
 *   3. pacing is driven by the counter, not by a loop count,
 *   4. a frozen counter ends the run with a STALL marker instead of hanging.
 */
#include <stdio.h>
#include <string.h>

#include "h700_payload_wdt.h"

#define TICKS 600u
#define HALF_PERIOD 1000u

struct fake {
    uint32_t counter;
    uint32_t step;        /* how much the counter advances per poll */
    uint32_t ctrl;        /* value read back from CTRL */
    uint32_t cfg;
    uint32_t mode;
    unsigned feeds;
    unsigned writes_other;
    int last_was_write;   /* ordering: 1 right after a reload */
    unsigned tick_after_write;
    unsigned bad_order;
    unsigned emitted_ticks;
    unsigned emitted_survived;
    unsigned emitted_stall;
    unsigned emitted_ctrl_end;
};

static void f_puts(void *ctx, const char *text)
{
    (void)ctx;
    (void)text;
}

static void f_emit(void *ctx, const char *tag, uint32_t value)
{
    struct fake *f = (struct fake *)ctx;

    if (strcmp(tag, "H700_PAYLOAD_TICK") == 0) {
        ++f->emitted_ticks;
        if (!f->last_was_write)
            ++f->bad_order;      /* tick reported before its reload */
        else
            ++f->tick_after_write;
        f->last_was_write = 0;
    } else if (strcmp(tag, "H700_PAYLOAD_SURVIVED") == 0) {
        if (value == TICKS)
            ++f->emitted_survived;
    } else if (strcmp(tag, "H700_PAYLOAD_STALL") == 0) {
        ++f->emitted_stall;
    } else if (strcmp(tag, "H700_WDT_CTRL_END") == 0) {
        ++f->emitted_ctrl_end;
    }
}

static uint32_t f_counter(void *ctx)
{
    struct fake *f = (struct fake *)ctx;
    uint32_t value = f->counter;

    f->counter += f->step;
    return value;
}

static uint32_t f_read(void *ctx, uint32_t address)
{
    struct fake *f = (struct fake *)ctx;

    if (address == H700_WDT_CTRL)
        return f->ctrl;
    if (address == H700_WDT_CFG)
        return f->cfg;
    if (address == H700_WDT_MODE)
        return f->mode;
    return 0xffffffffu;
}

static void f_write(void *ctx, uint32_t address, uint32_t value)
{
    struct fake *f = (struct fake *)ctx;

    if (address == H700_WDT_CTRL && value == H700_WDT_RELOAD) {
        ++f->feeds;
        f->last_was_write = 1;
        f->ctrl = 1u; /* the board shows CTRL=1 after the first reload */
    } else {
        ++f->writes_other;
    }
}

int main(void)
{
    struct fake f;
    struct h700_payload_wdt_io io;
    uint32_t done;

    memset(&f, 0, sizeof f);
    f.step = HALF_PERIOD; /* one poll per tick: pacing must terminate */
    f.cfg = 1u;
    f.mode = 0xb1u;

    io.ctx = &f;
    io.puts = f_puts;
    io.emit = f_emit;
    io.counter = f_counter;
    io.read = f_read;
    io.write = f_write;

    done = h700_payload_wdt_run(&io, TICKS, HALF_PERIOD);

    printf("run: done=%u feeds=%u ticks=%u bad_order=%u other_writes=%u\n", done,
           f.feeds, f.emitted_ticks, f.bad_order, f.writes_other);
    if (done != TICKS || f.emitted_ticks != TICKS) {
        printf("FAIL: expected %u ticks\n", TICKS);
        return 1;
    }
    if (f.feeds != TICKS) {
        printf("FAIL: expected one reload per tick, got %u\n", f.feeds);
        return 1;
    }
    if (f.bad_order != 0u) {
        printf("FAIL: %u ticks were reported before their reload\n", f.bad_order);
        return 1;
    }
    if (f.writes_other != 0u) {
        printf("FAIL: %u writes went somewhere other than the reload\n",
               f.writes_other);
        return 1;
    }
    if (f.emitted_ctrl_end != 1u) {
        printf("FAIL: CTRL_END not emitted\n");
        return 1;
    }

    /* Frozen counter: the run must stop with STALL instead of hanging. */
    memset(&f, 0, sizeof f);
    f.step = 0u;
    done = h700_payload_wdt_run(&io, TICKS, HALF_PERIOD);
    printf("stall: done=%u stall_marker=%u\n", done, f.emitted_stall);
    if (f.emitted_stall != 1u || done >= TICKS) {
        printf("FAIL: frozen counter did not produce a bounded stall\n");
        return 1;
    }

    printf("PASS: one keyed reload per tick, before the tick report; frozen counter stalls\n");
    return 0;
}
