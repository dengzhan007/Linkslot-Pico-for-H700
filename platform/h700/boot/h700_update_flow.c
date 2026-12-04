#include "h700_update_flow.h"

enum h700_update_flow_result h700_update_flow_run(
    const struct h700_shim_ab_state *state,
    const struct h700_update_flow_host *host)
{
    const void *data = 0;
    uint32_t length = 0u;
    struct h700_update_pkg package;
    enum h700_update_pkg_result parsed;
    enum h700_shim_install_result installed;

    if (state == 0 || host == 0 || host->read_package == 0 ||
        host->reboot == 0 || host->install == 0)
        return H700_UPDATE_FLOW_INVALID_ARGUMENT;

    if (host->read_package(host->context, &data, &length) != 0)
        return H700_UPDATE_FLOW_NO_PACKAGE;

    parsed = h700_update_pkg_parse(data, length, &package);
    if (parsed != H700_UPDATE_PKG_OK) {
        if (host->report != 0)
            host->report(host->context, h700_update_pkg_result_name(parsed));
        if (host->reject_package != 0)
            host->reject_package(host->context);
        return H700_UPDATE_FLOW_INVALID_PACKAGE;
    }

    installed = h700_shim_install(state, package.payload, package.payload_len,
                                  host->install);
    if (installed != H700_SHIM_INSTALL_OK) {
        if (host->report != 0)
            host->report(host->context, h700_shim_install_result_name(installed));
        if (host->reject_package != 0)
            host->reject_package(host->context);
        return H700_UPDATE_FLOW_INSTALL_FAILED;
    }

    host->reboot(host->context);
    return H700_UPDATE_FLOW_INSTALLED;
}

const char *h700_update_flow_result_name(enum h700_update_flow_result result)
{
    switch (result) {
    case H700_UPDATE_FLOW_NO_PACKAGE:
        return "no-package";
    case H700_UPDATE_FLOW_INSTALLED:
        return "installed";
    case H700_UPDATE_FLOW_INVALID_PACKAGE:
        return "invalid-package";
    case H700_UPDATE_FLOW_INSTALL_FAILED:
        return "install-failed";
    case H700_UPDATE_FLOW_INVALID_ARGUMENT:
        return "invalid-argument";
    }
    return "unknown";
}
