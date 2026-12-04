#include "h700_update_pkg.h"

static uint32_t read_u32(const uint8_t *bytes)
{
    return (uint32_t)bytes[0] | ((uint32_t)bytes[1] << 8) |
           ((uint32_t)bytes[2] << 16) | ((uint32_t)bytes[3] << 24);
}

enum h700_update_pkg_result h700_update_pkg_parse(
    const void *bytes, uint32_t size, struct h700_update_pkg *package)
{
    const uint8_t *raw = (const uint8_t *)bytes;
    uint8_t digest[H700_SHA256_DIGEST_BYTES];
    uint32_t payload_len;
    uint32_t payload_off;
    uint32_t flags;
    uint32_t index;

    if (package == 0 || raw == 0)
        return H700_UPDATE_PKG_INVALID_ARGUMENT;
    if (size < H700_UPDATE_PKG_HEADER_BYTES)
        return H700_UPDATE_PKG_BAD_LENGTH;

    if (read_u32(raw + 0u) != H700_UPDATE_PKG_MAGIC)
        return H700_UPDATE_PKG_BAD_MAGIC;
    if (read_u32(raw + 4u) != H700_UPDATE_PKG_HEADER_BYTES)
        return H700_UPDATE_PKG_BAD_HEADER;
    if (read_u32(raw + 8u) != H700_UPDATE_PKG_FORMAT)
        return H700_UPDATE_PKG_BAD_HEADER;
    payload_off = read_u32(raw + 12u);
    if (payload_off != H700_UPDATE_PKG_HEADER_BYTES)
        return H700_UPDATE_PKG_BAD_HEADER;

    flags = read_u32(raw + 52u);
    if (flags != 0u)
        return H700_UPDATE_PKG_UNSUPPORTED_FLAGS;

    payload_len = read_u32(raw + 16u);
    if (payload_len == 0u || payload_len > size - H700_UPDATE_PKG_HEADER_BYTES)
        return H700_UPDATE_PKG_BAD_LENGTH;

    h700_sha256(raw + payload_off, payload_len, digest);
    for (index = 0u; index < H700_SHA256_DIGEST_BYTES; ++index) {
        if (digest[index] != raw[20u + index])
            return H700_UPDATE_PKG_HASH_MISMATCH;
    }

    package->payload_offset = payload_off;
    package->payload_len = payload_len;
    package->payload = raw + payload_off;
    return H700_UPDATE_PKG_OK;
}

const char *h700_update_pkg_result_name(enum h700_update_pkg_result result)
{
    switch (result) {
    case H700_UPDATE_PKG_OK:
        return "ok";
    case H700_UPDATE_PKG_INVALID_ARGUMENT:
        return "invalid-argument";
    case H700_UPDATE_PKG_BAD_MAGIC:
        return "bad-magic";
    case H700_UPDATE_PKG_BAD_HEADER:
        return "bad-header";
    case H700_UPDATE_PKG_BAD_LENGTH:
        return "bad-length";
    case H700_UPDATE_PKG_UNSUPPORTED_FLAGS:
        return "unsupported-flags";
    case H700_UPDATE_PKG_HASH_MISMATCH:
        return "hash-mismatch";
    }
    return "unknown";
}