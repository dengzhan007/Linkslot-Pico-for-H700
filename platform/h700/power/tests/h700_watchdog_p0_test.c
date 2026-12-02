#include "h700_watchdog_p0.h"

#include <assert.h>
#include <stdio.h>

typedef struct write_record {
    uint32_t address;
    uint32_t value;
} write_record_t;

static write_record_t writes[4];
static unsigned int write_count;

void h700_watchdog_p0_host_write32(uint32_t address, uint32_t value)
{
    assert(write_count < (sizeof(writes) / sizeof(writes[0])));
    writes[write_count].address = address;
    writes[write_count].value = value;
    ++write_count;
}

static void test_single_restart_write(void)
{
    write_count = 0u;
    assert(h700_watchdog_p0_restart_once() == 0);
    assert(write_count == 1u);
    assert(writes[0].address == 0x030090b0u);
    assert(writes[0].value == 0x000014afu);
}

static void test_repeated_calls_are_still_one_write_each(void)
{
    write_count = 0u;
    assert(h700_watchdog_p0_restart_once() == 0);
    assert(h700_watchdog_p0_restart_once() == 0);
    assert(h700_watchdog_p0_restart_once() == 0);
    assert(write_count == 3u);
    for (unsigned int i = 0u; i < write_count; ++i) {
        assert(writes[i].address == H700_WATCHDOG_P0_CTRL_ADDRESS);
        assert(writes[i].value == H700_WATCHDOG_P0_RESTART_VALUE);
    }
}

int main(void)
{
    test_single_restart_write();
    test_repeated_calls_are_still_one_write_each();
    puts("PASS: each P0 restart is exactly one keyed WDT_CTRL write");
    puts("PASS: no CFG/MODE read-modify-write or unrelated MMIO is present in the primitive");
    return 0;
}
