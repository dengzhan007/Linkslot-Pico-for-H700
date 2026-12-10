/*
 * Host regression for the P4 shim payload contract.
 *
 * The source is a synthetic in-memory file, not a real FAT volume and not a
 * card: this proves the load/verify/jump state machine, bounds and failure
 * attribution, not file-system or device behaviour. No DRAM window used here
 * is a hardware claim; the window is caller-supplied by design.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_shim_payload.h"

#define MAX_FILE 8192u
#define WINDOW_SIZE 4096u
#define GUARD_BYTES 16u
#define WINDOW_BASE 0x50000000u

#define CHECK(condition, message) do { \
    if (!(condition)) { \
        fprintf(stderr, "FAIL: %s (line %d)\n", message, __LINE__); \
        return 0; \
    } \
} while (0)

/* Backing data; deliberately separate from the API struct. */
struct mem_file {
    uint8_t *bytes;
    uint32_t size;
    uint32_t read_calls;
    int fail_at; /* -1 = never */
};

static struct mem_file g_mem;
static struct h700_shim_source g_source;
static struct h700_shim_target g_target;
static int g_jump_calls;
static uint32_t g_jump_entry;
static int g_deadline_expired;
static int g_expire_after_payload_read;
static int g_expire_at_payload_crc;

int h700_shim_deadline_expired(void)
{
    return g_deadline_expired;
}

/* Observation hook: records what the loader saw for each CRC verdict. */
struct observation {
    uint32_t seen;
    uint32_t computed;
    uint32_t expected;
};
static struct observation g_obs[3];

void h700_shim_boot_observe(uint32_t kind, uint32_t computed, uint32_t expected)
{
    if (kind < 3u) {
        g_obs[kind].seen++;
        g_obs[kind].computed = computed;
        g_obs[kind].expected = expected;
    }
    if (kind == H700_SHIM_OBSERVE_PAYLOAD_CRC && g_expire_at_payload_crc != 0)
        g_deadline_expired = 1;
}
static uint8_t g_window[WINDOW_SIZE + GUARD_BYTES];
static uint8_t g_file[MAX_FILE];

static uint32_t source_size(void *context)
{
    return ((struct mem_file *)context)->size;
}

static int source_read(void *context, uint32_t offset, void *destination, uint32_t length)
{
    struct mem_file *file = (struct mem_file *)context;
    file->read_calls++;
    if (file->fail_at >= 0 && offset >= (uint32_t)file->fail_at)
        return -1;
    if (length > file->size || offset > file->size - length)
        return -1;
    memcpy(destination, file->bytes + offset, length);
    if (g_expire_after_payload_read != 0 && offset >= H700_SHIM_HEADER_SIZE)
        g_deadline_expired = 1;
    return 0;
}

static void jump_handler(void *context, uint32_t entry_addr)
{
    (void)context;
    g_jump_calls++;
    g_jump_entry = entry_addr;
}

static void write_le32(uint8_t *bytes, uint32_t value)
{
    bytes[0] = (uint8_t)(value & 0xffu);
    bytes[1] = (uint8_t)((value >> 8) & 0xffu);
    bytes[2] = (uint8_t)((value >> 16) & 0xffu);
    bytes[3] = (uint8_t)((value >> 24) & 0xffu);
}

static void reset_harness(void)
{
    memset(g_window, 0xa5, sizeof(g_window));
    memset(g_file, 0, sizeof(g_file));
    g_jump_calls = 0;
    g_jump_entry = 0;
    g_deadline_expired = 0;
    g_expire_after_payload_read = 0;
    g_expire_at_payload_crc = 0;
    memset(g_obs, 0, sizeof(g_obs));
    g_mem.bytes = g_file;
    g_mem.size = 0;
    g_mem.read_calls = 0;
    g_mem.fail_at = -1;
    g_source.context = &g_mem;
    g_source.size = source_size;
    g_source.read_at = source_read;
    g_target.context = 0;
    g_target.jump = jump_handler;
}

