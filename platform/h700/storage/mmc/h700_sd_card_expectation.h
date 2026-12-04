/*
 * Board expectation contract for the read-only SD card profile.
 *
 * The CID side already compares identity fields; this module answers the CSD
 * question P3 asks: does the inserted card look like the card the board profile
 * was captured from (SDHC, block addressed, expected capacity)?
 *
 * The RG34XX numbers come from the read-only Linux inventory (a 14.5 GiB SDHC
 * medium, 30,375,936 sectors). They describe the captured test card, not every
 * card a user may insert, so the profile is a comparison input and never a
 * rejection performed by the driver itself.
 */
#ifndef H700_SD_CARD_EXPECTATION_H
#define H700_SD_CARD_EXPECTATION_H

#include <stdbool.h>
#include <stdint.h>

#include "sunxi_sd_csd.h"

struct h700_sd_card_expectation {
    bool require_sdhc;              /* CSD structure 1 and block addressing */
    bool require_exact_sector_count;
    uint64_t exact_sector_count;
    bool require_min_sector_count;
    uint64_t min_sector_count;
};

enum h700_sd_card_expectation_result {
    H700_SD_CARD_MATCH = 0,
    H700_SD_CARD_INVALID_ARGUMENT = -1,
    H700_SD_CARD_STRUCTURE_MISMATCH = -2,
    H700_SD_CARD_ADDRESSING_MISMATCH = -3,
    H700_SD_CARD_CAPACITY_MISMATCH = -4
};

/* Compares a parsed CSD against the expectation; first failure wins. */
enum h700_sd_card_expectation_result h700_sd_card_expectation_check(
    const struct sunxi_sd_csd_info *csd,
    const struct h700_sd_card_expectation *expected);

/* The profile captured from the RG34XX inventory (SDHC, 30,375,936 sectors). */
const struct h700_sd_card_expectation *h700_sd_card_expectation_rg34xx(void);

/*
 * The card measured in the device on 2026-12-04 from BL33 (SDHC, 62,333,952
 * sectors = 29.7 GiB, CID MID 0x03 / OID 0x5344 / "SC32G"). It is kept beside
 * the earlier capture instead of replacing it: the two describe two different
 * media, and overwriting one with the other would manufacture a false "match".
 */
const struct h700_sd_card_expectation *h700_sd_card_expectation_rg34xx_sc32g(void);

/* Stable diagnostic name. */
const char *h700_sd_card_expectation_result_name(
    enum h700_sd_card_expectation_result result);

#endif /* H700_SD_CARD_EXPECTATION_H */