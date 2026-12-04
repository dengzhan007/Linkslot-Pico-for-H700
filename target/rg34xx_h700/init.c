#include "../../platform/h700/arch/h700_p2_coherence.h"
#include "../../platform/h700/arch/h700_p2_mmu.h"
#include "../../platform/h700/arch/h700_p2_mmu_cache.h"
#include "../../platform/h700/storage/mmc/h700_p3_sd_probe.h"

#if (defined(H700_P3_SD_IDENTIFY_ENABLE) && H700_P3_SD_IDENTIFY_ENABLE) && \
    !(defined(H700_P2_MMU_ENABLE) && H700_P2_MMU_ENABLE)
#error "H700_P3_SD_IDENTIFY_ENABLE requires H700_P2_MMU_ENABLE: SDC0 0x04020000 is only mapped by the reviewed section table"
#endif
#include "../../platform/h700/power/h700_rg34xx_power_led.h"
#include "../../platform/h700/runtime/lk_heap_service.h"

/* LK ABI declarations; keep this board file freestanding in host compile checks. */
extern int _dputs(const char *str);
extern void platform_halt(void);

#if defined(H700_WDT_P0_ENABLE) && H700_WDT_P0_ENABLE
#include "../../platform/h700/power/h700_watchdog_p0.h"
#ifndef H700_WDT_P0_FEED_COUNT
#error "H700_WDT_P0_FEED_COUNT must be set for the opt-in P0 path"
#endif
#ifndef H700_WDT_P0_DELAY_ITERATIONS
#error "H700_WDT_P0_DELAY_ITERATIONS must be set for the opt-in P0 path"
#endif
/* Upper bound is a sanity cap, not a design constraint: the sequence is
 * allowed to run long enough to straddle the capsule window, which needs
 * dozens of steps when one step is deliberately kept short. */
#if H700_WDT_P0_FEED_COUNT < 1 || H700_WDT_P0_FEED_COUNT > 64
#error "H700_WDT_P0_FEED_COUNT must be between 1 and 64"
#endif
#if H700_WDT_P0_DELAY_ITERATIONS < 1 || H700_WDT_P0_DELAY_ITERATIONS > 999999999
#error "H700_WDT_P0_DELAY_ITERATIONS must be between 1 and 999999999"
#endif

/* UART heartbeat is separate from the WDT-only restart primitive. */
static void h700_wdt_p0_emit_heartbeat(uint32_t sequence)
{
    /*
     * Keep this pre-runtime path scalar-only. A normal local-array string
     * initializer was vectorized into NEON loads/stores, but BL33 minimal mode
     * has not qualified CP10/CP11 access yet. Volatile byte accesses prevent
     * the compiler from introducing a VFP/NEON dependency here.
     */
    static const volatile char prefix[] = "H700_WDT_HEARTBEAT=0x";
    static const volatile char hex[] = "0123456789abcdef";
    volatile char line[31];
    unsigned int i;

    for (i = 0u; i < 21u; ++i)
        line[i] = prefix[i];

    for (i = 0u; i < 8u; ++i) {
        unsigned int shift = (7u - i) * 4u;
        line[21u + i] = hex[(sequence >> shift) & 0x0fu];
    }

    line[29] = '\n';
    line[30] = '\0';
    (void)_dputs((const char *)line);
}

/* Finite CPU-only delay: iteration count is calibration input, not seconds. */
static void h700_wdt_p0_bounded_delay(uint32_t iterations)
{
    while (iterations != 0u) {
        __asm__ volatile("nop" ::: "memory");
        --iterations;
    }
}
#endif

/*
 * RG34XX H700 target lifecycle hooks.
 *
 * GammaOS LK kernel/main.c calls both hooks unconditionally:
 *   - target_early_init() before heap/timer initialization;
 *   - target_init() after platform_init() and before apps_init().
 *
 * The generic MTK target/init.c is excluded. The H700 arch MMU hook maps
 * the PIO peripheral window as device memory before target_early_init().
 * Physical PI12 MMIO stays disabled by default until BL33 APB1/PIO access is
 * qualified; a separate build may explicitly opt in after that review.
 * No MTK fastboot/eMMC services are imported or enabled.
 */