static void build_valid_payload(uint32_t payload_size, uint32_t entry_delta)
{
    uint8_t header[64];
    uint32_t index;
    uint32_t crc;

    memset(header, 0, sizeof(header));
    write_le32(header + 0u, H700_SHIM_MAGIC);
    write_le32(header + 4u, H700_SHIM_HEADER_SIZE);
    write_le32(header + 8u, H700_SHIM_API_VERSION);
    write_le32(header + 12u, H700_SHIM_ARCH_ARMV7A);
    write_le32(header + 16u, WINDOW_BASE);
    write_le32(header + 20u, payload_size);
    write_le32(header + 24u, WINDOW_BASE + entry_delta);
    write_le32(header + 36u, 0u);

    for (index = 0u; index < payload_size; ++index)
        g_file[64u + index] = (uint8_t)((index * 37u + 11u) & 0xffu);

    crc = h700_shim_crc32(0u, g_file + 64u, payload_size);
    write_le32(header + 32u, crc);

    crc = h700_shim_crc32(0u, header, sizeof(header));
    write_le32(header + 28u, crc);

    memcpy(g_file, header, sizeof(header));
    g_mem.size = 64u + payload_size;
    g_mem.bytes = g_file;
    g_mem.read_calls = 0;
}

static void make_window(struct h700_shim_window *window)
{
    window->base = WINDOW_BASE;
    window->size = WINDOW_SIZE;
    window->destination = g_window;
}

static int guard_intact(uint32_t payload_size)
{
    uint32_t index;
    for (index = payload_size; index < WINDOW_SIZE + GUARD_BYTES; ++index) {
        if (g_window[index] != 0xa5u)
            return 0;
    }
    return 1;
}

static int expect(enum h700_shim_result expected, int expect_jump, const char *what)
{
    struct h700_shim_window window;
    struct h700_shim_report report;
    enum h700_shim_result result;

    make_window(&window);
    result = h700_shim_load_and_jump(&g_target, &window, &g_source, &report);
    if (result != expected) {
        fprintf(stderr, "FAIL: %s expected %s got %s\n", what,
                h700_shim_result_name(expected), h700_shim_result_name(result));
        return 0;
    }
    if (g_jump_calls != expect_jump) {
        fprintf(stderr, "FAIL: %s jump count %d\n", what, g_jump_calls);
        return 0;
    }
    return 1;
}

static int test_crc32_known_vector(void)
{
    static const char *text = "123456789";
    uint32_t crc = h700_shim_crc32(0u, text, 9u);
    uint32_t split;

    CHECK(crc == 0xcbf43926u, "CRC-32 check value");
    split = h700_shim_crc32(0u, text, 4u);
    split = h700_shim_crc32(split, text + 4, 5u);
    CHECK(split == crc, "incremental CRC-32 equals one-shot");
    return 1;
}

static int test_success(void)
{
    uint32_t index;
    struct h700_shim_window window;
    struct h700_shim_report report;
    enum h700_shim_result result;

    reset_harness();
    build_valid_payload(1000u, 0x40u);
    make_window(&window);
    result = h700_shim_load_and_jump(&g_target, &window, &g_source, &report);
    CHECK(result == H700_SHIM_OK, "valid payload loads");
    CHECK(g_jump_calls == 1, "exactly one jump");
    CHECK(g_jump_entry == WINDOW_BASE + 0x40u, "entry address");
    CHECK(report.payload_size == 1000u && report.entry_addr == WINDOW_BASE + 0x40u,
          "report fields");
    CHECK(g_obs[H700_SHIM_OBSERVE_HEADER_CRC].seen == 1u,
          "header CRC observed once");
    CHECK(g_obs[H700_SHIM_OBSERVE_HEADER_CRC].computed ==
              g_obs[H700_SHIM_OBSERVE_HEADER_CRC].expected,
          "header CRC computed equals on-disk value");
    CHECK(g_obs[H700_SHIM_OBSERVE_PAYLOAD_CRC].seen == 1u,
          "payload CRC observed once");
    CHECK(g_obs[H700_SHIM_OBSERVE_PAYLOAD_CRC].computed ==
              g_obs[H700_SHIM_OBSERVE_PAYLOAD_CRC].expected,
          "payload CRC computed equals on-disk value");
    CHECK(guard_intact(1000u), "no write beyond payload size");
    for (index = 0u; index < 1000u; ++index) {
        if (g_window[index] != (uint8_t)((index * 37u + 11u) & 0xffu)) {
            fprintf(stderr, "FAIL: payload byte %u mismatch\n", index);
            return 0;
        }
    }
    return 1;
}

