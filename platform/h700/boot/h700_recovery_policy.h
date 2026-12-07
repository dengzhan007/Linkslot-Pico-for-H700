/*
 * Direct-boot recovery policy (host contract).
 *
 * The direct path gets a bounded number of attempts. A failure before commit
 * consumes one attempt; a reset after commit belongs to the payload and the
 * next boot must be stock. Generation mismatch or an exhausted budget also
 * selects stock. This module only decides; it performs no MMIO, reset or
 * storage write.
 */
#ifndef H700_RECOVERY_POLICY_H
#define H700_RECOVERY_POLICY_H

#include <stdint.h>

enum h700_recovery_event {
    H700_RECOVERY_PRE_COMMIT_FAIL = 0,
    H700_RECOVERY_POST_COMMIT_RESET,
    H700_RECOVERY_GENERATION_MISMATCH,
    H700_RECOVERY_BUDGET_EXHAUSTED,
    H700_RECOVERY_VENDOR_RESUME
};

enum h700_recovery_action {
    H700_RECOVERY_RETRY_DIRECT = 0,
    H700_RECOVERY_BOOT_STOCK,
    H700_RECOVERY_REFUSE
};

struct h700_recovery_state {
    uint32_t attempts_remaining;
    int committed;
};

void h700_recovery_init(struct h700_recovery_state *state, uint32_t attempts);

/* Marks the handoff as committed; rollback is no longer available. */
void h700_recovery_note_commit(struct h700_recovery_state *state);

enum h700_recovery_action h700_recovery_decide(
    struct h700_recovery_state *state, enum h700_recovery_event event);

const char *h700_recovery_action_name(enum h700_recovery_action action);

#endif /* H700_RECOVERY_POLICY_H */
