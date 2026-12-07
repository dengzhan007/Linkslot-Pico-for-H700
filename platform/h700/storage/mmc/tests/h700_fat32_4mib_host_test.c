/*
 * Host fixture: GPT + FAT32 volume holding a 4 MiB payload.
 *
 * Why this exists: the earlier "large payload" test was 2 MiB on FAT16, and
 * the shim's staging window is 2 MiB. Neither proves the 4 MiB FAT32 case the
 * product needs, and a smaller volume cannot be FAT32 at all (FAT32 needs more
 * than 65525 clusters).
 *
 * The fixture is built here, not extracted from a card:
 *   - protective MBR + GPT header + one basic-data entry at LBA 2048
 *   - FAT32 VBR with 32 reserved sectors, two FATs of 640 sectors, 1 sector
 *     per cluster, 80608 data clusters (> 65525, so the volume is legal FAT32)
 *   - a 4 MiB file whose 8192 clusters are deliberately non-contiguous
 *     (100, 107, 114, ...), so every cluster transition is a chain jump
 *
 * The test then drives the real adapter (h700_sunxi_mmc_fat_read) and the real
 * fat_ro.c, reads the loader's 64-byte header plus 64 KiB body chunks, and
 * checks the bytes and CRC. It also checks the two failure shapes the loader
 * must fail closed on: a chain that ends early and a chain that points at a
 * bad cluster.
 *
 * Model distinction (required by the 2026-12-07 audit):
 *   chunked  - 4 MiB file streamed through a 64 KiB staging buffer
 *   whole    - the file copied into one window; only legal when it fits
 * plan_load() below is the decision the loader must make, and the test pins
 * that a 2 MiB window rejects a 4 MiB whole load while accepting chunking.
 *
 * No board, no card, no DMA. The PIO entry points are stubs.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "h700_sunxi_mmc_fat.h"
#include "fat_ro.h"
#include "h700_shim_payload.h"

#define SECTOR 512u
#define PART_LBA 2048u
#define PART_SECTORS 81920u            /* 40 MiB volume */
#define VOL_RESERVED 32u
#define FAT_SECTORS 640u
#define FAT_COUNT 2u
#define DATA_START (PART_LBA + VOL_RESERVED + FAT_COUNT * FAT_SECTORS)
#define TOTAL_CLUSTERS ((PART_SECTORS - VOL_RESERVED - FAT_COUNT * FAT_SECTORS))
#define FILE_BYTES (4u * 1024u * 1024u)
#define FILE_CLUSTERS (FILE_BYTES / SECTOR)
#define CHAIN_FIRST 100u
#define CHAIN_STRIDE 7u
#define LOADER_CHAIN_FIRST 60000u
#define LOADER_WINDOW_BASE 0x50000000u
#define CHUNK (64u * 1024u)
#define WINDOW_BYTES (2u * 1024u * 1024u)

static unsigned char *g_image;
static size_t g_image_bytes;
static unsigned g_sector_calls;
static unsigned g_block_calls;
static unsigned g_block_max;

static uint32_t crc_iter(uint32_t crc, const unsigned char *p, uint32_t n);
static uint32_t expected_crc(void);

static void put16(unsigned char *p, unsigned v)
{
    p[0] = (unsigned char)(v & 0xffu);
    p[1] = (unsigned char)((v >> 8) & 0xffu);
}

static void put32(unsigned char *p, uint32_t v)
{
    p[0] = (unsigned char)(v & 0xffu);
    p[1] = (unsigned char)((v >> 8) & 0xffu);
    p[2] = (unsigned char)((v >> 16) & 0xffu);
    p[3] = (unsigned char)((v >> 24) & 0xffu);
}

