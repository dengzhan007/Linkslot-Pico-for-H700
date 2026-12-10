/*
 * P4 shim board backend: SD identify, FAT32 mount, payload open.
 *
 * Runs with the MMU off (the start code clears SCTLR.M/C), so every register
 * access here is physical. The image shares one 32 KiB BL33 slot with its own
 * stack, so stack use is a first-class constraint: the FAT open path needs
 * about 1.2 KiB on top of everything the mount used, and the earlier 8 KiB
 * budget had only 1.1 KiB left, which is why the open corrupted globals. The
 * big directory buffers now live outside the stack and the remaining depth is
 * measured with a painted stack so a regression is visible immediately.
 */
#include <stdint.h>

#include "h700_shim_boot.h"
#include "h700_meter.h"
#include "h700_shim_layout.h"
#include "h700_shim_fat_source.h"
#include "h700_sunxi_mmc_block_device.h"
#include "h700_sunxi_mmc_fat.h"
#include "sunxi_h616_sdc0_pins.h"
#include "sunxi_h616_sdc0_platform.h"
#include "sunxi_mmc_module_clock.h"
#include "sunxi_mmc_regs.h"
#include "sunxi_sd_card_init.h"
#include "uart0_inherited.h"

#define H700_SHIM_SDC0_BASE 0x04020000u
#define H700_SHIM_CCU_BASE 0x03001000u
#define H700_SHIM_PIO_BASE 0x0300b000u
#define H700_SHIM_WINDOW_BASE 0x50000000u
#define H700_SHIM_WINDOW_BYTES 0x00200000u
#define H700_SHIM_PAYLOAD_PATH "lk-payload.bin"
#define H700_SHIM_PAINT 0xA5A5A5A5u
/* Finite CPU-iteration escape if CNTPCT stops after the initial probe.
 * This is not a wall-clock calibration or a 16-second deadline. */
#define H700_SHIM_CNTPCT_SPIN_LIMIT 65536u
/* Provisional abort threshold; not a silicon watchdog qualification. */
#define H700_SHIM_BOOT_BUDGET_SECONDS 14u

static struct h700_shim_fat_volume g_volume;
static struct h700_shim_fat_source g_source;

/* Captured by the assembly entry before UART diagnostics and BSS clear. */
static uint64_t g_entry_ticks;

void h700_shim_platform_set_entry_ticks(uint64_t ticks)
{
    g_entry_ticks = ticks;
}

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

static void sd_emit(void *context, const char *tag, uint32_t value)
{
    (void)context;
    sd_puts(tag);
    sd_puts("=");
    sd_put_u32(value);
    sd_puts("\n");
}

/*
 * Register access is per-block: the SD, CCU and PIO stacks all address their
 * registers as offsets from their own base, which the first silicon run proved
 * the hard way (an absolute reader made every CCU write land on 0x520).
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
 * Every wait loop polls time_ms() and every poll calls delay_us(), so the two
 * must agree on real time or a timeout fires too early (or never). The previous
 * version advanced one millisecond per 10 µs poll, which compressed a 500 ms
 * command timeout into about 5 ms of real time: two reads completed, the third
 * timed out, and the directory walk ended after two records.
 *
 * CNTPCT is preferred because it is real wall-clock; the earlier hang blamed on
 * it was actually the stub __aeabi_uldivmod returning zero for the 64-bit
 * division. That stub is now a real divider, so the counter is usable again. If
 * the counter does not advance, the fallback accumulates microseconds instead
 * of milliseconds.
 */
static volatile uint64_t g_fallback_us;
static uint32_t g_time_mode;   /* 1 = CNTPCT, 2 = software microseconds */
static uint32_t g_cntfrq_hz;
static uint32_t g_timer_valid;
static uint64_t g_deadline_last_ticks;
static uint32_t g_deadline_stagnant_reads;

static uint64_t sd_cntpct(void);

