/*
 * A/B slot boot. See h700_shim_boot.h.
 *
 * No libc, no MMIO: the caller owns the slots, the window and the report sink.
 */
#include "h700_shim_boot.h"

enum h700_shim_result h700_shim_boot(
    const struct h700_shim_target *target,
    const struct h700_shim_window *window,
    const struct h700_shim_source *source,
    h700_shim_report_fn report,
    void *report_context)
{
    enum h700_shim_result result = h700_shim_load_and_jump(target, window, source, 0);

    if (result != H700_SHIM_OK && report != 0)
        report(report_context, h700_shim_result_name(result));
    return result;
}

enum h700_shim_result h700_shim_boot_ab(
    const struct h700_shim_target *target,
    const struct h700_shim_window *window,
    const struct h700_shim_ab_state *state,
    const struct h700_shim_slot_set *slots,
    h700_shim_report_fn report,
    void *report_context)
{
    struct h700_shim_ab_plan plan;
    enum h700_shim_result last = H700_SHIM_NO_SLOT;
    unsigned attempt;

    if (target == 0 || window == 0 || slots == 0 || slots->open == 0)
        return H700_SHIM_INVALID_ARGUMENT;

    h700_shim_ab_plan(state, &plan);

    for (attempt = 0u; attempt < 2u; ++attempt) {
        char slot = attempt == 0u ? plan.first : plan.second;
        struct h700_shim_source source;
        enum h700_shim_result result;

        if (slots->open(slots->context, slot, &source) != 0) {
            if (report != 0) {
                report(report_context, slot == 'a' ? "slot=a" : "slot=b");
                report(report_context, h700_shim_result_name(H700_SHIM_NO_SLOT));
            }
            last = H700_SHIM_NO_SLOT;
            continue;
        }

        result = h700_shim_load_and_jump(target, window, &source, 0);
        if (result == H700_SHIM_OK)
            return H700_SHIM_OK;

        if (report != 0) {
            report(report_context, slot == 'a' ? "slot=a" : "slot=b");
            report(report_context, h700_shim_result_name(result));
        }
        last = result;
    }

    return last;
}
