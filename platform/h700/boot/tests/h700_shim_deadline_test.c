#include <stdint.h>
#include <stdio.h>

#include "../h700_shim_deadline.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 0; } \
} while (0)

static int test_valid_frequency_and_deadline(void)
{
    struct h700_shim_deadline d;
    const uint32_t hz = 24000000u;
    const uint64_t entry = 100u;

    CHECK(h700_shim_deadline_init(&d, entry, 200u, 201u, hz) == 0,
          "valid timer accepted");
    CHECK(d.valid != 0u && d.frequency_hz == hz,
          "valid timer state initialized");
    CHECK(h700_shim_deadline_expired(&d, entry + 14u * (uint64_t)hz - 1u, 14u) == 0,
          "one tick before deadline remains valid");
    CHECK(h700_shim_deadline_expired(&d, entry + 14u * (uint64_t)hz, 14u) == 1,
          "deadline expires at exact boundary");
    return 1;
}

static int test_frequency_and_progress_rejections(void)
{
    struct h700_shim_deadline d;

    CHECK(h700_shim_deadline_init(&d, 10u, 20u, 21u, 0u) != 0 && d.valid == 0u,
          "zero CNTFRQ rejected");
    CHECK(h700_shim_deadline_init(&d, 10u, 20u, 21u,
                                  H700_SHIM_DEADLINE_MIN_HZ - 1u) != 0,
          "too-low CNTFRQ rejected");
    CHECK(h700_shim_deadline_init(&d, 10u, 20u, 21u,
                                  H700_SHIM_DEADLINE_MAX_HZ + 1u) != 0,
          "too-high CNTFRQ rejected");
    CHECK(h700_shim_deadline_init(&d, 10u, 20u, 20u, 24000000u) != 0,
          "non-advancing initialization probe rejected");
    CHECK(h700_shim_deadline_init(&d, 10u, 20u, 10u, 24000000u) != 0,
          "entry sample must differ from current probe");
    CHECK(h700_shim_deadline_expired(&d, 21u, 14u) != 0,
          "invalid timer always reports expired");
    return 1;
}

static int test_stagnation_latch_and_recovery(void)
{
    struct h700_shim_deadline d;
    uint32_t i;

    CHECK(h700_shim_deadline_init(&d, 1u, 2u, 3u, 24000000u) == 0,
          "stagnation fixture initialized");
    for (i = 0u; i < H700_SHIM_DEADLINE_STAGNANT_LIMIT - 1u; ++i)
        CHECK(h700_shim_deadline_expired(&d, 3u, 14u) == 0,
              "stagnation below threshold tolerated");
    CHECK(d.stagnant_reads == H700_SHIM_DEADLINE_STAGNANT_LIMIT - 1u,
          "stagnant sample count tracked");
    CHECK(h700_shim_deadline_expired(&d, 4u, 14u) == 0,
          "counter advancement resets stagnation");
    CHECK(d.stagnant_reads == 0u && d.last_ticks == 4u,
          "progress updates last sample and clears count");
    for (i = 0u; i < H700_SHIM_DEADLINE_STAGNANT_LIMIT; ++i) {
        int expired = h700_shim_deadline_expired(&d, 4u, 14u);
        if (i + 1u < H700_SHIM_DEADLINE_STAGNANT_LIMIT)
            CHECK(expired == 0, "stagnation threshold not reached early");
        else
            CHECK(expired == 1, "stagnation threshold fails closed");
    }
    CHECK(d.valid == 0u, "stagnation permanently invalidates timer");
    CHECK(h700_shim_deadline_expired(&d, 5u, 14u) == 1,
          "invalidated timer stays expired");
    return 1;
}

static int test_unsigned_counter_wrap(void)
{
    struct h700_shim_deadline d;
    const uint64_t entry = UINT64_MAX - 1000000u;
    const uint32_t hz = 1000000u;
    const uint64_t deadline = entry + 14u * (uint64_t)hz;

    CHECK(h700_shim_deadline_init(&d, entry, entry + 1u, entry + 2u, hz) == 0,
          "wrap fixture initialized");
    CHECK(h700_shim_deadline_expired(&d, entry + 1000u, 14u) == 0,
          "wrapped counter delta remains below budget");
    CHECK(h700_shim_deadline_expired(&d, deadline, 14u) == 1,
          "wrapped counter delta expires at exact budget");
    return 1;
}

int main(void)
{
    if (!test_valid_frequency_and_deadline() ||
        !test_frequency_and_progress_rejections() ||
        !test_stagnation_latch_and_recovery() ||
        !test_unsigned_counter_wrap())
        return 1;
    puts("PASS: H700 shim deadline frequency, monotonicity, wrap and fail-closed tests");
    return 0;
}
