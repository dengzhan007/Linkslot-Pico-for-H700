/*
 * Fault-vector bridge: turns a caught AArch32 fault into one diagnostic line.
 *
 * The assembly entry reads DFSR/DFAR (data) or IFSR/IFAR (prefetch) and calls
 * h700_fault_bridge_report(kind, fsr, far). This layer only formats and hands
 * the line to the caller's reporter; it performs no MMIO and no register read
 * of its own, so the wording and classification are host-testable.
 *
 * Data faults are classified with h700_fault_report (reviewed FS set only).
 * Instruction faults are reported with their raw IFSR because this project has
 * not reviewed an IFSR mapping yet -- the line says "unclassified" rather than
 * guessing.
 */
#ifndef H700_FAULT_BRIDGE_H
#define H700_FAULT_BRIDGE_H

#include <stddef.h>
#include <stdint.h>

enum h700_fault_bridge_kind {
    H700_FAULT_BRIDGE_DATA = 0,
    H700_FAULT_BRIDGE_PREFETCH = 1,
    H700_FAULT_BRIDGE_UNDEFINED = 2
};

typedef void (*h700_fault_bridge_reporter)(void *context, const char *line);

/* Installs (or clears with 0) the line sink, e.g. the UART writer. */
void h700_fault_bridge_set_reporter(h700_fault_bridge_reporter reporter, void *context);

/*
 * Formats the diagnostic into dst (NUL terminated) and returns its length.
 * Returns 0 and writes "H700_FAULT error\n" when the buffer is unusable.
 */
size_t h700_fault_bridge_format(char *dst, size_t capacity,
                                uint32_t kind, uint32_t fsr, uint32_t far);

/* Called from assembly. Emits exactly one line when a reporter is installed. */
void h700_fault_bridge_report(uint32_t kind, uint32_t fsr, uint32_t far);

#endif /* H700_FAULT_BRIDGE_H */