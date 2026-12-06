/*
 * Host benchmark for the shim's CRC32.
 *
 * P4's acceptance needs "CRC32 >= 50 MB/s" and a 4 MB payload load within
 * 1.5 s. The load time on the board is dominated by the PIO read rate, not by
 * CRC, so this harness does two things the host can decide:
 *
 *   1. prove the implementation is still correct at multi-megabyte sizes and
 *      that incremental chunking equals one-shot (a regression here would
 *      silently pass on small vectors),
 *   2. measure this machine's rate as a ceiling and print what the 1.5 s budget
 *      implies, so the silicon measurement has a reference point.
 *
 * It does not predict Cortex-A53 timing. That number must come from a boot.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "../h700_shim_payload.h"

#define PAYLOAD_BYTES (4u * 1024u * 1024u)
#define CHUNK 4096u

static uint32_t reference_crc32(uint32_t crc, const unsigned char *data, size_t length)
{
    size_t i;
    int bit;

    crc = ~crc;
    for (i = 0; i < length; ++i) {
        crc ^= data[i];
        for (bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

int main(void)
{
    static unsigned char buffer[PAYLOAD_BYTES];
    uint32_t one_shot;
    uint32_t incremental = 0u;
    uint32_t reference;
    clock_t start, end;
    double seconds;
    double mb_per_second;
    size_t offset;
    unsigned i;

    /* Deterministic pseudo-random content: a repeated pattern would let a
     * broken implementation pass. */
    for (i = 0u; i < PAYLOAD_BYTES; ++i)
        buffer[i] = (unsigned char)((i * 1103515245u + 12345u) >> 16);

    reference = reference_crc32(0u, buffer, PAYLOAD_BYTES);

    start = clock();
    one_shot = h700_shim_crc32(0u, buffer, PAYLOAD_BYTES);
    end = clock();
    seconds = (double)(end - start) / (double)CLOCKS_PER_SEC;
    if (seconds <= 0.0)
        seconds = 1e-9;
    mb_per_second = ((double)PAYLOAD_BYTES / (1024.0 * 1024.0)) / seconds;

    for (offset = 0u; offset < PAYLOAD_BYTES; offset += CHUNK) {
        size_t chunk = PAYLOAD_BYTES - offset;

        if (chunk > CHUNK)
            chunk = CHUNK;
        incremental = h700_shim_crc32(incremental, buffer + offset, (uint32_t)chunk);
    }

    printf("bytes=%u one_shot=0x%08x incremental=0x%08x reference=0x%08x\n",
           (unsigned)PAYLOAD_BYTES, one_shot, incremental, reference);
    printf("host rate: %.1f MB/s over 4 MiB (%.3f s)\n", mb_per_second, seconds);

    if (one_shot != reference) {
        printf("FAIL: one-shot CRC differs from the reference\n");
        return 1;
    }
    if (incremental != reference) {
        printf("FAIL: chunked CRC differs from one-shot\n");
        return 1;
    }

    /* What the acceptance budget implies, independent of this machine. */
    printf("budget: 4 MiB in 1.5 s needs %.2f MB/s; "
           "at 50 MB/s it takes %.3f s\n",
           (4.0 * 1024.0 * 1024.0) / (1.5 * 1024.0 * 1024.0),
           (4.0 * 1024.0 * 1024.0) / (50.0 * 1024.0 * 1024.0));

    printf("PASS: CRC32 correct at 4 MiB and equal when chunked\n");
    return 0;
}
