/*
 * Host regression for the read-only SD CID decoder and identity contract.
 *
 * The two fixed vectors were produced by an independent bit model and their
 * CRC7 was checked against the SD command CRC7 check points (CMD0 frame
 * 40 00 00 00 00 -> 0x4A, CMD8 -> 0x43). No RG34XX card identity is used:
 * the card CID has never been captured, so these are synthetic vectors that
 * only validate bit positions, CRC7 and comparison semantics.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../sunxi_sd_cid.h"
#include "../sunxi_sd_csd.h"

#define CHECK(condition, message) do { \
    if (!(condition)) { \
        fprintf(stderr, "FAIL: %s (line %d)\n", message, __LINE__); \
        return 0; \
    } \
} while (0)

/* Independent byte-oriented CRC7: polynomial 0x09, init 0, MSB first. */
static uint8_t test_crc7(const uint8_t *bytes, size_t count)
{
    uint8_t crc = 0u;
    size_t index;
    unsigned bit;

    for (index = 0u; index < count; ++index) {
        for (bit = 0u; bit < 8u; ++bit) {
            uint8_t in = (uint8_t)((bytes[index] >> (7u - bit)) & 1u);
            uint8_t top = (uint8_t)((crc >> 6) & 1u);
            crc = (uint8_t)((crc << 1) & 0x7fu);
            if ((uint8_t)(top ^ in) != 0u)
                crc ^= 0x09u;
        }
    }
    return (uint8_t)(crc & 0x7fu);
}

static void pack_words(const uint8_t cid[16], uint32_t words[4])
{
    unsigned word;
    for (word = 0u; word < 4u; ++word) {
        unsigned base = word * 4u;
        words[word] = ((uint32_t)cid[base] << 24) |
                      ((uint32_t)cid[base + 1u] << 16) |
                      ((uint32_t)cid[base + 2u] << 8) |
                      (uint32_t)cid[base + 3u];
    }
}

static void refresh_crc(uint8_t cid[16])
{
    cid[15] = (uint8_t)((test_crc7(cid, 15u) << 1) | 1u);
}

static void build_cid(uint8_t cid[16], uint8_t mid, uint16_t oid,
                      const char pnm[6], uint8_t prv, uint32_t psn,
                      unsigned year, unsigned month, uint8_t reserved)
{
    uint32_t mdt = ((uint32_t)(year - 2000u) << 4) | (uint32_t)month;

    memset(cid, 0, 16u);
    cid[0] = mid;
    cid[1] = (uint8_t)((oid >> 8) & 0xffu);
    cid[2] = (uint8_t)(oid & 0xffu);
    cid[3] = (uint8_t)pnm[0];
    cid[4] = (uint8_t)pnm[1];
    cid[5] = (uint8_t)pnm[2];
    cid[6] = (uint8_t)pnm[3];
    cid[7] = (uint8_t)pnm[4];
    cid[8] = prv;
    cid[9] = (uint8_t)((psn >> 24) & 0xffu);
    cid[10] = (uint8_t)((psn >> 16) & 0xffu);
    cid[11] = (uint8_t)((psn >> 8) & 0xffu);
    cid[12] = (uint8_t)(psn & 0xffu);
    cid[13] = (uint8_t)((reserved << 4) | ((mdt >> 8) & 0x0fu));
    cid[14] = (uint8_t)(mdt & 0xffu);
    refresh_crc(cid);
}

static void make_sdhc_csd(uint32_t response[4], uint32_t c_size)
{
    /* CSD structure 1: CSD_STRUCTURE is response[0] bit 30, C_SIZE starts at
       response[2] bit 16 (CSD bits 48..69). */
    response[0] = 1u << 30;
    response[1] = 0u;
    response[2] = c_size << 16;
    response[3] = 0u;
}