static int sd_deadline_expired(void *context)
{
    uint64_t now;
    uint64_t elapsed;

    (void)context;
    if (g_timer_valid == 0u || g_cntfrq_hz == 0u)
        return 1;
    now = sd_cntpct();
    if (now == g_deadline_last_ticks) {
        if (++g_deadline_stagnant_reads >= H700_SHIM_CNTPCT_SPIN_LIMIT) {
            g_timer_valid = 0u;
            return 1;
        }
    } else {
        g_deadline_last_ticks = now;
        g_deadline_stagnant_reads = 0u;
    }
    elapsed = now - g_entry_ticks;
    return elapsed >= (uint64_t)H700_SHIM_BOOT_BUDGET_SECONDS *
                      (uint64_t)g_cntfrq_hz;
}

int h700_shim_deadline_expired(void)
{
    return sd_deadline_expired(0);
}

static uint64_t sd_cntpct(void)
{
    uint32_t low;
    uint32_t high;

    __asm__ volatile("mrrc p15, 0, %0, %1, c14" : "=r"(low), "=r"(high));
    return ((uint64_t)high << 32) | (uint64_t)low;
}

static uint32_t sd_cntpct_low(void)
{
    return (uint32_t)sd_cntpct();
}

static uint32_t sd_cntfrq(void)
{
    uint32_t frequency;

    __asm__ volatile("mrc p15, 0, %0, c14, c0, 0" : "=r"(frequency));
    return frequency;
}

static uint64_t sd_ticks_to_us(uint64_t ticks)
{
    uint64_t whole;
    uint64_t remainder;

    if (g_cntfrq_hz == 0u)
        return 0u;
    whole = ticks / g_cntfrq_hz;
    remainder = ticks % g_cntfrq_hz;
    return whole * 1000000u +
           (remainder * 1000000u) / g_cntfrq_hz;
}

static void sd_time_init(void)
{
    uint64_t start = sd_cntpct();
    uint64_t current;
    volatile uint32_t spin;

    g_cntfrq_hz = sd_cntfrq();
    for (spin = 0u; spin < 200000u; ++spin)
        __asm__ volatile("nop");
    current = sd_cntpct();
    g_deadline_last_ticks = current;
    g_deadline_stagnant_reads = 0u;
    /* Reject zero, implausible and non-advancing architectural timer states.
     * The range is a sanity bound, not a substitute for H700 TRM evidence. */
    g_timer_valid = (g_cntfrq_hz >= 1000000u &&
                     g_cntfrq_hz <= 100000000u &&
                     current != start &&
                     current != g_entry_ticks) ? 1u : 0u;
    g_time_mode = g_timer_valid != 0u ? 1u : 2u;
    if (g_timer_valid == 0u)
        g_fallback_us = 0u;
}

static uint64_t sd_time_ms(void *context)
{
    (void)context;
    if (g_time_mode == 1u) {
        uint64_t ticks = sd_cntpct();
        return (ticks / g_cntfrq_hz) * 1000u +
               ((ticks % g_cntfrq_hz) * 1000u) / g_cntfrq_hz;
    }
    return (uint64_t)(g_fallback_us / 1000u);
}

static void sd_delay_us(void *context, uint32_t microseconds)
{
    (void)context;
    if (g_time_mode == 1u) {
        uint64_t start = sd_cntpct();
        uint64_t ticks = ((uint64_t)microseconds * g_cntfrq_hz +
                          999999u) / 1000000u;
        uint32_t spins;

        for (spins = 0u; spins < H700_SHIM_CNTPCT_SPIN_LIMIT; ++spins) {
            if ((sd_cntpct() - start) >= ticks)
                break;
        }
        if (spins == H700_SHIM_CNTPCT_SPIN_LIMIT) {
            /* Preserve the millisecond epoch when switching clocks. The
             * fallback is finite/progress-making, but not wall-clock
             * calibrated and cannot prove the 16-second watchdog budget. */
            g_fallback_us = sd_ticks_to_us(sd_cntpct());
            g_timer_valid = 0u;
            g_time_mode = 2u;
        }
    }
    if (g_time_mode != 1u) {
        volatile uint32_t index;
        uint32_t loops = microseconds * 12u + 12u;

        for (index = 0u; index < loops; ++index)
            __asm__ volatile("nop");
    }
    g_fallback_us += microseconds;
}

