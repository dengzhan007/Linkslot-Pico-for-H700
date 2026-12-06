/*
 * Pack a P4 payload into the 64-byte shim container.
 *
 * Uses h700_shim_crc32() from the loader itself, so the header and payload
 * CRCs cannot drift from what the target verifies. Replaces a Python
 * reimplementation that produced a header CRC the loader rejected.
 *
 * Usage: h700_shim_pack <payload> <out> <load-hex> <entry-hex>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "h700_shim_payload.h"

static void put_le32(unsigned char *p, uint32_t value)
{
    p[0] = (unsigned char)(value & 0xffu);
    p[1] = (unsigned char)((value >> 8) & 0xffu);
    p[2] = (unsigned char)((value >> 16) & 0xffu);
    p[3] = (unsigned char)((value >> 24) & 0xffu);
}

int main(int argc, char **argv)
{
    if (argc != 5) {
        fprintf(stderr, "usage: %s <payload> <out> <load-hex> <entry-hex>\n", argv[0]);
        return 2;
    }
    uint32_t load = (uint32_t)strtoul(argv[3], 0, 0);
    uint32_t entry = (uint32_t)strtoul(argv[4], 0, 0);

    FILE *in = fopen(argv[1], "rb");
    if (in == 0) {
        fprintf(stderr, "cannot open %s\n", argv[1]);
        return 2;
    }
    if (fseek(in, 0, SEEK_END) != 0) { fclose(in); return 2; }
    long raw_size = ftell(in);
    if (raw_size <= 0 || fseek(in, 0, SEEK_SET) != 0) { fclose(in); return 2; }

    /* The loader rejects a payload_size that is not a multiple of four. */
    uint32_t payload_size = (uint32_t)((raw_size + 3L) & ~3L);
    unsigned char *payload = (unsigned char *)calloc(1u, payload_size);
    if (payload == 0) { fclose(in); return 2; }
    if (fread(payload, 1, (size_t)raw_size, in) != (size_t)raw_size) {
        free(payload); fclose(in); return 2;
    }
    fclose(in);

    unsigned char header[H700_SHIM_HEADER_SIZE];
    memset(header, 0, sizeof(header));
    put_le32(header + 0u, 0x31594150u);
    put_le32(header + 4u, H700_SHIM_HEADER_SIZE);
    put_le32(header + 8u, H700_SHIM_API_VERSION);
    put_le32(header + 12u, H700_SHIM_ARCH_ARMV7A);
    put_le32(header + 16u, load);
    put_le32(header + 20u, payload_size);
    put_le32(header + 24u, entry);
    put_le32(header + 28u, 0u);
    put_le32(header + 32u, h700_shim_crc32(0u, payload, payload_size));
    put_le32(header + 28u, h700_shim_crc32(0u, header, H700_SHIM_HEADER_SIZE));

    FILE *out = fopen(argv[2], "wb");
    if (out == 0) { free(payload); return 2; }
    int ok = fwrite(header, 1, sizeof(header), out) == sizeof(header) &&
             fwrite(payload, 1, payload_size, out) == payload_size;
    fclose(out);
    if (!ok) { free(payload); return 2; }
    printf("payload=%u raw=%ld header_crc=0x%08x payload_crc=0x%08x\n",
           payload_size, raw_size,
           h700_shim_crc32(0u, header, H700_SHIM_HEADER_SIZE),
           h700_shim_crc32(0u, payload, payload_size));
    free(payload);
    return 0;
}