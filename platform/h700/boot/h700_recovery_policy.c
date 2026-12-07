#include "h700_recovery_policy.h"

void h700_recovery_init(struct h700_recovery_state *state, uint32_t attempts)
{
    if (state == 0)
        return;
    state->attempts_remaining = attempts;
    state->committed = 0;
}

void h700_recovery_note_commit(struct h700_recovery_state *state)
{
    if (state != 0)
        state->committed = 1;
}

enum h700_recovery_action h700_recovery_decide(
    struct h700_recovery_state *state, enum h700_recovery_event event)
{
    if (state == 0)
        return H700_RECOVERY_REFUSE;

    switch (event) {
    case H700_RECOVERY_PRE_COMMIT_FAIL:
        if (state->committed)
            return H700_RECOVERY_REFUSE;
        if (state->attempts_remaining == 0u)
            return H700_RECOVERY_BOOT_STOCK;
        state->attempts_remaining--;
        return state->attempts_remaining > 0u
                   ? H700_RECOVERY_RETRY_DIRECT
                   : H700_RECOVERY_BOOT_STOCK;
    case H700_RECOVERY_POST_COMMIT_RESET:
        return state->committed ? H700_RECOVERY_BOOT_STOCK
                                : H700_RECOVERY_REFUSE;
    case H700_RECOVERY_GENERATION_MISMATCH:
    case H700_RECOVERY_BUDGET_EXHAUSTED:
        return H700_RECOVERY_BOOT_STOCK;
    case H700_RECOVERY_VENDOR_RESUME:
        /* The direct path never loaded the vendor monitor; RMR resume is
         * unavailable, so stock fallback must be a cold boot/reset. */
        return H700_RECOVERY_REFUSE;
    default:
        return H700_RECOVERY_REFUSE;
    }
}

const char *h700_recovery_action_name(enum h700_recovery_action action)
{
    switch (action) {
    case H700_RECOVERY_RETRY_DIRECT:
        return "retry-direct";
    case H700_RECOVERY_BOOT_STOCK:
        return "boot-stock";
    case H700_RECOVERY_REFUSE:
        return "refuse";
    default:
        return "unknown";
    }
}
