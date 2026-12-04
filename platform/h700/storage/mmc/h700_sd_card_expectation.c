/*
 * See h700_sd_card_expectation.h.
 */
#include "h700_sd_card_expectation.h"

#define H700_RG34XX_SECTOR_COUNT 30375936ull

#define H700_RG34XX_SC32G_SECTOR_COUNT 62333952ull

static const struct h700_sd_card_expectation g_rg34xx_sc32g = {
    true,
    true,
    H700_RG34XX_SC32G_SECTOR_COUNT,
    true,
    H700_RG34XX_SC32G_SECTOR_COUNT
};

static const struct h700_sd_card_expectation g_rg34xx = {
    true,
    true,
    H700_RG34XX_SECTOR_COUNT,
    true,
    H700_RG34XX_SECTOR_COUNT
};

enum h700_sd_card_expectation_result h700_sd_card_expectation_check(
    const struct sunxi_sd_csd_info *csd,
    const struct h700_sd_card_expectation *expected)
{
    if (csd == 0 || expected == 0)
        return H700_SD_CARD_INVALID_ARGUMENT;

    if (expected->require_sdhc) {
        if (csd->structure != 1u)
            return H700_SD_CARD_STRUCTURE_MISMATCH;
        if (!csd->block_addressed)
            return H700_SD_CARD_ADDRESSING_MISMATCH;
    }
    if (expected->require_exact_sector_count &&
        csd->sector_count != expected->exact_sector_count)
        return H700_SD_CARD_CAPACITY_MISMATCH;
    if (expected->require_min_sector_count &&
        csd->sector_count < expected->min_sector_count)
        return H700_SD_CARD_CAPACITY_MISMATCH;
    return H700_SD_CARD_MATCH;
}

const struct h700_sd_card_expectation *h700_sd_card_expectation_rg34xx(void)
{
    return &g_rg34xx;
}

const char *h700_sd_card_expectation_result_name(
    enum h700_sd_card_expectation_result result)
{
    switch (result) {
    case H700_SD_CARD_MATCH:
        return "match";
    case H700_SD_CARD_INVALID_ARGUMENT:
        return "invalid-argument";
    case H700_SD_CARD_STRUCTURE_MISMATCH:
        return "structure-mismatch";
    case H700_SD_CARD_ADDRESSING_MISMATCH:
        return "addressing-mismatch";
    case H700_SD_CARD_CAPACITY_MISMATCH:
        return "capacity-mismatch";
    }
    return "unknown";
}
const struct h700_sd_card_expectation *h700_sd_card_expectation_rg34xx_sc32g(void)
{
    return &g_rg34xx_sc32g;
}