/*
 * Milestone A entry: bounded proof-of-entry plus a fixed, read-only diagnostic
 * set. This bypasses normal LK platform, heap, scheduler, timer and application
 * initialization and always ends in platform_halt().
 *
 * Why the diagnostic set stops where it does
 * ------------------------------------------
 * In the NORMAL LK boot, platform_init_mmu_mappings() would install four
 * identity sections (platform/h700/arch/h700_pio_mmu_mapping.c). It does NOT
 * run on this minimal path: kmain()'s H700_MINIMAL_BOOT branch calls
 * h700_minimal_boot() directly and never reaches arch_early_init(), so the MMU
 * stays off. Measured on 2026-12-03: SCTLR=0x30c00822 (M=0, C=0, I=0), i.e.
 * every access below is a plain physical address, not a translated one. The
 * windows listed are the ones the normal path maps; they are documented here
 * as the address contract, not as a claim that translation is active.
 *
 * Windows (normal-path mapping, 1 MiB sections):
 *
 *   0x40000000 .. 0x80000000   1 GiB DRAM, normal write-back
 *   0x03000000 .. 0x03100000   SYS_CFG / PIO / CCU / GIC / timer, Device/XN
 *   0x05000000 .. 0x05100000   UART0 aperture, Device/XN
 *   0x09000000 .. 0x09100000   CPUCFG cluster, Device/XN (read-only probe)
 *
 * Anything outside those three windows is unmapped, and a read there takes a
 * data abort that would destroy the very evidence this path exists to produce.
 * So the diagnostic set deliberately excludes the RTC block at 0x07000000:
 * GP14/GP15 (0x07000138 / 0x0700013c) and the retention word (0x070001f8) are
 * NOT reachable from BL33 on this build and must be read from booted Linux.
 *
 * Ordering rule: every register is announced before it is dereferenced, so if
 * one access hangs the bus and the watchdog resets the SoC, the last printed
 * line names the register responsible.
 */
#if defined(__arm__)
static unsigned int h700_diag_cpsr(void)
{
    unsigned int value;
    __asm__ volatile("mrs %0, cpsr" : "=r"(value));
    return value;
}

static unsigned int h700_diag_sp(void)
{
    unsigned int value;
    __asm__ volatile("mov %0, sp" : "=r"(value));
    return value;
}

static unsigned int h700_diag_read32(unsigned int address)
{
    return *(volatile unsigned int *)address;
}

/* Emit "<prefix>=0x%08x\n" without any libc dependency. */
static void h700_diag_emit(const char *prefix, unsigned int value)
{
    char line[48];
    int index = 0;
    int shift;

    while (index < 24 && prefix[index] != '\0') {
        line[index] = prefix[index];
        index++;
    }
    line[index++] = '=';
    line[index++] = '0';
    line[index++] = 'x';
    for (shift = 28; shift >= 0; shift -= 4) {
        unsigned int nibble = (value >> shift) & 0xfu;
        line[index++] = (char)(nibble < 10u ? (0x30u + nibble) : (0x57u + nibble));
    }
    line[index++] = '\n';
    line[index] = '\0';
    (void)_dputs(line);
}

#define H700_DIAG_READ(tag, address)                    \
    do {                                                \
        (void)_dputs(tag "?\n");                        \
        h700_diag_emit(tag, h700_diag_read32(address)); \
    } while (0)

/*
 * P1 isolated-scratch experiment (compile-time opt-in, hardware variant only).
 *
 * The window is 0x7f000000, i.e. the last 4 KiB below the top of the mapped
 * 1 GiB DRAM section. It is outside the active 32 KiB BL33 loader extent
 * [0x4a000000,0x4a008000) that holds this image's code, stack and BSS, and
 * outside the range the matched BL31 was observed to touch
 * ([0x48000000,0x49000000) in the first-ERET trace).
 *
 * What this does and does not establish: a matching read-back over a sustained
 * interval shows the window stays readable and retains the written pattern
 * while the BL33 path keeps running. It is NOT proof of exclusive ownership -
 * another bus master could write the same values, and a single boot is not a
 * repeatability result. Nothing here touches the loader extent, RTC/GP, CPUCFG
 * or any PSCI service.
 */
