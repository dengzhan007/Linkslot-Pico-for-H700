/*
 * P4 shim board backend (stage 1: SD identify only).
 *
 * This is the strong definition of h700_shim_platform_open() that the shim main
 * asks for. Stage 1 deliberately stops after identifying the card: it proves
 * the SD stack links inside the 32 KiB slot and prints the capacity, before any
 * GPT/FAT code is added on top. Returning non-zero keeps the shim's existing
 * "no source" path intact, so a failed identify can never jump anywhere.
 *
 * Timing uses CNTPCT at 24 MHz (measured 0x016e3600 on this unit). The shim
 * image runs with the MMU off, so every register access below is physical.
 */
#include <stdint.h>

#include "h700_shim_boot.h"
#include "h700_shim_layout.h"
#include "h700_shim_fat_source.h"
#include "h700_sunxi_mmc_block_device.h"
#include "h700_sunxi_mmc_fat.h"
#include "sunxi_h616_sdc0_pins.h"
#include "sunxi_h616_sdc0_platform.h"
#include "sunxi_sd_card_init.h"
#include "uart0_inherited.h"

#define H700_SHIM_SDC0_BASE 0x04020000u
#define H700_SHIM_CCU_BASE 0x03001000u
#define H700_SHIM_PIO_BASE 0x0300b000u
#define H700_SHIM_CNTFRQ_HZ 24000000u
#define H700_SHIM_WINDOW_BASE 0x50000000u
#define H700_SHIM_WINDOW_BYTES 0x00200000u
#define H700_SHIM_PAYLOAD_PATH "lk-payload.bin"

/*
 * Boot partition geometry lives in h700_shim_layout.h so the shim and the host
 * packer share one definition. It replaces GPT parsing: the parse plus its two
 * CRC32 passes cost more than the slot had left, and the GPT-based first
 * version actually selected "special" (LBA 73,728), which is not a FAT volume.
 */

static struct h700_shim_fat_volume g_volume;
static struct h700_shim_fat_source g_source;

/*
 * Pass-through reader for the mount, with the request recorded. The mount keeps
 * its boot sector in a local array, so this is also the cheapest way to see
 * whether the read itself failed or the BPB was rejected. Bytes are emitted
 * after the read completes so the log order matches the call order.
 */
static uint32_t sd_fat_read_logged(void *context, uint32_t lba,
                                   uint32_t count, void *buffer);


static void sd_puts(const char *text)
{
    while (*text != '\0') {
        if (h700_uart0_putc_inherited((uint8_t)*text) != 0)
            return;
        ++text;
    }
}

static void sd_put_u32(uint32_t value)
{
    static const char hex[] = "0123456789abcdef";
    char line[11];
    int index;

    line[0] = '0';
    line[1] = 'x';
    for (index = 0; index < 8; ++index)
        line[2 + index] = hex[(value >> (28 - 4 * index)) & 0xfu];
    line[10] = '\0';
    sd_puts(line);
}

/*
 * The SD, CCU and PIO stacks all address their registers as offsets from a
 * per-block base. The first silicon run proved why that matters: passing an
 * absolute reader with context 0 made the APB1 clock write land on physical
 * 0x520, the read-back never matched, and the shim stopped at
 * H700_SHIM_SD_PIO_CLOCK_FAIL. Each block therefore carries its own base.
 */
struct sd_block_base {
    uint32_t base;
};

static struct sd_block_base g_mmc_base = { H700_SHIM_SDC0_BASE };
static struct sd_block_base g_ccu_base = { H700_SHIM_CCU_BASE };
static struct sd_block_base g_pio_base = { H700_SHIM_PIO_BASE };

static uint32_t sd_block_read32(void *context, uint32_t offset)
{
    const struct sd_block_base *block = (const struct sd_block_base *)context;

    return *(volatile uint32_t *)(uintptr_t)(block->base + offset);
}

