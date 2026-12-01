#ifndef H700_RG34XX_INPUT_POLLER_H
#define H700_RG34XX_INPUT_POLLER_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "h700_rg34xx_input_scan.h"
#define H700_RG34XX_INPUT_POLLER_ABI_VERSION 1u
#define H700_RG34XX_INPUT_POLLER_OK 0
#define H700_RG34XX_INPUT_POLLER_NOT_DUE 1
#define H700_RG34XX_INPUT_POLLER_ERR_ARGUMENT (-1)
#define H700_RG34XX_INPUT_POLLER_ERR_ABI (-2)
#define H700_RG34XX_INPUT_POLLER_ERR_STATE (-3)
#define H700_RG34XX_INPUT_POLLER_ERR_TIME_RANGE (-4)
#define H700_RG34XX_INPUT_POLLER_ERR_SCAN (-5)
/* Caller owns lifetime, monotonic clock, queue and IO context. This is a
 * single-context poller, not ISR/multi-producer safe without LK locking.
 * It creates no timer/IRQ/thread, performs no writes, and chooses no
 * production cadence/debounce. Each due step performs one PA_DAT + PE_DAT
 * read-only sample. Late periods coalesce rather than generating catch-up. */
typedef struct h700_rg34xx_input_poller_v1 {
    uint32_t abi_version;
    uint32_t struct_size;
    h700_rg34xx_input_scan_io_v1_t io;
    h700_rg34xx_input_debounce_state_t debounce;
    h700_input_queue_t *queue;
    uint64_t next_poll_ms;
    uint32_t interval_ms;
    uint32_t debounce_ms;
    bool initialized;
} h700_rg34xx_input_poller_v1_t;
int h700_rg34xx_input_poller_init_v1(
    h700_rg34xx_input_poller_v1_t *poller,
    const h700_rg34xx_input_scan_io_v1_t *io,
    h700_input_queue_t *queue,
    uint64_t first_poll_ms,
    uint32_t interval_ms,
    uint32_t debounce_ms
);
int h700_rg34xx_input_poller_step_v1(
    h700_rg34xx_input_poller_v1_t *poller,
    uint64_t now_ms,
    size_t *events_pushed
);
#endif
