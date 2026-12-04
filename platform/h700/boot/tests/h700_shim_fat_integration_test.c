/*
 * Host integration: FAT file -> shim verification -> jump.
 *
 * The volume is synthesized in memory (one FAT16 superfloppy, one file), so
 * this exercises the real fat_ro.c mount/open/read code together with the real
 * shim loader. It does not touch a card, a controller or MMIO.
 */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "fat_ro.h"
#include "../h700_shim_fat_source.h"
#include "../h700_shim_payload.h"

#define SECTOR 512u
#define TOTAL_SECTORS 4200u
#define FAT_SECTORS 17u
#define ROOT_ENTRIES 16u
#define RESERVED 1u
#define DATA_START (RESERVED + FAT_SECTORS + 1u)   /* root dir is one sector */
#define PAYLOAD_CLUSTER 2u
#define PAYLOAD_SIZE 300u
#define WINDOW_SIZE 4096u
#define WINDOW_BASE 0x50000000u

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 0; } \
} while (0)

static uint8_t *g_image;
static uint8_t g_window[WINDOW_SIZE + 16u];
static int g_jump_calls;
static uint32_t g_jump_entry;

static void put16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v & 0xffu);
    p[1] = (uint8_t)(v >> 8);
}

static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v & 0xffu);
    p[1] = (uint8_t)((v >> 8) & 0xffu);
    p[2] = (uint8_t)((v >> 16) & 0xffu);
    p[3] = (uint8_t)((v >> 24) & 0xffu);
}

static unsigned image_read(void *ctx, uint32_t lba, uint32_t count, void *buf)
{
    (void)ctx;
    if (lba >= TOTAL_SECTORS || count > TOTAL_SECTORS - lba)
        return 0;
    memcpy(buf, g_image + (size_t)lba * SECTOR, (size_t)count * SECTOR);
    return count;
}

/* Build the header + payload bytes that the FAT file will contain. */
static uint32_t build_payload_bytes(uint8_t *out, uint32_t payload_size)
{
    uint8_t header[64];
    uint32_t index;
    uint32_t crc;

    memset(header, 0, sizeof(header));
    put32(header + 0u, H700_SHIM_MAGIC);
    put32(header + 4u, H700_SHIM_HEADER_SIZE);
    put32(header + 8u, H700_SHIM_API_VERSION);
    put32(header + 12u, H700_SHIM_ARCH_ARMV7A);
    put32(header + 16u, WINDOW_BASE);
    put32(header + 20u, payload_size);
    put32(header + 24u, WINDOW_BASE + 0x20u);
    put32(header + 36u, 0u);

    for (index = 0u; index < payload_size; ++index)
        out[64u + index] = (uint8_t)((index * 53u + 7u) & 0xffu);

    crc = h700_shim_crc32(0u, out + 64u, payload_size);
    put32(header + 32u, crc);
    crc = h700_shim_crc32(0u, header, sizeof(header));
    put32(header + 28u, crc);
    memcpy(out, header, sizeof(header));
    return 64u + payload_size;
}

static void build_volume(const uint8_t *file_data, uint32_t file_size)
{
    uint8_t *bpb;
    uint8_t *fat;
    uint8_t *root;
    uint8_t *entry;
    uint8_t *data;

    g_image = calloc(TOTAL_SECTORS, SECTOR);
    if (g_image == 0)
        return;
    bpb = g_image;
    /* boot sector / BPB */
    bpb[0] = 0xEB; bpb[1] = 0x3C; bpb[2] = 0x90;
    memcpy(bpb + 3, "MSWIN4.1", 8);
    put16(bpb + 0x0B, SECTOR);
    bpb[0x0D] = 1;                 /* sectors per cluster */
    put16(bpb + 0x0E, RESERVED);
    bpb[0x10] = 1;                 /* one FAT */
    put16(bpb + 0x11, ROOT_ENTRIES);
    put16(bpb + 0x13, (uint16_t)TOTAL_SECTORS);
    bpb[0x15] = 0xF8;              /* fixed media */
    put16(bpb + 0x16, FAT_SECTORS);
    put16(bpb + 0x18, 18);         /* sectors per track */
    put16(bpb + 0x1A, 2);          /* heads */
    bpb[0x24] = 0x80;              /* drive number */
    bpb[0x26] = 0x29;              /* extended boot signature */
    bpb[510] = 0x55; bpb[511] = 0xAA;

    fat = g_image + (size_t)RESERVED * SECTOR;
    put16(fat + 0, 0xFFF8);
    put16(fat + 2, 0xFFFF);
    put16(fat + PAYLOAD_CLUSTER * 2u, 0xFFFF);

    root = g_image + (size_t)(RESERVED + FAT_SECTORS) * SECTOR;
    entry = root;                  /* first entry: the payload file */
    memset(entry, ' ', 11);
    memcpy(entry, "SHIMPAY", 7);
    memcpy(entry + 8, "BIN", 3);
    entry[11] = 0x20;              /* archive */
    put16(entry + 26, PAYLOAD_CLUSTER);
    put32(entry + 28, file_size);

    data = g_image + (size_t)DATA_START * SECTOR;
    memcpy(data, file_data, file_size);
}


