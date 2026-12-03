/*
 * Synthetic payload source for the Unicorn model.
 *
 * Linked only into the demo variant. It fabricates a valid container in RAM:
 * a 64-byte header plus a four-byte "b ." stub, then serves it through the
 * same h700_shim_source contract the real FAT backend will implement. The
 * window is 0x50000000, deliberately outside the 32 KiB loader extent.
 */
#include <stdint.h>

#include "h700_shim_boot.h"

#define DEMO_WINDOW_BASE  0x50000000u
#define DEMO_WINDOW_SIZE  0x1000u
#define DEMO_FILE_BYTES   68u

static uint8_t g_file[DEMO_FILE_BYTES];
static int g_ready;

static void put32(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)(value & 0xffu);
    p[1] = (uint8_t)((value >> 8) & 0xffu);
    p[2] = (uint8_t)((value >> 16) & 0xffu);
    p[3] = (uint8_t)((value >> 24) & 0xffu);
}

static void demo_build(void)
{
    uint32_t crc;

    if (g_ready)
        return;
    for (unsigned i = 0u; i < DEMO_FILE_BYTES; ++i)
        g_file[i] = 0u;
    put32(g_file + 0u, H700_SHIM_MAGIC);
    put32(g_file + 4u, H700_SHIM_HEADER_SIZE);
    put32(g_file + 8u, H700_SHIM_API_VERSION);
    put32(g_file + 12u, H700_SHIM_ARCH_ARMV7A);
    put32(g_file + 16u, DEMO_WINDOW_BASE);
    put32(g_file + 20u, 4u);
    put32(g_file + 24u, DEMO_WINDOW_BASE);

    /* b . -> loops at the window base once control transfers there. */
    put32(g_file + 64u, 0xeafffffEu);

    crc = h700_shim_crc32(0u, g_file + 64u, 4u);
    put32(g_file + 32u, crc);
    crc = h700_shim_crc32(0u, g_file, H700_SHIM_HEADER_SIZE);
    put32(g_file + 28u, crc);
    g_ready = 1;
}

static uint32_t demo_size(void *context)
{
    (void)context;
    demo_build();
    return DEMO_FILE_BYTES;
}

static int demo_read(void *context, uint32_t offset, void *destination, uint32_t length)
{
    uint8_t *out = (uint8_t *)destination;
    uint32_t index;

    (void)context;
    demo_build();
    if (offset > DEMO_FILE_BYTES || length > DEMO_FILE_BYTES - offset)
        return -1;
    for (index = 0u; index < length; ++index)
        out[index] = g_file[offset + index];
    return 0;
}

int h700_shim_platform_open(struct h700_shim_window *window,
                            struct h700_shim_source *source)
{
    demo_build();
    window->base = DEMO_WINDOW_BASE;
    window->size = DEMO_WINDOW_SIZE;
    window->destination = (uint8_t *)(uintptr_t)DEMO_WINDOW_BASE;
    source->context = 0;
    source->size = demo_size;
    source->read_at = demo_read;
    return 0;
}