static int test_argument_validation(void)
{
    struct h700_shim_window window;

    reset_harness();
    build_valid_payload(64u, 0u);
    make_window(&window);
    CHECK(h700_shim_load_and_jump(0, &window, &g_source, 0) == H700_SHIM_INVALID_ARGUMENT,
          "NULL target");
    g_target.jump = 0;
    CHECK(h700_shim_load_and_jump(&g_target, &window, &g_source, 0) == H700_SHIM_INVALID_ARGUMENT,
          "NULL jump callback");
    g_target.jump = jump_handler;
    CHECK(h700_shim_load_and_jump(&g_target, 0, &g_source, 0) == H700_SHIM_INVALID_ARGUMENT,
          "NULL window");
    CHECK(h700_shim_load_and_jump(&g_target, &window, 0, 0) == H700_SHIM_INVALID_ARGUMENT,
          "NULL source");
    g_source.size = 0;
    CHECK(h700_shim_load_and_jump(&g_target, &window, &g_source, 0) == H700_SHIM_INVALID_ARGUMENT,
          "NULL size callback");
    return 1;
}

static int test_window_rejections(void)
{
    struct h700_shim_window window;

    reset_harness();
    build_valid_payload(64u, 0u);

    make_window(&window);
    window.destination = 0;
    CHECK(h700_shim_load_and_jump(&g_target, &window, &g_source, 0) == H700_SHIM_WINDOW_INVALID,
          "NULL destination");

    make_window(&window);
    window.size = 0u;
    CHECK(h700_shim_load_and_jump(&g_target, &window, &g_source, 0) == H700_SHIM_WINDOW_INVALID,
          "zero window size");

    make_window(&window);
    window.base = 0x4a000000u;
    CHECK(h700_shim_load_and_jump(&g_target, &window, &g_source, 0) == H700_SHIM_WINDOW_INVALID,
          "window overlapping loader extent");

    make_window(&window);
    window.base = 0x4a007000u;
    CHECK(h700_shim_load_and_jump(&g_target, &window, &g_source, 0) == H700_SHIM_WINDOW_INVALID,
          "partial loader overlap");

    make_window(&window);
    window.base = 0xfffff000u;
    window.size = 0x2000u;
    CHECK(h700_shim_load_and_jump(&g_target, &window, &g_source, 0) == H700_SHIM_WINDOW_INVALID,
          "wrapping window");

    make_window(&window);
    window.base = WINDOW_BASE + 2u;
    CHECK(h700_shim_load_and_jump(&g_target, &window, &g_source, 0) == H700_SHIM_WINDOW_INVALID,
          "unaligned window base");

    CHECK(g_mem.read_calls == 0u, "window rejection happens before any read");
    return 1;
}

static int test_short_source(void)
{
    reset_harness();
    g_mem.size = 63u;
    CHECK(expect(H700_SHIM_SOURCE_TOO_SMALL, 0, "file shorter than header"), "short source");
    return 1;
}

