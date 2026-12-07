/*
 * P3a: map the documented capsule/attempt semantics onto the recovery policy.
 *
 * Host-only. This file asserts a *mapping*, not hardware behaviour:
 *
 *   durable observation                  -> policy event          -> action
 *   ---------------------------------------------------------------------
 *   attempt pair all zero (fresh boot)   -> PRE_COMMIT_FAIL       -> retry-direct
 *   attempt pair non-zero, no ack        -> BUDGET_EXHAUSTED      -> boot-stock
 *   reset after commit                   -> POST_COMMIT_RESET     -> boot-stock
 *   vendor resume requested              -> VENDOR_RESUME         -> refuse
 *   generation differs from pinned       -> GENERATION_MISMATCH   -> boot-stock
 *   attempts already exhausted           -> PRE_COMMIT_FAIL       -> boot-stock
 *
 * The mapping is derived from the stated mechanism, not from silicon:
 * boot_plan() selects NATIVE_ATTEMPT only when the pair is all zero, the pair
 * is cleared solely by the Linux health supervisor's ack, and the direct path
 * never loads the vendor monitor, so RMR resume cannot be a fallback.
 *
 * Nothing here writes RTC/GP registers or storage.
 */
#include <stdio.h>

#include "h700_recovery_policy.h"

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

static enum h700_recovery_action decide(uint32_t attempts, int commit_first,
                                        enum h700_recovery_event event)
{
    struct h700_recovery_state state;

    h700_recovery_init(&state, attempts);
    if (commit_first)
        h700_recovery_note_commit(&state);
    return h700_recovery_decide(&state, event);
}

int main(void)
{
    /* Fresh boot: pair is all zero, one attempt available. */
    check(decide(1u, 0, H700_RECOVERY_PRE_COMMIT_FAIL) ==
              H700_RECOVERY_BOOT_STOCK,
          "a single-attempt failure falls back to stock");

    /* Two attempts available: the first failure retries. */
    check(decide(2u, 0, H700_RECOVERY_PRE_COMMIT_FAIL) ==
              H700_RECOVERY_RETRY_DIRECT,
          "a failure with budget left retries the direct path");

    /* Non-zero pair without an ack consumes the budget. */
    check(decide(1u, 0, H700_RECOVERY_BUDGET_EXHAUSTED) ==
              H700_RECOVERY_BOOT_STOCK,
          "an unacked attempt pair selects stock");

    /* Reset after commit belongs to the payload; next boot is stock. */
    check(decide(2u, 1, H700_RECOVERY_POST_COMMIT_RESET) ==
              H700_RECOVERY_BOOT_STOCK,
          "a reset after commit boots stock");

    /* A pre-commit failure reported after commit is not retried. */
    check(decide(2u, 1, H700_RECOVERY_PRE_COMMIT_FAIL) ==
              H700_RECOVERY_REFUSE,
          "a pre-commit failure after commit is refused");

    /* Post-commit reset without a commit flag is inconsistent input. */
    check(decide(2u, 0, H700_RECOVERY_POST_COMMIT_RESET) ==
              H700_RECOVERY_REFUSE,
          "a post-commit reset without commit is refused");

    /* Generation drift always selects stock. */
    check(decide(2u, 0, H700_RECOVERY_GENERATION_MISMATCH) ==
              H700_RECOVERY_BOOT_STOCK,
          "a generation mismatch boots stock");

    /* The direct path never loaded the vendor monitor. */
    check(decide(2u, 0, H700_RECOVERY_VENDOR_RESUME) == H700_RECOVERY_REFUSE,
          "vendor resume is refused on the direct path");

    /* Unknown event is refused rather than guessed. */
    check(decide(2u, 0, (enum h700_recovery_event)99) == H700_RECOVERY_REFUSE,
          "an unknown event is refused");

    /* Decision must not mutate state for terminal events. */
    {
        struct h700_recovery_state state;

        h700_recovery_init(&state, 3u);
        (void)h700_recovery_decide(&state, H700_RECOVERY_GENERATION_MISMATCH);
        check(state.attempts_remaining == 3u,
              "terminal events leave the attempt budget untouched");
        check(state.committed == 0, "terminal events do not set commit");
    }

    if (failures != 0) {
        printf("%d failure(s)\n", failures);
        return 1;
    }
    printf("h700_recovery_capsule_mapping: all checks passed\n");
    return 0;
}
