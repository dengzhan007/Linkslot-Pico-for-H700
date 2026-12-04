/*
 * A/B payload slot selection for the shim.
 *
 * `update.state` is a single line: "slot=<a|b> gen=<n>". Writing that line is
 * the commit point of an update, so a torn write leaves the previous slot
 * current. This module only parses and plans; it never touches storage.
 *
 * The plan is deliberately two entries: the current slot first, the other one
 * second. That gives exactly one fallback attempt, which is what the loader
 * needs to survive a single bad copy without looping.
 */
#ifndef H700_SHIM_AB_H
#define H700_SHIM_AB_H

#include <stdint.h>

#define H700_SHIM_AB_TEXT_MAX 64u

struct h700_shim_ab_state {
    char slot;              /* 'a' or 'b' */
    uint32_t generation;
};

struct h700_shim_ab_plan {
    char first;
    char second;
};

enum h700_shim_ab_result {
    H700_SHIM_AB_OK = 0,
    H700_SHIM_AB_INVALID_ARGUMENT = -1,
    H700_SHIM_AB_INVALID_TEXT = -2
};

/* Strict parse of one line; a trailing newline is accepted. */
enum h700_shim_ab_result h700_shim_ab_parse(
    const char *text, uint32_t length, struct h700_shim_ab_state *state);

/* Absent or unreadable state: slot a, generation 0. */
void h700_shim_ab_default(struct h700_shim_ab_state *state);

void h700_shim_ab_plan(const struct h700_shim_ab_state *state,
                       struct h700_shim_ab_plan *plan);

char h700_shim_ab_other(char slot);

#endif /* H700_SHIM_AB_H */