static int test_header_field_rejections(void)
{
    struct {
        uint32_t magic;
        uint32_t header_size;
        uint32_t api_version;
        uint32_t arch;
        uint32_t load_addr;
        uint32_t payload_size;
        uint32_t entry_delta;
        enum h700_shim_result expected;
        const char *name;
    } cases[] = {
        { 0u, 64u, 1u, 1u, WINDOW_BASE, 64u, 0u, H700_SHIM_BAD_MAGIC, "magic" },
        { H700_SHIM_MAGIC, 32u, 1u, 1u, WINDOW_BASE, 64u, 0u, H700_SHIM_BAD_HEADER_SIZE, "header size" },
        { H700_SHIM_MAGIC, 64u, 2u, 1u, WINDOW_BASE, 64u, 0u, H700_SHIM_BAD_API_VERSION, "api version" },
        { H700_SHIM_MAGIC, 64u, 1u, 2u, WINDOW_BASE, 64u, 0u, H700_SHIM_BAD_ARCH, "architecture" },
        { H700_SHIM_MAGIC, 64u, 1u, 1u, WINDOW_BASE + 0x1000u, 64u, 0u, H700_SHIM_BAD_LOAD_ADDR, "load address" },
        { H700_SHIM_MAGIC, 64u, 1u, 1u, WINDOW_BASE, 0u, 0u, H700_SHIM_BAD_PAYLOAD_SIZE, "zero payload" },
        { H700_SHIM_MAGIC, 64u, 1u, 1u, WINDOW_BASE, 6u, 0u, H700_SHIM_BAD_PAYLOAD_SIZE, "unaligned payload" },
        { H700_SHIM_MAGIC, 64u, 1u, 1u, WINDOW_BASE, WINDOW_SIZE + 4u, 0u, H700_SHIM_BAD_PAYLOAD_SIZE, "payload larger than window" },
        { H700_SHIM_MAGIC, 64u, 1u, 1u, WINDOW_BASE, 64u, 64u, H700_SHIM_BAD_ENTRY, "entry outside payload" },
        { H700_SHIM_MAGIC, 64u, 1u, 1u, WINDOW_BASE, 64u, 2u, H700_SHIM_BAD_ENTRY, "unaligned entry" },
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t header[64];
        uint32_t crc;

        reset_harness();
        build_valid_payload(64u, 0u);
        memcpy(header, g_file, sizeof(header));
        write_le32(header + 0u, cases[index].magic);
        write_le32(header + 4u, cases[index].header_size);
        write_le32(header + 8u, cases[index].api_version);
        write_le32(header + 12u, cases[index].arch);
        write_le32(header + 16u, cases[index].load_addr);
        write_le32(header + 20u, cases[index].payload_size);
        write_le32(header + 24u, WINDOW_BASE + cases[index].entry_delta);
        crc = h700_shim_crc32(0u, header, sizeof(header));
        write_le32(header + 28u, crc);
        memcpy(g_file, header, sizeof(header));
        if (!expect(cases[index].expected, 0, cases[index].name))
            return 0;
    }
    return 1;
}

static int test_header_crc_mismatch(void)
{
    reset_harness();
    build_valid_payload(64u, 0u);
    g_file[28] ^= 0x01u;
    CHECK(expect(H700_SHIM_HEADER_CRC_MISMATCH, 0, "header CRC"), "header CRC mismatch");
    CHECK(g_obs[H700_SHIM_OBSERVE_HEADER_CRC].seen == 1u &&
              g_obs[H700_SHIM_OBSERVE_HEADER_CRC].computed !=
                  g_obs[H700_SHIM_OBSERVE_HEADER_CRC].expected,
          "header CRC mismatch visible as computed != on-disk");
    CHECK(g_obs[H700_SHIM_OBSERVE_PAYLOAD_CRC].seen == 0u,
          "payload CRC not reached after header rejection");
    return 1;
}

static int test_payload_crc_mismatch(void)
{
    reset_harness();
    build_valid_payload(256u, 0u);
    g_file[64u + 100u] ^= 0x80u;
    CHECK(expect(H700_SHIM_PAYLOAD_CRC_MISMATCH, 0, "payload CRC"), "payload CRC mismatch");
    CHECK(g_obs[H700_SHIM_OBSERVE_PAYLOAD_CRC].seen == 1u &&
              g_obs[H700_SHIM_OBSERVE_PAYLOAD_CRC].computed !=
                  g_obs[H700_SHIM_OBSERVE_PAYLOAD_CRC].expected,
          "payload CRC mismatch visible as computed != on-disk");
    CHECK(guard_intact(256u), "no write beyond payload after CRC failure");
    return 1;
}