/*
 * P2 step 1: read-only system registers.
 *
 * SCTLR tells us whether the MMU (M) and caches (C/I) are on when BL33 runs and
 * therefore what BL31 left behind; CTR gives the data-cache line geometry that a
 * later bounded cache test inside the approved scratch window would need;
 * CNTFRQ reports whether the generic timer has a frequency programmed.
 *
 * Nothing here writes a system register, performs cache maintenance, or touches
 * memory. Values are printed raw; no bit-level conclusion is drawn from them.
 */
#if defined(H700_P2_SYSTEM_REG_ENABLE) && H700_P2_SYSTEM_REG_ENABLE
static unsigned int h700_p2_sctlr(void)
{
    unsigned int value;
    __asm__ volatile("mrc p15, 0, %0, c1, c0, 0" : "=r"(value));
    return value;
}

static unsigned int h700_p2_ctr(void)
{
    unsigned int value;
    __asm__ volatile("mrc p15, 0, %0, c0, c0, 1" : "=r"(value));
    return value;
}

static unsigned int h700_p2_cntfrq(void)
{
    unsigned int value;
    __asm__ volatile("mrc p15, 0, %0, c14, c0, 0" : "=r"(value));
    return value;
}
#endif /* H700_P2_SYSTEM_REG_ENABLE */

#if defined(H700_SCRATCH_TEST_ENABLE) && H700_SCRATCH_TEST_ENABLE
#define H700_SCRATCH_BASE 0x7f000000u
#define H700_SCRATCH_WORDS 1024u /* 4 KiB */

static unsigned int h700_scratch_pattern(unsigned int index)
{
    /* Address-derived, so an unchanged value cannot come from reading back
     * whatever happened to be there before the write. */
    return 0xa5a50000u | (index & 0xffffu);
}

static void h700_scratch_write(void)
{
    volatile unsigned int *base = (volatile unsigned int *)H700_SCRATCH_BASE;
    unsigned int index;

    for (index = 0u; index < H700_SCRATCH_WORDS; ++index)
        base[index] = h700_scratch_pattern(index);
}

static unsigned int h700_scratch_count_bad(void)
{
    volatile unsigned int *base = (volatile unsigned int *)H700_SCRATCH_BASE;
    unsigned int index;
    unsigned int bad = 0u;

    for (index = 0u; index < H700_SCRATCH_WORDS; ++index) {
        if (base[index] != h700_scratch_pattern(index))
            ++bad;
    }
    return bad;
}
#endif /* H700_SCRATCH_TEST_ENABLE */
#endif /* __arm__ */

#if defined(H700_P3_SD_IDENTIFY_ENABLE) && H700_P3_SD_IDENTIFY_ENABLE
/*
 * P3 step 1 register access.
 *
 * There is deliberately no timer here: the minimal path never initialised one,
 * and whether CNTPCT ticks in this state has not been observed. Timeouts are
 * therefore counted polls, not wall-clock milliseconds - they bound the wait
 * deterministically instead of pretending to measure it. A missing or unpowered
 * card ends at the identify stage after that bounded count rather than hanging.
 */
static unsigned int h700_p3_io_counter;

static unsigned int h700_p3_io_read32(void *context, uint32_t address)
{
    (void)context;
    return *(volatile unsigned int *)address;
}

static void h700_p3_io_write32(void *context, uint32_t address, uint32_t value)
{
    (void)context;
    *(volatile unsigned int *)address = value;
}

static uint64_t h700_p3_io_time_ms(void *context)
{
    (void)context;
    return (uint64_t)(++h700_p3_io_counter);
}

static void h700_p3_io_delay_us(void *context, uint32_t microseconds)
{
    (void)context;
    h700_p3_io_counter += (microseconds / 1000u) + 1u;
}

static void h700_p3_io_barrier(void *context)
{
    (void)context;
    __asm__ volatile("dsb sy" ::: "memory");
}

static void h700_p3_io_emit(void *context, const char *tag, uint32_t value)
{
    (void)context;
    h700_diag_emit(tag, value);
}

static void h700_p3_io_puts(void *context, const char *text)
{
    (void)context;
    (void)_dputs(text);
}
#endif /* H700_P3_SD_IDENTIFY_ENABLE */

