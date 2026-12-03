/*
 * Host regression for the P4 shim entry glue.
 *
 * Confirms that a failed verification prints exactly one stable line and never
 * reaches the jump, and that a clean payload jumps without reporting.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_shim_boot.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 0; } \
} while (0)

static uint8_t g_file[256];
static uint8_t g_window[256];
static int g_jumps;
static uint32_t g_entry;
static int g_reports;
static char g_message[64];

static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v & 0xffu);
    p[1] = (uint8_t)((v >> 8) & 0xffu);
    p[2] = (uint8_t)((v >> 16) & 0xffu);
    p[3] = (uint8_t)((v >> 24) & 0xffu);
}

static uint32_t source_size(void *context)
{
    (void)context;
    return 128u;
}

static int source_read(void *context, uint32_t offset, void *destination, uint32_t length)
{
    (void)context;
    if (offset > 128u || length > 128u - offset)
        return -1;
    memcpy(destination, g_file + offset, length);
    return 0;
}

static void jump_handler(void *context, uint32_t entry)
{
    (void)context;
    g_jumps++;
    g_entry = entry;
}

static void report_handler(void *context, const char *message)
{
    (void)context;
    g_reports++;
    snprintf(g_message, sizeof(g_message), "%s", message);
}

static void build(uint32_t magic)
{
    uint8_t header[64];
    uint32_t index;
    uint32_t crc;

    memset(g_window, 0xa5, sizeof(g_window));
    memset(g_file, 0, sizeof(g_file));
    memset(header, 0, sizeof(header));
    put32(header + 0u, magic);
    put32(header + 4u, H700_SHIM_HEADER_SIZE);
    put32(header + 8u, H700_SHIM_API_VERSION);
    put32(header + 12u, H700_SHIM_ARCH_ARMV7A);
    put32(header + 16u, 0x50000000u);
    put32(header + 20u, 64u);
    put32(header + 24u, 0x50000000u);
    for (index = 0u; index < 64u; ++index)
        g_file[64u + index] = (uint8_t)(index + 1u);
    crc = h700_shim_crc32(0u, g_file + 64u, 64u);
    put32(header + 32u, crc);
    crc = h700_shim_crc32(0u, header, sizeof(header));
    put32(header + 28u, crc);
    memcpy(g_file, header, sizeof(header));
    g_jumps = 0;
    g_entry = 0;
    g_reports = 0;
    g_message[0] = '\0';
}

static int run_case(enum h700_shim_result expected, int expect_jump,
                    const char *expected_message, const char *what)
{
    struct h700_shim_source source;
    struct h700_shim_window window;
    struct h700_shim_target target;
    enum h700_shim_result result;

    source.context = 0;
    source.size = source_size;
    source.read_at = source_read;
    window.base = 0x50000000u;
    window.size = (uint32_t)sizeof(g_window);
    window.destination = g_window;
    target.context = 0;
    target.jump = jump_handler;

    result = h700_shim_boot(&target, &window, &source, report_handler, 0);
    if (result != expected) {
        fprintf(stderr, "FAIL: %s result %s\n", what, h700_shim_result_name(result));
        return 0;
    }
    CHECK(g_jumps == expect_jump, what);
    if (expected_message != 0) {
        if (strcmp(g_message, expected_message) != 0) {
            fprintf(stderr, "FAIL: %s message '%s'\n", what, g_message);
            return 0;
        }
        CHECK(g_reports == 1, "exactly one report");
    } else {
        CHECK(g_reports == 0, "no report on success");
    }
    return 1;
}

int main(void)
{
    build(H700_SHIM_MAGIC);
    if (!run_case(H700_SHIM_OK, 1, 0, "clean payload jumps"))
        return 1;
    if (g_entry != 0x50000000u) {
        fprintf(stderr, "FAIL: entry address 0x%08x\n", g_entry);
        return 1;
    }

    build(0u);
    if (!run_case(H700_SHIM_BAD_MAGIC, 0, "bad-magic", "bad magic reports"))
        return 1;

    build(H700_SHIM_MAGIC);
    g_file[64u + 7u] ^= 0x20u;
    if (!run_case(H700_SHIM_PAYLOAD_CRC_MISMATCH, 0, "payload-crc-mismatch",
                  "corrupted payload reports"))
        return 1;
    {
        uint32_t index;
        for (index = 64u; index < sizeof(g_window); ++index) {
            if (g_window[index] != 0xa5u) {
                fprintf(stderr, "FAIL: window byte %u written past the payload\n", index);
                return 1;
            }
        }
    }

    build(H700_SHIM_MAGIC);
    g_file[64u + 7u] ^= 0x20u;
    {
        struct h700_shim_source source;
        struct h700_shim_window window;
        struct h700_shim_target target;
        source.context = 0;
        source.size = source_size;
        source.read_at = source_read;
        window.base = 0x50000000u;
        window.size = (uint32_t)sizeof(g_window);
        window.destination = g_window;
        target.context = 0;
        target.jump = jump_handler;
        if (h700_shim_boot(&target, &window, &source, 0, 0) != H700_SHIM_PAYLOAD_CRC_MISMATCH) {
            fprintf(stderr, "FAIL: NULL report is tolerated\n");
            return 1;
        }
    }

    printf("PASS: shim entry glue\n");
    return 0;
}