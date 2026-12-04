/*
 * End-to-end: UPD1 bytes -> installer -> FAT writes -> read back.
 *
 * The volume is a synthetic FAT16 superfloppy with one directory (/linkSlot).
 * It exercises the real fat_wr.c and fat_ro.c, not a mock, and never touches a
 * card or a controller.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fat_ro.h"
#include "fat_wr.h"

#include "../h700_shim_ab.h"
#include "../h700_shim_install_fat.h"
#include "../h700_shim_installer.h"
#include "../h700_update_flow.h"
#include "../h700_update_pkg.h"

#define SECTOR 512u
#define TOTAL_SECTORS 4200u
#define FAT_SECTORS 17u
#define ROOT_ENTRIES 16u
#define RESERVED 1u
#define ROOT_START (RESERVED + FAT_SECTORS)
#define DATA_START (ROOT_START + 1u)
#define LINKSLOT_CLUSTER 2u
#define PAYLOAD_BYTES 300u
#define TOTAL_PKG (H700_UPDATE_PKG_HEADER_BYTES + 64u + PAYLOAD_BYTES)

static uint8_t *g_image;
static uint8_t g_final[64u + PAYLOAD_BYTES];
static uint8_t g_package[64u + PAYLOAD_BYTES];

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
    if (lba >= TOTAL_SECTORS || count > TOTAL_SECTORS - lba)
        return 0;
    memcpy(buf, g_image + (size_t)lba * SECTOR, (size_t)count * SECTOR);
    return count;
}

static unsigned image_write(void *ctx, uint32_t lba, uint32_t count, const void *buf)
{
    (void)ctx;
    if (lba >= TOTAL_SECTORS || count > TOTAL_SECTORS - lba)
        return 0;
    memcpy(g_image + (size_t)lba * SECTOR, buf, (size_t)count * SECTOR);
    return count;
}

static void build_volume(void)
{
    uint8_t *bpb;
    uint8_t *fat;
    uint8_t *root;
    uint8_t *entry;
    uint8_t *dir;

    g_image = calloc(TOTAL_SECTORS, SECTOR);
    bpb = g_image;
    bpb[0] = 0xEB; bpb[1] = 0x3C; bpb[2] = 0x90;
    memcpy(bpb + 3, "MSWIN4.1", 8);
    put16(bpb + 0x0B, SECTOR);
    bpb[0x0D] = 1;
    put16(bpb + 0x0E, RESERVED);
    bpb[0x10] = 1;
    put16(bpb + 0x11, ROOT_ENTRIES);
    put16(bpb + 0x13, (uint16_t)TOTAL_SECTORS);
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
    put16(fat + LINKSLOT_CLUSTER * 2u, 0xFFFF);

    root = g_image + (size_t)ROOT_START * SECTOR;
    entry = root;
    memset(entry, ' ', 11);
    memcpy(entry, "LINKSLOT", 8);
    memcpy(entry + 8, "   ", 3);
    entry[11] = 0x10;   /* directory */
    put16(entry + 26, LINKSLOT_CLUSTER);

    dir = g_image + (size_t)DATA_START * SECTOR;
    memset(dir, ' ', 11);
    memcpy(dir, ".", 1);
    dir[11] = 0x10;
    put16(dir + 26, LINKSLOT_CLUSTER);
    memset(dir + 32, ' ', 11);
    memcpy(dir + 32, "..", 2);
    dir[32 + 11] = 0x10;
    put16(dir + 32 + 26, 0u);
}

