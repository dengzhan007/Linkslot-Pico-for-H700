#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "h700_service.h"

struct test_context {
    uint8_t tx[128];
    unsigned int tx_length;
    unsigned int read_count;
    unsigned int write_count;
    uint32_t last_read;
};

static void test_tx(void *opaque, uint8_t byte)
{
    struct test_context *ctx = opaque;
    if (ctx->tx_length < sizeof(ctx->tx))
        ctx->tx[ctx->tx_length++] = byte;
}

static uint32_t test_now(void *opaque)
{
    (void)opaque;
    return 100u;
}

static uint32_t test_period(void *opaque)
{
    (void)opaque;
    return 10u;
}

static uint32_t test_read32(void *opaque, uint32_t address)
{
    struct test_context *ctx = opaque;
    ++ctx->read_count;
    ctx->last_read = address;
    return address ^ 0xa5a55a5au;
}

static void test_write32(void *opaque, uint32_t address, uint32_t value)
{
    struct test_context *ctx = opaque;
    (void)address;
    (void)value;
    ++ctx->write_count;
}

static int fail(const char *message)
{
    fprintf(stderr, "FAIL: %s\n", message);
    return 1;
}

static void reset_capture(struct test_context *ctx)
{
    ctx->tx_length = 0u;
    ctx->read_count = 0u;
    ctx->write_count = 0u;
    ctx->last_read = 0u;
}

static void send_mem_read(struct h700_service *service,
                          const struct h700_service_io *io,
                          uint32_t address, uint8_t length)
{
    uint8_t frame[11];
    uint16_t crc;
    unsigned int i;

    frame[0] = H700_SERVICE_SOF;
    frame[1] = H700_SERVICE_VER;
    frame[2] = H700_CMD_MEM_READ;
    frame[3] = 5u;
    frame[4] = (uint8_t)address;
    frame[5] = (uint8_t)(address >> 8);
    frame[6] = (uint8_t)(address >> 16);
    frame[7] = (uint8_t)(address >> 24);
    frame[8] = length;
    crc = h700_service_crc16(frame + 1, 8u);
    frame[9] = (uint8_t)(crc >> 8);
    frame[10] = (uint8_t)crc;

    for (i = 0u; i < sizeof(frame); ++i)
        h700_service_rx_byte(service, io, frame[i]);
}

static int expect_error(const struct test_context *ctx, uint8_t error)
{
    uint16_t actual;
    uint16_t expected;

    if (ctx->tx_length != 7u || ctx->tx[0] != H700_SERVICE_SOF ||
        ctx->tx[1] != H700_SERVICE_VER ||
        ctx->tx[2] != (uint8_t)(H700_CMD_MEM_READ | H700_SERVICE_RESP_FLAG) ||
        ctx->tx[3] != 1u || ctx->tx[4] != error)
        return 0;
    actual = (uint16_t)(((uint16_t)ctx->tx[5] << 8) | ctx->tx[6]);
    expected = h700_service_crc16(ctx->tx + 1, 4u);
    return actual == expected;
}

static int expect_word(const struct test_context *ctx, uint32_t address)
{
    uint32_t value = address ^ 0xa5a55a5au;
    uint16_t actual;
    uint16_t expected;

    if (ctx->tx_length != 10u || ctx->tx[0] != H700_SERVICE_SOF ||
        ctx->tx[1] != H700_SERVICE_VER ||
        ctx->tx[2] != (uint8_t)(H700_CMD_MEM_READ | H700_SERVICE_RESP_FLAG) ||
        ctx->tx[3] != 4u)
        return 0;
    if (ctx->tx[4] != (uint8_t)value ||
        ctx->tx[5] != (uint8_t)(value >> 8) ||
        ctx->tx[6] != (uint8_t)(value >> 16) ||
        ctx->tx[7] != (uint8_t)(value >> 24))
        return 0;
    actual = (uint16_t)(((uint16_t)ctx->tx[8] << 8) | ctx->tx[9]);
    expected = h700_service_crc16(ctx->tx + 1, 7u);
    return actual == expected;
}

int main(void)
{
    struct test_context ctx;
    struct h700_service service;
    struct h700_service_io io;

    memset(&ctx, 0, sizeof(ctx));
    io.ctx = &ctx;
    io.tx = test_tx;
    io.now = test_now;
    io.tick_period = test_period;
    io.read32 = test_read32;
    io.write32 = test_write32;
    h700_service_init(&service, test_now(&ctx));

    /* First and last complete words in the declared window remain readable. */
    send_mem_read(&service, &io, H700_SERVICE_MEM_MIN, 4u);
    if (ctx.read_count != 1u || ctx.last_read != H700_SERVICE_MEM_MIN ||
        !expect_word(&ctx, H700_SERVICE_MEM_MIN))
        return fail("valid lower-bound read");

    reset_capture(&ctx);
    send_mem_read(&service, &io, H700_SERVICE_MEM_MAX - 4u, 4u);
    if (ctx.read_count != 1u || ctx.last_read != H700_SERVICE_MEM_MAX - 4u ||
        !expect_word(&ctx, H700_SERVICE_MEM_MAX - 4u))
        return fail("valid final word read");

    /* A wrapped 32-bit end must never authorize an arbitrary high address. */
    reset_capture(&ctx);
    send_mem_read(&service, &io, 0xfffffffcu, 4u);
    if (ctx.read_count != 0u || !expect_error(&ctx, H700_ERR_BAD_ARG))
        return fail("uint32 address-plus-length overflow");

    reset_capture(&ctx);
    send_mem_read(&service, &io, H700_SERVICE_MEM_MAX - 4u, 8u);
    if (ctx.read_count != 0u || !expect_error(&ctx, H700_ERR_BAD_ARG))
        return fail("read extending beyond exclusive upper bound");

    reset_capture(&ctx);
    send_mem_read(&service, &io, H700_SERVICE_MEM_MIN, 1u);
    if (ctx.read_count != 0u || !expect_error(&ctx, H700_ERR_BAD_ARG))
        return fail("partial-word read rejected");

    reset_capture(&ctx);
    send_mem_read(&service, &io, H700_SERVICE_MEM_MIN, 0u);
    if (ctx.read_count != 0u || !expect_error(&ctx, H700_ERR_BAD_ARG))
        return fail("zero-length read rejected");

    reset_capture(&ctx);
    send_mem_read(&service, &io, H700_SERVICE_MEM_MIN + 1u, 4u);
    if (ctx.read_count != 0u || !expect_error(&ctx, H700_ERR_BAD_ARG))
        return fail("unaligned read rejected");

    if (ctx.write_count != 0u)
        return fail("MEM_READ must not write");

    puts("PASS: payload MEM_READ bounds, alignment, exact word length and read-only behavior");
    return 0;
}
