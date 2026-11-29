#pragma once

#include <stdint.h>

#define H700_UART0_BASE       0x05000000u
#define H700_UART0_THR        0x000u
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
