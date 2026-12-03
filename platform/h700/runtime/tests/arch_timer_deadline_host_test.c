/*
 * Host regression for the Generic Timer deadline module.
 *
 * The counter and compare register are a fake pair, so the arithmetic and the
 * programming sequence are testable without touching CP15.
 */
#include <stdio.h>
#include <stdint.h>

#include "../h700_arch_timer_deadline.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 0; } \
} while (0)

#define FREQ_24MHZ 24000000u

static uint64_t g_now;
static uint64_t g_compare;
static unsigned g_writes;

static uint64_t fake_read(void *context)
{
    (void)context;
    return g_now;
}

static void fake_write(void *context, uint64_t value)
{
    (void)context;
    g_compare = value;
    g_writes++;
}

static struct h700_arch_timer_deadline_io make_io(void)
{
    struct h700_arch_timer_deadline_io io;
    io.context = 0;
    io.read_counter = fake_read;
    io.write_compare = fake_write;
    g_now = 0u;
    g_compare = 0u;
    g_writes = 0u;
    return io;
}

static int test_conversions(void)
{
    CHECK(h700_arch_timer_us_to_ticks(1u, FREQ_24MHZ) == 24u, "1 us at 24 MHz");
    CHECK(h700_arch_timer_us_to_ticks(1000u, FREQ_24MHZ) == 24000u, "1 ms at 24 MHz");
    CHECK(h700_arch_timer_us_to_ticks(0u, FREQ_24MHZ) == 0u, "zero delay");
    CHECK(h700_arch_timer_us_to_ticks(1000u, 0u) == 0u, "zero frequency");
    CHECK(h700_arch_timer_ticks_to_us(24000u, FREQ_24MHZ) == 1000u, "ticks to us");
    CHECK(h700_arch_timer_us_to_ticks(UINT64_MAX, FREQ_24MHZ) == UINT64_MAX,
          "conversion saturates");
    return 1;
}

static int test_deadline_reached(void)
{
    CHECK(h700_arch_timer_deadline_reached(100u, 200u) == 0, "before the deadline");
    CHECK(h700_arch_timer_deadline_reached(200u, 200u) == 1, "exactly at the deadline");
    CHECK(h700_arch_timer_deadline_reached(201u, 200u) == 1, "after the deadline");
    CHECK(h700_arch_timer_deadline_reached(5u, UINT64_MAX - 10u) == 1,
          "single wrap is treated as passed");
    return 1;
}

static int test_program_after_us(void)
{
    struct h700_arch_timer_deadline_io io = make_io();
    uint64_t deadline = 0u;

    g_now = 1000u;
    CHECK(h700_arch_timer_program_after_us(&io, FREQ_24MHZ, 1000u, &deadline) ==
          H700_ARCH_TIMER_DEADLINE_OK, "program succeeds");
    CHECK(g_compare == 25000u, "compare = now + ticks");
    CHECK(deadline == 25000u, "deadline reported");
    CHECK(g_writes == 1u, "exactly one compare write");

    g_now = UINT64_MAX - 10u;
    g_writes = 0u;
    CHECK(h700_arch_timer_program_after_us(&io, FREQ_24MHZ, 1000u, 0) ==
          H700_ARCH_TIMER_DEADLINE_ERANGE, "overflow is rejected");
    CHECK(g_writes == 0u, "rejected programme writes nothing");
    return 1;
}

static int test_invalid_and_disarm(void)
{
    struct h700_arch_timer_deadline_io io = make_io();

    CHECK(h700_arch_timer_program_after_us(0, FREQ_24MHZ, 1u, 0) ==
          H700_ARCH_TIMER_DEADLINE_EINVAL, "NULL io");
    CHECK(h700_arch_timer_program_after_us(&io, 0u, 1u, 0) ==
          H700_ARCH_TIMER_DEADLINE_EINVAL, "zero frequency");

    io.write_compare = 0;
    CHECK(h700_arch_timer_disarm_compare(&io) == H700_ARCH_TIMER_DEADLINE_EINVAL,
          "missing write callback");

    io.write_compare = fake_write;
    CHECK(h700_arch_timer_disarm_compare(&io) == H700_ARCH_TIMER_DEADLINE_OK, "disarm");
    CHECK(g_compare == UINT64_MAX, "disarm programs the never value");
    return 1;
}

int main(void)
{
    struct {
        const char *name;
        int (*run)(void);
    } tests[] = {
        { "conversions", test_conversions },
        { "deadline_reached", test_deadline_reached },
        { "program_after_us", test_program_after_us },
        { "invalid_and_disarm", test_invalid_and_disarm },
    };
    size_t index;

    for (index = 0; index < sizeof(tests) / sizeof(tests[0]); ++index) {
        if (!tests[index].run()) {
            fprintf(stderr, "case: %s\n", tests[index].name);
            return 1;
        }
        printf("ok %s\n", tests[index].name);
    }
    printf("PASS: %u arch timer deadline cases\n",
           (unsigned)(sizeof(tests) / sizeof(tests[0])));
    return 0;
}