static void jump_handler(void *ctx, uint32_t entry)
{
    (void)ctx;
    g_jump_calls++;
    g_jump_entry = entry;
}

int main(void)
{
    uint8_t file_data[64u + PAYLOAD_SIZE];
    uint32_t file_size;
    struct h700_shim_fat_volume volume;
    struct h700_shim_fat_source fat_source;
    struct h700_shim_source source;
    struct h700_shim_window window;
    struct h700_shim_target target;
    struct h700_shim_report report;
    enum h700_shim_result result;
    uint32_t index;

    file_size = build_payload_bytes(file_data, PAYLOAD_SIZE);
    build_volume(file_data, file_size);
    CHECK(g_image != 0, "volume allocation");

    CHECK(h700_shim_fat_volume_mount(&volume, image_read, 0) == 0, "FAT16 volume mounts");
    CHECK(volume.volume.is_fat32 == 0, "volume classified as FAT16");

    CHECK(h700_shim_fat_source_open(&fat_source, &volume, "MISSING.BIN") != 0, "missing file is rejected");
    CHECK(h700_shim_fat_source_open(&fat_source, &volume, "SHIMPAY.BIN") == 0, "payload file opens");
    CHECK(fat_source.file.size == file_size, "file size matches");

    source = fat_source.source;
    window.base = WINDOW_BASE;
    window.size = WINDOW_SIZE;
    window.destination = g_window;
    target.context = 0;
    target.jump = jump_handler;

    memset(g_window, 0xa5, sizeof(g_window));
    g_jump_calls = 0;
    g_jump_entry = 0;
    result = h700_shim_load_and_jump(&target, &window, &source, &report);
    CHECK(result == H700_SHIM_OK, "payload verified through FAT");
    CHECK(g_jump_calls == 1, "exactly one jump");
    CHECK(g_jump_entry == WINDOW_BASE + 0x20u, "entry from FAT payload");
    for (index = 0u; index < PAYLOAD_SIZE; ++index) {
        if (g_window[index] != (uint8_t)((index * 53u + 7u) & 0xffu)) {
            fprintf(stderr, "FAIL: payload byte %u mismatch\n", index);
            return 0;
        }
    }
    for (index = PAYLOAD_SIZE; index < WINDOW_SIZE + 16u; ++index) {
        if (g_window[index] != 0xa5u) {
            fprintf(stderr, "FAIL: guard byte %u changed\n", index);
            return 0;
        }
    }

    /* Corrupt one payload byte inside the FAT data area: the chain must fail
     * closed even though the file-system read itself still succeeds. */
    g_image[(size_t)DATA_START * SECTOR + 64u + 10u] ^= 0x40u;
    CHECK(h700_shim_fat_source_open(&fat_source, &volume, "SHIMPAY.BIN") == 0, "reopen after corruption");
    g_jump_calls = 0;
    result = h700_shim_load_and_jump(&target, &window, &source, &report);
    CHECK(result == H700_SHIM_PAYLOAD_CRC_MISMATCH, "corrupted payload rejected");
    CHECK(g_jump_calls == 0, "no jump on corrupted payload");

    /* Module contract beyond the happy path: explicit partition mount, empty
     * path rejection, and the interface the loader actually consumes. */
    {
        struct h700_shim_fat_volume partitioned;
        CHECK(h700_shim_fat_volume_mount_partition(&partitioned, image_read, 0,
                                                   0u, TOTAL_SECTORS) == 0,
              "explicit partition mount parses the same volume");
    }
    CHECK(h700_shim_fat_source_open(&fat_source, &volume, "") != 0,
          "empty path is rejected");
    CHECK(fat_source.source.size != 0 && fat_source.source.read_at != 0,
          "source interface is populated");
    CHECK(fat_source.source.size(fat_source.source.context) == file_size,
          "interface size reports the file size");

    free(g_image);
    printf("PASS: FAT -> shim -> jump integration\n");
    return 0;
}