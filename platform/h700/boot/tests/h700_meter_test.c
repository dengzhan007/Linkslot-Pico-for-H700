/*
 * Host test for the load meter arithmetic.
 *
 * No counter is read here: the caller supplies deltas, exactly as the shim
 * backend does from CNTPCT. The test pins the accounting rules the parser
 * relies on: phases sum to the interval, sectors are 512-byte units, and a
 * nonsensical meter is rejected instead of printed.
 */
#include <stdio.h>
#include <string.h>

#include "../h700_meter.h"

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

static void test_split(void)
{
    struct h700_meter meter;
    struct h700_meter_totals totals;

    h700_meter_begin(&meter, 1000u);
    h700_meter_add_read(&meter, 200u);
    h700_meter_add_crc(&meter, 50u);
    h700_meter_add_bytes(&meter, 4096u);

    check(h700_meter_finish(&meter, 1300u, &totals) == 0, "valid split accepted");
    check(totals.total_counts == 300u, "total is the whole interval");
    check(totals.read_counts == 200u, "read segment kept");
    check(totals.crc_counts == 50u, "CRC segment kept");
    check(totals.other_counts == 50u, "remainder is the loader's own time");
    check(totals.bytes == 4096u, "byte count kept");
    check(totals.sectors == 8u, "sectors are 512-byte units");
}

static void test_accumulation(void)
{
    struct h700_meter meter;
    struct h700_meter_totals totals;

    h700_meter_begin(&meter, 0u);
    h700_meter_add_read(&meter, 10u);
    h700_meter_add_crc(&meter, 1u);
    h700_meter_add_read(&meter, 20u);
    h700_meter_add_crc(&meter, 2u);
    h700_meter_add_bytes(&meter, 512u);

    check(h700_meter_finish(&meter, 100u, &totals) == 0, "repeated segments accepted");
    check(totals.read_counts == 30u, "reads accumulate");
    check(totals.crc_counts == 3u, "CRC accumulates");
    check(totals.other_counts == 67u, "remainder after accumulation");
}

static void test_wraparound(void)
{
    struct h700_meter meter;
    struct h700_meter_totals totals;

    /* A 32-bit counter wraps; the interval is an unsigned subtraction. */
    h700_meter_begin(&meter, 0xffffff00u);
    h700_meter_add_read(&meter, 0x80u);
    h700_meter_add_bytes(&meter, 512u);

    check(h700_meter_finish(&meter, 0x00000100u, &totals) == 0,
          "wrapped interval accepted");
    check(totals.total_counts == 0x200u, "wrapped total");
    check(totals.other_counts == 0x180u, "wrapped remainder");
}

static void test_rejections(void)
{
    struct h700_meter meter;
    struct h700_meter_totals totals;

    memset(&meter, 0, sizeof meter);
    check(h700_meter_finish(&meter, 10u, &totals) == -1, "unstarted meter rejected");

    h700_meter_begin(&meter, 0u);
    h700_meter_add_bytes(&meter, 100u);
    check(h700_meter_finish(&meter, 10u, &totals) == -1,
          "byte count that is not whole sectors is rejected");

    h700_meter_begin(&meter, 0u);
    h700_meter_add_read(&meter, 20u);
    check(h700_meter_finish(&meter, 10u, &totals) == -1,
          "segments longer than the interval are rejected");

    h700_meter_begin(&meter, 0u);
    h700_meter_add_bytes(&meter, 512u);
    check(h700_meter_finish(&meter, 0u, &totals) == 0,
          "zero-length interval is arithmetically valid");

    h700_meter_begin(&meter, 0u);
    h700_meter_add_read(&meter, 1u);
    check(h700_meter_finish(&meter, 0u, 0) == -1, "null totals rejected");
}

int main(void)
{
    test_split();
    test_accumulation();
    test_wraparound();
    test_rejections();

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: load meter accounting\n");
    return 0;
}
