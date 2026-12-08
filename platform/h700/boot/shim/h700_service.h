#ifndef H700_SERVICE_H
#define H700_SERVICE_H

#include <stdint.h>

/*
 * Minimal control channel and service loop for the BL33 payload.
 *
 * Framing is deliberately tiny and fixed:
 *   SOF(0xA5) VER(0x01) CMD LEN PAYLOAD[LEN] CRC16_HI CRC16_LO
 * The CRC covers VER..PAYLOAD. Responses set CMD bit 7 and carry either the
 * answer or a single error byte.
 *
 * Only read-only commands exist. Anything unknown, oversized or mis-checksummed
 * is rejected with an error frame; the receiver resynchronises on the next SOF.
 */

#define H700_SERVICE_SOF 0xA5u
#define H700_SERVICE_VER 0x01u
#define H700_SERVICE_MAX_PAYLOAD 32u
#define H700_SERVICE_RESP_FLAG 0x80u

enum h700_service_cmd {
    H700_CMD_PING = 0x01,       /* echoes up to 4 bytes */
    H700_CMD_INFO = 0x02,       /* ver, feeds, uptime ticks */
    H700_CMD_WDT_STATUS = 0x03, /* raw CTRL/CFG/MODE */
    H700_CMD_MEM_READ = 0x04    /* addr u32 + len u8, read-only window */
};

enum h700_service_error {
    H700_ERR_NONE = 0,
    H700_ERR_BAD_CRC = 1,
    H700_ERR_BAD_LEN = 2,
    H700_ERR_UNKNOWN_CMD = 3,
    H700_ERR_BAD_ARG = 4
};

/* MEM_READ performs raw 32-bit reads over a broad address window that
 * includes MMIO. It issues no writes, but some MMIO reads can have hardware
 * side effects; callers must request only independently known-safe addresses. */
#define H700_SERVICE_MEM_MIN 0x03000000u
#define H700_SERVICE_MEM_MAX 0x50200000u
#define H700_SERVICE_MEM_ALIGN 4u

struct h700_service_io {
    void *ctx;
    void (*tx)(void *ctx, uint8_t byte);
    uint32_t (*now)(void *ctx);
    uint32_t (*tick_period)(void *ctx);
    uint32_t (*read32)(void *ctx, uint32_t address);
    void (*write32)(void *ctx, uint32_t address, uint32_t value);
};

struct h700_service {
    uint32_t start;
    uint32_t last_feed;
    uint32_t last_beat;
    uint32_t feeds;
    uint32_t frames_ok;
    uint32_t frames_bad;
    uint8_t state;
    uint8_t cmd;
    uint8_t len;
    uint8_t index;
    uint8_t crc_hi;
    uint8_t payload[H700_SERVICE_MAX_PAYLOAD];
    uint16_t crc;
};

void h700_service_init(struct h700_service *service, uint32_t now);
void h700_service_rx_byte(struct h700_service *service,
                          const struct h700_service_io *io, uint8_t byte);
void h700_service_poll_wdt(struct h700_service *service,
                           const struct h700_service_io *io);

/*
 * One iteration of the product loop: schedule the watchdog, drain every
 * available RX byte through the parser, and report when `beat_ticks` reloads
 * have elapsed. `rx` returns 1 with a byte, 0 when empty (same contract as the
 * UART helper). Returns 1 on a heartbeat iteration, 0 otherwise.
 */
int h700_service_step(struct h700_service *service,
                      const struct h700_service_io *io,
                      int (*rx)(void *ctx, uint8_t *byte), void *rx_ctx,
                      uint32_t beat_ticks);
uint16_t h700_service_crc16(const uint8_t *data, uint32_t length);

#endif /* H700_SERVICE_H */
