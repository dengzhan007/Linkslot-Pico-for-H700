/*
 * Host regression for the fault-vector bridge.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_fault_bridge.h"
#include "../h700_fault_report.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 0; } \
} while (0)

static char g_line[128];
static unsigned g_lines;

static void capture(void *context, const char *line)
{
    (void)context;
    snprintf(g_line, sizeof(g_line), "%s", line);
    g_lines++;
}

static uint32_t raw_from_fs(uint32_t fs)
{
    return (fs & 0x0Fu) | ((fs & 0x10u) << 6);
}

int main(void)
{
    char line[96];
    size_t length;

    /* Data fault: translation page + write. */
    length = h700_fault_bridge_format(line, sizeof(line),
                                      H700_FAULT_BRIDGE_DATA,
                                      raw_from_fs(0x07u) | H700_FAULT_DFSR_WNR,
                                      0x40001000u);
    CHECK(length > 0u, "format returns a length");
    CHECK(strstr(line, "H700_FAULT data translation-page write") != 0, "data class and direction");
    CHECK(strstr(line, "fsr=0x") != 0 && strstr(line, "far=0x40001000") != 0, "addresses printed");

    /* Data fault: read side. */
    (void)h700_fault_bridge_format(line, sizeof(line), H700_FAULT_BRIDGE_DATA, raw_from_fs(0x05u), 0u);
    CHECK(strstr(line, "data translation-section read") != 0, "read direction");

    /* Prefetch is reported without classification. */
    (void)h700_fault_bridge_format(line, sizeof(line), H700_FAULT_BRIDGE_PREFETCH, 0x05u, 0x4a000010u);
    CHECK(strstr(line, "prefetch unclassified") != 0, "prefetch wording");

    /* Undefined instruction. */
    (void)h700_fault_bridge_format(line, sizeof(line), H700_FAULT_BRIDGE_UNDEFINED, 0u, 0u);
    CHECK(strstr(line, "H700_FAULT undefined") != 0, "undefined wording");

    /* A buffer that is too small fails closed with a stable message. */
    CHECK(h700_fault_bridge_format(line, 8u, H700_FAULT_BRIDGE_DATA, 0u, 0u) == 0u,
          "small buffer returns 0");
    CHECK(strncmp(line, "H700_FA", 7) == 0, "small buffer still says fault");

    /* Reporter plumbing. */
    h700_fault_bridge_set_reporter(0, 0);
    h700_fault_bridge_report(H700_FAULT_BRIDGE_DATA, raw_from_fs(0x07u), 0u);
    CHECK(g_lines == 0u, "no reporter means no line");

    h700_fault_bridge_set_reporter(capture, 0);
    h700_fault_bridge_report(H700_FAULT_BRIDGE_DATA, raw_from_fs(0x07u), 0u);
    CHECK(g_lines == 1u, "exactly one line per fault");
    CHECK(strstr(g_line, "translation-page") != 0, "captured class");

    printf("PASS: fault bridge\n");
    return 0;
}