static void sd_block_write32(void *context, uint32_t offset, uint32_t value)
{
    const struct sd_block_base *block = (const struct sd_block_base *)context;

    *(volatile uint32_t *)(uintptr_t)(block->base + offset) = value;
}

/*
 * Time base.
 *
 * The first silicon runs of the SD stage never returned from identify, and the
 * reason is structural: every wait loop polls time_ms() and every poll calls
 * delay_us(), so a counter that does not advance turns a timeout into an
 * infinite loop. The shim therefore owns a tick that always increases:
 * delay_us() advances it, and time_ms() reports it. Identify timing does not
 * need wall-clock accuracy, but it does need every loop to terminate.
 */
static volatile uint32_t g_shim_ms_tick;

static uint32_t sd_cntpct_low(void)
{
    uint32_t low;
    uint32_t high;

    __asm__ volatile("mrrc p15, 0, %0, %1, c14" : "=r"(low), "=r"(high));
    return low;
}

static uint64_t sd_time_ms(void *context)
{
    (void)context;
    return (uint64_t)g_shim_ms_tick;
}

static void sd_delay_us(void *context, uint32_t microseconds)
{
    volatile uint32_t index;
    uint32_t loops = microseconds * 12u + 12u;

    (void)context;
    for (index = 0u; index < loops; ++index)
        __asm__ volatile("nop");
    g_shim_ms_tick += (microseconds + 999u) / 1000u;
}

static void sd_barrier(void *context)
{
    (void)context;
    __asm__ volatile("dsb sy" ::: "memory");
}

static void sd_emit(void *context, const char *tag, uint32_t value)
{
    (void)context;
    sd_puts(tag);
    sd_puts("=");
    sd_put_u32(value);
    sd_puts("\n");
}

static uint32_t sd_fat_read_logged(void *context, uint32_t lba,
                                   uint32_t count, void *buffer)
{
    /* The reader's first parameter is void *, so no cast is needed here. */
    uint32_t got = h700_sunxi_mmc_fat_read(context, lba, count, buffer);

    sd_emit(0, "SHIM_MRD_LBA", lba);
    sd_emit(0, "SHIM_MRD_CNT", count);
    sd_emit(0, "SHIM_MRD_ALIGN", (uint32_t)((uintptr_t)buffer & 3u));
    sd_emit(0, "SHIM_MRD_GOT", got);
    /* Dump what the caller will parse. If these words differ from the VBR we
     * read ourselves, the problem is the copy path, not the BPB checks. */
    if (got == 1u && count == 1u) {
        const uint32_t *w = (const uint32_t *)buffer;

        sd_emit(0, "SHIM_MRD_W0", w[0]);
        sd_emit(0, "SHIM_MRD_W1", w[1]);
        sd_emit(0, "SHIM_MRD_W2", w[2]);
        sd_emit(0, "SHIM_MRD_W3", w[3]);
        sd_emit(0, "SHIM_MRD_W4", w[4]);
        sd_emit(0, "SHIM_MRD_W5", w[5]);
        sd_emit(0, "SHIM_MRD_W6", w[6]);
        sd_emit(0, "SHIM_MRD_W7", w[7]);
        sd_emit(0, "SHIM_MRD_W8", w[8]);
        sd_emit(0, "SHIM_MRD_W9", w[9]);
        sd_emit(0, "SHIM_MRD_W10", w[10]);
        sd_emit(0, "SHIM_MRD_W11", w[11]);
        /* Recompute the BPB arithmetic from the same bytes the parser gets.
         * If these disagree with the reject code, the parser is not looking at
         * this buffer at all. */
        {
            const uint8_t *v = (const uint8_t *)buffer;
            uint32_t bps = (uint32_t)v[11] | ((uint32_t)v[12] << 8);
            uint32_t spc = v[13];
            uint32_t rsvd = (uint32_t)v[14] | ((uint32_t)v[15] << 8);
            uint32_t nfats = v[16];
            uint32_t root_ents = (uint32_t)v[17] | ((uint32_t)v[18] << 8);
            uint32_t tot16 = (uint32_t)v[19] | ((uint32_t)v[20] << 8);
            uint32_t fatsz16 = (uint32_t)v[22] | ((uint32_t)v[23] << 8);
            uint32_t tot32 = (uint32_t)v[32] | ((uint32_t)v[33] << 8) |
                             ((uint32_t)v[34] << 16) | ((uint32_t)v[35] << 24);
            uint32_t fatsz32 = (uint32_t)v[36] | ((uint32_t)v[37] << 8) |
                               ((uint32_t)v[38] << 16) | ((uint32_t)v[39] << 24);
            uint32_t total = tot16 ? tot16 : tot32;
            uint32_t fatsz = fatsz16 ? fatsz16 : fatsz32;
            uint32_t root_dir_secs = (root_ents * 32u + (bps - 1u)) / bps;
            uint32_t first = rsvd + nfats * fatsz + root_dir_secs;

            sd_emit(0, "SHIM_CALC_BPS", bps);
            sd_emit(0, "SHIM_CALC_SPC", spc);
            sd_emit(0, "SHIM_CALC_FATSZ", fatsz);
            sd_emit(0, "SHIM_CALC_FIRST", first);
            sd_emit(0, "SHIM_CALC_TOTAL", total);
            sd_emit(0, "SHIM_CALC_CLUS",
                    (total > first && spc != 0u) ? (total - first) / spc : 0u);
        }
    }
    return got;
}