static int test_parse_fixed_vectors(void)
{
    static const uint32_t vector_a[4] = {
        0x03534453u, 0x43313647u, 0x80123456u, 0x780136ffu
    };
    static const uint32_t vector_b[4] = {
        0x1b544d53u, 0x41333247u, 0x10deadbeu, 0xef015c2fu
    };
    struct sunxi_sd_cid_info info;

    CHECK(sunxi_sd_cid_parse(vector_a, &info) == SUNXI_SD_CID_OK,
          "vector A must decode");
    CHECK(info.manufacturer_id == 0x03u, "vector A manufacturer");
    CHECK(info.oem_id == 0x5344u, "vector A OEM");
    CHECK(strcmp(info.product_name, "SC16G") == 0, "vector A product name");
    CHECK(info.product_revision == 0x80u, "vector A revision");
    CHECK(info.serial_number == 0x12345678u, "vector A serial");
    CHECK(info.manufacture_year == 2019u, "vector A year");
    CHECK(info.manufacture_month == 6u, "vector A month");
    CHECK(sunxi_sd_cid_crc7(vector_a) == 0x7fu, "vector A CRC7");

    CHECK(sunxi_sd_cid_parse(vector_b, &info) == SUNXI_SD_CID_OK,
          "vector B must decode");
    CHECK(info.manufacturer_id == 0x1bu, "vector B manufacturer");
    CHECK(info.oem_id == 0x544du, "vector B OEM");
    CHECK(strcmp(info.product_name, "SA32G") == 0, "vector B product name");
    CHECK(info.serial_number == 0xdeadbeefu, "vector B serial");
    CHECK(info.manufacture_year == 2021u, "vector B year");
    CHECK(info.manufacture_month == 12u, "vector B month");
    CHECK(sunxi_sd_cid_crc7(vector_b) == 0x17u, "vector B CRC7");
    return 1;
}

static int test_parse_rejects_bad_stop_bit(void)
{
    uint8_t cid[16];
    uint32_t words[4];
    struct sunxi_sd_cid_info info;

    build_cid(cid, 0x03u, 0x5344u, "SC16G", 0x80u, 0x12345678u, 2019u, 6u, 0u);
    cid[15] = (uint8_t)(cid[15] & 0xfeu);
    pack_words(cid, words);
    CHECK(sunxi_sd_cid_parse(words, &info) == SUNXI_SD_CID_INVALID,
          "stop bit clear must be rejected");
    return 1;
}

static int test_parse_rejects_crc_mismatch(void)
{
    uint8_t cid[16];
    uint32_t words[4];
    struct sunxi_sd_cid_info info;

    build_cid(cid, 0x03u, 0x5344u, "SC16G", 0x80u, 0x12345678u, 2019u, 6u, 0u);
    cid[5] = (uint8_t)(cid[5] ^ 0x01u);
    pack_words(cid, words);
    CHECK(sunxi_sd_cid_parse(words, &info) == SUNXI_SD_CID_CRC_MISMATCH,
          "corrupted product name must fail CRC");
    return 1;
}

static int test_parse_rejects_reserved_field(void)
{
    uint8_t cid[16];
    uint32_t words[4];
    struct sunxi_sd_cid_info info;

    build_cid(cid, 0x03u, 0x5344u, "SC16G", 0x80u, 0x12345678u, 2019u, 6u, 0x5u);
    pack_words(cid, words);
    CHECK(sunxi_sd_cid_parse(words, &info) == SUNXI_SD_CID_INVALID,
          "reserved field must be zero");
    return 1;
}

static int test_parse_rejects_invalid_month(void)
{
    uint8_t cid[16];
    uint32_t words[4];
    struct sunxi_sd_cid_info info;

    build_cid(cid, 0x03u, 0x5344u, "SC16G", 0x80u, 0x12345678u, 2019u, 0u, 0u);
    pack_words(cid, words);
    CHECK(sunxi_sd_cid_parse(words, &info) == SUNXI_SD_CID_INVALID_DATE,
          "month 0 must be rejected");

    build_cid(cid, 0x03u, 0x5344u, "SC16G", 0x80u, 0x12345678u, 2019u, 13u, 0u);
    pack_words(cid, words);
    CHECK(sunxi_sd_cid_parse(words, &info) == SUNXI_SD_CID_INVALID_DATE,
          "month 13 must be rejected");
    return 1;
}

static int test_parse_rejects_nonprintable_name(void)
{
    uint8_t cid[16];
    uint32_t words[4];
    struct sunxi_sd_cid_info info;

    build_cid(cid, 0x03u, 0x5344u, "SC16G", 0x80u, 0x12345678u, 2019u, 6u, 0u);
    cid[6] = 0x01u;
    refresh_crc(cid);
    pack_words(cid, words);
    CHECK(sunxi_sd_cid_parse(words, &info) == SUNXI_SD_CID_INVALID_PRODUCT_NAME,
          "control byte in product name must be rejected");
    return 1;
}

static int test_parse_rejects_null_arguments(void)
{
    uint32_t words[4];
    struct sunxi_sd_cid_info info;

    memset(words, 0, sizeof(words));
    CHECK(sunxi_sd_cid_parse(0, &info) == SUNXI_SD_CID_INVALID,
          "NULL response must be rejected");
    CHECK(sunxi_sd_cid_parse(words, 0) == SUNXI_SD_CID_INVALID,
          "NULL info must be rejected");
    CHECK(sunxi_sd_cid_crc7(0) == 0u, "NULL CRC7 input must return zero");
    return 1;
}

