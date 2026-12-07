/*
 * Segmented load metering for the H700 shim.
 *
 * The load budget has to be split into the part spent moving bytes and the
 * part spent checking them, otherwise a slow card and a slow CRC are
 * indistinguishable in the capture. The loader reads a 64 KiB chunk and then
 * CRCs it, so wall-clock gaps between reads cannot separate the two phases:
 * the caller must bracket each phase and hand the deltas here.
 *
 * This module is pure arithmetic over caller-supplied counter deltas. It does
 * not read CNTPCT itself, which keeps it host-testable; the shim backend
 * supplies deltas from its existing 24 MHz counter.
 */
#ifndef H700_METER_H
#define H700_METER_H

#include <stdint.h>

struct h700_meter {
    uint32_t start;
    uint32_t read_counts;
    uint32_t crc_counts;
    uint32_t bytes;
    uint8_t started;
};

struct h700_meter_totals {
    uint32_t total_counts;
    uint32_t read_counts;
    uint32_t crc_counts;
    uint32_t other_counts;
    uint32_t bytes;
    uint32_t sectors;
};

static inline void h700_meter_begin(struct h700_meter *meter, uint32_t now)
{
    if (meter == 0)
        return;
    meter->start = now;
    meter->read_counts = 0u;
    meter->crc_counts = 0u;
    meter->bytes = 0u;
    meter->started = 1u;
}

static inline void h700_meter_add_read(struct h700_meter *meter, uint32_t delta)
{
    if (meter == 0 || meter->started == 0u)
        return;
    meter->read_counts += delta;
}

static inline void h700_meter_add_crc(struct h700_meter *meter, uint32_t delta)
{
    if (meter == 0 || meter->started == 0u)
        return;
    meter->crc_counts += delta;
}

static inline void h700_meter_add_bytes(struct h700_meter *meter, uint32_t bytes)
{
    if (meter == 0 || meter->started == 0u)
        return;
    meter->bytes += bytes;
}

/*
 * 0 when the segments add up; -1 when the meter never started, the byte count
 * is not a whole number of 512-byte sectors, or the phases claim more time
 * than the whole interval (which means a delta was recorded outside the
 * window or the counter went backwards).
 */
static inline int h700_meter_finish(const struct h700_meter *meter, uint32_t now,
                                    struct h700_meter_totals *out)
{
    uint32_t total;

    if (meter == 0 || out == 0 || meter->started == 0u)
        return -1;

    total = now - meter->start;
    if ((uint64_t)meter->read_counts + meter->crc_counts > total)
        return -1;
    if ((meter->bytes % 512u) != 0u)
        return -1;

    out->total_counts = total;
    out->read_counts = meter->read_counts;
    out->crc_counts = meter->crc_counts;
    out->other_counts = total - meter->read_counts - meter->crc_counts;
    out->bytes = meter->bytes;
    out->sectors = meter->bytes / 512u;
    return 0;
}

#endif /* H700_METER_H */
