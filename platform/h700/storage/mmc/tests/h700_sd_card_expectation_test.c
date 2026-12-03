/*
 * Host regression for the SD card CSD expectation contract.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_sd_card_expectation.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 1; } \
} while (0)

static void set_bits(uint32_t response[4], uint32_t start, uint32_t count, uint32_t value)
{
    uint32_t index;
    for (index = 0u; index < count; ++index) {
        uint32_t bit = start + index;
        uint32_t word = 3u - (bit / 32u);
        uint32_t mask = 1u << (bit % 32u);
        if (((value >> index) & 1u) != 0u)
            response[word] |= mask;
        else
            response[word] &= ~mask;
    }
}

static struct sunxi_sd_csd_info parse_sdhc(uint32_t c_size, bool block_addressed)
{
    uint32_t response[4] = { 0u, 0u, 0u, 0u };
    struct sunxi_sd_csd_info info;

    set_bits(response, 126u, 2u, 1u);
    set_bits(response, 48u, 22u, c_size);
    if (sunxi_sd_csd_parse(response, block_addressed, &info) != SUNXI_SD_CSD_OK)
        memset(&info, 0, sizeof(info));
    return info;
}

int main(void)
{
    const struct h700_sd_card_expectation *profile = h700_sd_card_expectation_rg34xx();
    struct h700_sd_card_expectation relaxed;
    struct sunxi_sd_csd_info csd;

    csd = parse_sdhc(29663u, true);
    CHECK(csd.sector_count == 30375936ull, "synthetic SDHC capacity");
    CHECK(h700_sd_card_expectation_check(&csd, profile) == H700_SD_CARD_MATCH,
          "captured profile matches the inventory card");

    csd = parse_sdhc(29664u, true);
    CHECK(h700_sd_card_expectation_check(&csd, profile) == H700_SD_CARD_CAPACITY_MISMATCH,
          "one sector too many is rejected");

    /* The CSD parser already refuses structure 1 with byte addressing, so this
       case is built by hand to exercise the expectation check itself. */
    csd = parse_sdhc(29663u, true);
    csd.block_addressed = false;
    CHECK(h700_sd_card_expectation_check(&csd, profile) == H700_SD_CARD_ADDRESSING_MISMATCH,
          "byte-addressed card is rejected");

    memset(&relaxed, 0, sizeof(relaxed));
    csd = parse_sdhc(1000u, false);
    CHECK(h700_sd_card_expectation_check(&csd, &relaxed) == H700_SD_CARD_MATCH,
          "empty expectation matches anything");

    relaxed.require_min_sector_count = true;
    relaxed.min_sector_count = 30375936ull;
    csd = parse_sdhc(29663u, true);
    CHECK(h700_sd_card_expectation_check(&csd, &relaxed) == H700_SD_CARD_MATCH,
          "minimum capacity satisfied");

    relaxed.min_sector_count = 30375937ull;
    CHECK(h700_sd_card_expectation_check(&csd, &relaxed) == H700_SD_CARD_CAPACITY_MISMATCH,
          "minimum capacity not satisfied");

    relaxed.require_min_sector_count = false;
    relaxed.require_sdhc = true;
    csd.structure = 0u;
    CHECK(h700_sd_card_expectation_check(&csd, &relaxed) == H700_SD_CARD_STRUCTURE_MISMATCH,
          "SDSC structure is rejected by an SDHC profile");

    CHECK(h700_sd_card_expectation_check(0, profile) == H700_SD_CARD_INVALID_ARGUMENT,
          "NULL CSD rejected");
    CHECK(h700_sd_card_expectation_check(&csd, 0) == H700_SD_CARD_INVALID_ARGUMENT,
          "NULL expectation rejected");

    CHECK(strcmp(h700_sd_card_expectation_result_name(H700_SD_CARD_CAPACITY_MISMATCH),
                 "capacity-mismatch") == 0, "capacity name");
    CHECK(strcmp(h700_sd_card_expectation_result_name((enum h700_sd_card_expectation_result)99),
                 "unknown") == 0, "unknown name");

    printf("PASS: SD card CSD expectation\n");
    return 0;
}