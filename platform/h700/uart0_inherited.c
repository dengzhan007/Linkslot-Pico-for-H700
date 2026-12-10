/*
 * Optional H700 UART0 inherited-state output candidate.
 * Does not touch DLL/DLH, LCR, FCR, MCR, CCU, reset, or PIO.
 * Build opt-in: H700_UART0_DEBUG_ENABLE=yes. Default is no MMIO access.
 */
#include <stdint.h>
#include "uart0_inherited.h"

#ifndef H700_UART0_DEBUG_ENABLE
#define H700_UART0_DEBUG_ENABLE 0
#endif

#ifdef H700_UART0_HOST_TEST
extern uint32_t h700_uart0_test_read32(uintptr_t address);
extern void h700_uart0_test_write32(uintptr_t address, uint32_t value);
#define H700_UART0_READ32(address) h700_uart0_test_read32((uintptr_t)(address))
#define H700_UART0_WRITE32(address, value) h700_uart0_test_write32((uintptr_t)(address), (uint32_t)(value))
#define H700_UART0_IO_BARRIER() __asm__ volatile("" ::: "memory")
#else
#define H700_UART0_READ32(address) (*(volatile uint32_t *)(uintptr_t)(address))
#define H700_UART0_WRITE32(address, value) (*(volatile uint32_t *)(uintptr_t)(address) = (uint32_t)(value))
#define H700_UART0_IO_BARRIER() __asm__ volatile("dmb sy" ::: "memory")
#endif

__attribute__((weak)) int h700_uart0_deadline_expired(void)
{
    return 0;
}

int h700_uart0_putc_inherited(uint8_t byte)
{
#if !H700_UART0_DEBUG_ENABLE
    (void)byte;
    return -2;
#else
    uint32_t poll;

    for (poll = 0; poll < H700_UART0_POLL_LIMIT; ++poll) {
        uint32_t status;

        /* Amortize the global timer read; never spin to the local per-byte cap
         * after the P4 boot deadline has expired. */
        if ((poll & 0xffu) == 0u && h700_uart0_deadline_expired())
            return -3;
        status = H700_UART0_READ32(H700_UART0_BASE + H700_UART0_USR);

        if (status & H700_UART0_USR_TFNF) {
            H700_UART0_IO_BARRIER();
            H700_UART0_WRITE32(H700_UART0_BASE + H700_UART0_THR, byte);
            H700_UART0_IO_BARRIER();
            return 0;
        }
    }

    return -1;
#endif
}

int h700_uart0_getc_inherited(uint8_t *byte)
{
#if !H700_UART0_DEBUG_ENABLE
    (void)byte;
    return -2;
#else
    uint32_t status;

    if (byte == 0)
        return -1;
    status = H700_UART0_READ32(H700_UART0_BASE + H700_UART0_LSR);
    if ((status & H700_UART0_LSR_DR) == 0u)
        return 0;
    H700_UART0_IO_BARRIER();
    *byte = (uint8_t)(H700_UART0_READ32(H700_UART0_BASE + H700_UART0_RBR) & 0xffu);
    H700_UART0_IO_BARRIER();
    return 1;
#endif
}