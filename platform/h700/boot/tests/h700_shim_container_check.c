/*
 * End-to-end check for a packaged shim container.
 *
 * Reads the container, serves it through the same h700_shim_source contract the
 * FAT backend will use, and reports the loader's verdict. The jump callback
 * only records the entry: this never executes the payload.
 *
 * Exit: 0 verified, 1 rejected, 2 usage/IO error.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "h700_shim_payload.h"

static unsigned char *g_file;
static unsigned g_size;
static int g_jumped;
static unsigned g_entry;

static uint32_t source_size(void *context)
{
    (void)context;
    return g_size;
}

static int source_read(void *context, uint32_t offset, void *destination, uint32_t length)
{
    (void)context;
    if (offset > g_size || length > g_size - offset)
        return -1;
    memcpy(destination, g_file + offset, length);
    return 0;
}

static void jump(void *context, uint32_t entry)
{
    (void)context;
    g_jumped = 1;
    g_entry = entry;
}

int main(int argc, char **argv)
{
    struct h700_shim_source source;
    struct h700_shim_window window;
    struct h700_shim_target target;
    struct h700_shim_report report;
    enum h700_shim_result result;
    FILE *handle;
    long size;
    uint32_t base = 0x50000000u;
    uint32_t window_size = 0x1000u;
    unsigned char *buffer;

    if (argc < 2 || argc > 4) {
        fprintf(stderr, "usage: %s <container> [base-hex] [window-bytes]\n", argv[0]);
        return 2;
    }
    if (argc >= 3)
        base = (uint32_t)strtoul(argv[2], 0, 0);
    if (argc == 4)
        window_size = (uint32_t)strtoul(argv[3], 0, 0);

    handle = fopen(argv[1], "rb");
    if (handle == 0) {
        fprintf(stderr, "cannot open %s\n", argv[1]);
        return 2;
    }
    if (fseek(handle, 0, SEEK_END) != 0 || (size = ftell(handle)) <= 0 ||
        fseek(handle, 0, SEEK_SET) != 0) {
        fprintf(stderr, "cannot size %s\n", argv[1]);
        fclose(handle);
        return 2;
    }
    g_file = (unsigned char *)malloc((size_t)size);
    buffer = (unsigned char *)calloc(1, window_size);
    if (g_file == 0 || buffer == 0) {
        fprintf(stderr, "allocation failed\n");
        fclose(handle);
        return 2;
    }
    if (fread(g_file, 1, (size_t)size, handle) != (size_t)size) {
        fprintf(stderr, "short read\n");
        fclose(handle);
        return 2;
    }
    fclose(handle);
    g_size = (unsigned)size;

    source.context = 0;
    source.size = source_size;
    source.read_at = source_read;
    window.base = base;
    window.size = window_size;
    window.destination = buffer;
    target.context = 0;
    target.jump = jump;

    result = h700_shim_load_and_jump(&target, &window, &source, &report);
    printf("container=%s result=%s jumped=%d entry=0x%08x payload=%u size=%u\n",
           argv[1], h700_shim_result_name(result), g_jumped, g_entry,
           report.payload_size, g_size);
    free(g_file);
    free(buffer);
    return (result == H700_SHIM_OK && g_jumped) ? 0 : 1;
}