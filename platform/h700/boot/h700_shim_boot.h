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

#include "h700_shim_ab.h"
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

/*
 * Slot provider: opens one payload copy for a slot letter. Returns 0 on
 * success and fills `source`; any non-zero value means "try the other slot".
 */
struct h700_shim_slot_set {
    void *context;
    int (*open)(void *context, char slot, struct h700_shim_source *source);
};

/*
 * A/B boot: try the committed slot, then the other one exactly once. Every
 * failed attempt is reported before the next is tried, so a capture names the
 * slot and the reason. On success the target's jump callback runs and does not
 * return; when both slots fail the last reason is returned and nothing jumps.
 */
enum h700_shim_result h700_shim_boot_ab(
    const struct h700_shim_target *target,
    const struct h700_shim_window *window,
    const struct h700_shim_ab_state *state,
    const struct h700_shim_slot_set *slots,
    h700_shim_report_fn report,
    void *report_context);

#endif /* H700_SHIM_BOOT_H */