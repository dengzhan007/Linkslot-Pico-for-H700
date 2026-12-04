/*
 * Update result view (P5).
 *
 * The installer runs inside the payload, so "did it work" must not depend on
 * the Linkslot frontend: the payload switches to a dedicated result screen
 * built from this module. The same result is also written to update.result, so
 * a power cut before the reboot still leaves a record the next boot can show
 * once.
 *
 * Literal text lives here on purpose: it is a system screen, not part of the
 * translatable product catalogue.
 */
#ifndef H700_UPDATE_RESULT_H
#define H700_UPDATE_RESULT_H

#include <stdint.h>

#include "h700_update_flow.h"

#define H700_UPDATE_RESULT_TEXT_MAX 96u

enum h700_update_result_language {
    H700_UPDATE_RESULT_EN = 0,
    H700_UPDATE_RESULT_ZH = 1
};

struct h700_update_result_view {
    const char *title;     /* "Update complete" / "更新完成" */
    char detail[H700_UPDATE_RESULT_TEXT_MAX];
    const char *prompt;    /* reboot instruction */
};

/* Builds the screen for a finished attempt. `reason` may be NULL. */
void h700_update_result_view_build(enum h700_update_flow_result result,
                                   char slot,
                                   uint32_t generation,
                                   const char *reason,
                                   enum h700_update_result_language language,
                                   struct h700_update_result_view *view);

/*
 * Persisted marker, one line:
 *   "ok slot=b gen=2"     or     "failed reason=hash-mismatch"
 * Returns the number of bytes written, or 0 on error.
 */
uint32_t h700_update_result_encode(enum h700_update_flow_result result,
                                   char slot,
                                   uint32_t generation,
                                   const char *reason,
                                   char *out,
                                   uint32_t capacity);

#endif /* H700_UPDATE_RESULT_H */