static int test_identity_matches_all_fields(void)
{
    static const uint32_t vector_a[4] = {
        0x03534453u, 0x43313647u, 0x80123456u, 0x780136ffu
    };
    uint32_t csd[4];
    struct sunxi_sd_cid_info info;
    struct sunxi_sd_csd_info capacity;
    struct sunxi_sd_identity_expectation expected;

    CHECK(sunxi_sd_cid_parse(vector_a, &info) == SUNXI_SD_CID_OK, "CID decode");
    make_sdhc_csd(csd, 29663u);
    CHECK(sunxi_sd_csd_parse(csd, true, &capacity) == SUNXI_SD_CSD_OK, "CSD decode");

    memset(&expected, 0, sizeof(expected));
    expected.require_manufacturer_id = true;
    expected.manufacturer_id = 0x03u;
    expected.require_oem_id = true;
    expected.oem_id = 0x5344u;
    expected.require_product_name = true;
    memcpy(expected.product_name, "SC16G", 6u);
    expected.require_serial_number = true;
    expected.serial_number = 0x12345678u;
    expected.require_min_sector_count = true;
    expected.min_sector_count = 30375936u;
    expected.require_exact_sector_count = true;
    expected.exact_sector_count = 30375936u;

    CHECK(sunxi_sd_identity_check(&info, &capacity, &expected) ==
          SUNXI_SD_IDENTITY_MATCH, "full identity must match");
    return 1;
}

static int test_identity_partial_expectation(void)
{
    static const uint32_t vector_a[4] = {
        0x03534453u, 0x43313647u, 0x80123456u, 0x780136ffu
    };
    struct sunxi_sd_cid_info info;
    struct sunxi_sd_identity_expectation expected;

    CHECK(sunxi_sd_cid_parse(vector_a, &info) == SUNXI_SD_CID_OK, "CID decode");
    memset(&expected, 0, sizeof(expected));
    CHECK(sunxi_sd_identity_check(&info, 0, &expected) == SUNXI_SD_IDENTITY_MATCH,
          "empty expectation matches without a CSD");

    expected.require_manufacturer_id = true;
    expected.manufacturer_id = 0x03u;
    CHECK(sunxi_sd_identity_check(&info, 0, &expected) == SUNXI_SD_IDENTITY_MATCH,
          "MID-only expectation matches");
    return 1;
}

static int test_identity_field_mismatches(void)
{
    static const uint32_t vector_a[4] = {
        0x03534453u, 0x43313647u, 0x80123456u, 0x780136ffu
    };
    struct sunxi_sd_cid_info info;
    struct sunxi_sd_identity_expectation expected;

    CHECK(sunxi_sd_cid_parse(vector_a, &info) == SUNXI_SD_CID_OK, "CID decode");

    memset(&expected, 0, sizeof(expected));
    expected.require_manufacturer_id = true;
    expected.manufacturer_id = 0x1bu;
    CHECK(sunxi_sd_identity_check(&info, 0, &expected) ==
          SUNXI_SD_IDENTITY_MANUFACTURER_MISMATCH, "manufacturer mismatch");

    memset(&expected, 0, sizeof(expected));
    expected.require_oem_id = true;
    expected.oem_id = 0x544du;
    CHECK(sunxi_sd_identity_check(&info, 0, &expected) ==
          SUNXI_SD_IDENTITY_OEM_MISMATCH, "OEM mismatch");

    memset(&expected, 0, sizeof(expected));
    expected.require_product_name = true;
    memcpy(expected.product_name, "SU16G", 6u);
    CHECK(sunxi_sd_identity_check(&info, 0, &expected) ==
          SUNXI_SD_IDENTITY_PRODUCT_MISMATCH, "product mismatch");

    memset(&expected, 0, sizeof(expected));
    expected.require_serial_number = true;
    expected.serial_number = 0x12345679u;
    CHECK(sunxi_sd_identity_check(&info, 0, &expected) ==
          SUNXI_SD_IDENTITY_SERIAL_MISMATCH, "serial mismatch");
    return 1;
}