int h700_shim_platform_open(struct h700_shim_window *window,
                            struct h700_shim_source *source)
{
    struct sunxi_mmc_io mmc_io;
    struct sunxi_h616_ccu_io ccu_io;
    struct sunxi_h616_pio_io pio_io;
    struct sunxi_h616_sdc0_platform platform;
    struct sunxi_sd_init_host host;
    struct sunxi_sd_card_info card;
    struct h700_sunxi_mmc_block_device device;
    struct h700_block_reader reader;
    struct h700_sunxi_mmc_block_timeouts timeouts = { 500u, 500u, 2000u, 500u };

    int result;

    (void)window;
    (void)source;

    mmc_io.context = &g_mmc_base;
    mmc_io.read32 = sd_block_read32;
    mmc_io.time_ms = sd_time_ms;
    mmc_io.delay_us = sd_delay_us;
    mmc_io.read_barrier = sd_barrier;
    mmc_io.write32 = sd_block_write32;
    ccu_io.context = &g_ccu_base;
    ccu_io.read32 = sd_block_read32;
    ccu_io.write32 = sd_block_write32;
    pio_io.context = &g_pio_base;
    pio_io.read32 = sd_block_read32;
    pio_io.write32 = sd_block_write32;

    platform.mmc_io = &mmc_io;
    platform.ccu.context = ccu_io.context;
    platform.ccu.read32 = ccu_io.read32;
    platform.ccu.write32 = ccu_io.write32;
    platform.osc24m_hz = 24000000u;
    platform.pll6_effective_hz = 0u;

    sd_puts("H700_SHIM_SD_BEGIN\n");
    sd_emit(0, "SHIM_SDC0_BASE", H700_SHIM_SDC0_BASE);
    /* A marker before every call: a hang inside a step is then distinguishable
     * from a hang between steps, without another boot. */
    sd_puts("H700_SHIM_SD_PIO_CLOCK\n");
    if (sunxi_h616_pio_enable_apb1_24m(&platform) != 0) {
        sd_puts("H700_SHIM_SD_PIO_CLOCK_FAIL\n");
        return -1;
    }
    sd_puts("H700_SHIM_SD_BUS\n");
    if (sunxi_h616_sdc0_enable_bus(&platform) != 0) {
        sd_puts("H700_SHIM_SD_BUS_FAIL\n");
        return -1;
    }
    sd_puts("H700_SHIM_SD_PINS\n");
    if (sunxi_h616_sdc0_configure_pins(&pio_io) != 0) {
        sd_puts("H700_SHIM_SD_PINS_FAIL\n");
        return -1;
    }
    sd_puts("H700_SHIM_SD_IDENTIFY\n");
    /* One line that says whether the architectural counter runs at all. The
     * tick above no longer depends on it, but the answer decides whether later
     * stages may use CNTPCT for real timing. */
    {
        uint32_t before = sd_cntpct_low();
        volatile uint32_t spin;
        for (spin = 0u; spin < 100000u; ++spin)
            __asm__ volatile("nop");
        sd_emit(0, "SHIM_CNT_MOVES", sd_cntpct_low() != before ? 1u : 0u);
    }

