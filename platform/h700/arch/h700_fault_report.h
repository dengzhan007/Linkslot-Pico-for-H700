/*
 * AArch32 data-abort fault classification for B-stage diagnostics.
 *
 * The encoded set is exactly the one already reviewed in
 * h700_data_abort_recovery.c (short-descriptor AArch32, DFSR.FS split across
 * bit 10 and bits [3:0]). Codes outside that set stay UNKNOWN on purpose: this
 * project does not guess encodings it has not reviewed.
 *
 * Instruction aborts are deliberately out of scope until IFSR has its own
 * reviewed mapping.
 */
#ifndef H700_FAULT_REPORT_H
#define H700_FAULT_REPORT_H

#include <stdint.h>

#define H700_FAULT_DFSR_WNR  (1u << 11)
#define H700_FAULT_DFSR_LPAE (1u << 9)

enum h700_fault_class {
    H700_FAULT_UNKNOWN = 0,
    H700_FAULT_ALIGNMENT,
    H700_FAULT_ACCESS_FLAG_SECTION,
    H700_FAULT_TRANSLATION_SECTION,
    H700_FAULT_ACCESS_FLAG_PAGE,
    H700_FAULT_TRANSLATION_PAGE,
    H700_FAULT_EXTERNAL_ABORT,
    H700_FAULT_DOMAIN_SECTION,
    H700_FAULT_DOMAIN_PAGE,
    H700_FAULT_EXTERNAL_ABORT_WALK_L1,
    H700_FAULT_PERMISSION_SECTION,
    H700_FAULT_EXTERNAL_ABORT_WALK_L2,
    H700_FAULT_PERMISSION_PAGE,
    H700_FAULT_PARITY,
    H700_FAULT_PARITY_WALK_L1,
    H700_FAULT_PARITY_WALK_L2
};

struct h700_fault_info {
    uint32_t fs;             /* decoded DFSR.FS */
    enum h700_fault_class cls;
    int write;               /* DFSR.WnR */
    int lpae;                /* DFSR.LPAE */
};

/* Returns 0 on success, -1 for a NULL output. Does not touch hardware. */
int h700_fault_classify_data(uint32_t dfsr, struct h700_fault_info *info);

/* Stable diagnostic name; "unknown" for codes outside the reviewed set. */
const char *h700_fault_class_name(enum h700_fault_class cls);

#endif /* H700_FAULT_REPORT_H */