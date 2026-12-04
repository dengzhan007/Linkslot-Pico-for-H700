#include "h700_shim_ab.h"

static int is_digit(char c)
{
    return c >= '0' && c <= '9';
}

enum h700_shim_ab_result h700_shim_ab_parse(
    const char *text, uint32_t length, struct h700_shim_ab_state *state)
{
    uint32_t index = 0u;
    uint32_t generation = 0u;
    uint32_t digits = 0u;

    if (state == 0 || (text == 0 && length != 0u))
        return H700_SHIM_AB_INVALID_ARGUMENT;
    if (length == 0u || length > H700_SHIM_AB_TEXT_MAX)
        return H700_SHIM_AB_INVALID_TEXT;

    if (length < 5u)
        return H700_SHIM_AB_INVALID_TEXT;
    if (text[0] != 's' || text[1] != 'l' || text[2] != 'o' || text[3] != 't' ||
        text[4] != '=')
        return H700_SHIM_AB_INVALID_TEXT;
    index = 5u;
    if (index >= length)
        return H700_SHIM_AB_INVALID_TEXT;
    if (text[index] != 'a' && text[index] != 'b')
        return H700_SHIM_AB_INVALID_TEXT;
    state->slot = text[index];
    ++index;

    if (index >= length || text[index] != ' ')
        return H700_SHIM_AB_INVALID_TEXT;
    ++index;

    if (length - index < 4u)
        return H700_SHIM_AB_INVALID_TEXT;
    if (text[index] != 'g' || text[index + 1u] != 'e' || text[index + 2u] != 'n' ||
        text[index + 3u] != '=')
        return H700_SHIM_AB_INVALID_TEXT;
    index += 4u;

    while (index < length && is_digit(text[index])) {
        if (digits >= 9u)
            return H700_SHIM_AB_INVALID_TEXT;
        generation = generation * 10u + (uint32_t)(text[index] - '0');
        ++digits;
        ++index;
    }
    if (digits == 0u)
        return H700_SHIM_AB_INVALID_TEXT;
    if (index < length && text[index] == '\n')
        ++index;
    if (index != length)
        return H700_SHIM_AB_INVALID_TEXT;

    state->generation = generation;
    return H700_SHIM_AB_OK;
}

void h700_shim_ab_default(struct h700_shim_ab_state *state)
{
    if (state == 0)
        return;
    state->slot = 'a';
    state->generation = 0u;
}

char h700_shim_ab_other(char slot)
{
    return slot == 'a' ? 'b' : 'a';
}

void h700_shim_ab_plan(const struct h700_shim_ab_state *state,
                       struct h700_shim_ab_plan *plan)
{
    if (plan == 0)
        return;
    if (state == 0) {
        plan->first = 'a';
        plan->second = 'b';
        return;
    }
    plan->first = state->slot;
    plan->second = h700_shim_ab_other(state->slot);
}