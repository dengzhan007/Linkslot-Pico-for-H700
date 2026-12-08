#include "h700_service.h"

#include "h700_payload_wdt.h"

enum {
    RX_SOF = 0,
    RX_VER,
    RX_CMD,
    RX_LEN,
    RX_PAYLOAD,
    RX_CRC_HI,
    RX_CRC_LO
};

static uint16_t crc_step(uint16_t crc, uint8_t byte)
{
    int bit;

    crc ^= (uint16_t)byte << 8;
    for (bit = 0; bit < 8; ++bit) {
        if ((crc & 0x8000u) != 0u)
            crc = (uint16_t)((crc << 1) ^ 0x1021u);
        else
            crc = (uint16_t)(crc << 1);
    }
    return crc;
}

uint16_t h700_service_crc16(const uint8_t *data, uint32_t length)
{
    uint16_t crc = 0xFFFFu;
    uint32_t i;

    for (i = 0u; i < length; ++i)
        crc = crc_step(crc, data[i]);
    return crc;
}

static void send_frame(const struct h700_service_io *io, uint8_t cmd,
                       const uint8_t *payload, uint8_t length)
{
    uint16_t crc = 0xFFFFu;
    uint8_t i;

    io->tx(io->ctx, H700_SERVICE_SOF);
    crc = crc_step(crc, H700_SERVICE_VER);
    io->tx(io->ctx, H700_SERVICE_VER);
    crc = crc_step(crc, (uint8_t)(cmd | H700_SERVICE_RESP_FLAG));
    io->tx(io->ctx, (uint8_t)(cmd | H700_SERVICE_RESP_FLAG));
    crc = crc_step(crc, length);
    io->tx(io->ctx, length);
    for (i = 0u; i < length; ++i) {
        crc = crc_step(crc, payload[i]);
        io->tx(io->ctx, payload[i]);
    }
    io->tx(io->ctx, (uint8_t)(crc >> 8));
    io->tx(io->ctx, (uint8_t)(crc & 0xffu));
}

static void send_error(const struct h700_service_io *io, uint8_t cmd, uint8_t error)
{
    send_frame(io, cmd, &error, 1u);
}

static uint32_t read_le32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static void put_le32(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)(value & 0xffu);
    p[1] = (uint8_t)((value >> 8) & 0xffu);
    p[2] = (uint8_t)((value >> 16) & 0xffu);
    p[3] = (uint8_t)((value >> 24) & 0xffu);
}

static void dispatch(struct h700_service *service, const struct h700_service_io *io)
{
    uint8_t out[H700_SERVICE_MAX_PAYLOAD];
    uint32_t now = io->now(io->ctx);
    uint32_t period = io->tick_period(io->ctx);

    switch (service->cmd) {
    case H700_CMD_PING:
        if (service->len > 4u) {
            send_error(io, service->cmd, H700_ERR_BAD_ARG);
            return;
        }
        send_frame(io, service->cmd, service->payload, service->len);
        return;

    case H700_CMD_INFO:
        out[0] = H700_SERVICE_VER;
        put_le32(out + 1u, service->feeds);
        put_le32(out + 5u, period == 0u ? 0u : (now - service->start) / period);
        send_frame(io, service->cmd, out, 9u);
        return;

    case H700_CMD_WDT_STATUS:
        put_le32(out + 0u, io->read32(io->ctx, H700_WDT_CTRL));
        put_le32(out + 4u, io->read32(io->ctx, H700_WDT_CFG));
        put_le32(out + 8u, io->read32(io->ctx, H700_WDT_MODE));
        send_frame(io, service->cmd, out, 12u);
        return;

    case H700_CMD_MEM_READ: {
        uint32_t address;
        uint8_t length;
        uint8_t i;

        if (service->len != 5u) {
            send_error(io, service->cmd, H700_ERR_BAD_ARG);
            return;
        }
        address = read_le32(service->payload);
        length = service->payload[4];
        /* read32 accesses whole words: reject partial words and avoid
         * uint32_t wrap in the exclusive-end range check. */
        if (length == 0u || length > 32u || (length & 3u) != 0u ||
            (address % H700_SERVICE_MEM_ALIGN) != 0u ||
            address < H700_SERVICE_MEM_MIN ||
            address > H700_SERVICE_MEM_MAX - length) {
            send_error(io, service->cmd, H700_ERR_BAD_ARG);
            return;
        }
        for (i = 0u; i < length; i += 4u) {
            uint32_t word = io->read32(io->ctx, address + i);
            out[i + 0u] = (uint8_t)(word & 0xffu);
            out[i + 1u] = (uint8_t)((word >> 8) & 0xffu);
            out[i + 2u] = (uint8_t)((word >> 16) & 0xffu);
            out[i + 3u] = (uint8_t)((word >> 24) & 0xffu);
        }
        send_frame(io, service->cmd, out, length);
        return;
    }

    default:
        send_error(io, service->cmd, H700_ERR_UNKNOWN_CMD);
        return;
    }
}

