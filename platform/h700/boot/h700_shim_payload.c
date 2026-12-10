/*
 * P4 shim payload loader. See h700_shim_payload.h.
 *
 * Pure C over caller memory: no libc, no allocation, no MMIO, no file system.
 * It can therefore be linked into the freestanding BL33 shim and exercised on
 * the host against a synthetic source.
 */
#include "h700_shim_payload.h"

#define H700_SHIM_COPY_CHUNK 4096u

/* Weak default: the loader stays usable on host and in images without a
 * printing backend. A board backend overrides this to emit markers. */
__attribute__((weak)) void h700_shim_boot_observe(uint32_t kind, uint32_t computed,
                                                  uint32_t expected)
{
    (void)kind;
    (void)computed;
    (void)expected;
}

/*
 * Optional phase brackets for the load meter. The shim backend overrides these
 * to time CRC separately from the card reads; every other link keeps the no-op
 * definition, so the loader stays testable on its own.
 */
__attribute__((weak)) int h700_shim_deadline_expired(void)
{
    return 0;
}

__attribute__((weak)) void h700_shim_meter_crc_begin(void)
{
}

__attribute__((weak)) void h700_shim_meter_crc_end(void)
{
}

static uint32_t h700_shim_read_le32(const uint8_t *bytes)
{
    return (uint32_t)bytes[0] |
           ((uint32_t)bytes[1] << 8) |
           ((uint32_t)bytes[2] << 16) |
           ((uint32_t)bytes[3] << 24);
}

static void h700_shim_write_le32(uint8_t *bytes, uint32_t value)
{
    bytes[0] = (uint8_t)(value & 0xffu);
    bytes[1] = (uint8_t)((value >> 8) & 0xffu);
    bytes[2] = (uint8_t)((value >> 16) & 0xffu);
    bytes[3] = (uint8_t)((value >> 24) & 0xffu);
}

uint32_t h700_shim_crc32(uint32_t crc, const void *data, uint32_t length)
{
    const uint8_t *bytes = (const uint8_t *)data;
    uint32_t value = crc ^ 0xffffffffu;
    uint32_t index;

    if (bytes == 0 && length != 0u)
        return crc;
    for (index = 0u; index < length; ++index) {
        unsigned bit;
        value ^= bytes[index];
        for (bit = 0u; bit < 8u; ++bit)
            value = (value >> 1) ^ (0xedb88320u & (0u - (value & 1u)));
    }
    return value ^ 0xffffffffu;
}

static int h700_shim_window_valid(const struct h700_shim_window *window)
{
    uint32_t end;

    if (window->destination == 0 || window->size == 0u)
        return 0;
    if ((window->base & 3u) != 0u)
        return 0;
    if (window->size > 0xffffffffu - window->base)
        return 0;
    end = window->base + window->size;
    if (window->base < H700_SHIM_LOADER_END && end > H700_SHIM_LOADER_BASE)
        return 0;
    return 1;
}

static enum h700_shim_result h700_shim_check_header(
    const struct h700_shim_header *header,
    const struct h700_shim_window *window)
{
    if (header->magic != H700_SHIM_MAGIC)
        return H700_SHIM_BAD_MAGIC;
    if (header->header_size != H700_SHIM_HEADER_SIZE)
        return H700_SHIM_BAD_HEADER_SIZE;
    if (header->api_version != H700_SHIM_API_VERSION)
        return H700_SHIM_BAD_API_VERSION;
    if (header->arch != H700_SHIM_ARCH_ARMV7A)
        return H700_SHIM_BAD_ARCH;
    if (header->load_addr != window->base)
        return H700_SHIM_BAD_LOAD_ADDR;
    if (header->payload_size == 0u || (header->payload_size & 3u) != 0u)
        return H700_SHIM_BAD_PAYLOAD_SIZE;
    if (header->payload_size > window->size)
        return H700_SHIM_BAD_PAYLOAD_SIZE;
    if (header->entry_addr < window->base)
        return H700_SHIM_BAD_ENTRY;
    if (header->entry_addr - window->base >= header->payload_size)
        return H700_SHIM_BAD_ENTRY;
    if ((header->entry_addr & 3u) != 0u)
        return H700_SHIM_BAD_ENTRY;
    return H700_SHIM_OK;
}

enum h700_shim_result h700_shim_load_and_jump(
    const struct h700_shim_target *target,
    const struct h700_shim_window *window,
    const struct h700_shim_source *source,
    struct h700_shim_report *report)
{
    uint8_t raw[H700_SHIM_HEADER_SIZE];
    struct h700_shim_header header;
    uint32_t file_size;
    uint32_t header_crc;
    uint32_t crc;
    uint32_t offset;
    enum h700_shim_result result;

    if (report != 0) {
        report->file_size = 0u;
        report->payload_size = 0u;
        report->load_addr = 0u;
        report->entry_addr = 0u;
        report->header_crc32 = 0u;
        report->payload_crc32 = 0u;
    }

    if (h700_shim_deadline_expired())
        return H700_SHIM_DEADLINE_EXPIRED;
    if (target == 0 || target->jump == 0 || window == 0 || source == 0 ||
        source->size == 0 || source->read_at == 0)
        return H700_SHIM_INVALID_ARGUMENT;
    if (!h700_shim_window_valid(window))
        return H700_SHIM_WINDOW_INVALID;

    if (h700_shim_deadline_expired())
        return H700_SHIM_DEADLINE_EXPIRED;
    file_size = source->size(source->context);
    if (h700_shim_deadline_expired())
        return H700_SHIM_DEADLINE_EXPIRED;
    if (report != 0)
        report->file_size = file_size;
    if (file_size < H700_SHIM_HEADER_SIZE)
        return H700_SHIM_SOURCE_TOO_SMALL;

