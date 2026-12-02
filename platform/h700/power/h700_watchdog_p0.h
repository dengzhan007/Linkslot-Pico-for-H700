#ifndef H700_WATCHDOG_P0_H
#define H700_WATCHDOG_P0_H

#include <stdint.h>

/*
 * H700/T507 watchdog control register. CTRL is a restart strobe, not an
 * enable bit: [12:1] must carry key 0xA57 and bit 0 is W1S.
 */
#define H700_WATCHDOG_P0_CTRL_ADDRESS 0x030090b0u
#define H700_WATCHDOG_P0_RESTART_VALUE 0x000014afu

/*
 * Perform one watchdog restart. Production code issues exactly one write to
 * CTRL and does not read/modify CFG or MODE.
 */
int h700_watchdog_p0_restart_once(void);

#endif
