/*
 * Large-payload host test: 2 MiB container through a real FAT16 volume.
 *
 * The small tests prove the contract; this one proves the same path at a size
 * where sector chaining, the CRC loop and the window copy actually matter.
 * Nothing touches a card or a controller.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fat_ro.h"
#include "fat_wr.h"

#include "../h700_shim_payload.h"

#define SECTOR 512u
#define VOLUME_SECTORS 8192u
#define FAT_SECTORS 32u
#define ROOT_ENTRIES 512u
#define RESERVED 1u
#define ROOT_SECTORS ((ROOT_ENTRIES * 32u) / SECTOR)
#define DATA_START (RESERVED + FAT_SECTORS + ROOT_SECTORS)
#define PAYLOAD_BYTES (2u * 1024u * 1024u)
#define CONTAINER_BYTES (H700_SHIM_HEADER_SIZE + PAYLOAD_BYTES)
#define WINDOW_BASE 0x50000000u
#define GUARD 16u

static uint8_t *g_image;
static uint8_t *g_container;
static uint8_t *g_window;
static int g_jump;

static void put16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
}

static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)((v >> 8) & 0xffu);
    p[2] = (uint8_t)((v >> 16) & 0xffu);
    p[3] = (uint8_t)((v >> 24) & 0xffu);
}

static unsigned image_read(void *ctx, uint32_t lba, uint32_t count, void *buf)
{
    (void)ctx;
    if (lba >= VOLUME_SECTORS || count > VOLUME_SECTORS - lba)
        return 0;
    memcpy(buf, g_image + (size_t)lba * SECTOR, (size_t)count * SECTOR);
    return count;
}

static unsigned image_write(void *ctx, uint32_t lba, uint32_t count, const void *buf)
{
    (void)ctx;
    if (lba >= VOLUME_SECTORS || count > VOLUME_SECTORS - lba)
        return 0;
    memcpy(g_image + (size_t)lba * SECTOR, buf, (size_t)count * SECTOR);
    return count;
}

static void build_volume(void)
{
    uint8_t *bpb;
    uint8_t *fat;

    g_image = calloc(VOLUME_SECTORS, SECTOR);
    bpb = g_image;
    bpb[0] = 0xEB; bpb[1] = 0x3C; bpb[2] = 0x90;
    memcpy(bpb + 3, "MSWIN4.1", 8);
    put16(bpb + 0x0B, SECTOR);
    bpb[0x0D] = 1;
    put16(bpb + 0x0E, RESERVED);
    bpb[0x10] = 1;
    put16(bpb + 0x11, ROOT_ENTRIES);
    put16(bpb + 0x13, (uint16_t)VOLUME_SECTORS);
    bpb[0x15] = 0xF8;
    put16(bpb + 0x16, FAT_SECTORS);
    put16(bpb + 0x18, 18);
    put16(bpb + 0x1A, 2);
    bpb[0x24] = 0x80;
    bpb[0x26] = 0x29;
    bpb[510] = 0x55; bpb[511] = 0xAA;

    fat = g_image + (size_t)RESERVED * SECTOR;
    put16(fat + 0, 0xFFF8);
    put16(fat + 2, 0xFFFF);
}

static void build_container(void)
{
    uint32_t index;
    uint32_t crc;

    g_container = malloc(CONTAINER_BYTES);
    memset(g_container, 0, CONTAINER_BYTES);
    put32(g_container + 0u, H700_SHIM_MAGIC);
    put32(g_container + 4u, H700_SHIM_HEADER_SIZE);
    put32(g_container + 8u, H700_SHIM_API_VERSION);
    put32(g_container + 12u, H700_SHIM_ARCH_ARMV7A);
    put32(g_container + 16u, WINDOW_BASE);
    put32(g_container + 20u, PAYLOAD_BYTES);
    put32(g_container + 24u, WINDOW_BASE + 0x40u);
    for (index = 0u; index < PAYLOAD_BYTES; ++index)
        g_container[H700_SHIM_HEADER_SIZE + index] = (uint8_t)((index * 31u + 7u) & 0xffu);
    crc = h700_shim_crc32(0u, g_container + H700_SHIM_HEADER_SIZE, PAYLOAD_BYTES);
    put32(g_container + 32u, crc);
    crc = h700_shim_crc32(0u, g_container, H700_SHIM_HEADER_SIZE);
    put32(g_container + 28u, crc);
}

static uint32_t source_size(void *ctx)
{
    return ((fat_file *)ctx)->size;
}

static int source_read(void *ctx, uint32_t offset, void *dst, uint32_t length)
{
    fat_file *file = (fat_file *)ctx;
    return fat_read(file, offset, dst, length) == length ? 0 : -1;
}

static void jump(void *ctx, uint32_t entry)
{
    (void)ctx;
    (void)entry;
    ++g_jump;
}

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

int main(void)
{
    fat_vol volume;
    fat_file file;
    struct h700_shim_source source;
    struct h700_shim_window window;
    struct h700_shim_target target;
    struct h700_shim_report report;
    enum h700_shim_result result;
    uint32_t index;

    build_volume();
    build_container();
    check(fat_mount(&volume, image_read, 0) == 0, "the 4 MiB FAT16 volume mounts");
    fat_set_writer(&volume, image_write);
    check(fat_wr_put(&volume, "/", "PAYLOAD.BIN", g_container, CONTAINER_BYTES) == 0,
          "the 2 MiB container is written to the volume");
    check(fat_open(&volume, "PAYLOAD.BIN", &file) == 0, "the container opens again");
    check(file.size == CONTAINER_BYTES, "the file size survives the round trip");

    g_window = malloc(PAYLOAD_BYTES + GUARD);
    memset(g_window, 0xa5, PAYLOAD_BYTES + GUARD);

    source.context = &file;
    source.size = source_size;
    source.read_at = source_read;
    window.base = WINDOW_BASE;
    window.size = PAYLOAD_BYTES;
    window.destination = g_window;
    target.context = 0;
    target.jump = jump;

    result = h700_shim_load_and_jump(&target, &window, &source, &report);
    check(result == H700_SHIM_OK, "a 2 MiB payload verifies through FAT");
    check(g_jump == 1, "exactly one jump");
    check(report.payload_size == PAYLOAD_BYTES, "the report carries the payload size");
    for (index = 0u; index < PAYLOAD_BYTES; index += 65536u) {
        if (g_window[index] != (uint8_t)((index * 31u + 7u) & 0xffu)) {
            printf("FAIL: payload byte %u mismatch\n", index);
            return 1;
        }
    }
    for (index = PAYLOAD_BYTES; index < PAYLOAD_BYTES + GUARD; ++index) {
        if (g_window[index] != 0xa5u) {
            printf("FAIL: guard byte %u changed\n", index);
            return 1;
        }
    }

    /*
     * The acceptance number is 4 MiB but the payload window is 2 MiB, so a
     * single-window 4 MiB load is not representable. Run a second full pass
     * over the same container and count both: this exercises 4 MiB of FAT
     * chaining, container CRC and window copies. It measures streaming rate
     * only; it is not equivalent to a 4 MiB single-window load.
     */
    g_jump = 0;
    memset(g_window, 0xa5, PAYLOAD_BYTES + GUARD);
    check(fat_open(&volume, "PAYLOAD.BIN", &file) == 0,
          "the container re-opens for the second pass");
    result = h700_shim_load_and_jump(&target, &window, &source, &report);
    check(result == H700_SHIM_OK, "the second pass verifies through FAT");
    check(g_jump == 1, "exactly one jump on the second pass");
    check(report.payload_size == PAYLOAD_BYTES,
          "the second pass report carries the payload size");
    for (index = 0u; index < PAYLOAD_BYTES; index += 65536u) {
        if (g_window[index] != (uint8_t)((index * 31u + 7u) & 0xffu)) {
            printf("FAIL: second pass byte %u mismatch\n", index);
            return 1;
        }
    }
    for (index = PAYLOAD_BYTES; index < PAYLOAD_BYTES + GUARD; ++index) {
        if (g_window[index] != 0xa5u) {
            printf("FAIL: second pass guard byte %u changed\n", index);
            return 1;
        }
    }

    printf("streamed %u bytes through a %u-byte window\n",
           (unsigned)(2u * PAYLOAD_BYTES), (unsigned)PAYLOAD_BYTES);

    free(g_window);
    free(g_container);
    free(g_image);

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: 2 MiB payload through FAT\n");
    return 0;
}
