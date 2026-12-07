/*
 * Host test for the direct-boot recovery policy.
 *
 * The policy must never retry after commit, must bound pre-commit attempts,
 * and must select stock for generation mismatch or budget exhaustion.
 */
#include <stdio.h>

#include "../h700_recovery_policy.h"

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

int main(void)
{
    struct h700_recovery_state state;

    /* Two attempts: retry once, then stock. */
    h700_recovery_init(&state, 2u);
    check(h700_recovery_decide(&state, H700_RECOVERY_PRE_COMMIT_FAIL) ==
              H700_RECOVERY_RETRY_DIRECT,
          "first pre-commit failure retries");
    check(state.attempts_remaining == 1u, "one attempt consumed");
    check(h700_recovery_decide(&state, H700_RECOVERY_PRE_COMMIT_FAIL) ==
              H700_RECOVERY_BOOT_STOCK,
          "second pre-commit failure selects stock");
    check(state.attempts_remaining == 0u, "attempt budget exhausted");
    check(h700_recovery_decide(&state, H700_RECOVERY_PRE_COMMIT_FAIL) ==
              H700_RECOVERY_BOOT_STOCK,
          "exhausted budget stays on stock");

    /* Reset after commit belongs to the payload: stock, never retry. */
    h700_recovery_init(&state, 2u);
    check(h700_recovery_decide(&state, H700_RECOVERY_POST_COMMIT_RESET) ==
              H700_RECOVERY_REFUSE,
          "post-commit reset before commit is refused");
    h700_recovery_note_commit(&state);
    check(h700_recovery_decide(&state, H700_RECOVERY_POST_COMMIT_RESET) ==
              H700_RECOVERY_BOOT_STOCK,
          "post-commit reset selects stock");

    /* Nothing may be retried after commit. */
    check(h700_recovery_decide(&state, H700_RECOVERY_PRE_COMMIT_FAIL) ==
              H700_RECOVERY_REFUSE,
          "pre-commit failure after commit is refused");

    /* These events always fall back to stock. */
    check(h700_recovery_decide(&state, H700_RECOVERY_GENERATION_MISMATCH) ==
              H700_RECOVERY_BOOT_STOCK,
          "generation mismatch selects stock");
    check(h700_recovery_decide(&state, H700_RECOVERY_BUDGET_EXHAUSTED) ==
              H700_RECOVERY_BOOT_STOCK,
          "budget exhaustion selects stock");
    check(h700_recovery_decide(&state, H700_RECOVERY_VENDOR_RESUME) ==
              H700_RECOVERY_REFUSE,
          "vendor resume is refused on the direct path");

    check(h700_recovery_decide(0, H700_RECOVERY_PRE_COMMIT_FAIL) ==
              H700_RECOVERY_REFUSE,
          "missing state is refused");
    check(h700_recovery_decide(&state, (enum h700_recovery_event)99) ==
              H700_RECOVERY_REFUSE,
          "unknown event is refused");

    check(h700_recovery_action_name(H700_RECOVERY_RETRY_DIRECT)[0] == 'r',
          "retry name");
    check(h700_recovery_action_name(H700_RECOVERY_BOOT_STOCK)[0] == 'b',
          "stock name");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: direct-boot recovery policy\n");
    return 0;
}
