/*
 * Read-only SD CID (card identification) decoder and identity contract.
 *
 * The decoder is a pure function over the four R2 response words. It performs
 * no MMIO access, allocation or I/O, and it validates the CRC7 that the card
 * carries in CID[7:1] so a corrupted response fails closed instead of being
 * reported as card identity.
 *
 * No RG34XX card identity has ever been captured: there is no vendor, product
 * name, serial or date hardcoded anywhere in this module. P3 compares a live
 * card against a caller-supplied expectation (populated from a capture), and
 * the comparison reports the first failing field so a device run can attribute
 * the mismatch instead of printing a bare mismatch.
 */
#ifndef H700_SUNXI_SD_CID_H
#define H700_SUNXI_SD_CID_H

#include <stdbool.h>
#include <stdint.h>

#include "sunxi_sd_csd.h"

#define SUNXI_SD_CID_PRODUCT_NAME_LEN 5u

struct sunxi_sd_cid_info {
    uint8_t manufacturer_id;   /* MID, CID[127:120] */
    uint16_t oem_id;           /* OID, CID[119:104], ASCII pair */
    char product_name[SUNXI_SD_CID_PRODUCT_NAME_LEN + 1u]; /* PNM, NUL */
    uint8_t product_revision;  /* PRV, CID[63:56], packed BCD */
    uint32_t serial_number;    /* PSN, CID[55:24] */
    uint16_t manufacture_year; /* MDT[11:4] + 2000 */
    uint8_t manufacture_month; /* MDT[3:0], 1..12 */
};

enum sunxi_sd_cid_result {
    SUNXI_SD_CID_OK = 0,
    SUNXI_SD_CID_INVALID = -1,
    SUNXI_SD_CID_CRC_MISMATCH = -2,
    SUNXI_SD_CID_INVALID_DATE = -3,
    SUNXI_SD_CID_INVALID_PRODUCT_NAME = -4
};

/*
 * Decode the four 32-bit CID words in controller order: response[0] contains
 * bits 127..96 and response[3] contains bits 31..0.
 *
 * Rejected, in this order: NULL arguments, CID[0] stop bit clear, CRC7
 * mismatch, nonzero reserved field CID[23:20], out-of-range manufacture month,
 * and a product name byte outside printable ASCII. The caller must have
 * obtained an R2 response; this function does not itself issue CMD2.
 */
enum sunxi_sd_cid_result sunxi_sd_cid_parse(
    const uint32_t response[4],
    struct sunxi_sd_cid_info *info);

/* CRC7 over CID[127:8], polynomial x^7 + x^3 + 1, initial value 0. */
uint8_t sunxi_sd_cid_crc7(const uint32_t response[4]);

/*
 * Identity expectation for one board profile. Every requirement is opt-in, so
 * a partial capture (for example MID and capacity only) stays expressible
 * without inventing the fields that were never observed.
 */
struct sunxi_sd_identity_expectation {
    bool require_manufacturer_id;
    uint8_t manufacturer_id;

    bool require_oem_id;
    uint16_t oem_id;

    bool require_product_name;
    char product_name[SUNXI_SD_CID_PRODUCT_NAME_LEN + 1u];

    bool require_serial_number;
    uint32_t serial_number;

    bool require_min_sector_count;
    uint64_t min_sector_count;

    bool require_exact_sector_count;
    uint64_t exact_sector_count;
};

enum sunxi_sd_identity_result {
    SUNXI_SD_IDENTITY_MATCH = 0,
    SUNXI_SD_IDENTITY_INVALID_ARGUMENT = -1,
    SUNXI_SD_IDENTITY_MISSING_CSD = -2,
    SUNXI_SD_IDENTITY_MANUFACTURER_MISMATCH = -3,
    SUNXI_SD_IDENTITY_OEM_MISMATCH = -4,
    SUNXI_SD_IDENTITY_PRODUCT_MISMATCH = -5,
    SUNXI_SD_IDENTITY_SERIAL_MISMATCH = -6,
    SUNXI_SD_IDENTITY_CAPACITY_MISMATCH = -7
};

/*
 * Compare a decoded CID (and, when capacity is required, a decoded CSD)
 * against the expectation. Checks run manufacturer, OEM, product name, serial,
 * then capacity, and the first failure is returned. Capacity never triggers a
 * CSD read; pass NULL only when no capacity requirement is set.
 */
enum sunxi_sd_identity_result sunxi_sd_identity_check(
    const struct sunxi_sd_cid_info *cid,
    const struct sunxi_sd_csd_info *csd,
    const struct sunxi_sd_identity_expectation *expected);

/* Stable diagnostic names; they return static storage and never allocate. */
const char *sunxi_sd_cid_result_name(enum sunxi_sd_cid_result result);
const char *sunxi_sd_identity_result_name(enum sunxi_sd_identity_result result);

#endif /* H700_SUNXI_SD_CID_H */