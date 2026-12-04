#include "h700_p3_sd_probe.h"

#include "sunxi_h616_sdc0_pins.h"
#include "sunxi_h616_sdc0_platform.h"
#include "sunxi_mmc_regs.h"
#include "sunxi_sd_card_init.h"
#include "h700_sd_card_expectation.h"
#include "sunxi_sd_cid.h"
#include "sunxi_sd_csd.h"

struct adapter {
    const struct h700_p3_sd_probe *probe;
    uint32_t base;
};

static uint32_t adapter_read(void *context, uint32_t offset)
{
    const struct adapter *adapter = (const struct adapter *)context;
    return adapter->probe->io.read32(adapter->probe->io.context,
                                     adapter->base + offset);
}

static void adapter_write(void *context, uint32_t offset, uint32_t value)
{
    const struct adapter *adapter = (const struct adapter *)context;
    adapter->probe->io.write32(adapter->probe->io.context,
                               adapter->base + offset, value);
}

static uint64_t adapter_time_ms(void *context)
{
    const struct adapter *adapter = (const struct adapter *)context;
    return adapter->probe->io.time_ms(adapter->probe->io.context);
}

static void adapter_delay_us(void *context, uint32_t microseconds)
{
    const struct adapter *adapter = (const struct adapter *)context;
    adapter->probe->io.delay_us(adapter->probe->io.context, microseconds);
}

static void adapter_barrier(void *context)
{
    (void)context;
}

static void say(const struct h700_p3_sd_probe *probe, const char *text)
{
    if (probe->io.puts != 0)
        probe->io.puts(probe->io.context, text);
}

static void emit(const struct h700_p3_sd_probe *probe, const char *tag,
                 uint32_t value)
{
    if (probe->io.emit != 0)
        probe->io.emit(probe->io.context, tag, value);
}

static int io_complete(const struct h700_p3_sd_probe_io *io)
{
    return io->read32 != 0 && io->write32 != 0 && io->time_ms != 0 &&
           io->delay_us != 0 && io->read_barrier != 0;
}

enum h700_p3_sd_stage h700_p3_sd_probe_run(const struct h700_p3_sd_probe *probe)
{
    struct adapter mmc;
    struct adapter ccu;
    struct adapter pio;
    struct sunxi_mmc_io mmc_io;
    struct sunxi_h616_ccu_io ccu_io;
    struct sunxi_h616_pio_io pio_io;
    /*
     * Eight-byte aligned on purpose. The entry SCTLR has A=1 (alignment check),
     * so a compiler-emitted paired access to an unaligned multi-word struct is
     * an alignment fault, and this path installs no abort handler.
     */
    struct sunxi_h616_sdc0_platform platform __attribute__((aligned(8)));
    struct sunxi_sd_init_host host;
    struct sunxi_sd_card_info card;
    struct sunxi_sd_cid_info cid;
    unsigned int index;

    /*
     * Two markers inside the probe itself. They separate "the call never
     * arrived" from "the argument check failed" from "the first say() hung",
     * which the outer H700_P3_ENTRY / H700_P3_STRUCT_OK pair cannot do.
     */
    if (probe != 0 && probe->io.puts != 0)
        probe->io.puts(probe->io.context, "H700_P3_RUN_IN\n");

    if (probe == 0 || !io_complete(&probe->io))
        return H700_P3_SD_INVALID_ARGUMENT;

    if (probe->io.puts != 0)
        probe->io.puts(probe->io.context, "H700_P3_ARGS_OK\n");

    mmc.probe = probe;
    mmc.base = probe->mmc_base;
    ccu.probe = probe;
    ccu.base = probe->ccu_base;
    pio.probe = probe;
    pio.base = probe->pio_base;

    mmc_io.context = &mmc;
    mmc_io.read32 = adapter_read;
    mmc_io.write32 = adapter_write;
    mmc_io.time_ms = adapter_time_ms;
    mmc_io.delay_us = adapter_delay_us;
    mmc_io.read_barrier = adapter_barrier;

    ccu_io.context = &ccu;
    ccu_io.read32 = adapter_read;
    ccu_io.write32 = adapter_write;

