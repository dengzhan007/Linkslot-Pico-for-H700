/*
 * P4 shim entry glue.
 *
 * The shim is its own BL33 image, not a set of objects inside LK: LK's layout
 * link uses a much larger arena, while the deployed loader must fit the 32 KiB
 * slot. This function is the only "main" the shim needs: attempt the verified
 * load, and on any failure print one stable line and stop instead of falling
 * through into an unloaded image.
 */
#ifndef H700_SHIM_BOOT_H
#define H700_SHIM_BOOT_H

#include "h700_shim_payload.h"

/*
 * Report callback. It must emit one line and return; the shim's real backend
 * is the already-qualified BL33 UART0 writer, and the host test records text.
 */
typedef void (*h700_shim_report_fn)(void *context, const char *message);

/*
 * Run the payload contract. On success the target's jump callback is invoked
 * (and on the real target never returns); on failure the result name is
 * reported once as "H700_SHIM_LOAD <reason>" and the enum is returned so the
 * caller can halt. Nothing is written to the window before the header passes
 * the same checks as h700_shim_load_and_jump().
 */
enum h700_shim_result h700_shim_boot(
    const struct h700_shim_target *target,
    const struct h700_shim_window *window,
    const struct h700_shim_source *source,
    h700_shim_report_fn report,
    void *report_context);

#endif /* H700_SHIM_BOOT_H */