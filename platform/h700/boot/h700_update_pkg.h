/*
 * UPD1 package header (64 B), followed by the P4 shim container.
 *
 * Layout (little endian):
 *   0  magic        0x31445055 ("UPD1")
 *   4  header_size  64
 *   8  format       1
 *  12  payload_off  64
 *  16  payload_len
 *  20  sha256[32]   over the payload bytes
 *  52  flags        must be 0 at L1 (bit0 is reserved for signatures)
 *  56  reserved[2]
 *
 * The parser verifies the whole header and the payload digest; it never
 * allocates and never touches storage.
 */
#ifndef H700_UPDATE_PKG_H
#define H700_UPDATE_PKG_H

#include <stdint.h>

#include "h700_sha256.h"

#define H700_UPDATE_PKG_MAGIC 0x31445055u
#define H700_UPDATE_PKG_HEADER_BYTES 64u
#define H700_UPDATE_PKG_FORMAT 1u

struct h700_update_pkg {
    uint32_t payload_offset;
    uint32_t payload_len;
    const uint8_t *payload;
};

enum h700_update_pkg_result {
    H700_UPDATE_PKG_OK = 0,
    H700_UPDATE_PKG_INVALID_ARGUMENT = -1,
    H700_UPDATE_PKG_BAD_MAGIC = -2,
    H700_UPDATE_PKG_BAD_HEADER = -3,
    H700_UPDATE_PKG_BAD_LENGTH = -4,
    H700_UPDATE_PKG_UNSUPPORTED_FLAGS = -5,
    H700_UPDATE_PKG_HASH_MISMATCH = -6
};

enum h700_update_pkg_result h700_update_pkg_parse(
    const void *bytes, uint32_t size, struct h700_update_pkg *package);

const char *h700_update_pkg_result_name(enum h700_update_pkg_result result);

#endif /* H700_UPDATE_PKG_H */