    host.io = &mmc_io;
    host.clock_context = &platform;
    host.set_clock_hz = sunxi_h616_sdc0_set_clock_hz;
    host.controller_reset_timeout_ms = 100u;
    host.command_timeout_ms = 500u;
    host.ocr_timeout_ms = 3000u;
    host.busy_timeout_ms = 2000u;
    host.clock_update_timeout_ms = 100u;

    result = (int)sunxi_sd_card_identify(&host, &card);
    sd_emit(0, "SHIM_SD_IDENTIFY", (uint32_t)result);
    if (result != 0) {
        sd_puts("H700_SHIM_SD_IDENTIFY_FAIL\n");
        return -1;
    }

    sd_emit(0, "SHIM_SD_SECTORS_HI", (uint32_t)(card.capacity.sector_count >> 32));
    sd_emit(0, "SHIM_SD_SECTORS_LO", (uint32_t)(card.capacity.sector_count));
    sd_puts("H700_SHIM_SD_IDENTIFIED\n");

    if (h700_sunxi_mmc_block_device_init(&device, &reader, &mmc_io, &card,
                                         &timeouts) != 0) {
        sd_puts("H700_SHIM_BLOCK_INIT_FAIL\n");
        return -1;
    }

    sd_emit(0, "SHIM_PART_LBA", H700_SHIM_BOOT_PARTITION_LBA);
    sd_emit(0, "SHIM_PART_SECTORS", H700_SHIM_BOOT_PARTITION_SECTORS);
    /* Read the VBR through the same path the mount will use and print what came
     * back, so a failed mount separates "the read failed" from "the BPB was
     * rejected". Buffer is a word array: SCTLR.A is set on this path. */
    {
        static uint32_t vbr_words[128];
        uint8_t *vbr = (uint8_t *)vbr_words;

        if (h700_sunxi_mmc_fat_read(&device, H700_SHIM_BOOT_PARTITION_LBA, 1u,
                                    vbr_words) == 1u) {
            sd_emit(0, "SHIM_VBR_W0", vbr_words[0]);
            sd_emit(0, "SHIM_VBR_BPS",
                    (uint32_t)(vbr[11] | ((uint32_t)vbr[12] << 8)));
            sd_emit(0, "SHIM_VBR_SPC", (uint32_t)vbr[13]);
            sd_emit(0, "SHIM_VBR_TOTAL32",
                    (uint32_t)vbr[32] | ((uint32_t)vbr[33] << 8) |
                    ((uint32_t)vbr[34] << 16) | ((uint32_t)vbr[35] << 24));
            sd_emit(0, "SHIM_VBR_SIG",
                    (uint32_t)(vbr[510] | ((uint32_t)vbr[511] << 8)));
        } else {
            sd_puts("H700_SHIM_VBR_READ_FAIL\n");
        }
    }