void h700_minimal_boot(void)
{
#if defined(H700_RG34XX_PI12_EARLY_ACCESS_ENABLE) && H700_RG34XX_PI12_EARLY_ACCESS_ENABLE
    /* Optional visible proof-of-entry: active-high PI12 power LED on.
     * This path is compile-time disabled by default and is not hardware-approved. */
    (void)h700_rg34xx_power_led_early_init();
#endif
    /* Must stay the first bytes BL33 emits: earlier captures stay comparable
     * only while this prefix is unchanged. */
    (void)_dputs("H700_MINIMAL_LK_ENTRY\n");

#if defined(__arm__)
    (void)_dputs("H700_DIAG_BEGIN\n");
    h700_diag_emit("DIAG_CPSR", h700_diag_cpsr());
    h700_diag_emit("DIAG_SP", h700_diag_sp());

    /* Watchdog: the capsule arms it before handoff and nothing on this path
     * feeds it, which is what restarts the SoC into stock BOOT0 afterwards.
     * Reading it from BL33 shows whether that arming is still visible here. */
    H700_DIAG_READ("DIAG_WDT_CTRL", 0x030090b0u);
    H700_DIAG_READ("DIAG_WDT_CFG", 0x030090b4u);
    H700_DIAG_READ("DIAG_WDT_MODE", 0x030090b8u);

    /* DRAM sanity: the base word of the range, then the first word of this very
     * image, which must equal the first four bytes the loader copied in. */
    H700_DIAG_READ("DIAG_DRAM0", 0x40000000u);
    H700_DIAG_READ("DIAG_SELF0", 0x4a000000u);

    /*
     * P1 owner probe: are CPU1-CPU3 still held at reset when BL33 runs?
     *
     * These are raw CPUCFG words, printed without interpretation. Nothing here
     * writes CPUCFG, releases a core, starts a core, or calls a PSCI/SMC path;
     * the AFFINITY_INFO implementation in this monitor has side effects, so the
     * register file is read directly instead of through that callable service.
     * If the capture stops after an announce line, that register read is the
     * cause and the address is named by the last line.
     */
    H700_DIAG_READ("DIAG_CPUCFG0", 0x09010000u);
    H700_DIAG_READ("DIAG_CPUCFG40", 0x09010040u);
    H700_DIAG_READ("DIAG_CPUCFG60", 0x09010060u);
    H700_DIAG_READ("DIAG_CPUCFG64", 0x09010064u);
    H700_DIAG_READ("DIAG_CPUCFG68", 0x09010068u);
    H700_DIAG_READ("DIAG_CPUCFG6C", 0x0901006cu);

    /* GIC distributor: already inside the mapped SoC section, so this needs no
     * new mapping. Read-only; it tells whether the distributor is initialized
     * before BL33, which gates the Milestone B GIC work. */
    H700_DIAG_READ("DIAG_GICD_CTLR", 0x03021000u);
    H700_DIAG_READ("DIAG_GICD_TYPER", 0x03021004u);

#if defined(H700_P2_SYSTEM_REG_ENABLE) && H700_P2_SYSTEM_REG_ENABLE
    /* Read-only CP15 reads: no MMIO, no writes, no cache maintenance. */
    (void)_dputs("DIAG_SCTLR?\n");
    h700_diag_emit("DIAG_SCTLR", h700_p2_sctlr());
    (void)_dputs("DIAG_CTR?\n");
    h700_diag_emit("DIAG_CTR", h700_p2_ctr());
    (void)_dputs("DIAG_CNTFRQ?\n");
    h700_diag_emit("DIAG_CNTFRQ", h700_p2_cntfrq());
#endif

#if defined(H700_P2_MMU_ENABLE) && H700_P2_MMU_ENABLE
    /*
     * P2 step 2: install the reviewed section map and enable MMU + caches.
     *
     * The table is built at H700_P2_MMU_TABLE_BASE, inside the isolated DRAM
     * window the P1 supplementary test exercised, never inside the 32 KiB
     * extent. Every step is announced first: if the machine faults or resets,
     * the last printed line names the step responsible.
     */
    {
        volatile unsigned int *table =
            (volatile unsigned int *)(H700_P2_MMU_TABLE_BASE);
        unsigned int after;

        (void)_dputs("H700_MMU_BEGIN\n");
        h700_p2_build_table((unsigned int *)table);
        h700_diag_emit("MMU_TABLE_DEV",
                       h700_p2_table_deviation_count((const unsigned int *)table));
        (void)_dputs("H700_MMU_ENABLE?\n");
        after = h700_p2_enable_mmu(H700_P2_MMU_TABLE_BASE);
        h700_diag_emit("DIAG_SCTLR_MMU", after);
        {
            /* Reuse the reviewed decision helper instead of re-deriving bits. */
            struct h700_p2_sctlr_state state;

            h700_p2_sctlr_decode(after, &state);
            (void)_dputs("DIAG_P2_BRANCH=");
            (void)_dputs(h700_p2_branch_name(h700_p2_branch_for(&state)));
            (void)_dputs("\n");
        }

        /* Identity mapping means the canary keeps its physical address; a
         * mismatch here would mean translation or cache behaviour is wrong. */
        *((volatile unsigned int *)(H700_P2_MMU_CANARY_BASE)) = 0x5a5a1234u;
        h700_diag_emit("MMU_CANARY",
                       *((volatile unsigned int *)(H700_P2_MMU_CANARY_BASE)));
        (void)_dputs("H700_MMU_END\n");
    }
#endif

#if defined(H700_P2_COHERENCE_ENABLE) && H700_P2_COHERENCE_ENABLE
    /*
     * P2 step 3: prove the scratch write reaches DRAM rather than only the cache.
     *
     * write -> clean each line to PoC -> invalidate each line -> re-read.
     * After the invalidate a read must come from DRAM, so a zero count means the
     * data really landed there. Everything stays inside the 4 KiB scratch window
     * at 0x7f000000; no other address is ever passed to a cache operation.
     */
    {
        struct h700_p2_cache_ops ops;

        ops.context = 0;
        ops.clean_line = h700_p2_cache_clean_line;
        ops.invalidate_line = h700_p2_cache_invalidate_line;
        ops.barrier = h700_p2_cache_barrier;

        (void)_dputs("H700_COHERENCE_BEGIN\n");
        h700_diag_emit("SCRATCH_COHERENT_BAD",
                       h700_p2_coherence_check((void *)0x7f000000u, 0x00001000u, &ops));
        (void)_dputs("H700_COHERENCE_END\n");
    }
#endif

#if defined(H700_P3_SD_IDENTIFY_ENABLE) && H700_P3_SD_IDENTIFY_ENABLE
    /*
     * P3 step 1: identify the card through SDC0 with read-only commands.
     *
     * Runs after the MMU block on purpose: SDC0 lives at 0x04020000, which the
     * reviewed section table maps as its own 1 MiB Device/XN section. Without
     * that mapping this access would fault. Card power, the regulator and the
     * CCU parent rates remain platform preconditions that nothing here
     * programs or verifies.
     */
    {
        struct h700_p3_sd_probe probe;
        enum h700_p3_sd_stage stage;

        /* Two markers that separate "never entered this block" from "entered,
         * then died on the first SDC0 access". Both are plain UART writes with
         * no MMIO, so they cannot be confused with a peripheral stall. */
        (void)_dputs("H700_P3_ENTRY\n");

        probe.io.context = 0;
        probe.io.read32 = h700_p3_io_read32;
        probe.io.write32 = h700_p3_io_write32;
        probe.io.time_ms = h700_p3_io_time_ms;
        probe.io.delay_us = h700_p3_io_delay_us;
        probe.io.read_barrier = h700_p3_io_barrier;
        probe.io.emit = h700_p3_io_emit;
        probe.io.puts = h700_p3_io_puts;
        probe.mmc_base = H700_P3_SDC0_BASE;
        probe.ccu_base = H700_P3_CCU_BASE;
        probe.pio_base = H700_P3_PIO_BASE;

        (void)_dputs("H700_P3_STRUCT_OK\n");

        stage = h700_p3_sd_probe_run(&probe);
        h700_diag_emit("DIAG_P3_SD_STAGE", (unsigned int)stage);
        (void)_dputs("DIAG_P3_SD_STAGE_NAME=");
        (void)_dputs(h700_p3_sd_stage_name(stage));
        (void)_dputs("\n");
    }
#endif

    /* Last on purpose: this is the only access here whose bus behaviour has
     * never been exercised from BL33. If a capture ends right after its
     * announce line, this read is the cause. */
    H700_DIAG_READ("DIAG_SYSCFG", 0x03000024u);

    (void)_dputs("H700_DIAG_END\n");

#if defined(H700_SCRATCH_TEST_ENABLE) && H700_SCRATCH_TEST_ENABLE
    (void)_dputs("H700_SCRATCH_BEGIN\n");
    h700_scratch_write();
    h700_diag_emit("SCRATCH_WRITE_BAD", h700_scratch_count_bad());
#endif
#else
    /* Host compile and link checks build this file too; there is no MMU
     * contract to honour off-target, so the diagnostic set is not emitted. */
    (void)_dputs("H700_DIAG_HOST_BUILD\n");
#endif

#if defined(H700_WDT_P0_ENABLE) && H700_WDT_P0_ENABLE
    {
        uint32_t sequence;

        /*
         * Ordering is the whole experiment, not an implementation detail.
         *
         * The 2026-12-02 run emitted heartbeat 1, then fed, then delayed for a
         * single bounded loop counted at >= 16.79 s, which is the capsule
         * window itself. The SoC reset inside that delay, so heartbeat 2 could
         * never appear and the capture could not distinguish "feed reloads the
         * timer" from "feed does nothing": both end in a ~16.7 s silence.
         *
         * So each iteration now feeds first and only then reports, and the
         * caller must size H700_WDT_P0_DELAY_ITERATIONS so that one step stays
         * well inside the window while the whole sequence spans beyond it.
         * Heartbeat N therefore means "feed N returned", and a full 1..N
         * sequence whose timestamps straddle the window is positive evidence
         * that the strobe reloads the timer. A sequence that stops early at
         * roughly one window after entry is the negative result.
         *
         * The first attempt at that resize still failed the same way: 150 M
         * iterations per step reset the SoC after exactly one heartbeat, which
         * bounds the real loop rate at <= 8.94 M iterations/s - the earlier
         * "44.7 M/s" was read off a lower bound and was simply too optimistic.
         * Budgeting from the measured upper bound gives 4 M iterations per step
         * (~0.45 s) and 48 steps (~21.6 s), so heartbeat 2..48 become reachable
         * and a sequence that breaks off around +16.7 s is unambiguously the
         * negative result rather than a mis-sized delay.
         */
        for (sequence = 1u; sequence <= (uint32_t)H700_WDT_P0_FEED_COUNT; ++sequence) {
            if (h700_watchdog_p0_restart_once() != 0) {
                (void)_dputs("H700_WDT_P0_FEED_ERROR\n");
                break;
            }
            h700_wdt_p0_emit_heartbeat(sequence);
            h700_wdt_p0_bounded_delay((uint32_t)H700_WDT_P0_DELAY_ITERATIONS);
        }
    }
#endif

#if defined(__arm__) && defined(H700_SCRATCH_TEST_ENABLE) && H700_SCRATCH_TEST_ENABLE
    /* Re-read after the heartbeat loop: the interval between the write and this
     * line is the sustained-retention interval the capture measures. */
    h700_diag_emit("SCRATCH_RECHECK_BAD", h700_scratch_count_bad());
    (void)_dputs("H700_SCRATCH_END\n");
#endif

    platform_halt();
}

void target_early_init(void)
{
#if defined(H700_RG34XX_PI12_EARLY_ACCESS_ENABLE) && H700_RG34XX_PI12_EARLY_ACCESS_ENABLE
    (void)h700_rg34xx_power_led_early_init();
#endif
}

void target_init(void)
{
#if defined(H700_RG34XX_PI12_EARLY_ACCESS_ENABLE) && H700_RG34XX_PI12_EARLY_ACCESS_ENABLE
    if (!h700_rg34xx_power_led_is_ready())
        (void)h700_rg34xx_power_led_early_init();
#endif

    /* The NAND-write bootstrap bypasses heap_init(); never qualify that path. */
#if !defined(ENABLE_NANDWRITE) || !(ENABLE_NANDWRITE)
    /* Normal pinned-LK path reaches target_init() after heap_init() and timer_init(). */
    h700_lk_heap_service_mark_target_init_complete();
#endif
}