    pio_io.context = &pio;
    pio_io.read32 = adapter_read;
    pio_io.write32 = adapter_write;

    /* Everything above is plain stores; if this marker is missing the fault is
     * in the adapter/io setup, not in the peripheral path. */
    probe->io.puts(probe->io.context, "H700_P3_SETUP1\n");

    platform.mmc_io = &mmc_io;
    /* Field-wise on purpose: a whole-struct copy of the 12-byte ccu_io can be
     * lowered to ldrd/strd, which is an alignment fault under SCTLR.A=1. */
    platform.ccu.context = ccu_io.context;
    platform.ccu.read32 = ccu_io.read32;
    platform.ccu.write32 = ccu_io.write32;
    platform.osc24m_hz = 24000000u;
    platform.pll6_effective_hz = 0u;

    /* Last marker before the first say(): the only code between this and
     * H700_P3_SD_BEGIN is the struct copies above and the call itself. */
    probe->io.puts(probe->io.context, "H700_P3_PRE_SAY\n");

    /* Announce first: a hang or reset leaves this as the last capture line. */
    say(probe, "H700_P3_SD_BEGIN\n");

    say(probe, "H700_P3_STAGE_PIO_CLOCK?\n");
    if (sunxi_h616_pio_enable_apb1_24m(&platform) != 0)
        return H700_P3_SD_PIO_CLOCK;

    say(probe, "H700_P3_STAGE_BUS?\n");
    if (sunxi_h616_sdc0_enable_bus(&platform) != 0)
        return H700_P3_SD_BUS_ENABLE;

    say(probe, "H700_P3_STAGE_PINS?\n");
    if (sunxi_h616_sdc0_configure_pins(&pio_io) != 0)
        return H700_P3_SD_PINS;

    /*
     * The card power rail is a platform precondition that this module cannot
     * verify: no regulator or GPIO is programmed here. If the card is unpowered
     * the identification simply times out and the stage line says so.
     */
    host.io = &mmc_io;
    host.clock_context = &platform;
    host.set_clock_hz = sunxi_h616_sdc0_set_clock_hz;
    host.controller_reset_timeout_ms = 100u;
    /*
     * 500 ms for the first command window. The 100 ms window is what the
     * snapshot showed: CMD0 was accepted and completed, but the done bit
     * arrived after the driver had already given up.
     */
    host.command_timeout_ms = 500u;
    /*
     * The snapshot showed RESP0 = 0x40ff8000 (READY=1, valid voltage window)
     * *after* the driver had already given up at 1000 ms: the card finishes
     * power-up just outside that window on this board. 3000 ms keeps the
     * poll bounded while covering a slow ramp.
     */
    host.ocr_timeout_ms = 3000u;
    host.busy_timeout_ms = 1000u;
    host.clock_update_timeout_ms = 100u;

    say(probe, "H700_P3_STAGE_IDENTIFY?\n");
    {
        int init_result = sunxi_sd_card_identify(&host, &card);

        if (init_result != SUNXI_SD_INIT_OK) {
            /*
             * The init module already distinguishes controller, command, OCR,
             * busy and CSD failures. Surface that code instead of collapsing
             * every failure to "identify", so the failing step can be named
             * without another blind bisect. Negative codes print as two's
             * complement: -2..-10 map to the enum in sunxi_sd_card_init.h.
             */
            emit(probe, "SD_CMD_FAILED", sunxi_sd_card_last_command());
            emit(probe, "SD_INIT_CODE", (unsigned int)init_result);

            /*
             * One boot should answer several questions at once, so the
             * controller and clock state are captured here rather than in a
             * follow-up image: is the card clock enabled and stable, is the
             * controller still command-inhibited, and what did the last
             * command leave in RINT/STATUS/RESP0.
             */
            emit(probe, "SD_CCU_CLK",
                 ccu_io.read32(ccu_io.context, SUNXI_CCU_MMC0_CLK_CFG));
            emit(probe, "SD_CLKCR",
                 mmc_io.read32(mmc_io.context, SUNXI_MMC_REG_CLKCR));
            emit(probe, "SD_GCTRL",
                 mmc_io.read32(mmc_io.context, SUNXI_MMC_REG_GCTRL));
            emit(probe, "SD_RINT",
                 mmc_io.read32(mmc_io.context, SUNXI_MMC_REG_RINT));
            emit(probe, "SD_STATUS",
                 mmc_io.read32(mmc_io.context, SUNXI_MMC_REG_STATUS));
            emit(probe, "SD_CMD",
                 mmc_io.read32(mmc_io.context, SUNXI_MMC_REG_CMD));
            emit(probe, "SD_RESP0",
                 mmc_io.read32(mmc_io.context, SUNXI_MMC_REG_RESP0));

            /*
             * Retry once. sunxi_sd_card_identify() resets the controller on
             * entry, so a success here means the first failure was residual
             * controller state or a too-short window - not a card that never
             * answers. Both attempts are reported, so a second failure is
             * evidence rather than a silent retry.
             */
            init_result = sunxi_sd_card_identify(&host, &card);
            emit(probe, "SD_RETRY_CODE", (unsigned int)init_result);
            if (init_result != SUNXI_SD_INIT_OK)
                return H700_P3_SD_IDENTIFY;
        }
    }