    result = h700_shim_fat_volume_mount_partition(&g_volume, sd_fat_read_logged,
                                                 &device,
                                                 H700_SHIM_BOOT_PARTITION_LBA,
                                                 H700_SHIM_BOOT_PARTITION_SECTORS);
    /* Stack headroom evidence: .stack sits above .bss and grows down, so a
     * small gap means a deep call corrupted globals (which is one way a mount
     * can return -1 with a perfectly valid VBR). */
    {
        extern char __bss_end[];
        uint32_t sp;

        __asm__ volatile("mov %0, sp" : "=r"(sp));
        sd_emit(0, "SHIM_BSS_END", (uint32_t)(uintptr_t)__bss_end);
        sd_emit(0, "SHIM_SP_NOW", sp);
    }
    sd_emit(0, "SHIM_MOUNT_RESULT", (uint32_t)result);
    /* Volume shape and a direct read of the root directory sector. If the read
     * returns the label entry, the directory walker is at fault; if it fails,
     * the block path is. */
    if (result == 0) {
        static uint32_t dir_words[128];

        sd_emit(0, "SHIM_IS_FAT32", (uint32_t)g_volume.volume.is_fat32);
        sd_emit(0, "SHIM_ROOT_CLUS", g_volume.volume.root_cluster);
        sd_emit(0, "SHIM_DATA_START", g_volume.volume.data_start);
        if (h700_sunxi_mmc_fat_read(&device, g_volume.volume.data_start, 1u,
                                    dir_words) == 1u) {
            sd_emit(0, "SHIM_DIR_W0", dir_words[0]);
            sd_emit(0, "SHIM_DIR_W1", dir_words[1]);
            sd_emit(0, "SHIM_DIR_W2", dir_words[2]);
        } else {
            sd_puts("H700_SHIM_DIR_READ_FAIL\n");
        }
    }
    /* Which check inside fat_ro refused it; 0 would mean accepted. */
    {
        extern int fat_ro_last_reject;
        extern int fat_ro_mount_attempts;

        sd_emit(0, "SHIM_MOUNT_REJECT", (uint32_t)fat_ro_last_reject);
        sd_emit(0, "SHIM_MOUNT_TRIES", (uint32_t)fat_ro_mount_attempts);
        {
            extern unsigned fat_ro_trace_total, fat_ro_trace_first;
            extern unsigned fat_ro_trace_spc, fat_ro_trace_clus;

            sd_emit(0, "SHIM_TRACE_TOTAL", (uint32_t)fat_ro_trace_total);
            sd_emit(0, "SHIM_TRACE_FIRST", (uint32_t)fat_ro_trace_first);
            sd_emit(0, "SHIM_TRACE_SPC", (uint32_t)fat_ro_trace_spc);
            sd_emit(0, "SHIM_TRACE_CLUS", (uint32_t)fat_ro_trace_clus);
        }
    }
    if (result != 0) {
        sd_puts("H700_SHIM_MOUNT_FAIL\n");
        return -1;
    }
    /*
     * Read-only evidence, all of it inside one boot:
     *   BLOCK0          - the FAT VBR actually read through CMD17
     *   BLOCK0_SIG      - 0x55AA, so a wrong LBA is visible immediately
     *   CAPSULE_CRC32   - the LBA16 capsule block (P3's known-byte check)
     * The buffer is a word array: the entry SCTLR has A=1, so a byte array
     * cast to a struct would raise an alignment fault on this path.
     */
    {
        static uint32_t block[128];

        if (h700_sunxi_mmc_fat_read(&device, H700_SHIM_BOOT_PARTITION_LBA, 1u,
                                    block) == 1u) {
            sd_emit(0, "SHIM_BLOCK0", block[0]);
            sd_emit(0, "SHIM_BLOCK0_SIG", block[127] >> 16);
        } else {
            sd_puts("H700_SHIM_BLOCK0_READ_FAIL\n");
        }

        if (h700_sunxi_mmc_fat_read(&device, 16u, 1u, block) == 1u) {
            sd_emit(0, "SHIM_CAPSULE_CRC32",
                    h700_shim_crc32(0u, block, 512u));
        } else {
            sd_puts("H700_SHIM_CAPSULE_READ_FAIL\n");
        }
    }