static int test_identity_capacity(void)
{
    static const uint32_t vector_a[4] = {
        0x03534453u, 0x43313647u, 0x80123456u, 0x780136ffu
    };
    uint32_t csd[4];
    struct sunxi_sd_cid_info info;
    struct sunxi_sd_csd_info capacity;
    struct sunxi_sd_identity_expectation expected;

    CHECK(sunxi_sd_cid_parse(vector_a, &info) == SUNXI_SD_CID_OK, "CID decode");
    make_sdhc_csd(csd, 29663u);
    CHECK(sunxi_sd_csd_parse(csd, true, &capacity) == SUNXI_SD_CSD_OK, "CSD decode");
    CHECK(capacity.sector_count == 30375936u, "capacity vector");

    memset(&expected, 0, sizeof(expected));
    expected.require_exact_sector_count = true;
    expected.exact_sector_count = 30375937u;
    CHECK(sunxi_sd_identity_check(&info, &capacity, &expected) ==
          SUNXI_SD_IDENTITY_CAPACITY_MISMATCH, "exact capacity mismatch");

    expected.exact_sector_count = 30375936u;
    CHECK(sunxi_sd_identity_check(&info, &capacity, &expected) ==
          SUNXI_SD_IDENTITY_MATCH, "exact capacity match");

    memset(&expected, 0, sizeof(expected));
    expected.require_min_sector_count = true;
    expected.min_sector_count = 30375937u;
    CHECK(sunxi_sd_identity_check(&info, &capacity, &expected) ==
          SUNXI_SD_IDENTITY_CAPACITY_MISMATCH, "minimum capacity mismatch");

    memset(&expected, 0, sizeof(expected));
    expected.require_min_sector_count = true;
    expected.min_sector_count = 30375936u;
    CHECK(sunxi_sd_identity_check(&info, 0, &expected) ==
          SUNXI_SD_IDENTITY_MISSING_CSD, "capacity requirement without CSD");
    return 1;
}

static int test_identity_argument_checks(void)
{
    struct sunxi_sd_cid_info info;
    struct sunxi_sd_identity_expectation expected;

    memset(&info, 0, sizeof(info));
    memset(&expected, 0, sizeof(expected));
    CHECK(sunxi_sd_identity_check(0, 0, &expected) ==
          SUNXI_SD_IDENTITY_INVALID_ARGUMENT, "NULL CID");
    CHECK(sunxi_sd_identity_check(&info, 0, 0) ==
          SUNXI_SD_IDENTITY_INVALID_ARGUMENT, "NULL expectation");
    return 1;
}

static int test_result_names(void)
{
    CHECK(strcmp(sunxi_sd_cid_result_name(SUNXI_SD_CID_CRC_MISMATCH),
                 "crc-mismatch") == 0, "CID CRC name");
    CHECK(strcmp(sunxi_sd_identity_result_name(SUNXI_SD_IDENTITY_CAPACITY_MISMATCH),
                 "capacity-mismatch") == 0, "identity capacity name");
    CHECK(strcmp(sunxi_sd_cid_result_name((enum sunxi_sd_cid_result)-99),
                 "unknown") == 0, "unknown CID result name");
    CHECK(strcmp(sunxi_sd_identity_result_name((enum sunxi_sd_identity_result)-99),
                 "unknown") == 0, "unknown identity result name");
    return 1;
}

int main(void)
{
    struct {
        const char *name;
        int (*run)(void);
    } tests[] = {
        { "parse_fixed_vectors", test_parse_fixed_vectors },
        { "parse_rejects_bad_stop_bit", test_parse_rejects_bad_stop_bit },
        { "parse_rejects_crc_mismatch", test_parse_rejects_crc_mismatch },
        { "parse_rejects_reserved_field", test_parse_rejects_reserved_field },
        { "parse_rejects_invalid_month", test_parse_rejects_invalid_month },
        { "parse_rejects_nonprintable_name", test_parse_rejects_nonprintable_name },
        { "parse_rejects_null_arguments", test_parse_rejects_null_arguments },
        { "identity_matches_all_fields", test_identity_matches_all_fields },
        { "identity_partial_expectation", test_identity_partial_expectation },
        { "identity_field_mismatches", test_identity_field_mismatches },
        { "identity_capacity", test_identity_capacity },
        { "identity_argument_checks", test_identity_argument_checks },
        { "result_names", test_result_names },
    };
    size_t index;

    for (index = 0u; index < sizeof(tests) / sizeof(tests[0]); ++index) {
        if (!tests[index].run()) {
            fprintf(stderr, "case: %s\n", tests[index].name);
            return 1;
        }
        printf("ok %s\n", tests[index].name);
    }
    printf("PASS: %u SD CID and identity cases\n",
           (unsigned)(sizeof(tests) / sizeof(tests[0])));
    return 0;
}