    if (h700_shim_deadline_expired())
        return H700_SHIM_DEADLINE_EXPIRED;
    if (source->read_at(source->context, 0u, raw, H700_SHIM_HEADER_SIZE) != 0)
        return h700_shim_deadline_expired() ? H700_SHIM_DEADLINE_EXPIRED : H700_SHIM_READ_FAILED;
    if (h700_shim_deadline_expired())
        return H700_SHIM_DEADLINE_EXPIRED;

    header.magic = h700_shim_read_le32(raw + 0u);
    header.header_size = h700_shim_read_le32(raw + 4u);
    header.api_version = h700_shim_read_le32(raw + 8u);
    header.arch = h700_shim_read_le32(raw + 12u);
    header.load_addr = h700_shim_read_le32(raw + 16u);
    header.payload_size = h700_shim_read_le32(raw + 20u);
    header.entry_addr = h700_shim_read_le32(raw + 24u);
    header.header_crc32 = h700_shim_read_le32(raw + 28u);
    header.payload_crc32 = h700_shim_read_le32(raw + 32u);
    header.flags = h700_shim_read_le32(raw + 36u);

    result = h700_shim_check_header(&header, window);
    if (result != H700_SHIM_OK)
        return result;

    /* The header CRC covers the header with its own field zeroed. */
    h700_shim_write_le32(raw + 28u, 0u);
    h700_shim_meter_crc_begin();
    header_crc = h700_shim_crc32(0u, raw, H700_SHIM_HEADER_SIZE);
    h700_shim_meter_crc_end();
    if (h700_shim_deadline_expired())
        return H700_SHIM_DEADLINE_EXPIRED;
    if (report != 0)
        report->header_crc32 = header_crc;
    h700_shim_boot_observe(H700_SHIM_OBSERVE_HEADER_CRC, header_crc,
                           header.header_crc32);
    if (header_crc != header.header_crc32)
        return H700_SHIM_HEADER_CRC_MISMATCH;

    if (header.payload_size > 0xffffffffu - H700_SHIM_HEADER_SIZE)
        return H700_SHIM_SOURCE_TOO_SMALL;
    if (file_size < H700_SHIM_HEADER_SIZE + header.payload_size)
        return H700_SHIM_SOURCE_TOO_SMALL;

    crc = 0u;
    offset = 0u;
    while (offset < header.payload_size) {
        uint32_t chunk = header.payload_size - offset;
        if (chunk > H700_SHIM_COPY_CHUNK)
            chunk = H700_SHIM_COPY_CHUNK;
        if (h700_shim_deadline_expired())
            return H700_SHIM_DEADLINE_EXPIRED;
        if (source->read_at(source->context, H700_SHIM_HEADER_SIZE + offset,
                            window->destination + offset, chunk) != 0)
            return h700_shim_deadline_expired() ? H700_SHIM_DEADLINE_EXPIRED : H700_SHIM_READ_FAILED;
        if (h700_shim_deadline_expired())
            return H700_SHIM_DEADLINE_EXPIRED;
        h700_shim_meter_crc_begin();
        crc = h700_shim_crc32(crc, window->destination + offset, chunk);
        h700_shim_meter_crc_end();
        if (h700_shim_deadline_expired())
            return H700_SHIM_DEADLINE_EXPIRED;
        offset += chunk;
    }
    if (report != 0) {
        report->payload_size = header.payload_size;
        report->load_addr = header.load_addr;
        report->entry_addr = header.entry_addr;
        report->payload_crc32 = crc;
    }
    h700_shim_boot_observe(H700_SHIM_OBSERVE_PAYLOAD_CRC, crc,
                           header.payload_crc32);
    if (crc != header.payload_crc32)
        return H700_SHIM_PAYLOAD_CRC_MISMATCH;

    if (h700_shim_deadline_expired())
        return H700_SHIM_DEADLINE_EXPIRED;
    target->jump(target->context, header.entry_addr);
    return H700_SHIM_OK;
}

const char *h700_shim_result_name(enum h700_shim_result result)
{
    switch (result) {
    case H700_SHIM_OK:
        return "ok";
    case H700_SHIM_INVALID_ARGUMENT:
        return "invalid-argument";
    case H700_SHIM_WINDOW_INVALID:
        return "window-invalid";
    case H700_SHIM_SOURCE_TOO_SMALL:
        return "source-too-small";
    case H700_SHIM_READ_FAILED:
        return "read-failed";
    case H700_SHIM_BAD_MAGIC:
        return "bad-magic";
    case H700_SHIM_BAD_HEADER_SIZE:
        return "bad-header-size";
    case H700_SHIM_BAD_API_VERSION:
        return "bad-api-version";
    case H700_SHIM_BAD_ARCH:
        return "bad-arch";
    case H700_SHIM_BAD_LOAD_ADDR:
        return "bad-load-address";
    case H700_SHIM_BAD_PAYLOAD_SIZE:
        return "bad-payload-size";
    case H700_SHIM_BAD_ENTRY:
        return "bad-entry";
    case H700_SHIM_HEADER_CRC_MISMATCH:
        return "header-crc-mismatch";
    case H700_SHIM_NO_SLOT:
        return "no-slot";
    case H700_SHIM_DEADLINE_EXPIRED:
        return "deadline-expired";
    case H700_SHIM_PAYLOAD_CRC_MISMATCH:
        return "payload-crc-mismatch";
    }
    return "unknown";
}