static void sd_barrier(void *context)
{
    (void)context;
    __asm__ volatile("dsb sy" ::: "memory");
}

/* Paint the unused part of the stack so the deepest use can be measured. */
static void stack_paint(void)
{
    extern char __bss_end[];
    uint32_t sp;
    uint32_t *p;
    uint32_t *stop;

    __asm__ volatile("mov %0, sp" : "=r"(sp));
    p = (uint32_t *)(uintptr_t)__bss_end;
    stop = (uint32_t *)(uintptr_t)(sp - 256u);
    while (p < stop)
        *p++ = H700_SHIM_PAINT;
}

static uint32_t stack_low_water(void)
{
    extern char __bss_end[];
    const uint32_t *p = (const uint32_t *)(uintptr_t)__bss_end;

    while (*p == H700_SHIM_PAINT)
        ++p;
    return (uint32_t)(uintptr_t)p;
}

/*
 * Read-path instrumentation. The loader's read_at is wrapped so a short read
 * reports the call index, the offset/length it asked for, what it got, and the
 * last sector command the adapter issued. Without those, a failure only says
 * "read-failed" and the next image has to guess.
 */
static uint32_t g_ra_calls;
static uint32_t g_io_lba;
static uint32_t g_io_count;
static uint32_t g_io_ok;
static uint32_t g_chain_from;
static uint32_t g_chain_to;
static uint32_t g_ex_got, g_ex_len, g_ex_clus, g_ex_inclus, g_ex_cbytes, g_ex_reason;
static uint32_t g_load_start;
static uint32_t g_load_bytes;
static uint32_t g_load_started;
static struct h700_meter g_meter;
static uint32_t g_crc_t0;

void h700_fat_read_exit_probe(uint32_t got, uint32_t len, uint32_t clus,
                              uint32_t inclus, uint32_t cbytes, uint32_t reason)
{
    g_ex_got = got;
    g_ex_len = len;
    g_ex_clus = clus;
    g_ex_inclus = inclus;
    g_ex_cbytes = cbytes;
    g_ex_reason = reason;
}

void h700_fat_chain_probe(uint32_t clus, uint32_t next)
{
    g_chain_from = clus;
    g_chain_to = next;
}

void h700_mmc_read_probe(uint32_t lba, uint32_t count, int ok)
{
    g_io_lba = lba;
    g_io_count = count;
    g_io_ok = (uint32_t)(ok != 0);
}
static int shim_counted_read_at(void *context, uint32_t offset, void *destination,
                                uint32_t length)
{
    uint32_t got;
    uint32_t t0;

    if (sd_deadline_expired(0) != 0)
        return -1;
    ++g_ra_calls;
    t0 = sd_cntpct_low();
    if (g_load_started == 0u) {
        g_load_started = 1u;
        g_load_start = t0;
        h700_meter_begin(&g_meter, t0);
    }
    got = fat_read((fat_file *)context, offset, destination, length);
    if (sd_deadline_expired(0) != 0)
        return -1;
    h700_meter_add_read(&g_meter, sd_cntpct_low() - t0);
    if (got == length) {
        g_load_bytes += got;
        h700_meter_add_bytes(&g_meter, got);
    }
    if (got != length) {
        sd_emit(0, "SHIM_RA_CALLS", g_ra_calls);
        sd_emit(0, "SHIM_RA_OFF", offset);
        sd_emit(0, "SHIM_RA_LEN", length);
        sd_emit(0, "SHIM_RA_GOT", got);
        sd_emit(0, "SHIM_IO_LBA", g_io_lba);
        sd_emit(0, "SHIM_IO_COUNT", g_io_count);
        sd_emit(0, "SHIM_IO_OK", g_io_ok);
        sd_emit(0, "SHIM_CHAIN_FROM", g_chain_from);
        sd_emit(0, "SHIM_CHAIN_TO", g_chain_to);
        sd_emit(0, "SHIM_EXIT_GOT", g_ex_got);
        sd_emit(0, "SHIM_EXIT_LEN", g_ex_len);
        sd_emit(0, "SHIM_EXIT_CLUS", g_ex_clus);
        sd_emit(0, "SHIM_EXIT_INCLUS", g_ex_inclus);
        sd_emit(0, "SHIM_EXIT_CBYTES", g_ex_cbytes);
        sd_emit(0, "SHIM_EXIT_REASON", g_ex_reason);
        /* Deepest point of the whole chain: if the FAT sector buffer or the
         * walker locals were overwritten, the watermark is what shows it. */
        sd_emit(0, "SHIM_RA_STACK_LOW", stack_low_water());
        return -1;
    }
    return 0;
}

