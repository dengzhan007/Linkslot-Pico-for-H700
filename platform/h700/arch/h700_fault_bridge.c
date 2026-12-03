/*
 * See h700_fault_bridge.h.
 */
#include "h700_fault_bridge.h"

#include "h700_fault_report.h"

#define H700_FAULT_LINE_BYTES 96u

static h700_fault_bridge_reporter g_reporter;
static void *g_reporter_context;

static size_t put_text(char *dst, size_t offset, size_t capacity, const char *text)
{
    while (*text != '\0' && offset + 1u < capacity) {
        dst[offset++] = *text++;
    }
    if (capacity != 0u)
        dst[offset] = '\0';
    return offset;
}

static size_t put_hex32(char *dst, size_t offset, size_t capacity, uint32_t value)
{
    static const char digits[] = "0123456789abcdef";
    int shift;

    offset = put_text(dst, offset, capacity, "0x");
    for (shift = 28; shift >= 0; shift -= 4) {
        if (offset + 1u < capacity)
            dst[offset++] = digits[(value >> shift) & 0xFu];
    }
    if (capacity != 0u)
        dst[offset] = '\0';
    return offset;
}

void h700_fault_bridge_set_reporter(h700_fault_bridge_reporter reporter, void *context)
{
    g_reporter = reporter;
    g_reporter_context = context;
}

size_t h700_fault_bridge_format(char *dst, size_t capacity,
                                uint32_t kind, uint32_t fsr, uint32_t far)
{
    struct h700_fault_info info;
    size_t offset = 0u;

    if (dst == 0 || capacity < 32u) {
        if (dst != 0 && capacity != 0u) {
            const char *fallback = "H700_FAULT error\n";
            size_t index = 0u;
            while (fallback[index] != '\0' && index + 1u < capacity)
                dst[index] = fallback[index], ++index;
            dst[index] = '\0';
        }
        return 0u;
    }

    offset = put_text(dst, offset, capacity, "H700_FAULT ");

    if (kind == (uint32_t)H700_FAULT_BRIDGE_DATA) {
        (void)h700_fault_classify_data(fsr, &info);
        offset = put_text(dst, offset, capacity, "data ");
        offset = put_text(dst, offset, capacity, h700_fault_class_name(info.cls));
        offset = put_text(dst, offset, capacity, info.write ? " write" : " read");
    } else if (kind == (uint32_t)H700_FAULT_BRIDGE_PREFETCH) {
        offset = put_text(dst, offset, capacity, "prefetch unclassified");
    } else {
        offset = put_text(dst, offset, capacity, "undefined");
    }

    offset = put_text(dst, offset, capacity, " fsr=");
    offset = put_hex32(dst, offset, capacity, fsr);
    offset = put_text(dst, offset, capacity, " far=");
    offset = put_hex32(dst, offset, capacity, far);
    offset = put_text(dst, offset, capacity, "\n");
    return offset;
}

void h700_fault_bridge_report(uint32_t kind, uint32_t fsr, uint32_t far)
{
    char line[H700_FAULT_LINE_BYTES];

    if (g_reporter == 0)
        return;
    (void)h700_fault_bridge_format(line, sizeof(line), kind, fsr, far);
    g_reporter(g_reporter_context, line);
}