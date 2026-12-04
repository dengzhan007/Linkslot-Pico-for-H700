/*
 * Host benchmark for the two PIO changes: byte vs word stores, and the
 * command count implied by single-block versus multi-block reads.
 *
 * This measures CPU copy cost and structure only. It does not model the SD bus,
 * the controller FIFO or card latency, so its MB/s numbers are not a forecast
 * of device throughput.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#if defined(_WIN32)
#include <windows.h>
static double now_seconds(void)
{
    LARGE_INTEGER frequency, counter;
    QueryPerformanceFrequency(&frequency);
    QueryPerformanceCounter(&counter);
    return (double)counter.QuadPart / (double)frequency.QuadPart;
}
#else
static double now_seconds(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}
#endif

#define PAYLOAD_BYTES (4u * 1024u * 1024u)
#define REPEATS 8u
#define SECTOR_BYTES 512u
#define BLOCKS_PER_CMD18 128u

static volatile unsigned long g_sink;
static void consume(const unsigned char *p, size_t n)
{
    unsigned long sum = 0u;
    size_t index;
    for (index = 0u; index < n; index += 4096u)
        sum += p[index];
    g_sink ^= sum;
}

static double best_mbps(void (*copy)(unsigned char *, const unsigned char *, size_t))
{
    unsigned char *source = (unsigned char *)malloc(PAYLOAD_BYTES);
    unsigned char *destination = (unsigned char *)malloc(PAYLOAD_BYTES);
    double best = 1e30;
    unsigned run;

    if (source == 0 || destination == 0) {
        free(source);
        free(destination);
        return 0.0;
    }
    memset(source, 0x5a, PAYLOAD_BYTES);

    /* time the whole loop: one 4 MiB copy is below clock() resolution */
    {
        double start = now_seconds();
        for (run = 0u; run < REPEATS; ++run)
            copy(destination, source, PAYLOAD_BYTES);
        {
            double end = now_seconds();
            double seconds = end - start;
            double total_mb = ((double)PAYLOAD_BYTES * (double)REPEATS) / 1048576.0;
            best = seconds > 0.0 ? total_mb / seconds : 0.0;
        }
    }

    consume(destination, PAYLOAD_BYTES);
    free(source);
    free(destination);
    return best;
}

static void copy_bytes(unsigned char *dst, const unsigned char *src, size_t bytes)
{
    size_t index;
    for (index = 0u; index < bytes; ++index)
        dst[index] = src[index];
}

static void copy_words(unsigned char *dst, const unsigned char *src, size_t bytes)
{
    size_t index;
    size_t words = bytes / 4u;
    for (index = 0u; index < words; ++index)
        ((unsigned int *)dst)[index] = ((const unsigned int *)src)[index];
}

int main(void)
{
    double byte_mbps = best_mbps(copy_bytes);
    double word_mbps = best_mbps(copy_words);
    unsigned sectors = PAYLOAD_BYTES / SECTOR_BYTES;
    unsigned cmd17 = sectors;
    unsigned cmd18_data = (sectors + BLOCKS_PER_CMD18 - 1u) / BLOCKS_PER_CMD18;
    unsigned cmd12 = cmd18_data;

    printf("payload_bytes=%u\n", PAYLOAD_BYTES);
    printf("copy_byte_mbps=%.1f\n", byte_mbps);
    printf("copy_word_mbps=%.1f\n", word_mbps);
    printf("copy_speedup=%.2f\n", byte_mbps > 0.0 ? word_mbps / byte_mbps : 0.0);
    printf("cmd17_commands=%u\n", cmd17);
    printf("cmd18_data_commands=%u\n", cmd18_data);
    printf("cmd18_stop_commands=%u\n", cmd12);
    printf("command_reduction=%.1fx\n", (double)cmd17 / (double)(cmd18_data + cmd12));
    return 0;
}
