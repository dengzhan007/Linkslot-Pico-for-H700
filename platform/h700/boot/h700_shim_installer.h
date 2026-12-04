/*
 * Payload-side installer for the UPD1 package (P5.2).
 *
 * The installer runs inside the running payload, never in the shim: the shim
 * stays read-only and only picks a slot at boot. Every storage operation is a
 * caller callback, which keeps this file free of FAT details and testable on
 * the host.
 *
 * Order is fixed by the plan:
 *   3  write the inactive slot as a temporary file
 *   4  read it back and compare the expected bytes
 *   5  publish it as payload.<slot>.bin, drop the temporary file
 *   6  write update.state  <- the only commit point
 *   7  delete the package
 *
 * `should_abort` is consulted before each step so a test can simulate a power
 * loss anywhere; an abort performs no storage operation for that step.
 */
#ifndef H700_SHIM_INSTALLER_H
#define H700_SHIM_INSTALLER_H

#include <stdint.h>

#include "h700_shim_ab.h"

struct h700_shim_install_host {
    void *context;
    /* Write (replacing) one file under /linkSlot. 0 on success. */
    int (*write_slot_file)(void *context, const char *name,
                           const void *data, uint32_t length);
    /* Compare a written file with the expected bytes. 0 when identical. */
    int (*verify_slot_file)(void *context, const char *name,
                            const void *expected, uint32_t length);
    int (*delete_slot_file)(void *context, const char *name);
    /* Commit point; 0 on success. */
    int (*write_state)(void *context, char slot, uint32_t generation);
    /* Remove the package from the card root. */
    int (*delete_package)(void *context);
    /* Non-zero means "power lost before this step" (3..7). */
    int (*should_abort)(void *context, unsigned step);
};

enum h700_shim_install_result {
    H700_SHIM_INSTALL_OK = 0,
    H700_SHIM_INSTALL_INVALID_ARGUMENT = -1,
    H700_SHIM_INSTALL_ABORTED = -2,
    H700_SHIM_INSTALL_WRITE_FAILED = -3,
    H700_SHIM_INSTALL_VERIFY_FAILED = -4,
    H700_SHIM_INSTALL_STATE_FAILED = -5
};

/*
 * Installs `payload`/`length` (container bytes already digest-checked by the
 * caller) into the slot `state` does not point at, then commits.
 */
enum h700_shim_install_result h700_shim_install(
    const struct h700_shim_ab_state *state,
    const void *payload,
    uint32_t length,
    const struct h700_shim_install_host *host);

const char *h700_shim_install_result_name(enum h700_shim_install_result result);

#endif /* H700_SHIM_INSTALLER_H */