void h700_shim_meter_crc_begin(void)
{
    g_crc_t0 = sd_cntpct_low();
}

void h700_shim_meter_crc_end(void)
{
    h700_meter_add_crc(&g_meter, sd_cntpct_low() - g_crc_t0);
}

int h700_shim_platform_open(struct h700_shim_window *window,
                            struct h700_shim_source *source)
{
    /* Everything the FAT volume points at must outlive this call: platform_open
     * returns before the loader reads the payload, and fat_vol keeps
     * v->ctx = &device. With these as locals the loader ran on a dead stack
     * frame: the FAT sector read still succeeded by luck, but the next cluster's
     * tail read failed with no sector command reaching the controller. */
    /* Only these four outlive the call: fat_vol keeps v->ctx = &device, and
     * device->host.io points at mmc_io. The rest are init-time only, so they
     * stay on the stack to keep the 32 KiB slot within budget. */
    static struct sunxi_mmc_io mmc_io;
    static struct sunxi_h616_ccu_io ccu_io;
    static struct sunxi_h616_pio_io pio_io;
    static struct h700_sunxi_mmc_block_device device;
    struct sunxi_h616_sdc0_platform platform;
    struct sunxi_sd_init_host host;
    struct sunxi_sd_card_info card;
    struct h700_block_reader reader;
    struct h700_sunxi_mmc_block_timeouts timeouts = { 500u, 500u, 2000u, 500u };
    int result;

    (void)window;
    (void)source;

    stack_paint();
    sd_time_init();
    sd_emit(0, "SHIM_TIME_MODE", g_time_mode);
    sd_emit(0, "SHIM_CNTFRQ_HZ", g_cntfrq_hz);
    sd_emit(0, "SHIM_TIMER_VALID", g_timer_valid);
    sd_emit(0, "SHIM_ENTRY_TO_OPEN_TICKS",
            (uint32_t)(sd_cntpct() - g_entry_ticks));
    if (sd_deadline_expired(0) != 0) {
        sd_puts("H700_SHIM_TIMER_INVALID_OR_DEADLINE\\n");
        return -1;
    }

    mmc_io.context = &g_mmc_base;
    mmc_io.read32 = sd_block_read32;
    mmc_io.time_ms = sd_time_ms;
    mmc_io.delay_us = sd_delay_us;
    mmc_io.read_barrier = sd_barrier;
    mmc_io.abort_requested = sd_deadline_expired;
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
    if (sunxi_h616_pio_enable_apb1_24m(&platform) != 0) {
        sd_puts("H700_SHIM_SD_PIO_CLOCK_FAIL\n");
        return -1;
    }
    if (sd_deadline_expired(0) != 0)
        return -1;
    if (sunxi_h616_sdc0_enable_bus(&platform) != 0) {
        sd_puts("H700_SHIM_SD_BUS_FAIL\n");
        return -1;
    }
    if (sd_deadline_expired(0) != 0)
        return -1;
    if (sunxi_h616_sdc0_configure_pins(&pio_io) != 0) {
        sd_puts("H700_SHIM_SD_PINS_FAIL\n");
        return -1;
    }
    if (sd_deadline_expired(0) != 0)
        return -1;

