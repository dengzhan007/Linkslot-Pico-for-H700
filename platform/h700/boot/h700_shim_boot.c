/*
 * P4 shim entry glue. See h700_shim_boot.h.
 *
 * Pure C: no libc, no MMIO. The caller owns the window, the FAT-backed source
 * and the jump/report backends.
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