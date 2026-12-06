/*
 * Host test for the payload's control channel and service loop.
 *
 * Everything here runs the real h700_service.c against fake UART, fake counter
 * and fake MMIO, so the protocol matrix and the watchdog schedule are proven
 * without a board. The 30-minute case advances the fake counter instead of
 * waiting, which is exactly what a boot would otherwise cost.
 */
#include <stdio.h>
#include <string.h>

#include "h700_service.h"
#include "h700_payload_wdt.h"

#define PERIOD 1000u
#define TX_MAX 4096u

static uint32_t g_now;
static uint8_t g_tx[TX_MAX];
static unsigned g_tx_len;
static unsigned g_reloads;
static unsigned g_stray_writes;
static uint32_t g_ctrl;
static uint32_t g_cfg;
static uint32_t g_mode;
static uint8_t g_mem[64];

static void tx(void *ctx, uint8_t byte)
{
    (void)ctx;
    if (g_tx_len < TX_MAX)
        g_tx[g_tx_len++] = byte;
}

static uint32_t now(void *ctx)
{
    (void)ctx;
    return g_now;
}

static uint32_t period(void *ctx)
{
    (void)ctx;
    return PERIOD;
}

static uint32_t read32(void *ctx, uint32_t address)
{
    (void)ctx;
    if (address == H700_WDT_CTRL)
        return g_ctrl;
    if (address == H700_WDT_CFG)
        return g_cfg;
    if (address == H700_WDT_MODE)
        return g_mode;
    if (address >= 0x03000000u && address + 4u <= 0x03000000u + sizeof g_mem) {
        unsigned offset = address - 0x03000000u;
        return (uint32_t)g_mem[offset] | ((uint32_t)g_mem[offset + 1u] << 8) |
               ((uint32_t)g_mem[offset + 2u] << 16) |
               ((uint32_t)g_mem[offset + 3u] << 24);
    }
    return 0xeeeeeeeeu;
}

static void write32(void *ctx, uint32_t address, uint32_t value)
{
    (void)ctx;
    if (address == H700_WDT_CTRL && value == H700_WDT_RELOAD) {
        ++g_reloads;
        g_ctrl = 1u;
    } else {
        ++g_stray_writes;
    }
}

static const struct h700_service_io g_io = {
    0, tx, now, period, read32, write32
};

/* Byte source for the interleaved loop: a plain queue the parser drains. */
static uint8_t g_queue[256];
static unsigned g_q_len;
static unsigned g_q_pos;

static int fake_rx(void *ctx, uint8_t *byte)
{
    (void)ctx;
    if (g_q_pos >= g_q_len)
        return 0;
    *byte = g_queue[g_q_pos++];
    return 1;
}

static void reset_world(void)
{
    g_now = 0u;
    g_tx_len = 0u;
    g_reloads = 0u;
    g_stray_writes = 0u;
    g_ctrl = 0u;
    g_cfg = 1u;
    g_mode = 0xb1u;
    memset(g_mem, 0, sizeof g_mem);
    memset(g_tx, 0, sizeof g_tx);
}

static unsigned build_frame(uint8_t *out, uint8_t cmd, const uint8_t *payload,
                            uint8_t length)
{
    uint8_t body[3u + H700_SERVICE_MAX_PAYLOAD];
    uint16_t crc;
    unsigned i;
    unsigned n = 0u;

    body[0] = H700_SERVICE_VER;
    body[1] = cmd;
    body[2] = length;
    for (i = 0u; i < length; ++i)
        body[3u + i] = payload[i];
    crc = h700_service_crc16(body, 3u + length);

    out[n++] = H700_SERVICE_SOF;
    for (i = 0u; i < 3u + length; ++i)
        out[n++] = body[i];
    out[n++] = (uint8_t)(crc >> 8);
    out[n++] = (uint8_t)(crc & 0xffu);
    return n;
}

/* Sends a frame one byte at a time, as the UART would deliver it. */
static void feed(struct h700_service *service, const uint8_t *frame, unsigned n)
{
    unsigned i;

    for (i = 0u; i < n; ++i)
        h700_service_rx_byte(service, &g_io, frame[i]);
}