    host.io = &mmc_io;
    host.clock_context = &platform;
    host.set_clock_hz = sunxi_h616_sdc0_set_clock_hz;
    host.controller_reset_timeout_ms = 100u;
    host.command_timeout_ms = 500u;
    host.ocr_timeout_ms = 3000u;
    host.busy_timeout_ms = 2000u;
    host.clock_update_timeout_ms = 100u;

    {
        uint32_t before = sd_cntpct_low();
        volatile uint32_t spin;

        for (spin = 0u; spin < 100000u; ++spin)
            __asm__ volatile("nop");
        if (sd_cntpct_low() == before) { /* time base check, value not printed */ }
    }
    result = (int)sunxi_sd_card_identify(&host, &card);
    if (sd_deadline_expired(0) != 0)
        return -1;
    sd_emit(0, "SHIM_SD_IDENTIFY", (uint32_t)result);
    if (result != 0) {
        sd_puts("H700_SHIM_SD_IDENTIFY_FAIL\n");
        return -1;
    }
    sd_emit(0, "SHIM_SD_SECTORS_LO", (uint32_t)card.capacity.sector_count);
    sd_puts("H700_SHIM_SD_IDENTIFIED\n");
    /*
     * Identification leaves the controller at 400 kHz. A 512-byte sector then
     * costs about 10 ms, which puts the 4 MB load budget out of reach, so raise
     * the card clock before any bulk read.
     */
    /*
     * Identification leaves the controller at 400 kHz. Raise the card clock to
     * 24 MHz (the HOSC itself, divider 0) before any bulk read. Done here, not
     * through sunxi_h616_sdc0_set_clock_hz(), because that entry point is
     * shared with the identification-only link whose 32 KiB slot is full.
     */
    {
        struct sunxi_mmc_module_clock_config module_clock;
        uint32_t clkcr;
        int clock_result = -1;

        if (sunxi_mmc_calculate_module_clock(24000000u, platform.osc24m_hz,
                                             platform.pll6_effective_hz,
                                             &module_clock) ==
                SUNXI_MMC_MODULE_CLOCK_OK &&
            sunxi_mmc_set_output_clock(&mmc_io, false, true, 100u) ==
                SUNXI_MMC_CLOCK_OK && sd_deadline_expired(0) == 0) {
            ccu_io.write32(ccu_io.context, SUNXI_CCU_MMC0_CLK_CFG,
                           module_clock.register_value);
            clkcr = mmc_io.read32(mmc_io.context, SUNXI_MMC_REG_CLKCR);
            clkcr &= ~SUNXI_MMC_CLKCR_DIVIDER_MASK;
            mmc_io.write32(mmc_io.context, SUNXI_MMC_REG_CLKCR, clkcr);
            if (sunxi_mmc_set_output_clock(&mmc_io, true, true, 100u) ==
                    SUNXI_MMC_CLOCK_OK && sd_deadline_expired(0) == 0)
                clock_result = 0;
        }
        sd_emit(0, "SHIM_SD_DATA_CLOCK", (uint32_t)clock_result);
#if !SHIM_MINIMAL_BL33
        /* Read the CCU divider back as well: CLKCR only proves the controller
         * side of the tree, not what the module clock actually selects. */
        sd_emit(0, "SHIM_CCU_MMC0_CFG",
                ccu_io.read32(ccu_io.context, SUNXI_CCU_MMC0_CLK_CFG));
#endif
#if !SHIM_MINIMAL_BL33
        /* CPUX source and divider, from the sun50iw9 CCU layout:
         *   0x000 pll1_cfg   EN b31, P b[17:16], N b[15:8]
         *   0x500 cpu_axi    MUX b[25:24] (0=OSC24M, 3=PLL_CPUX), AXI div b[1:0]
         * This is a read-only readback of documented fields. */
        {
            uint32_t pll1 = ccu_io.read32(ccu_io.context, 0x000u);
            uint32_t axi = ccu_io.read32(ccu_io.context, 0x500u);
            uint32_t n = (pll1 >> 8) & 0xffu;
            uint32_t p = (pll1 >> 16) & 0x3u;
            uint32_t mux = (axi >> 24) & 0x3u;
            uint32_t mhz = 0u;

            if (mux == 3u && p != 0u && n != 0u)
                mhz = (24u * n) / p;
            else if (mux == 0u)
                mhz = 24u;
            sd_emit(0, "SHIM_PLL1_CFG", pll1);
            sd_emit(0, "SHIM_CPU_AXI_CFG", axi);
            sd_emit(0, "SHIM_CPUX_MHZ", mhz);
        }
#endif
#if !SHIM_MINIMAL_BL33
        /* SCTLR tells whether the core is even running with caches and MMU on:
         * instruction fetch from DRAM with C/I clear is a plausible cause for
         * the measured ~2.3 M iterations/s. */
        {
            uint32_t sctlr;

            __asm__ volatile("mrc p15, 0, %0, c1, c0, 0" : "=r"(sctlr));
            sd_emit(0, "SHIM_SCTLR", sctlr);
            /* ARMv7-A allows SCTLR.I without an MMU; the D-cache does not.
             * Enabling I alone tests whether instruction fetch is the cost. */
            sctlr |= (1u << 12);
            __asm__ volatile("mcr p15, 0, %0, c1, c0, 0" ::
                             "r"(sctlr) : "memory");
            __asm__ volatile("isb" ::: "memory");
            __asm__ volatile("mrc p15, 0, %0, c1, c0, 0" : "=r"(sctlr));
            sd_emit(0, "SHIM_SCTLR_IC", sctlr);
        }
#endif
#if !SHIM_MINIMAL_BL33
        /* Fixed iteration count, small enough to keep the boot near a second
         * even on a very slow core. */
#ifndef SHIM_CPU_CAL_ITERS
#define SHIM_CPU_CAL_ITERS 1000000u
#endif
        /* CPU calibration, independent of the card: a fixed 32-bit add loop
         * timed with CNTPCT. P0 measured ~1.15 M iterations/s, which is far
         * below A53 expectations, so this separates "slow core" from "slow
         * SD transfer" before any further SD tuning. */
        {
            volatile uint32_t spin = 0u;
            uint32_t i;
            uint32_t t0 = sd_cntpct_low();

            for (i = 0u; i < SHIM_CPU_CAL_ITERS; ++i)
                spin = spin + 1u;
            sd_emit(0, "SHIM_CPU_CAL_CNT", sd_cntpct_low() - t0);
            (void)spin;
        }
#endif
        /* Readback: reveals whether the divider field really returned to /1
         * and whether the card clock stayed enabled after the update. */
        sd_emit(0, "SHIM_CLKCR_AFTER",
                mmc_io.read32(mmc_io.context, SUNXI_MMC_REG_CLKCR));
    }