    if (h700_shim_fat_source_open(&g_source, &g_volume,
                                  H700_SHIM_PAYLOAD_PATH) != 0) {
        /* Say why the open failed and what the directory actually holds: a
         * name mismatch and a directory-walk failure look identical otherwise. */
        extern int fat_ro_open_rc;

        sd_emit(0, "SHIM_OPEN_RC", (uint32_t)fat_ro_open_rc);
        {
            extern unsigned fat_ro_raw_calls, fat_ro_raw_rc, fat_ro_raw_b0;
            extern unsigned fat_ro_dir_cluster, fat_ro_dir_root_left;
            extern unsigned fat_ro_dir_total_clus;

            sd_emit(0, "SHIM_RAW_CALLS", fat_ro_raw_calls);
            sd_emit(0, "SHIM_RAW_RC", fat_ro_raw_rc);
            sd_emit(0, "SHIM_RAW_B0", fat_ro_raw_b0);
            sd_emit(0, "SHIM_DIR_CLUSTER", fat_ro_dir_cluster);
            sd_emit(0, "SHIM_DIR_ROOTLEFT", fat_ro_dir_root_left);
            sd_emit(0, "SHIM_DIR_TOTALCLUS", fat_ro_dir_total_clus);
            sd_emit(0, "SHIM_SEC_PER_CLUS", (uint32_t)g_volume.volume.sec_per_clus);
            sd_emit(0, "SHIM_TOTAL_CLUS", (uint32_t)g_volume.volume.total_clusters);
            {
                extern int fat_ro_probe_next(fat_vol *, unsigned *, unsigned *);
                extern unsigned fat_ro_probe_mounted, fat_ro_probe_exfat;
                extern unsigned fat_ro_probe_first_clus;
                unsigned probe_b0 = 0u, probe_rc = 0u;
                int probe = fat_ro_probe_next(&g_volume.volume, &probe_b0, &probe_rc);

                sd_emit(0, "SHIM_PROBE_RC", (uint32_t)probe);
                sd_emit(0, "SHIM_PROBE_B0", probe_b0);
                sd_emit(0, "SHIM_PROBE_MOUNTED", fat_ro_probe_mounted);
                sd_emit(0, "SHIM_PROBE_EXFAT", fat_ro_probe_exfat);
                sd_emit(0, "SHIM_PROBE_CLUS", fat_ro_probe_first_clus);
            }
        }
        {
            fat_dir d;
            fat_dirent e;
            int shown = 0;

            if (fat_opendir(&g_volume.volume, "/", &d) == 0) {
                while (shown < 6 && fat_readdir(&d, &e)) {
                    sd_puts("SHIM_ENTRY=");
                    sd_puts(e.name);
                    sd_puts("\n");
                    sd_emit(0, "SHIM_ENTRY_SIZE", e.size);
                    shown++;
                }
            }
        }
        sd_puts("H700_SHIM_OPEN_FAIL\n");
        return -1;
    }

    /*
     * Header words of the payload, printed before the loader validates them, so
     * a mismatch is visible even when the loader refuses to jump.
     */
    sd_emit(0, "SHIM_FILE_BYTES", g_source.source.size(g_source.source.context));
    {
        static uint32_t header[16];

        if (g_source.source.read_at(g_source.source.context, 0u, header, 64u) == 0) {
            sd_emit(0, "SHIM_HDR_MAGIC", header[0]);
            sd_emit(0, "SHIM_HDR_LOAD", header[4]);
            sd_emit(0, "SHIM_HDR_LEN", header[5]);
            sd_emit(0, "SHIM_HDR_ENTRY", header[6]);
        } else {
            sd_puts("H700_SHIM_HDR_READ_FAIL\n");
        }
    }

    window->base = H700_SHIM_WINDOW_BASE;
    window->size = H700_SHIM_WINDOW_BYTES;
    window->destination = (uint8_t *)(uintptr_t)H700_SHIM_WINDOW_BASE;
    *source = g_source.source;
    sd_puts("H700_SHIM_SD_READY\n");
    return 0;
}