static int test_declared_size_beyond_file(void)
{
    reset_harness();
    build_valid_payload(256u, 0u);
    g_mem.size = 64u + 128u;
    CHECK(expect(H700_SHIM_SOURCE_TOO_SMALL, 0, "declared size beyond file"),
          "declared size beyond file");
    return 1;
}

static int test_read_failures(void)
{
    reset_harness();
    build_valid_payload(512u, 0u);
    g_mem.fail_at = 0;
    CHECK(expect(H700_SHIM_READ_FAILED, 0, "header read failure"), "header read failure");

    reset_harness();
    build_valid_payload(512u, 0u);
    g_mem.fail_at = 64; /* header read at 0 succeeds, first payload read fails */
    CHECK(expect(H700_SHIM_READ_FAILED, 0, "payload read failure"), "payload read failure");
    return 1;
}

static int test_deadline_expired_before_read(void)
{
    reset_harness();
    build_valid_payload(256u, 0u);
    g_deadline_expired = 1;
    CHECK(expect(H700_SHIM_DEADLINE_EXPIRED, 0, "deadline before source read"),
          "deadline before source read");
    CHECK(g_mem.read_calls == 0u, "expired deadline performs no source reads");
    return 1;
}

static int test_deadline_expired_after_payload_read(void)
{
    reset_harness();
    build_valid_payload(256u, 0u);
    g_expire_after_payload_read = 1;
    CHECK(expect(H700_SHIM_DEADLINE_EXPIRED, 0, "deadline after payload read"),
          "deadline after payload read");
    CHECK(g_jump_calls == 0, "deadline after payload read prevents jump");
    return 1;
}

static int test_deadline_expires_at_final_jump_boundary(void)
{
    reset_harness();
    build_valid_payload(256u, 0u);
    g_expire_at_payload_crc = 1;
    CHECK(expect(H700_SHIM_DEADLINE_EXPIRED, 0, "deadline after payload CRC"),
          "deadline after payload CRC");
    CHECK(g_obs[H700_SHIM_OBSERVE_PAYLOAD_CRC].seen == 1u,
          "payload CRC completed before final deadline check");
    CHECK(g_jump_calls == 0, "final jump boundary rejects expired deadline");
    return 1;
}

static int test_result_names(void)
{
    CHECK(strcmp(h700_shim_result_name(H700_SHIM_OK), "ok") == 0, "ok name");
    CHECK(strcmp(h700_shim_result_name(H700_SHIM_PAYLOAD_CRC_MISMATCH),
                 "payload-crc-mismatch") == 0, "crc name");
    CHECK(strcmp(h700_shim_result_name((enum h700_shim_result)-99), "unknown") == 0,
          "unknown name");
    return 1;
}

int main(void)
{
    struct {
        const char *name;
        int (*run)(void);
    } tests[] = {
        { "crc32_known_vector", test_crc32_known_vector },
        { "success", test_success },
        { "argument_validation", test_argument_validation },
        { "window_rejections", test_window_rejections },
        { "short_source", test_short_source },
        { "header_field_rejections", test_header_field_rejections },
        { "header_crc_mismatch", test_header_crc_mismatch },
        { "payload_crc_mismatch", test_payload_crc_mismatch },
        { "declared_size_beyond_file", test_declared_size_beyond_file },
        { "read_failures", test_read_failures },
        { "deadline_before_read", test_deadline_expired_before_read },
        { "deadline_after_payload_read", test_deadline_expired_after_payload_read },
        { "deadline_final_jump_boundary", test_deadline_expires_at_final_jump_boundary },
        { "result_names", test_result_names },
    };
    size_t index;

    for (index = 0u; index < sizeof(tests) / sizeof(tests[0]); ++index) {
        if (!tests[index].run()) {
            fprintf(stderr, "case: %s\n", tests[index].name);
            return 1;
        }
        printf("ok %s\n", tests[index].name);
    }
    printf("PASS: %u shim payload cases\n",
           (unsigned)(sizeof(tests) / sizeof(tests[0])));
    return 0;
}