static void build_container(void)
{
    uint32_t index;
    uint32_t crc;

    memset(g_package, 0, sizeof(g_package));
    put32(g_package + 0u, 0x31594150u);
    put32(g_package + 4u, 64u);
    put32(g_package + 8u, 1u);
    put32(g_package + 12u, 1u);
    put32(g_package + 16u, 0x50000000u);
    put32(g_package + 20u, PAYLOAD_BYTES);
    put32(g_package + 24u, 0x50000020u);
    for (index = 0u; index < PAYLOAD_BYTES; ++index)
        g_package[64u + index] = (uint8_t)((index * 29u + 11u) & 0xffu);
    crc = 0u;
    for (index = 0u; index < PAYLOAD_BYTES; ++index) {
        uint32_t offset = 64u + index;
        uint32_t byte = g_package[offset];
        unsigned bit;
        crc ^= byte;
        for (bit = 0u; bit < 8u; ++bit)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    crc ^= 0xFFFFFFFFu;
    put32(g_package + 32u, crc);
    crc = 0u;
    for (index = 0u; index < 64u; ++index) {
        uint32_t byte = g_package[index];
        unsigned bit;
        crc ^= byte;
        for (bit = 0u; bit < 8u; ++bit)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    crc ^= 0xFFFFFFFFu;
    put32(g_package + 28u, crc);
}


static unsigned char g_pkg[TOTAL_PKG];
static unsigned char g_pkg_read[TOTAL_PKG];
static unsigned g_reboots;
static char g_reason[32];

static void build_udp1_package(void)
{
    uint32_t index;
    uint8_t digest[H700_SHA256_DIGEST_BYTES];

    memset(g_pkg, 0, sizeof(g_pkg));
    put32(g_pkg + 0u, H700_UPDATE_PKG_MAGIC);
    put32(g_pkg + 4u, H700_UPDATE_PKG_HEADER_BYTES);
    put32(g_pkg + 8u, H700_UPDATE_PKG_FORMAT);
    put32(g_pkg + 12u, H700_UPDATE_PKG_HEADER_BYTES);
    put32(g_pkg + 16u, sizeof(g_package));
    memcpy(g_pkg + H700_UPDATE_PKG_HEADER_BYTES, g_package, sizeof(g_package));
    h700_sha256(g_package, sizeof(g_package), digest);
    for (index = 0u; index < H700_SHA256_DIGEST_BYTES; ++index)
        g_pkg[20u + index] = digest[index];
}

static int read_package_fat(void *context, const void **data, uint32_t *length)
{
    const struct h700_shim_install_fat *fat = (const struct h700_shim_install_fat *)context;
    fat_vol *volume = fat->volume;
    fat_file file;

    if (fat_open(volume, "/update.pkg", &file) != 0)
        return 1;
    if (file.size > sizeof(g_pkg_read))
        return 1;
    if (fat_read(&file, 0u, g_pkg_read, file.size) != file.size)
        return 1;
    *data = g_pkg_read;
    *length = file.size;
    return 0;
}

static void flow_reboot(void *context)
{
    (void)context;
    ++g_reboots;
}

static void flow_reject(void *context)
{
    (void)h700_shim_install_fat_reject_package(context);
}

static void flow_report(void *context, const char *message)
{
    (void)context;
    strncpy(g_reason, message, sizeof(g_reason) - 1u);
    g_reason[sizeof(g_reason) - 1u] = '\0';
}

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

static int read_text(fat_vol *vol, const char *path, char *out, unsigned cap)
{
    fat_file file;
    uint32_t got;

    if (fat_open(vol, path, &file) != 0)
        return -1;
    got = fat_read(&file, 0u, out, cap - 1u);
    out[got] = '\0';
    return 0;
}

int main(void)
{
    fat_vol volume;
    struct h700_shim_install_fat fat;
    struct h700_shim_install_host host;
    struct h700_shim_ab_state state;
    char text[64];

    build_volume();
    build_container();
    check(fat_mount(&volume, image_read, 0) == 0, "synthetic FAT16 mounts");
    fat_set_writer(&volume, image_write);

    check(fat_wr_put(&volume, "/", "update.pkg", g_package, sizeof(g_package)) == 0,
          "the package can be placed at the card root");

    state.slot = 'a';
    state.generation = 0u;
    fat.volume = &volume;
    h700_shim_install_fat_bind(&fat, &host);

    check(h700_shim_install(&state, g_package, sizeof(g_package), &host) ==
              H700_SHIM_INSTALL_OK,
          "install completes through the FAT adapter");

    memset(g_final, 0, sizeof(g_final));
    {
        fat_file file;
        check(fat_open(&volume, "/linkSlot/payload.b.bin", &file) == 0,
              "the new slot file exists");
        check(file.size == sizeof(g_package), "the slot file has the package size");
        check(fat_read(&file, 0u, g_final, sizeof(g_final)) == sizeof(g_final),
              "the slot file reads back");
        check(memcmp(g_final, g_package, sizeof(g_package)) == 0,
              "the slot bytes match the package");
    }

    check(read_text(&volume, "/linkSlot/update.state", text, sizeof(text)) == 0,
          "the state file exists");
    check(strcmp(text, "slot=b gen=1\n") == 0, "the state line is committed");

    {
        fat_file file;
        check(fat_open(&volume, "/linkSlot/payload.b.tmp", &file) != 0,
              "the temporary file was removed");
        check(fat_open(&volume, "/update.pkg", &file) != 0,
              "the package was deleted from the root");
    }


    /* Corrupt package: the flow must reject it without touching the card. */
    free(g_image);
    build_volume();
    build_container();
    check(fat_mount(&volume, image_read, 0) == 0, "rebuilt volume mounts");
    fat_set_writer(&volume, image_write);
    build_udp1_package();
    g_pkg[H700_UPDATE_PKG_HEADER_BYTES + 10u] ^= 0x40u;   /* corrupt after hashing */
    check(fat_wr_put(&volume, "/", "update.pkg", g_pkg, sizeof(g_pkg)) == 0,
          "the corrupt package is placed at the root");

    {
        struct h700_update_flow_host flow;
        enum h700_update_flow_result flow_result;
        struct h700_shim_install_fat *fat_ptr = &fat;

        flow.context = fat_ptr;
        flow.read_package = read_package_fat;
        flow.reboot = flow_reboot;
        flow.report = flow_report;
        flow.reject_package = flow_reject;
        flow.install = &host;

        g_reboots = 0u;
        flow_result = h700_update_flow_run(&state, &flow);
        check(flow_result == H700_UPDATE_FLOW_INVALID_PACKAGE,
              "a corrupt package is rejected by the flow");
        check(g_reboots == 0u, "a corrupt package does not reboot");
        check(strcmp(g_reason, "hash-mismatch") == 0, "the flow names the reason");
        {
            fat_file file;
            check(fat_open(&volume, "/linkSlot/payload.b.bin", &file) != 0,
                  "no slot file is written for a corrupt package");
            check(fat_open(&volume, "/linkSlot/update.state", &file) != 0,
                  "the state is untouched by a corrupt package");
            check(fat_open(&volume, "/update.pkg", &file) != 0,
                  "the corrupt package is discarded");
        }
    }
    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: install through the FAT adapter\n");
    return 0;
}