    if (sd_deadline_expired(0) != 0)
        return -1;
    if (h700_sunxi_mmc_block_device_init(&device, &reader, &mmc_io, &card,
                                         &timeouts) != 0) {
        sd_puts("H700_SHIM_BLOCK_INIT_FAIL\n");
        return -1;
    }

    sd_emit(0, "SHIM_PART_LBA", H700_SHIM_BOOT_PARTITION_LBA);
    /* Only the CMD17 single-sector path has ever completed on this board; the
     * first multi-block read of the larger payload ended in read-failed. Stay on
     * the path the mount already proved. */
    /* CMD18 is an experimental configuration until it is qualified on
     * silicon: the default stays on the CMD17 path that is already proven on
     * the board. Build with -DSHIM_FAT_MULTIBLOCK_SECTORS=8 to opt in. */
#ifndef SHIM_FAT_MULTIBLOCK_SECTORS
#define SHIM_FAT_MULTIBLOCK_SECTORS 1u
#endif
    device.fat_max_blocks = SHIM_FAT_MULTIBLOCK_SECTORS;
    sd_emit(0, "SHIM_FAT_MAX_BLOCKS", device.fat_max_blocks);
    result = h700_shim_fat_volume_mount_partition(&g_volume,
                                                 h700_sunxi_mmc_fat_read,
                                                 &device,
                                                 H700_SHIM_BOOT_PARTITION_LBA,
                                                 H700_SHIM_BOOT_PARTITION_SECTORS);
    sd_emit(0, "SHIM_MOUNT_RESULT", (uint32_t)result);
    if (sd_deadline_expired(0) != 0)
        return -1;
    if (result != 0) {
        sd_puts("H700_SHIM_MOUNT_FAIL\n");
        return -1;
    }