/* Returns 1 and fills cmd/payload when exactly one response frame is present. */
static int parse_one(uint8_t *cmd, uint8_t *payload, uint8_t *length)
{
    uint16_t crc;
    uint16_t received;
    uint8_t body[3u + H700_SERVICE_MAX_PAYLOAD];
    uint8_t n;
    unsigned i;

    if (g_tx_len < 6u || g_tx[0] != H700_SERVICE_SOF)
        return 0;
    if (g_tx[1] != H700_SERVICE_VER)
        return 0;
    *cmd = g_tx[2];
    n = g_tx[3];
    if (n > H700_SERVICE_MAX_PAYLOAD)
        return 0;
    if (g_tx_len != 4u + (unsigned)n + 2u)
        return 0;
    body[0] = g_tx[1];
    body[1] = g_tx[2];
    body[2] = g_tx[3];
    for (i = 0u; i < n; ++i) {
        body[3u + i] = g_tx[4u + i];
        payload[i] = g_tx[4u + i];
    }
    crc = h700_service_crc16(body, 3u + n);
    received = (uint16_t)((g_tx[4u + n] << 8) | g_tx[5u + n]);
    *length = n;
    return crc == received;
}

int main(void)
{
    struct h700_service service;
    uint8_t frame[64];
    uint8_t body[64];
    uint8_t payload[H700_SERVICE_MAX_PAYLOAD];
    uint8_t cmd = 0u;
    uint8_t len = 0u;
    unsigned n;
    unsigned i;

    /* 1. PING echoes its payload. */
    reset_world();
    h700_service_init(&service, g_now);
    payload[0] = 0xde; payload[1] = 0xad; payload[2] = 0xbe; payload[3] = 0xef;
    n = build_frame(frame, H700_CMD_PING, payload, 4u);
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || cmd != (H700_CMD_PING | 0x80) ||
        len != 4u || payload[0] != 0xde || payload[3] != 0xef) {
        printf("FAIL: ping round-trip\n");
        return 1;
    }
    printf("ping: ok (%u bytes echoed)\n", len);

    /* 2. INFO reports version, feed count and uptime ticks. */
    reset_world();
    h700_service_init(&service, g_now);
    g_now = 7u * PERIOD;
    h700_service_poll_wdt(&service, &g_io);
    g_tx_len = 0u;
    n = build_frame(frame, H700_CMD_INFO, 0, 0u);
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || len != 9u || payload[0] != H700_SERVICE_VER) {
        printf("FAIL: info\n");
        return 1;
    }
    if ((payload[1] | (payload[2] << 8)) != 7u) {
        printf("FAIL: info feed count\n");
        return 1;
    }
    if ((payload[5] | (payload[6] << 8)) != 7u) {
        printf("FAIL: info uptime ticks\n");
        return 1;
    }
    printf("info: ver=%u feeds=%u uptime_ticks=%u\n", payload[0],
           payload[1] | (payload[2] << 8), payload[5] | (payload[6] << 8));

    /* 3. WDT_STATUS returns the raw registers. */
    reset_world();
    h700_service_init(&service, g_now);
    n = build_frame(frame, H700_CMD_WDT_STATUS, 0, 0u);
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || len != 12u || payload[4] != 1u ||
        payload[8] != 0xb1u) {
        printf("FAIL: wdt status\n");
        return 1;
    }
    printf("wdt-status: ctrl=%u cfg=%u mode=0x%02x\n", payload[0], payload[4],
           payload[8]);

    /* 4. MEM_READ: valid, then three rejects. */
    reset_world();
    h700_service_init(&service, g_now);
    for (i = 0u; i < 8u; ++i)
        g_mem[i] = (uint8_t)(0x10u + i);
    body[0] = 0x00; body[1] = 0x00; body[2] = 0x00; body[3] = 0x03; /* 0x03000000 */
    body[4] = 8u;
    n = build_frame(frame, H700_CMD_MEM_READ, body, 5u);
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || len != 8u || payload[0] != 0x10u ||
        payload[7] != 0x17u) {
        printf("FAIL: mem read\n");
        return 1;
    }
    printf("mem-read: ok (%u bytes)\n", len);

    reset_world();
    h700_service_init(&service, g_now);
    body[3] = 0x03; body[4] = 0u; /* length 0 */
    n = build_frame(frame, H700_CMD_MEM_READ, body, 5u);
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || len != 1u || payload[0] != H700_ERR_BAD_ARG) {
        printf("FAIL: mem read length 0 accepted\n");
        return 1;
    }

    reset_world();
    h700_service_init(&service, g_now);
    body[0] = 0x01; body[1] = 0x00; body[2] = 0x00; body[3] = 0x03; /* unaligned */
    body[4] = 4u;
    n = build_frame(frame, H700_CMD_MEM_READ, body, 5u);
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || payload[0] != H700_ERR_BAD_ARG) {
        printf("FAIL: unaligned mem read accepted\n");
        return 1;
    }

    reset_world();
    h700_service_init(&service, g_now);
    body[0] = 0x00; body[1] = 0x00; body[2] = 0x00; body[3] = 0x02; /* below window */
    body[4] = 4u;
    n = build_frame(frame, H700_CMD_MEM_READ, body, 5u);
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || payload[0] != H700_ERR_BAD_ARG) {
        printf("FAIL: out-of-window mem read accepted\n");
        return 1;
    }
    printf("mem-read: rejects length 0, unaligned and out-of-window\n");

    /* 5. Unknown command. */
    reset_world();
    h700_service_init(&service, g_now);
    n = build_frame(frame, 0x7fu, 0, 0u);
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || payload[0] != H700_ERR_UNKNOWN_CMD) {
        printf("FAIL: unknown command accepted\n");
        return 1;
    }
    printf("unknown: rejected\n");

    /* 6. Bad CRC is rejected and the receiver resynchronises. */
    reset_world();
    h700_service_init(&service, g_now);
    n = build_frame(frame, H700_CMD_PING, payload, 0u);
    frame[n - 1u] ^= 0x5au;
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || payload[0] != H700_ERR_BAD_CRC) {
        printf("FAIL: bad CRC accepted\n");
        return 1;
    }
    printf("bad-crc: rejected\n");

    g_tx_len = 0u;
    n = build_frame(frame, H700_CMD_PING, payload, 0u);
    feed(&service, frame, n);
    if (!parse_one(&cmd, payload, &len) || cmd != (H700_CMD_PING | 0x80)) {
        printf("FAIL: no resync after bad CRC\n");
        return 1;
    }
    printf("resync: next frame answered\n");

    /* 7. Oversized LEN is rejected without waiting for its payload. */
    reset_world();
    h700_service_init(&service, g_now);
    frame[0] = H700_SERVICE_SOF;
    frame[1] = H700_SERVICE_VER;
    frame[2] = H700_CMD_PING;
    frame[3] = H700_SERVICE_MAX_PAYLOAD + 1u;
    feed(&service, frame, 4u);
    if (!parse_one(&cmd, payload, &len) || payload[0] != H700_ERR_BAD_LEN) {
        printf("FAIL: oversized length accepted\n");
        return 1;
    }
    printf("oversize: rejected\n");

    /* 8. Watchdog schedule: one reload per period, catch-up on a gap. */
    reset_world();
    h700_service_init(&service, g_now);
    g_now = PERIOD - 1u;
    h700_service_poll_wdt(&service, &g_io);
    if (g_reloads != 0u) {
        printf("FAIL: early reload\n");
        return 1;
    }
    g_now = PERIOD;
    h700_service_poll_wdt(&service, &g_io);
    if (g_reloads != 1u) {
        printf("FAIL: no reload at the period boundary\n");
        return 1;
    }
    g_now = 11u * PERIOD;
    h700_service_poll_wdt(&service, &g_io);
    if (g_reloads != 11u) {
        printf("FAIL: catch-up reloads %u, expected 11\n", g_reloads);
        return 1;
    }
    printf("wdt: 1 per period, catch-up fills a 10-period gap\n");

    /* 9. Thirty minutes of watchdog service, advanced on the host. */
    reset_world();
    h700_service_init(&service, g_now);
    for (i = 0u; i < 3600u; ++i) { /* 3600 x 0.5 s = 30 min */
        g_now += PERIOD;
        h700_service_poll_wdt(&service, &g_io);
    }
    printf("30min: reloads=%u stray=%u\n", g_reloads, g_stray_writes);
    if (g_reloads != 3600u || g_stray_writes != 0u) {
        printf("FAIL: 30-minute schedule\n");
        return 1;
    }

    /* 10. Thirty minutes with commands interleaved, through the real step(). */
    {
        unsigned responses = 0u;
        unsigned beats = 0u;
        unsigned injected = 0u;
        unsigned round;

        reset_world();
        h700_service_init(&service, g_now);
        g_q_len = 0u;
        g_q_pos = 0u;

        for (round = 0u; round < 3600u; ++round) {
            g_now += PERIOD;
            if (round % 300u == 0u) {
                uint8_t ping[16];
                unsigned n2 = build_frame(ping, H700_CMD_PING, 0, 0u);
                unsigned k;

                for (k = 0u; k < n2 && g_q_len < sizeof g_queue; ++k)
                    g_queue[g_q_len++] = ping[k];
                ++injected;
            }
            if (h700_service_step(&service, &g_io, fake_rx, 0, 60u) != 0)
                ++beats;
            g_tx_len = 0u; /* keep the capture buffer bounded */
        }
        responses = service.frames_ok;
        printf("interleaved: reloads=%u beats=%u injected=%u frames_ok=%u\n",
               g_reloads, beats, injected, responses);
        if (g_reloads != 3600u || beats != 60u || responses != injected) {
            printf("FAIL: interleaved 30-minute run\n");
            return 1;
        }
    }

    printf("PASS: protocol matrix and 30-minute watchdog schedule\n");
    return 0;
}
