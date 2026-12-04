/*
 * Payload-side update flow (P5).
 *
 * Runs in the application, not the shim: the shim stays read-only. The flow
 * looks for an update package, verifies it, and only then calls the installer.
 * On success it asks the caller to reboot; on any failure it returns without
 * rebooting, so the current slot keeps running.
 *
 * The package bytes are borrowed from the caller (the card read layer owns
 * them); nothing here allocates.
 */
#ifndef H700_UPDATE_FLOW_H
#define H700_UPDATE_FLOW_H

#include <stdint.h>

#include "h700_shim_ab.h"
#include "h700_shim_installer.h"
#include "h700_update_pkg.h"

struct h700_update_flow_host {
    void *context;
    /*
     * Return 0 and fill `data`/`length` (borrowed) when a package is present.
     * Any non-zero return means "no package".
     */
    int (*read_package)(void *context, const void **data, uint32_t *length);
    /* Called once, after a successful install, and must not return. */
    void (*reboot)(void *context);
    /* One line per decision; may be NULL. */
    void (*report)(void *context, const char *message);
    /*
     * Called once when the package must not be retried (bad digest or a failed
     * install). The device stays on the current slot; the package is discarded
     * so the next boot does not try it again. May be NULL.
     */
    void (*reject_package)(void *context);

    /* Installer callbacks, already bound (see h700_shim_install_fat.h). */
    const struct h700_shim_install_host *install;
};

enum h700_update_flow_result {
    H700_UPDATE_FLOW_NO_PACKAGE = 0,
    H700_UPDATE_FLOW_INSTALLED = 1,
    H700_UPDATE_FLOW_INVALID_PACKAGE = -1,
    H700_UPDATE_FLOW_INSTALL_FAILED = -2,
    H700_UPDATE_FLOW_INVALID_ARGUMENT = -3
};

enum h700_update_flow_result h700_update_flow_run(
    const struct h700_shim_ab_state *state,
    const struct h700_update_flow_host *host);

const char *h700_update_flow_result_name(enum h700_update_flow_result result);

#endif /* H700_UPDATE_FLOW_H */
