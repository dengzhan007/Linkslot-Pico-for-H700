#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include "uart0_inherited.h"

static uint32_t status_values[8];
static size_t status_count;
static size_t status_index;
static size_t read_count;
static size_t write_count;
static uintptr_t write_address;
static uint32_t write_value;
static size_t abort_checks;
static size_t abort_after;

int h700_uart0_deadline_expired(void)
{
    ++abort_checks;
    return abort_after != 0u && abort_checks >= abort_after;
}

uint32_t h700_uart0_test_read32(uintptr_t address)
{
    assert(address == H700_UART0_BASE + H700_UART0_USR);
    ++read_count;
    if (status_index < status_count)
        return status_values[status_index++];
    return 0;
}

void h700_uart0_test_write32(uintptr_t address, uint32_t value)
{
    ++write_count;
    write_address = address;
    write_value = value;
}

static void reset_mock(const uint32_t *values, size_t count)
{
    size_t i;
    for (i = 0; i < count; ++i)
        status_values[i] = values[i];
    status_count = count;
    status_index = 0;
    read_count = 0;
    write_count = 0;
    write_address = 0;
    write_value = 0;
    abort_checks = 0u;
    abort_after = 0u;
}

int main(void)
{
#if H700_UART0_DEBUG_ENABLE
    {
        const uint32_t ready[] = { H700_UART0_USR_TFNF };
        reset_mock(ready, 1);
        assert(h700_uart0_putc_inherited('A') == 0);
        assert(read_count == 1);
        assert(write_count == 1);
        assert(write_address == H700_UART0_BASE + H700_UART0_THR);
        assert(write_value == 'A');
    }
    {
        const uint32_t wait_then_ready[] = { 0, H700_UART0_USR_TFNF };
        reset_mock(wait_then_ready, 2);
        assert(h700_uart0_putc_inherited('\n') == 0);
        assert(read_count == 2);
        assert(write_count == 1);
        assert(write_value == '\n');
    }
    {
        const uint32_t never_ready[] = { 0, 0, 0 };
        reset_mock(never_ready, 3);
        assert(h700_uart0_putc_inherited('X') == -1);
        assert(read_count == H700_UART0_POLL_LIMIT);
        assert(write_count == 0);
    }
    {
        reset_mock(NULL, 0);
        abort_after = 2u;
        assert(h700_uart0_putc_inherited('Y') == -3);
        assert(abort_checks == 2u);
        assert(read_count == 256u);
        assert(write_count == 0u);
    }
#else
    reset_mock(NULL, 0);
    assert(h700_uart0_putc_inherited('A') == -2);
    assert(read_count == 0);
    assert(write_count == 0);
#endif
    return 0;
}
