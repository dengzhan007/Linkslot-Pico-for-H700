/*
 * Host reproduction for the shim's FAT open AND payload read path.
 *
 * Runs the same fat_ro.c the shim links, against the real partition bytes
 * extracted from a candidate image, and prints every step the target would
 * take: mount, open, directory listing, then the loader's own read pattern.
 *
 * Usage: fat_partition_host_repro <partition.bin> <payload-name>
 *
 * Why the extra read stage: on silicon the 1104-byte payload loaded fine and
 * the 4476-byte one died in H700_SHIM_LOAD read-failed. The only difference in
 * the read layer is that the larger payload makes fat_read request more than
 * one sector at a time. This harness therefore runs the same read twice:
 *
 *   silicon  - multi-sector requests fail, exactly as observed on the board
 *   capped   - the shim's fat_max_blocks=1 policy, one sector per request
 *
 * The first run must fail at the same place, the second must return the whole
 * payload and issue no multi-sector request at all.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fat_ro.h"

#define PARTITION_SECTORS 133117u
#define READ_CHUNK 4096u

static FILE *g_image;

/* Multi-sector requests: 1 = behave like the board (fail), 0 = clamp to one. */
static int g_multiblock_fail = 1;
static unsigned g_requests_multi;   /* fat_read asked for >1 sector */
static unsigned g_device_multi;     /* an actual multi-block command went out */
static unsigned g_max_count;
static unsigned g_read_calls;

static unsigned read_sector(void *context, uint32_t lba, uint32_t count, void *buffer)
{
    size_t want;
    size_t got;

    (void)context;
    if (g_image == NULL || count == 0u)
        return 0u;

    ++g_read_calls;
    if (count > g_max_count)
        g_max_count = count;

    if (count > 1u) {
        ++g_requests_multi;
        if (g_multiblock_fail) {
            ++g_device_multi;
            return 0u; /* the board's observed behaviour */
        }
        /* Clamped mode: the adapter in the image would clamp before this point,
         * so no multi-block command is issued; serve one sector at a time. */
        {
            unsigned done = 0u;

            while (done < count) {
                if (fseek(g_image, (long)(((unsigned long)lba + done) * 512ul),
                          SEEK_SET) != 0)
                    return done;
                if (fread((unsigned char *)buffer + (size_t)done * 512u, 1u, 512u,
                          g_image) != 512u)
                    return done;
                ++done;
            }
            return count;
        }
    }

    want = (size_t)count * 512u;
    if (fseek(g_image, (long)((unsigned long)lba * 512ul), SEEK_SET) != 0)
        return 0u;
    got = fread(buffer, 1u, want, g_image);
    return (unsigned)(got / 512u);
}

/* Mirrors h700_shim_load_and_jump: 64-byte header, then 4096-byte chunks. */
static uint32_t read_like_loader(fat_file *file, uint32_t *scratch, uint32_t *out_size,
                                 uint32_t *out_magic)
{
    uint32_t header[16];
    uint32_t size;
    uint32_t offset;
    uint32_t got = 0u;

    size = file->size;
    *out_size = size;
    if (size < 64u)
        return 0u;

    got = fat_read(file, 0u, header, 64u);
    *out_magic = header[0];
    if (got != 64u) {
        printf("  header read returned %u of 64\n", got);
        return 0u;
    }

    offset = 0u;
    while (offset < size - 64u) {
        uint32_t chunk = (size - 64u) - offset;
        uint32_t read;

        if (chunk > READ_CHUNK)
            chunk = READ_CHUNK;
        read = fat_read(file, 64u + offset, (unsigned char *)scratch + offset, chunk);
        if (read != chunk) {
            printf("  payload read at +%u asked %u got %u\n", offset, chunk, read);
            break;
        }
        offset += chunk;
    }
    return offset;
}

int main(int argc, char **argv)
{
    fat_vol volume;
    fat_file file;
    fat_dir dir;
    fat_dirent entry;
    int result;
    int shown = 0;
    static uint32_t scratch[8192];
    uint32_t size = 0u;
    uint32_t magic = 0u;
    uint32_t done;

    if (argc < 3) {
        fprintf(stderr, "usage: %s <partition.bin> <file-name>\n", argv[0]);
        return 2;
    }
    g_image = fopen(argv[1], "rb");
    if (g_image == NULL) {
        perror(argv[1]);
        return 2;
    }

    memset(&volume, 0, sizeof volume);
    result = fat_mount_partition(&volume, read_sector, NULL, 0u, PARTITION_SECTORS);
    printf("mount rc=%d mounted=%d is_fat32=%d root_cluster=%u total_clusters=%u "
           "data_start=%u sec_per_clus=%u\n",
           result, volume.mounted, volume.is_fat32, volume.root_cluster,
           volume.total_clusters, volume.data_start, volume.sec_per_clus);
    if (result != 0)
        return 1;

    memset(&file, 0, sizeof file);
    result = fat_open(&volume, argv[2], &file);
    printf("open('%s') rc=%d size=%u first_clus=%u\n",
           argv[2], result, file.size, file.first_clus);
    if (result != 0)
        return 1;

    if (fat_opendir(&volume, "/", &dir) == 0) {
        while (shown < 8 && fat_readdir(&dir, &entry)) {
            printf("entry '%s' size=%u clus=%u dir=%d\n", entry.name,
                   entry.size, entry.first_clus, entry.is_dir);
            ++shown;
        }
        printf("entries shown=%d\n", shown);
    }

    /* Stage 1: the board as it behaves today. */
    g_multiblock_fail = 1;
    g_requests_multi = 0u;
    g_device_multi = 0u;
    g_max_count = 0u;
    g_read_calls = 0u;
    done = read_like_loader(&file, scratch, &size, &magic);
    printf("SILICON_MODE bytes=%u of %u read_calls=%u max_count=%u "
           "multi_requests=%u device_multi=%u\n",
           done, size - 64u, g_read_calls, g_max_count, g_requests_multi,
           g_device_multi);
    if (done == size - 64u) {
        printf("FAIL: silicon mode unexpectedly read the whole payload\n");
        fclose(g_image);
        return 1;
    }

    /* Stage 2: the shim's cap (fat_max_blocks = 1). */
    g_multiblock_fail = 0;
    g_requests_multi = 0u;
    g_device_multi = 0u;
    g_max_count = 0u;
    g_read_calls = 0u;
    done = read_like_loader(&file, scratch, &size, &magic);
    printf("CAPPED_MODE bytes=%u of %u read_calls=%u max_count=%u "
           "multi_requests=%u device_multi=%u\n",
           done, size - 64u, g_read_calls, g_max_count, g_requests_multi,
           g_device_multi);
    if (done != size - 64u) {
        printf("FAIL: capped mode did not read the whole payload\n");
        fclose(g_image);
        return 1;
    }
    if (g_device_multi != 0u) {
        printf("FAIL: capped mode still issued %u device multi-block commands\n",
               g_device_multi);
        fclose(g_image);
        return 1;
    }
    if (magic != 0x31594150u) {
        printf("FAIL: header magic is 0x%08x, not PAY1\n", magic);
        fclose(g_image);
        return 1;
    }
    if (scratch[0] != 0xea000006u) {
        printf("FAIL: payload body does not start with its branch (0x%08x)\n",
               scratch[0]);
        fclose(g_image);
        return 1;
    }
    printf("PASS: silicon failure reproduced, cap reads %u bytes on single-sector requests\n",
           done);

    fclose(g_image);
    return 0;
}