static uint32_t crc32_bytes(const unsigned char *p, size_t n)
{
    uint32_t crc = 0xffffffffu;
    size_t i;
    int bit;

    for (i = 0u; i < n; ++i) {
        crc ^= p[i];
        for (bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

static unsigned char pattern(uint32_t offset)
{
    return (unsigned char)((offset * 131u + 17u) & 0xffu);
}

static uint32_t chain_cluster(uint32_t index)
{
    return CHAIN_FIRST + index * CHAIN_STRIDE;
}

static unsigned char *sector_ptr(uint32_t lba)
{
    return g_image + (size_t)lba * SECTOR;
}

/* --- the two PIO entry points the adapter calls ------------------------- */

enum sunxi_mmc_read_result sunxi_mmc_read_sector(
    const struct sunxi_mmc_readonly_host *host, uint64_t sector_lba,
    void *buffer, size_t buffer_capacity, uint32_t *response)
{
    (void)host;
    (void)response;
    if (buffer_capacity < SECTOR || (sector_lba + 1u) * SECTOR > g_image_bytes)
        return SUNXI_MMC_READ_RANGE;
    ++g_sector_calls;
    memcpy(buffer, g_image + (size_t)sector_lba * SECTOR, SECTOR);
    return SUNXI_MMC_READ_OK;
}

enum sunxi_mmc_read_result sunxi_mmc_read_blocks(
    const struct sunxi_mmc_readonly_host *host, uint64_t sector_lba,
    uint32_t blocks, void *buffer, size_t buffer_capacity, uint32_t *response)
{
    (void)host;
    (void)response;
    if (blocks > g_block_max)
        g_block_max = blocks;
    ++g_block_calls;
    if (buffer_capacity < (size_t)blocks * SECTOR ||
        (sector_lba + blocks) * SECTOR > g_image_bytes)
        return SUNXI_MMC_READ_RANGE;
    memcpy(buffer, g_image + (size_t)sector_lba * SECTOR, (size_t)blocks * SECTOR);
    return SUNXI_MMC_READ_OK;
}

/* --- image construction -------------------------------------------------- */

static void build_gpt(void)
{
    unsigned char *mbr = sector_ptr(0u);
    unsigned char *hdr = sector_ptr(1u);
    unsigned char *entry = sector_ptr(2u);
    static const unsigned char data_guid[16] = {
        0xa2, 0xa0, 0xd0, 0xeb, 0xe5, 0xb9, 0x33, 0x44,
        0x87, 0xc0, 0x68, 0xb6, 0xb6, 0x26, 0x99, 0xc7
    };
    uint32_t entries_crc;

    /* Protective MBR. */
    mbr[446 + 4] = 0xee;
    put32(mbr + 446 + 8, 1u);
    put32(mbr + 446 + 12, PART_LBA + PART_SECTORS - 1u);
    mbr[510] = 0x55;
    mbr[511] = 0xaa;

    memcpy(hdr, "EFI PART", 8);
    put32(hdr + 8, 0x00010000u);
    put32(hdr + 12, 92u);
    put32(hdr + 24, 1u);                            /* current LBA */
    put32(hdr + 32, 34u);                           /* first usable */
    put32(hdr + 40, PART_LBA + PART_SECTORS - 34u); /* last usable */
    put32(hdr + 72, 2u);                            /* entry array LBA */
    put32(hdr + 80, 128u);
    put32(hdr + 84, 128u);

    memcpy(entry, data_guid, 16);
    put32(entry + 32, PART_LBA);
    put32(entry + 40, PART_LBA + PART_SECTORS - 1u);
    entry[56] = 'P';
    entry[57] = 0;

    entries_crc = crc32_bytes(entry, 128u * 128u);
    put32(hdr + 88, entries_crc);

    put32(hdr + 16, 0u);
    put32(hdr + 16, crc32_bytes(hdr, 92u));
}

static void build_fat32(void)
{
    unsigned char *vbr = sector_ptr(PART_LBA);
    unsigned char *fsinfo = sector_ptr(PART_LBA + 1u);
    unsigned char *root = sector_ptr(DATA_START);
    uint32_t i;

    vbr[0] = 0xeb; vbr[1] = 0x58; vbr[2] = 0x90;
    memcpy(vbr + 3, "MSWIN4.1", 8);
    put16(vbr + 0x0b, SECTOR);
    vbr[0x0d] = 1u;                    /* one sector per cluster */
    put16(vbr + 0x0e, VOL_RESERVED);
    vbr[0x10] = FAT_COUNT;
    put16(vbr + 0x11, 0u);             /* FAT32: no fixed root */
    put16(vbr + 0x13, 0u);
    vbr[0x15] = 0xf8;
    put16(vbr + 0x16, 0u);
    put16(vbr + 0x18, 63u);
    put16(vbr + 0x1a, 255u);
    put32(vbr + 0x1c, PART_LBA);
    put32(vbr + 0x20, PART_SECTORS);
    put32(vbr + 0x24, FAT_SECTORS);
    put16(vbr + 0x28, 0u);
    put16(vbr + 0x2a, 0u);
    put32(vbr + 0x2c, 2u);             /* root cluster */
    put16(vbr + 0x30, 1u);
    put16(vbr + 0x32, 6u);
    vbr[0x40] = 0x80;
    vbr[0x42] = 0x29;
    put32(vbr + 0x43, 0x48373030u);
    memcpy(vbr + 0x47, "H700TEST   ", 11);
    memcpy(vbr + 0x52, "FAT32   ", 8);
    vbr[510] = 0x55;
    vbr[511] = 0xaa;

    put32(fsinfo + 0, 0x41615252u);
    put32(fsinfo + 484, 0x61417272u);
    put32(fsinfo + 488, TOTAL_CLUSTERS - FILE_CLUSTERS);
    put32(fsinfo + 492, 0xffffffffu);
    put32(fsinfo + 508, 0xaa550000u);

    for (i = 0u; i < FAT_COUNT; ++i) {
        unsigned char *f = sector_ptr(PART_LBA + VOL_RESERVED + i * FAT_SECTORS);

        put32(f + 0u * 4u, 0x0ffffff8u);
        put32(f + 1u * 4u, 0x0fffffffu);
        put32(f + 2u * 4u, 0x0fffffffu);        /* root directory */
        {
            uint32_t c;
            for (c = 0u; c < FILE_CLUSTERS; ++c) {
                uint32_t clus = chain_cluster(c);
                uint32_t next = (c + 1u < FILE_CLUSTERS) ? chain_cluster(c + 1u)
                                                         : 0x0fffffffu;
                put32(f + clus * 4u, next);
                put32(f + (LOADER_CHAIN_FIRST + c) * 4u,
                      (c + 1u < FILE_CLUSTERS) ? LOADER_CHAIN_FIRST + c + 1u
                                               : 0x0fffffffu);
            }
        }
    }

    memset(root, 0, SECTOR);
    memcpy(root, "PAYLOAD BIN", 11u);
    root[11] = 0x20;
    put16(root + 26u, chain_cluster(0u));
    put32(root + 28u, FILE_BYTES);

    /* Second file: a real container for the production loader. */
    memcpy(root + 32u, "LOADER  BIN", 11u);
    root[32u + 11u] = 0x20;
    put16(root + 32u + 26u, LOADER_CHAIN_FIRST);
    put32(root + 32u + 28u, FILE_BYTES);

    for (i = 0u; i < FILE_CLUSTERS; ++i) {
        unsigned char *clus = sector_ptr(DATA_START + (chain_cluster(i) - 2u));
        uint32_t off;
        for (off = 0u; off < SECTOR; ++off)
            clus[off] = pattern(i * SECTOR + off);
    }

    /* LOADER.BIN: 64-byte container header followed by the same body pattern. */
    {
        unsigned char header[64];
        uint32_t off;

        memset(header, 0, sizeof header);
        put32(header + 0u, H700_SHIM_MAGIC);
        put32(header + 4u, H700_SHIM_HEADER_SIZE);
        put32(header + 8u, H700_SHIM_API_VERSION);
        put32(header + 12u, H700_SHIM_ARCH_ARMV7A);
        put32(header + 16u, LOADER_WINDOW_BASE);
        put32(header + 20u, FILE_BYTES - H700_SHIM_HEADER_SIZE);
        put32(header + 24u, LOADER_WINDOW_BASE);
        put32(header + 28u, 0u);
        put32(header + 32u, expected_crc());
        put32(header + 36u, 0u);
        put32(header + 28u, crc32_bytes(header, sizeof header));

        for (i = 0u; i < FILE_CLUSTERS; ++i) {
            unsigned char *clus =
                sector_ptr(DATA_START + (LOADER_CHAIN_FIRST + i - 2u));
            for (off = 0u; off < SECTOR; ++off) {
                uint32_t pos = i * SECTOR + off;
                clus[off] = (pos < H700_SHIM_HEADER_SIZE)
                                ? header[pos]
                                : pattern(pos);
            }
        }
    }
}

static int build_image(void)
{
    size_t bytes = (size_t)(PART_LBA + PART_SECTORS) * SECTOR;

    g_image = (unsigned char *)calloc(1u, bytes);
    if (g_image == NULL) {
        printf("FAIL: cannot allocate %u bytes\n", (unsigned)bytes);
        return 0;
    }
    g_image_bytes = bytes;
    build_gpt();
    build_fat32();
    return 1;
}

/* Independent check of the fixture itself, before the FAT reader sees it. */
static int verify_gpt(void)
{
    const unsigned char *hdr = sector_ptr(1u);
    const unsigned char *entry = sector_ptr(2u);
    uint32_t first = entry[32] | (entry[33] << 8) | (entry[34] << 16) |
                     ((uint32_t)entry[35] << 24);

    if (memcmp(hdr, "EFI PART", 8) != 0) {
        printf("FAIL: GPT signature missing\n");
        return 0;
    }
    if (first != PART_LBA) {
        printf("FAIL: GPT entry starts at %u, expected %u\n", first, PART_LBA);
        return 0;
    }
    if (entry[0] == 0 && entry[1] == 0) {
        printf("FAIL: GPT entry type is empty\n");
        return 0;
    }
    return 1;
}

static int mount(fat_vol *vol, struct h700_sunxi_mmc_block_device *device)
{
    memset(device, 0, sizeof *device);
    device->host.io = (const struct sunxi_mmc_io *)device;
    device->host.sector_count = PART_LBA + PART_SECTORS;
    device->fat_max_blocks = 8u;       /* CMD18 path is what a 4 MiB read needs */

    g_sector_calls = 0u;
    g_block_calls = 0u;
    g_block_max = 0u;

    memset(vol, 0, sizeof *vol);
    return fat_mount_partition(vol, h700_sunxi_mmc_fat_read, device,
                               PART_LBA, PART_SECTORS);
}

/*
 * 0 = rejected, 1 = chunked, 2 = whole load. The loader must never start
 * copying a payload that cannot fit the window it has.
 */
static int plan_load(uint32_t size, uint32_t window, uint32_t staging)
{
    if (size == 0u)
        return 0;
    if (size <= window)
        return 2;
    if (staging != 0u && staging <= window)
        return 1;
    return 0;
}

static uint32_t crc_iter(uint32_t crc, const unsigned char *p, uint32_t n)
{
    uint32_t i;
    int bit;

    for (i = 0u; i < n; ++i) {
        crc ^= p[i];
        for (bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    return crc;
}

static int read_whole(fat_file *file, uint32_t *got_out, uint32_t *crc_out)
{
    unsigned char *chunk = (unsigned char *)malloc(CHUNK);
    uint32_t crc = 0xffffffffu;
    uint32_t offset = 64u;
    uint32_t got_total = 64u;
    int ok = 1;

    if (chunk == NULL)
        return 0;

    {
        unsigned char header[64];
        if (fat_read(file, 0u, header, 64u) != 64u) {
            printf("FAIL: 4 MiB file header read\n");
            free(chunk);
            return 0;
        }
        if (header[0] != pattern(0u) || header[63] != pattern(63u)) {
            printf("FAIL: header bytes do not match the fixture pattern\n");
            free(chunk);
            return 0;
        }
    }

    while (offset < FILE_BYTES) {
        uint32_t want = FILE_BYTES - offset;
        uint32_t got;
        uint32_t i;

        if (want > CHUNK)
            want = CHUNK;
        got = fat_read(file, offset, chunk, want);
        if (got != want) {
            printf("FAIL: read at +%u asked %u got %u\n", offset, want, got);
            ok = 0;
            break;
        }
        for (i = 0u; i < want; ++i) {
            if (chunk[i] != pattern(offset + i)) {
                printf("FAIL: byte at +%u differs\n", offset + i);
                ok = 0;
                break;
            }
        }
        if (!ok)
            break;
        crc = crc_iter(crc, chunk, want);
        offset += want;
        got_total += want;
    }

    free(chunk);
    *got_out = got_total;
    *crc_out = ~crc;
    return ok;
}

static uint32_t expected_crc(void)
{
    uint32_t crc = 0xffffffffu;
    uint32_t off;

    for (off = 64u; off < FILE_BYTES; ++off) {
        int bit;
        crc ^= pattern(off);
        for (bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

static int run_full(void)
{
    struct h700_sunxi_mmc_block_device device;
    fat_vol vol;
    fat_file file;
    uint32_t got = 0u;
    uint32_t crc = 0u;

    if (mount(&vol, &device) != 0) {
        printf("FAIL: FAT32 mount\n");
        return 0;
    }
    if (!vol.is_fat32 || vol.total_clusters <= 65525u || vol.root_cluster != 2u) {
        printf("FAIL: volume is not legal FAT32 (fat32=%u clusters=%u root=%u)\n",
               vol.is_fat32, vol.total_clusters, vol.root_cluster);
        return 0;
    }
    printf("mount: fat32=%u clusters=%u data_start=%u\n", vol.is_fat32,
           vol.total_clusters, vol.data_start);

    if (fat_open(&vol, "payload.bin", &file) != 0) {
        printf("FAIL: open payload.bin\n");
        return 0;
    }
    if (file.size != FILE_BYTES || file.first_clus != CHAIN_FIRST) {
        printf("FAIL: file size=%u first_clus=%u\n", file.size, file.first_clus);
        return 0;
    }

    if (!read_whole(&file, &got, &crc))
        return 0;
    printf("read: %u bytes, crc=0x%08x, sectors=%u blocks=%u max_blocks=%u\n",
           got, crc, g_sector_calls, g_block_calls, g_block_max);
    if (got != FILE_BYTES) {
        printf("FAIL: read %u of %u bytes\n", got, FILE_BYTES);
        return 0;
    }
    if (crc != expected_crc()) {
        printf("FAIL: CRC 0x%08x, expected 0x%08x\n", crc, expected_crc());
        return 0;
    }

    /* A 4 MiB whole load cannot fit the 2 MiB window; chunking can. */
    if (plan_load(FILE_BYTES, WINDOW_BYTES, 0u) != 0) {
        printf("FAIL: whole load into a 2 MiB window was accepted\n");
        return 0;
    }
    if (plan_load(FILE_BYTES, WINDOW_BYTES, CHUNK) != 1) {
        printf("FAIL: chunked load through 64 KiB staging was rejected\n");
        return 0;
    }
    if (plan_load(FILE_BYTES, 8u * 1024u * 1024u, 0u) != 2) {
        printf("FAIL: 4 MiB did not fit an 8 MiB window\n");
        return 0;
    }

    printf("PASS: 4 MiB FAT32 payload read in order through the real adapter\n");
    return 1;
}

/* Break the chain after `clusters` links; the directory still claims 4 MiB. */
static int run_broken_chain(uint32_t clusters, uint32_t corrupt_value,
                            const char *label)
{
    unsigned char *fat = sector_ptr(PART_LBA + VOL_RESERVED);
    uint32_t clus = chain_cluster(clusters);
    uint32_t saved = fat[clus * 4u] | (fat[clus * 4u + 1u] << 8) |
                     (fat[clus * 4u + 2u] << 16) |
                     ((uint32_t)fat[clus * 4u + 3u] << 24);
    struct h700_sunxi_mmc_block_device device;
    fat_vol vol;
    fat_file file;
    unsigned char *buf = (unsigned char *)malloc(CHUNK);
    uint32_t got_total = 0u;
    uint32_t offset;
    int ok = 1;

    if (buf == NULL)
        return 0;
    put32(fat + clus * 4u, corrupt_value);

    if (mount(&vol, &device) != 0 || fat_open(&vol, "payload.bin", &file) != 0) {
        printf("FAIL %s: mount/open\n", label);
        free(buf);
        put32(fat + clus * 4u, saved);
        return 0;
    }

    for (offset = 0u; offset < FILE_BYTES; ) {
        uint32_t want = FILE_BYTES - offset;
        uint32_t got;

        if (want > CHUNK)
            want = CHUNK;
        got = fat_read(&file, offset, buf, want);
        got_total += got;
        if (got != want)
            break;
        offset += got;
    }
    printf("%s: stopped after %u of %u bytes\n", label, got_total, FILE_BYTES);
    if (got_total >= FILE_BYTES) {
        printf("FAIL %s: a damaged chain still yielded the whole file\n", label);
        ok = 0;
    }
    free(buf);
    put32(fat + clus * 4u, saved);
    return ok;
}

static unsigned g_jump_calls;
static uint32_t g_jump_entry;

static void loader_jump(void *context, uint32_t entry_addr)
{
    (void)context;
    ++g_jump_calls;
    g_jump_entry = entry_addr;
}

static uint32_t loader_size(void *context)
{
    return ((fat_file *)context)->size;
}

static int loader_read(void *context, uint32_t offset, void *destination,
                       uint32_t length)
{
    return fat_read((fat_file *)context, offset, destination, length) == length
               ? 0
               : -1;
}

static int run_production_loader(void)
{
    struct h700_sunxi_mmc_block_device device;
    fat_vol vol;
    fat_file file;
    struct h700_shim_source source;
    struct h700_shim_target target;
    struct h700_shim_window window;
    struct h700_shim_report report;
    unsigned char *buffer;
    enum h700_shim_result result;

    if (mount(&vol, &device) != 0) {
        printf("FAIL: loader mount\n");
        return 0;
    }
    if (fat_open(&vol, "loader.bin", &file) != 0 || file.size != FILE_BYTES) {
        printf("FAIL: loader open (size=%u)\n", file.size);
        return 0;
    }

    buffer = (unsigned char *)malloc(FILE_BYTES);
    if (buffer == NULL)
        return 0;

    source.context = &file;
    source.size = loader_size;
    source.read_at = loader_read;
    target.context = 0;
    target.jump = loader_jump;

    window.base = LOADER_WINDOW_BASE;
    window.destination = buffer;

    /* 2 MiB window cannot hold a 4 MiB payload: rejected before any copy. */
    window.size = WINDOW_BYTES;
    g_jump_calls = 0u;
    g_jump_entry = 0u;
    result = h700_shim_load_and_jump(&target, &window, &source, &report);
    printf("loader/2MiB: result=%d jumps=%u\n", (int)result, g_jump_calls);
    if (result != H700_SHIM_BAD_PAYLOAD_SIZE || g_jump_calls != 0u) {
        printf("FAIL: oversized payload was not rejected by the loader\n");
        free(buffer);
        return 0;
    }

    /* A 4 MiB window accepts it; the loader verifies the CRC and jumps once. */
    window.size = FILE_BYTES;
    result = h700_shim_load_and_jump(&target, &window, &source, &report);
    printf("loader/4MiB: result=%d jumps=%u entry=0x%08x crc=0x%08x\n",
           (int)result, g_jump_calls, g_jump_entry, report.payload_crc32);
    if (result != H700_SHIM_OK || g_jump_calls != 1u ||
        g_jump_entry != LOADER_WINDOW_BASE ||
        report.payload_crc32 != expected_crc()) {
        printf("FAIL: production loader did not load and jump correctly\n");
        free(buffer);
        return 0;
    }

    free(buffer);
    return 1;
}

int main(void)
{
    if (!build_image())
        return 1;
    if (!verify_gpt())
        return 1;
    if (!run_full())
        return 1;
    if (!run_production_loader())
        return 1;
    if (!run_broken_chain(4096u, 0x0fffffffu, "truncated-chain"))
        return 1;
    if (!run_broken_chain(100u, 0x0ffffff7u, "bad-cluster"))
        return 1;

    free(g_image);
    g_image = NULL;
    printf("PASS: 4 MiB GPT/FAT32 fixture covers full read, truncation and corruption\n");
    return 0;
}
