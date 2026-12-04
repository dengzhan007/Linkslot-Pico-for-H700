/*
 * Admission check for the aggregate runtime services (B-side seam).
 *
 * The startup order is fixed by slot-lk-runtime: validate descriptors, install
 * newlib, install VFS, open a static core. This module owns the first step and
 * nothing else: it never calls a service, never touches memory beyond the
 * descriptor, and names the first field that is wrong.
 */
#ifndef H700_RUNTIME_BINDING_H
#define H700_RUNTIME_BINDING_H

#include "runtime_services.h"

enum h700_runtime_bind_result {
    H700_RUNTIME_BIND_OK = 0,
    H700_RUNTIME_BIND_INVALID_ARGUMENT = -1,
    H700_RUNTIME_BIND_BAD_AGGREGATE = -2,
    H700_RUNTIME_BIND_BAD_TIME = -3,
    H700_RUNTIME_BIND_BAD_INPUT = -4,
    H700_RUNTIME_BIND_BAD_NEWLIB = -5,
    H700_RUNTIME_BIND_BAD_VFS = -6
};

enum h700_runtime_bind_result h700_runtime_bind_validate(
    const h700_runtime_services_v2_t *services);

const char *h700_runtime_bind_result_name(enum h700_runtime_bind_result result);

#endif /* H700_RUNTIME_BINDING_H */