    for (index = 0u; index < 4u; ++index) {
        char tag[8] = { 'C', 'I', 'D', (char)('0' + index), 0, 0, 0, 0 };
        emit(probe, tag, card.cid[index]);
    }
    for (index = 0u; index < 4u; ++index) {
        char tag[8] = { 'C', 'S', 'D', (char)('0' + index), 0, 0, 0, 0 };
        emit(probe, tag, card.csd[index]);
    }
    emit(probe, "SD_RCA", card.rca);
    emit(probe, "SD_OCR", card.ocr);
    emit(probe, "SD_SECTORS_HI", (uint32_t)(card.capacity.sector_count >> 32));
    emit(probe, "SD_SECTORS_LO", (uint32_t)(card.capacity.sector_count));

    /* CRC7 is the P3 acceptance criterion: a decoded field without it is only
     * a plausible reading, so the stage fails closed when the check does. */
    if (sunxi_sd_cid_parse(card.cid, &cid) != SUNXI_SD_CID_OK)
        return H700_P3_SD_CID;

    emit(probe, "SD_CID_MID", cid.manufacturer_id);
    emit(probe, "SD_CID_OID", (uint32_t)cid.oem_id);
    say(probe, cid.product_name);
    say(probe, "\n");

    /*
     * Compare against both captured profiles. Two cards are documented: the
     * 14.5 GiB medium of the earlier Linux inventory and the 29.7 GiB card this
     * unit actually carries. Neither overwrites the other, so a mismatch is
     * reported as a mismatch instead of being hidden by a rewritten profile.
     */
    {
        struct sunxi_sd_csd_info csd_info;
        enum sunxi_sd_csd_result csd_result =
            sunxi_sd_csd_parse(card.csd, true, &csd_info);

        if (csd_result == SUNXI_SD_CSD_OK) {
            emit(probe, "SD_EXPECT_CAPTURE_14G",
                 (unsigned int)h700_sd_card_expectation_check(
                     &csd_info, h700_sd_card_expectation_rg34xx()));
            emit(probe, "SD_EXPECT_CARD_29G",
                 (unsigned int)h700_sd_card_expectation_check(
                     &csd_info, h700_sd_card_expectation_rg34xx_sc32g()));
        } else {
            emit(probe, "SD_CSD_PARSE_CODE", (unsigned int)csd_result);
        }
    }

    say(probe, "H700_P3_SD_END\n");
    return H700_P3_SD_OK;
}

const char *h700_p3_sd_stage_name(enum h700_p3_sd_stage stage)
{
    switch (stage) {
    case H700_P3_SD_OK:
        return "ok";
    case H700_P3_SD_INVALID_ARGUMENT:
        return "invalid-argument";
    case H700_P3_SD_PIO_CLOCK:
        return "pio-clock";
    case H700_P3_SD_BUS_ENABLE:
        return "bus-enable";
    case H700_P3_SD_PINS:
        return "pins";
    case H700_P3_SD_IDENTIFY:
        return "identify";
    case H700_P3_SD_CID:
        return "cid";
    }
    return "unknown";
}