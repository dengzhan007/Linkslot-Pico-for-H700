/*
 * Read-only SD CID decoder and identity contract. See sunxi_sd_cid.h.
 *
 * Everything here is a pure function over caller memory: no libc, no MMIO,
 * no allocation. It is safe to link into the freestanding H700 objects.
 */
#include "sunxi_sd_cid.h"

static uint8_t sunxi_sd_cid_byte(const uint32_t response[4], unsigned index)
{
    unsigned word = index / 4u;
    unsigned shift = 24u - 8u * (index % 4u);
    return (uint8_t)((response[word] >> shift) & 0xffu);
}

static uint8_t sunxi_sd_cid_crc7_byte(uint8_t crc, uint8_t byte)
{
    unsigned bit;
    for (bit = 0u; bit < 8u; ++bit) {
        uint8_t in = (uint8_t)((byte >> (7u - bit)) & 1u);
        uint8_t top = (uint8_t)((crc >> 6) & 1u);
        crc = (uint8_t)((crc << 1) & 0x7fu);
        if ((uint8_t)(top ^ in) != 0u)
            crc ^= 0x09u;
    }
    return crc;
}

uint8_t sunxi_sd_cid_crc7(const uint32_t response[4])
{
    uint8_t crc = 0u;
    unsigned index;

    if (response == 0)
        return 0u;
    for (index = 0u; index < 15u; ++index)
        crc = sunxi_sd_cid_crc7_byte(crc, sunxi_sd_cid_byte(response, index));
    return (uint8_t)(crc & 0x7fu);
}

enum sunxi_sd_cid_result sunxi_sd_cid_parse(
    const uint32_t response[4],
    struct sunxi_sd_cid_info *info)
{
    uint32_t word3;
    uint32_t mdt;
    unsigned index;

    if (response == 0 || info == 0)
        return SUNXI_SD_CID_INVALID;

    word3 = response[3];
    if ((word3 & 1u) == 0u)
        return SUNXI_SD_CID_INVALID;
    if ((uint8_t)((word3 >> 1) & 0x7fu) != sunxi_sd_cid_crc7(response))
        return SUNXI_SD_CID_CRC_MISMATCH;
    if (((word3 >> 20) & 0xfu) != 0u)
        return SUNXI_SD_CID_INVALID;

    mdt = (word3 >> 8) & 0xfffu;
    if ((mdt & 0xfu) == 0u || (mdt & 0xfu) > 12u)
        return SUNXI_SD_CID_INVALID_DATE;

    info->manufacturer_id = (uint8_t)((response[0] >> 24) & 0xffu);
    info->oem_id = (uint16_t)((response[0] >> 8) & 0xffffu);
    info->product_name[0] = (char)sunxi_sd_cid_byte(response, 3u);
    info->product_name[1] = (char)sunxi_sd_cid_byte(response, 4u);
    info->product_name[2] = (char)sunxi_sd_cid_byte(response, 5u);
    info->product_name[3] = (char)sunxi_sd_cid_byte(response, 6u);
    info->product_name[4] = (char)sunxi_sd_cid_byte(response, 7u);
    info->product_name[5] = '\0';

    for (index = 0u; index < SUNXI_SD_CID_PRODUCT_NAME_LEN; ++index) {
        uint8_t c = (uint8_t)info->product_name[index];
        if (c < 0x20u || c > 0x7eu)
            return SUNXI_SD_CID_INVALID_PRODUCT_NAME;
    }

    info->product_revision = (uint8_t)((response[2] >> 24) & 0xffu);
    info->serial_number = (uint32_t)(((response[2] & 0x00ffffffu) << 8) |
                                     ((word3 >> 24) & 0xffu));
    info->manufacture_year = (uint16_t)(2000u + ((mdt >> 4) & 0xffu));
    info->manufacture_month = (uint8_t)(mdt & 0xfu);
    return SUNXI_SD_CID_OK;
}

static bool sunxi_sd_cid_name_equal(const char *left, const char *right)
{
    unsigned index;
    for (index = 0u; index < SUNXI_SD_CID_PRODUCT_NAME_LEN; ++index) {
        if (left[index] != right[index])
            return false;
    }
    return true;
}

enum sunxi_sd_identity_result sunxi_sd_identity_check(
    const struct sunxi_sd_cid_info *cid,
    const struct sunxi_sd_csd_info *csd,
    const struct sunxi_sd_identity_expectation *expected)
{
    if (cid == 0 || expected == 0)
        return SUNXI_SD_IDENTITY_INVALID_ARGUMENT;

    if (expected->require_manufacturer_id &&
        cid->manufacturer_id != expected->manufacturer_id)
        return SUNXI_SD_IDENTITY_MANUFACTURER_MISMATCH;

    if (expected->require_oem_id && cid->oem_id != expected->oem_id)
        return SUNXI_SD_IDENTITY_OEM_MISMATCH;

    if (expected->require_product_name &&
        !sunxi_sd_cid_name_equal(cid->product_name, expected->product_name))
        return SUNXI_SD_IDENTITY_PRODUCT_MISMATCH;

    if (expected->require_serial_number &&
        cid->serial_number != expected->serial_number)
        return SUNXI_SD_IDENTITY_SERIAL_MISMATCH;

    if (expected->require_min_sector_count ||
        expected->require_exact_sector_count) {
        if (csd == 0)
            return SUNXI_SD_IDENTITY_MISSING_CSD;
        if (expected->require_exact_sector_count &&
            csd->sector_count != expected->exact_sector_count)
            return SUNXI_SD_IDENTITY_CAPACITY_MISMATCH;
        if (expected->require_min_sector_count &&
            csd->sector_count < expected->min_sector_count)
            return SUNXI_SD_IDENTITY_CAPACITY_MISMATCH;
    }

    return SUNXI_SD_IDENTITY_MATCH;
}

const char *sunxi_sd_cid_result_name(enum sunxi_sd_cid_result result)
{
    switch (result) {
    case SUNXI_SD_CID_OK:
        return "ok";
    case SUNXI_SD_CID_INVALID:
        return "invalid";
    case SUNXI_SD_CID_CRC_MISMATCH:
        return "crc-mismatch";
    case SUNXI_SD_CID_INVALID_DATE:
        return "invalid-date";
    case SUNXI_SD_CID_INVALID_PRODUCT_NAME:
        return "invalid-product-name";
    }
    return "unknown";
}

const char *sunxi_sd_identity_result_name(enum sunxi_sd_identity_result result)
{
    switch (result) {
    case SUNXI_SD_IDENTITY_MATCH:
        return "match";
    case SUNXI_SD_IDENTITY_INVALID_ARGUMENT:
        return "invalid-argument";
    case SUNXI_SD_IDENTITY_MISSING_CSD:
        return "missing-csd";
    case SUNXI_SD_IDENTITY_MANUFACTURER_MISMATCH:
        return "manufacturer-mismatch";
    case SUNXI_SD_IDENTITY_OEM_MISMATCH:
        return "oem-mismatch";
    case SUNXI_SD_IDENTITY_PRODUCT_MISMATCH:
        return "product-mismatch";
    case SUNXI_SD_IDENTITY_SERIAL_MISMATCH:
        return "serial-mismatch";
    case SUNXI_SD_IDENTITY_CAPACITY_MISMATCH:
        return "capacity-mismatch";
    }
    return "unknown";
}