    /*
     * Call fat_open directly before the wrapper: the wrapper turns every
     * failure into -1, which hides whether the lookup, the size check or the
     * directory walk is the one refusing.
     */
    {
        fat_file probe_file;
        int probe_rc;

        probe_file.size = 0u;
        probe_rc = fat_open(&g_volume.volume, H700_SHIM_PAYLOAD_PATH, &probe_file);
        sd_emit(0, "SHIM_RAW_OPEN", (uint32_t)probe_rc);
        sd_emit(0, "SHIM_RAW_SIZE", probe_rc == 0 ? probe_file.size : 0u);
        sd_emit(0, "SHIM_DATA_START", g_volume.volume.data_start);
        sd_emit(0, "SHIM_ROOT_CLUS", g_volume.volume.root_cluster);
    }
    if (sd_deadline_expired(0) != 0)
        return -1;

    if (h700_shim_fat_source_open(&g_source, &g_volume,
                                  H700_SHIM_PAYLOAD_PATH) != 0) {
        extern unsigned fat_ro_raw_calls;
        extern unsigned fat_ro_read_calls, fat_ro_read_fails, fat_ro_read_last_lba;
        extern unsigned fat_ro_dir_cluster, fat_ro_dir_root_left;
        extern unsigned fat_ro_dir_total_clus;

#if !SHIM_MINIMAL_BL33
        sd_emit(0, "SHIM_RAW_CALLS", fat_ro_raw_calls);
        sd_emit(0, "SHIM_IS_FAT32", (uint32_t)g_volume.volume.is_fat32);
        sd_emit(0, "SHIM_TOTAL_CLUS", (uint32_t)g_volume.volume.total_clusters);
        sd_emit(0, "SHIM_DIR_CLUSTER", fat_ro_dir_cluster);
        sd_emit(0, "SHIM_FAT_RD_CALLS", fat_ro_read_calls);
        sd_emit(0, "SHIM_FAT_RD_FAILS", fat_ro_read_fails);
        sd_emit(0, "SHIM_FAT_RD_LBA", fat_ro_read_last_lba);
#endif
        {
            fat_dir listing;
            fat_dirent entry;
            int shown = 0;

            if (fat_opendir(&g_volume.volume, "/", &listing) == 0) {
                while (shown < 3 && fat_readdir(&listing, &entry)) {
                    sd_puts("SHIM_ENTRY=");
                    sd_puts(entry.name);
                    sd_puts("\n");
                    sd_emit(0, "SHIM_ENTRY_SIZE", entry.size);
                    ++shown;
                }
            }
            sd_emit(0, "SHIM_ENTRIES", (uint32_t)shown);
        }
        sd_emit(0, "SHIM_STACK_LOW", stack_low_water());
        sd_puts("H700_SHIM_OPEN_FAIL\n");
        return -1;
    }

    if (sd_deadline_expired(0) != 0)
        return -1;

    /* Route the loader's reads through the instrumented wrapper. The open path
     * above is unchanged; only the loader's view is wrapped. */
    g_source.source.read_at = shim_counted_read_at;