void h700_service_init(struct h700_service *service, uint32_t now)
{
    uint32_t i;

    service->start = now;
    service->last_feed = now;
    service->last_beat = 0u;
    service->feeds = 0u;
    service->frames_ok = 0u;
    service->frames_bad = 0u;
    service->state = RX_SOF;
    service->cmd = 0u;
    service->len = 0u;
    service->index = 0u;
    service->crc_hi = 0u;
    service->crc = 0xFFFFu;
    for (i = 0u; i < H700_SERVICE_MAX_PAYLOAD; ++i)
        service->payload[i] = 0u;
}

void h700_service_rx_byte(struct h700_service *service,
                          const struct h700_service_io *io, uint8_t byte)
{
    switch (service->state) {
    case RX_SOF:
        if (byte == H700_SERVICE_SOF) {
            service->crc = 0xFFFFu;
            service->state = RX_VER;
        }
        return;

    case RX_VER:
        service->crc = crc_step(service->crc, byte);
        if (byte != H700_SERVICE_VER) {
            ++service->frames_bad;
            service->state = (byte == H700_SERVICE_SOF) ? RX_VER : RX_SOF;
            return;
        }
        service->state = RX_CMD;
        return;

    case RX_CMD:
        service->crc = crc_step(service->crc, byte);
        service->cmd = byte;
        service->state = RX_LEN;
        return;

    case RX_LEN:
        service->crc = crc_step(service->crc, byte);
        service->len = byte;
        service->index = 0u;
        if (byte > H700_SERVICE_MAX_PAYLOAD) {
            ++service->frames_bad;
            send_error(io, service->cmd, H700_ERR_BAD_LEN);
            service->state = RX_SOF;
            return;
        }
        service->state = (byte == 0u) ? RX_CRC_HI : RX_PAYLOAD;
        return;

    case RX_PAYLOAD:
        service->crc = crc_step(service->crc, byte);
        service->payload[service->index++] = byte;
        if (service->index >= service->len)
            service->state = RX_CRC_HI;
        return;

    case RX_CRC_HI:
        service->crc_hi = byte;
        service->state = RX_CRC_LO;
        return;

    case RX_CRC_LO: {
        uint16_t received = (uint16_t)(((uint16_t)service->crc_hi << 8) | byte);
        service->state = RX_SOF;
        if (received != service->crc) {
            ++service->frames_bad;
            send_error(io, service->cmd, H700_ERR_BAD_CRC);
            return;
        }
        ++service->frames_ok;
        dispatch(service, io);
        return;
    }

    default:
        service->state = RX_SOF;
        return;
    }
}

void h700_service_poll_wdt(struct h700_service *service,
                           const struct h700_service_io *io)
{
    uint32_t period = io->tick_period(io->ctx);
    uint32_t now;
    uint32_t guard = 0u;

    if (period == 0u)
        return;
    now = io->now(io->ctx);
    while ((uint32_t)(now - service->last_feed) >= period) {
        io->write32(io->ctx, H700_WDT_CTRL, H700_WDT_RELOAD);
        service->last_feed += period;
        ++service->feeds;
        if (++guard > 1000000u) { /* absurd gap: resynchronise instead of spinning */
            service->last_feed = now;
            break;
        }
    }
}

int h700_service_step(struct h700_service *service,
                      const struct h700_service_io *io,
                      int (*rx)(void *ctx, uint8_t *byte), void *rx_ctx,
                      uint32_t beat_ticks)
{
    uint8_t byte;

    h700_service_poll_wdt(service, io);
    while (rx != 0) {
        int got = rx(rx_ctx, &byte);
        if (got != 1)
            break;
        h700_service_rx_byte(service, io, byte);
    }
    if (beat_ticks != 0u &&
        (uint32_t)(service->feeds - service->last_beat) >= beat_ticks) {
        service->last_beat = service->feeds;
        return 1;
    }
    return 0;
}
