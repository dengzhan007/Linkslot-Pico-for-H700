#include "h700_rg34xx_input_poller.h"

int h700_rg34xx_input_poller_init_v1(
    h700_rg34xx_input_poller_v1_t *poller,
    const h700_rg34xx_input_scan_io_v1_t *io,
    h700_input_queue_t *queue,
    uint64_t first_poll_ms,
    uint32_t interval_ms,
    uint32_t debounce_ms
) {
    if (poller == NULL || io == NULL || queue == NULL || interval_ms == 0u)
        return H700_RG34XX_INPUT_POLLER_ERR_ARGUMENT;
    if (io->abi_version != H700_RG34XX_INPUT_SCAN_ABI_VERSION ||
        io->struct_size < sizeof(*io) || io->read32 == NULL)
        return H700_RG34XX_INPUT_POLLER_ERR_ABI;
    poller->abi_version = H700_RG34XX_INPUT_POLLER_ABI_VERSION;
    poller->struct_size = (uint32_t)sizeof(*poller);
    poller->io = *io;
    poller->queue = queue;
    poller->next_poll_ms = first_poll_ms;
    poller->interval_ms = interval_ms;
    poller->debounce_ms = debounce_ms;
    h700_rg34xx_input_debounce_state_init(&poller->debounce);
    poller->initialized = true;
    return H700_RG34XX_INPUT_POLLER_OK;
}

int h700_rg34xx_input_poller_step_v1(
    h700_rg34xx_input_poller_v1_t *poller,
    uint64_t now_ms,
    size_t *events_pushed
) {
    int scan_status;
    if (events_pushed != NULL) *events_pushed = 0u;
    if (poller == NULL || events_pushed == NULL)
        return H700_RG34XX_INPUT_POLLER_ERR_ARGUMENT;
    if (!poller->initialized ||
        poller->abi_version != H700_RG34XX_INPUT_POLLER_ABI_VERSION ||
        poller->struct_size < sizeof(*poller) ||
        poller->queue == NULL || poller->interval_ms == 0u)
        return H700_RG34XX_INPUT_POLLER_ERR_STATE;
    if (now_ms < poller->next_poll_ms)
        return H700_RG34XX_INPUT_POLLER_NOT_DUE;
    if (UINT64_MAX - now_ms < (uint64_t)poller->interval_ms)
        return H700_RG34XX_INPUT_POLLER_ERR_TIME_RANGE;
    /* Rebase from actual call time: missed periods never cause catch-up scans. */
    poller->next_poll_ms = now_ms + (uint64_t)poller->interval_ms;
    scan_status = h700_rg34xx_input_scan_debounced_once_v1(
        &poller->io, &poller->debounce, poller->queue, now_ms,
        poller->debounce_ms, events_pushed);
    if (scan_status != H700_RG34XX_INPUT_SCAN_OK) {
        *events_pushed = 0u;
        return H700_RG34XX_INPUT_POLLER_ERR_SCAN;
    }
    return H700_RG34XX_INPUT_POLLER_OK;
}
