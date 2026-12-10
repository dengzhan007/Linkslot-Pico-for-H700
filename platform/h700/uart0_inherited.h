#pragma once

#include <stdint.h>

#define H700_UART0_BASE       0x05000000u
#define H700_UART0_THR        0x000u
#define H700_UART0_RBR        0x000u
#define H700_UART0_LSR        0x014u
#define H700_UART0_LSR_DR     (1u << 0)
#define H700_UART0_LSR_OE     (1u << 1)
#define H700_UART0_USR        0x07cu
#define H700_UART0_USR_TFNF   (1u << 1)
#ifndef H700_UART0_POLL_LIMIT
#define H700_UART0_POLL_LIMIT 100000u
#endif

/*
 * Inherited-state only: poll USR.TFNF and write THR.
 * This API must remain disabled until UART0 handoff access and physical
 * PH0/PH1 routing are separately qualified.
 */
int h700_uart0_putc_inherited(uint8_t byte);

/* Optional deadline hook; weakly defaults to no abort outside the P4 shim. */
int h700_uart0_deadline_expired(void);

/*
 * Non-blocking receive. Returns 1 and stores a byte when one is pending, 0
 * when the FIFO holds nothing, and -2 when the build has UART access disabled.
 * Reading RBR clears the data-ready bit, so callers must keep pulling until
 * this returns 0.
 */
int h700_uart0_getc_inherited(uint8_t *byte);
