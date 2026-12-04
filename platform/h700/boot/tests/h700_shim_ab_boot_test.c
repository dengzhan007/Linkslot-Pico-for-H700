/*
 * Host regression for the A/B boot path.
 *
 * Two synthetic payload copies live in memory; the provider opens them by
 * slot letter, so this exercises the fallback policy and its reporting, not a
 * file system or a card.
 */
#include <stdio.h>
#include <string.h>

#include "../h700_shim_ab.h"
#include "../h700_shim_boot.h"

#define PAYLOAD_SIZE 96u
#define WINDOW_SIZE 4096u
#define WINDOW_BASE 0x50000000u
#define MAX_LINES 8u

struct slot_fake {
    unsigned char a[64u + PAYLOAD_SIZE];
    unsigned char b[64u + PAYLOAD_SIZE];
    unsigned a_size;
    unsigned b_size;
    int fail_open_a;
    int fail_open_b;
    unsigned opens;
    char last_slot;
};

static char lines[MAX_LINES][32];
static unsigned line_count;
static unsigned jump_calls;
static uint32_t jump_entry;

static void put32(unsigned char *p, uint32_t v)
{
    p[0] = (unsigned char)v;
    p[1] = (unsigned char)(v >> 8);
    p[2] = (unsigned char)(v >> 16);
    p[3] = (unsigned char)(v >> 24);
}

static void build_payload(unsigned char *out, unsigned char seed)
{
    unsigned index;
    uint32_t crc;

    memset(out, 0, 64u + PAYLOAD_SIZE);
    put32(out + 0u, H700_SHIM_MAGIC);
    put32(out + 4u, H700_SHIM_HEADER_SIZE);
    put32(out + 8u, H700_SHIM_API_VERSION);
    put32(out + 12u, H700_SHIM_ARCH_ARMV7A);
    put32(out + 16u, WINDOW_BASE);
    put32(out + 20u, PAYLOAD_SIZE);
    put32(out + 24u, WINDOW_BASE + 0x20u);
    for (index = 0u; index < PAYLOAD_SIZE; ++index)
        out[64u + index] = (unsigned char)((index * 37u + seed) & 0xffu);
    crc = h700_shim_crc32(0u, out + 64u, PAYLOAD_SIZE);
    put32(out + 32u, crc);
    crc = h700_shim_crc32(0u, out, 64u);
    put32(out + 28u, crc);
}

struct slot_view {
    uint32_t size;
    unsigned char *bytes;
};

static uint32_t view_size(void *context)
{
    return ((struct slot_view *)context)->size;
}

static int view_read(void *context, uint32_t offset, void *destination, uint32_t length)
{
    struct slot_view *view = (struct slot_view *)context;
    memcpy(destination, view->bytes + offset, length);
    return 0;
}

static struct slot_view view_a;
static struct slot_view view_b;

static int open_view(void *context, char slot, struct h700_shim_source *source)
{
    struct slot_fake *fake = (struct slot_fake *)context;

    ++fake->opens;
    fake->last_slot = slot;
    if (slot == 'a') {
        if (fake->fail_open_a)
            return -1;
        view_a.size = fake->a_size;
        view_a.bytes = fake->a;
        source->context = &view_a;
    } else {
        if (fake->fail_open_b)
            return -1;
        view_b.size = fake->b_size;
        view_b.bytes = fake->b;
        source->context = &view_b;
    }
    source->size = view_size;
    source->read_at = view_read;
    return 0;
}

static void jump(void *context, uint32_t entry)
{
    (void)context;
    ++jump_calls;
    jump_entry = entry;
}

static void report(void *context, const char *message)
{
    (void)context;
    if (line_count < MAX_LINES) {
        strncpy(lines[line_count], message, sizeof(lines[0]) - 1u);
        lines[line_count][sizeof(lines[0]) - 1u] = '\0';
        ++line_count;
    }
}

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

static void reset(struct slot_fake *fake, struct h700_shim_ab_state *state,
                  struct h700_shim_target *target, struct h700_shim_window *window,
                  struct h700_shim_slot_set *slots)
{
    memset(fake, 0, sizeof(*fake));
    build_payload(fake->a, 1u);
    build_payload(fake->b, 2u);
    fake->a_size = 64u + PAYLOAD_SIZE;
    fake->b_size = 64u + PAYLOAD_SIZE;
    h700_shim_ab_default(state);
    target->context = 0;
    target->jump = jump;
    window->base = WINDOW_BASE;
    window->size = WINDOW_SIZE;
    window->destination = 0;
    slots->context = fake;
    slots->open = open_view;
    line_count = 0u;
    jump_calls = 0u;
    jump_entry = 0u;
}

static unsigned char window_storage[WINDOW_SIZE];

int main(void)
{
    struct slot_fake fake;
    struct h700_shim_ab_state state;
    struct h700_shim_target target;
    struct h700_shim_window window;
    struct h700_shim_slot_set slots;
    enum h700_shim_result result;

    reset(&fake, &state, &target, &window, &slots);
    window.destination = window_storage;
    result = h700_shim_boot_ab(&target, &window, &state, &slots, report, 0);
    check(result == H700_SHIM_OK, "valid slot a boots");
    check(jump_calls == 1u && jump_entry == WINDOW_BASE + 0x20u, "jump came from slot a");
    check(fake.opens == 1u, "no fallback when the first slot is good");
    check(line_count == 0u, "no report on success");

    reset(&fake, &state, &target, &window, &slots);
    window.destination = window_storage;
    fake.a[64u + 10u] ^= 0x40u;   /* corrupt a */
    result = h700_shim_boot_ab(&target, &window, &state, &slots, report, 0);
    check(result == H700_SHIM_OK, "corrupt a falls back to b");
    check(fake.opens == 2u && fake.last_slot == 'b', "both slots were opened");
    check(jump_calls == 1u, "exactly one jump after fallback");
    check(line_count == 2u, "one failed attempt reported as two lines");
    check(strcmp(lines[0], "slot=a") == 0, "the failing slot is named");
    check(strcmp(lines[1], "payload-crc-mismatch") == 0, "the failure reason is named");

    reset(&fake, &state, &target, &window, &slots);
    window.destination = window_storage;
    fake.a[64u + 10u] ^= 0x40u;
    fake.b[64u + 10u] ^= 0x40u;
    result = h700_shim_boot_ab(&target, &window, &state, &slots, report, 0);
    check(result == H700_SHIM_PAYLOAD_CRC_MISMATCH, "both slots failing returns the last reason");
    check(jump_calls == 0u, "nothing jumps when both slots fail");

    reset(&fake, &state, &target, &window, &slots);
    window.destination = window_storage;
    fake.fail_open_a = 1;
    result = h700_shim_boot_ab(&target, &window, &state, &slots, report, 0);
    check(result == H700_SHIM_OK, "an unopenable slot falls back");
    check(strcmp(lines[1], "no-slot") == 0, "open failure is named");

    check(h700_shim_boot_ab(0, &window, &state, &slots, report, 0) ==
              H700_SHIM_INVALID_ARGUMENT,
          "missing target fails closed");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: shim A/B boot fallback\n");
    return 0;
}
