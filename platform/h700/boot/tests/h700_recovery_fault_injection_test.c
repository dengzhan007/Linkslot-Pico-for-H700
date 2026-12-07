/*
 * T4 fault injection against the real h700_recovery_policy implementation.
 *
 * Only semantics that the shipped policy actually implements are exercised:
 * attempt budget, commit latch, reset before/after commit, generation
 * mismatch, budget exhaustion and vendor resume. Capsule decoding, attempt
 * pairs and ack ordering have no implementation in this tree and are
 * deliberately not modelled here (see docs/h700-t4-recovery-faults-20261207.md).
 */

#include <stdint.h>
#include <stdio.h>

#include "h700_recovery_policy.h"

static int failures;

static void expect_action(const char *what, enum h700_recovery_action got,
                          enum h700_recovery_action want)
{
    if (got != want) {
        printf("FAIL %s: got %s want %s\n", what,
               h700_recovery_action_name(got), h700_recovery_action_name(want));
        failures++;
    }
}

static void budget_walk(void)
{
    uint32_t attempts;

    for (attempts = 0; attempts <= 4u; attempts++) {
        struct h700_recovery_state state;
        uint32_t left = attempts;
        uint32_t i;

        h700_recovery_init(&state, attempts);
        for (i = 0; i < attempts; i++) {
            enum h700_recovery_action want;

            left--;
            want = left > 0u ? H700_RECOVERY_RETRY_DIRECT
                             : H700_RECOVERY_BOOT_STOCK;
            expect_action("budget walk", h700_recovery_decide(
                              &state, H700_RECOVERY_PRE_COMMIT_FAIL), want);
            if (state.attempts_remaining != left) {
                printf("FAIL budget walk: remaining %u want %u\n",
                       state.attempts_remaining, left);
                failures++;
            }
        }
        /* Exhausted: further failures fall back instead of underflowing. */
        expect_action("exhausted fail", h700_recovery_decide(
                          &state, H700_RECOVERY_PRE_COMMIT_FAIL),
                      H700_RECOVERY_BOOT_STOCK);
        if (state.attempts_remaining != 0u) {
            printf("FAIL exhausted fail: remaining %u\n",
                   state.attempts_remaining);
            failures++;
        }
    }
}

static void commit_latch(void)
{
    struct h700_recovery_state state;

    h700_recovery_init(&state, 3u);
    h700_recovery_note_commit(&state);
    expect_action("fail after commit", h700_recovery_decide(
                      &state, H700_RECOVERY_PRE_COMMIT_FAIL),
                  H700_RECOVERY_REFUSE);
    expect_action("reset after commit", h700_recovery_decide(
                      &state, H700_RECOVERY_POST_COMMIT_RESET),
                  H700_RECOVERY_BOOT_STOCK);

    /* Repeated decisions must stay refuse: no escalation, no state change. */
    expect_action("fail after commit again", h700_recovery_decide(
                      &state, H700_RECOVERY_PRE_COMMIT_FAIL),
                  H700_RECOVERY_REFUSE);
    if (state.attempts_remaining != 3u) {
        printf("FAIL commit latch: attempts consumed %u\n",
               state.attempts_remaining);
        failures++;
    }
}

static void reset_without_commit(void)
{
    struct h700_recovery_state state;

    h700_recovery_init(&state, 2u);
    /* Reset before the commit record exists is ambiguous by construction:
     * the policy refuses instead of claiming stock fallback happened. */
    expect_action("reset before commit", h700_recovery_decide(
                      &state, H700_RECOVERY_POST_COMMIT_RESET),
                  H700_RECOVERY_REFUSE);
    if (state.attempts_remaining != 2u || state.committed != 0u) {
        printf("FAIL reset before commit mutated state\n");
        failures++;
    }
}

static void terminal_events(void)
{
    static const enum h700_recovery_event events[] = {
        H700_RECOVERY_GENERATION_MISMATCH,
        H700_RECOVERY_BUDGET_EXHAUSTED,
    };
    unsigned i;

    struct h700_recovery_state state;

    for (i = 0; i < sizeof(events) / sizeof(events[0]); i++) {
        h700_recovery_init(&state, 2u);
        expect_action("terminal event", h700_recovery_decide(&state, events[i]),
                      H700_RECOVERY_BOOT_STOCK);
        if (state.attempts_remaining != 2u || state.committed != 0u) {
            printf("FAIL terminal event %u mutated state\n", i);
            failures++;
        }
        expect_action("terminal event repeats",
                      h700_recovery_decide(&state, events[i]),
                      H700_RECOVERY_BOOT_STOCK);
    }

    expect_action("vendor resume", h700_recovery_decide(&state,
                      H700_RECOVERY_VENDOR_RESUME), H700_RECOVERY_REFUSE);
    expect_action("null state", h700_recovery_decide(0,
                      H700_RECOVERY_PRE_COMMIT_FAIL), H700_RECOVERY_REFUSE);
    expect_action("bad event", h700_recovery_decide(&state,
                      (enum h700_recovery_event)99), H700_RECOVERY_REFUSE);
}

/* Bounded exhaustive sequences: every ordering of up to four events over the
 * real API must keep the budget in range and the latch monotonic. */
static void exhaustive_sequences(void)
{
    static const enum h700_recovery_event events[] = {
        H700_RECOVERY_PRE_COMMIT_FAIL,
        H700_RECOVERY_POST_COMMIT_RESET,
        H700_RECOVERY_GENERATION_MISMATCH,
        H700_RECOVERY_BUDGET_EXHAUSTED,
        H700_RECOVERY_VENDOR_RESUME,
    };
    const unsigned count = sizeof(events) / sizeof(events[0]);
    uint32_t start;
    unsigned length;

    for (start = 0; start <= 2u; start++) {
        for (length = 1; length <= 4u; length++) {
            unsigned total = 1;
            unsigned code;

            for (code = 0; code < length; code++)
                total *= count;

            for (code = 0; code < total; code++) {
                struct h700_recovery_state state;
                unsigned c = code;
                unsigned step;
                uint32_t previous = start;

                h700_recovery_init(&state, start);
                for (step = 0; step < length; step++) {
                    uint32_t before = state.attempts_remaining;
                    uint32_t committed_before = state.committed;

                    (void)h700_recovery_decide(&state, events[c % count]);
                    c /= count;

                    if (state.attempts_remaining > before) {
                        printf("FAIL sequence: budget grew %u->%u\n",
                               before, state.attempts_remaining);
                        failures++;
                    }
                    if (state.committed < committed_before) {
                        printf("FAIL sequence: commit latch cleared\n");
                        failures++;
                    }
                    previous = state.attempts_remaining;
                }
                if (previous > start) {
                    printf("FAIL sequence: budget above start\n");
                    failures++;
                }
            }
        }
    }
}

int main(void)
{
    budget_walk();
    commit_latch();
    reset_without_commit();
    terminal_events();
    exhaustive_sequences();

    if (failures != 0) {
        printf("%d failure(s)\n", failures);
        return 1;
    }
    printf("h700-recovery-fault-injection: all checks passed\n");
    return 0;
}
