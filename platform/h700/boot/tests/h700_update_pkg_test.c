/* Host regression for the UPD1 package header and its digest check. */
#include <stdio.h>
#include <string.h>

#include "../h700_update_pkg.h"

#define PAYLOAD 96u
#define TOTAL (H700_UPDATE_PKG_HEADER_BYTES + PAYLOAD)

static unsigned char package[TOTAL + 16u];

static void put32(unsigned char *p, uint32_t v)
{
    p[0] = (unsigned char)v;
    p[1] = (unsigned char)(v >> 8);
    p[2] = (unsigned char)(v >> 16);
    p[3] = (unsigned char)(v >> 24);
}

static void build(unsigned same)
{
    unsigned index;
    uint8_t digest[H700_SHA256_DIGEST_BYTES];

    memset(package, 0, sizeof(package));
    put32(package + 0u, H700_UPDATE_PKG_MAGIC);
    put32(package + 4u, H700_UPDATE_PKG_HEADER_BYTES);
    put32(package + 8u, H700_UPDATE_PKG_FORMAT);
    put32(package + 12u, H700_UPDATE_PKG_HEADER_BYTES);
    put32(package + 16u, PAYLOAD);
    for (index = 0u; index < PAYLOAD; ++index)
        package[H700_UPDATE_PKG_HEADER_BYTES + index] = (unsigned char)((index * 13u + 5u) & 0xffu);
    h700_sha256(package + H700_UPDATE_PKG_HEADER_BYTES, PAYLOAD, digest);
    if (!same) {
        digest[0] ^= 0x01u;
    }
    for (index = 0u; index < H700_SHA256_DIGEST_BYTES; ++index)
        package[20u + index] = digest[index];
}

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

int main(void)
{
    struct h700_update_pkg parsed;

    build(1u);
    check(h700_update_pkg_parse(package, (uint32_t)sizeof(package), &parsed) == H700_UPDATE_PKG_OK,
          "a well-formed package parses");
    check(parsed.payload_len == PAYLOAD, "payload length reported");
    check(parsed.payload == package + H700_UPDATE_PKG_HEADER_BYTES, "payload points past the header");

    build(0u);
    check(h700_update_pkg_parse(package, (uint32_t)sizeof(package), &parsed) ==
              H700_UPDATE_PKG_HASH_MISMATCH,
          "a wrong digest is rejected");

    build(1u);
    package[0] = 0x00u;
    check(h700_update_pkg_parse(package, (uint32_t)sizeof(package), &parsed) ==
              H700_UPDATE_PKG_BAD_MAGIC,
          "a wrong magic is rejected");

    build(1u);
    put32(package + 8u, 2u);
    check(h700_update_pkg_parse(package, (uint32_t)sizeof(package), &parsed) ==
              H700_UPDATE_PKG_BAD_HEADER,
          "an unknown format is rejected");

    build(1u);
    put32(package + 52u, 1u);
    check(h700_update_pkg_parse(package, (uint32_t)sizeof(package), &parsed) ==
              H700_UPDATE_PKG_UNSUPPORTED_FLAGS,
          "reserved flags are rejected at L1");

    build(1u);
    put32(package + 16u, (uint32_t)sizeof(package));
    check(h700_update_pkg_parse(package, (uint32_t)sizeof(package), &parsed) ==
              H700_UPDATE_PKG_BAD_LENGTH,
          "a length beyond the data is rejected");

    build(1u);
    check(h700_update_pkg_parse(package, 32u, &parsed) == H700_UPDATE_PKG_BAD_LENGTH,
          "a truncated header is rejected");
    check(h700_update_pkg_parse(0, (uint32_t)sizeof(package), &parsed) ==
              H700_UPDATE_PKG_INVALID_ARGUMENT,
          "a missing buffer is rejected");
    check(h700_update_pkg_parse(package, (uint32_t)sizeof(package), 0) ==
              H700_UPDATE_PKG_INVALID_ARGUMENT,
          "a missing output is rejected");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: UPD1 package header\n");
    return 0;
}