    /* Independent re-read of the FAT entry for the payload's first cluster.
     * The loader stopped exactly at the end of the first 4 KiB cluster with the
     * FAT sector command reported OK, so the next question is what that sector
     * actually contains when read from here. */
    {
        static uint32_t fatsec[128];
        uint32_t first = g_source.file.first_clus;
        uint32_t byteoff = first * 4u;
        uint32_t sector = g_volume.volume.fat_start + byteoff / 512u;
        uint32_t index = (byteoff % 512u) / 4u;

        sd_emit(0, "SHIM_FAT_FIRST_CLUS", first);
        sd_emit(0, "SHIM_FAT_SECTOR", sector);
        if (h700_sunxi_mmc_fat_read(&device, sector, 1u, fatsec) == 1u) {
            sd_emit(0, "SHIM_FAT_ENTRY", fatsec[index]);
            sd_emit(0, "SHIM_FAT_ENTRY_NEXT", fatsec[index + 1u]);
        } else {
            sd_puts("H700_SHIM_FAT_ENTRY_READ_FAIL\n");
        }
    }

    /* Header words before the loader validates them, so a mismatch is visible
     * even when the loader refuses to jump. */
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
    sd_emit(0, "SHIM_STACK_LOW", stack_low_water());

    if (sd_deadline_expired(0) != 0)
        return -1;
    window->base = H700_SHIM_WINDOW_BASE;
    window->size = H700_SHIM_WINDOW_BYTES;
    window->destination = (uint8_t *)(uintptr_t)H700_SHIM_WINDOW_BASE;
    *source = g_source.source;
    sd_puts("H700_SHIM_SD_READY\n");
    return 0;
}

/*
 * Strong override of the loader's CRC observation hook: the two verdicts are
 * printed with both the computed and the on-disk value, so a mismatch is
 * visible even when the loader refuses to jump.
 */
void h700_shim_boot_observe(uint32_t kind, uint32_t computed, uint32_t expected)
{
    /* Split the load budget in two: the header verdict marks the end of the
     * header read plus header CRC, so the payload figure excludes it. */
    static uint32_t mark_hdr;

    if (kind == 1u) {
        sd_emit(0, "SHIM_CRC_HDR_CALC", computed);
        mark_hdr = g_load_started == 0u ? 0u : (sd_cntpct_low() - g_load_start);
        sd_emit(0, "SHIM_MARK_HDR_CNT", mark_hdr);
    } else if (kind == 2u) {
        sd_emit(0, "SHIM_CRC_PAY_CALC", computed);
        sd_emit(0, "SHIM_CRC_PAY_WANT", expected);
        /* Load budget: counters since the loader's first read, plus how many
         * bytes it took. FREQ is the fixed 24 MHz CNTFRQ, so it is not emitted. */
        {
            uint32_t now = sd_cntpct_low();
            uint32_t total = g_load_started == 0u ? 0u : (now - g_load_start);
            struct h700_meter_totals totals;

            sd_emit(0, "SHIM_LOAD_COUNTS", total);
            sd_emit(0, "SHIM_LOAD_BYTES", g_load_bytes);
            sd_emit(0, "SHIM_MARK_PAY_CNT",
                    g_load_started == 0u ? 0u : (total - mark_hdr));
            /* Split the budget: card reads, CRC, and the loader's own
             * bookkeeping. The three must add up to the whole interval. */
            if (h700_meter_finish(&g_meter, now, &totals) == 0) {
                sd_emit(0, "SHIM_LOAD_TOTAL_CNT", totals.total_counts);
                sd_emit(0, "SHIM_LOAD_READ_CNT", totals.read_counts);
                sd_emit(0, "SHIM_LOAD_CRC_CNT", totals.crc_counts);
                sd_emit(0, "SHIM_LOAD_OTHER_CNT", totals.other_counts);
                sd_emit(0, "SHIM_LOAD_SECTORS", totals.sectors);
            } else {
                sd_emit(0, "SHIM_LOAD_METER_ERR", 1u);
            }
        }
    }
}