/*
 * Fault-line sink for the inherited-state UART0 writer.
 *
 * h700_fault_bridge_report() produces one line; this adapter installs a
 * reporter that pushes it through h700_uart0_putc_inherited(). No register is
 * configured here: the writer only polls USR.TFNF and writes THR, exactly like
 * the BL33 proof-of-life path.
 */
#ifndef H700_FAULT_UART_H
#define H700_FAULT_UART_H

/* Returns 0 when the reporter was installed, -1 for a NULL bridge. */
int h700_fault_uart_install(void);

/* Removes the reporter again (host tests and fail-closed bring-up). */
void h700_fault_uart_uninstall(void);

#endif /* H700_FAULT_UART_H */