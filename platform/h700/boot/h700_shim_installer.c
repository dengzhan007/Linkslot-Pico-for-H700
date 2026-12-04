#include "h700_shim_installer.h"

#define H700_INSTALL_NAME_MAX 16u

static void slot_file_name(char *out, char slot, int temporary)
{
    static const char prefix[] = "payload.";
    unsigned index;

    for (index = 0u; index < 8u; ++index)
        out[index] = prefix[index];
    out[8] = slot;
    out[9] = '.';
    if (temporary) {
        out[10] = 't';
        out[11] = 'm';
        out[12] = 'p';
        out[13] = '\0';
    } else {
        out[10] = 'b';
        out[11] = 'i';
        out[12] = 'n';
        out[13] = '\0';
    }
}

static int aborted(const struct h700_shim_install_host *host, unsigned step)
{
    return host->should_abort != 0 && host->should_abort(host->context, step) != 0;
}

enum h700_shim_install_result h700_shim_install(
    const struct h700_shim_ab_state *state,
    const void *payload,
    uint32_t length,
    const struct h700_shim_install_host *host)
{
    char slot;
    char temporary[H700_INSTALL_NAME_MAX];
    char final_name[H700_INSTALL_NAME_MAX];

    if (state == 0 || payload == 0 || length == 0u || host == 0 ||
        host->write_slot_file == 0 || host->verify_slot_file == 0 ||
        host->delete_slot_file == 0 || host->write_state == 0 ||
        host->delete_package == 0)
        return H700_SHIM_INSTALL_INVALID_ARGUMENT;

    slot = h700_shim_ab_other(state->slot);
    slot_file_name(temporary, slot, 1);
    slot_file_name(final_name, slot, 0);

    if (aborted(host, 3u))
        return H700_SHIM_INSTALL_ABORTED;
    if (host->write_slot_file(host->context, temporary, payload, length) != 0)
        return H700_SHIM_INSTALL_WRITE_FAILED;

    if (aborted(host, 4u))
        return H700_SHIM_INSTALL_ABORTED;
    if (host->verify_slot_file(host->context, temporary, payload, length) != 0)
        return H700_SHIM_INSTALL_VERIFY_FAILED;

    if (aborted(host, 5u))
        return H700_SHIM_INSTALL_ABORTED;
    if (host->write_slot_file(host->context, final_name, payload, length) != 0)
        return H700_SHIM_INSTALL_WRITE_FAILED;
    (void)host->delete_slot_file(host->context, temporary);

    if (aborted(host, 6u))
        return H700_SHIM_INSTALL_ABORTED;
    if (host->write_state(host->context, slot, state->generation + 1u) != 0)
        return H700_SHIM_INSTALL_STATE_FAILED;

    if (aborted(host, 7u))
        return H700_SHIM_INSTALL_ABORTED;
    (void)host->delete_package(host->context);

    return H700_SHIM_INSTALL_OK;
}

const char *h700_shim_install_result_name(enum h700_shim_install_result result)
{
    switch (result) {
    case H700_SHIM_INSTALL_OK:
        return "ok";
    case H700_SHIM_INSTALL_INVALID_ARGUMENT:
        return "invalid-argument";
    case H700_SHIM_INSTALL_ABORTED:
        return "aborted";
    case H700_SHIM_INSTALL_WRITE_FAILED:
        return "write-failed";
    case H700_SHIM_INSTALL_VERIFY_FAILED:
        return "verify-failed";
    case H700_SHIM_INSTALL_STATE_FAILED:
        return "state-failed";
    }
    return "unknown";
}
