/*
 * P4 shim payload contract: bounded load, verify, then jump.
 *
 * The 32 KiB BL33 loader extent cannot host the B-stage runtime, so the shim
 * reads a second-stage payload from the boot-partition FAT into a caller-owned
 * DRAM window, verifies it completely, and only then transfers control. Any
 * failure returns a distinct reason and never reaches the jump callback.
 *
 * This module performs no file-system, block-device or MMIO access of its own:
 * the caller supplies a bounded read callback. It never selects a DRAM window
 * and never hardcodes one; the window is a board decision that stays behind
 * the existing memory-ownership gate.
 */
#ifndef H700_SHIM_PAYLOAD_H
#define H700_SHIM_PAYLOAD_H

#include <stdint.h>

#define H700_SHIM_HEADER_SIZE   64u
#define H700_SHIM_API_VERSION   1u
#define H700_SHIM_ARCH_ARMV7A   1u
#define H700_SHIM_MAGIC         0x31594150u /* bytes "PAY1" in LE order */

/* The loader extent the payload must never overlap. */
#define H700_SHIM_LOADER_BASE   0x4a000000u
#define H700_SHIM_LOADER_END    0x4a008000u

/*
 * Little-endian on-disk header, 64 bytes. header_crc32 covers the 64 header
 * bytes with its own field treated as zero; payload_crc32 covers the payload
 * bytes that follow the header.
 */
struct h700_shim_header {
    uint32_t magic;
    uint32_t header_size;
    uint32_t api_version;
    uint32_t arch;
    uint32_t load_addr;
    uint32_t payload_size;
    uint32_t entry_addr;
    uint32_t header_crc32;
    uint32_t payload_crc32;
    uint32_t flags;
    uint32_t reserved[6];
};

/* Compile-time size guard; a padding change must fail the build. */
typedef char h700_shim_header_size_check[
    (sizeof(struct h700_shim_header) == H700_SHIM_HEADER_SIZE) ? 1 : -1];

struct h700_shim_window {
    /* Physical base the payload is linked for. */
    uint32_t base;
    uint32_t size;
    /* Write target for base; host tests pass a buffer, target passes (void *)base. */
    uint8_t *destination;
};

struct h700_shim_source {
    void *context;
    /* File size in bytes; 0 means an empty or unreadable source. */
    uint32_t (*size)(void *context);
    /* Must fill exactly length bytes at offset, or return non-zero. */
    int (*read_at)(void *context, uint32_t offset, void *destination, uint32_t length);
};

struct h700_shim_target {
    void *context;
    /* Called once, after full verification, and must not return. */
    void (*jump)(void *context, uint32_t entry_addr);
};

enum h700_shim_result {
    H700_SHIM_OK = 0,
    H700_SHIM_INVALID_ARGUMENT = -1,
    H700_SHIM_WINDOW_INVALID = -2,
    H700_SHIM_SOURCE_TOO_SMALL = -3,
    H700_SHIM_READ_FAILED = -4,
    H700_SHIM_BAD_MAGIC = -5,
    H700_SHIM_BAD_HEADER_SIZE = -6,
    H700_SHIM_BAD_API_VERSION = -7,
    H700_SHIM_BAD_ARCH = -8,
    H700_SHIM_BAD_LOAD_ADDR = -9,
    H700_SHIM_BAD_PAYLOAD_SIZE = -10,
    H700_SHIM_BAD_ENTRY = -11,
    H700_SHIM_HEADER_CRC_MISMATCH = -12,
    H700_SHIM_PAYLOAD_CRC_MISMATCH = -13,
    /* A/B: neither slot could even be opened. */
    H700_SHIM_NO_SLOT = -14,
    H700_SHIM_DEADLINE_EXPIRED = -15
};

struct h700_shim_report {
    uint32_t file_size;
    uint32_t payload_size;
    uint32_t load_addr;
    uint32_t entry_addr;
    uint32_t header_crc32;  /* computed */
    uint32_t payload_crc32; /* computed */
};

/*
 * Validate the window, read and validate the header, copy the payload into the
 * window while computing its CRC, and jump only when everything matches.
 *
 * Check order is fixed: arguments, window, file size, header read, magic,
 * header size, API version, architecture, load address, payload size, entry,
 * header CRC, bounded file size, payload copy, payload CRC.
 */
enum h700_shim_result h700_shim_load_and_jump(
    const struct h700_shim_target *target,
    const struct h700_shim_window *window,
    const struct h700_shim_source *source,
    struct h700_shim_report *report);

/* Streaming CRC-32 (IEEE 802.3, reflected, init 0xFFFFFFFF, final xor). */
uint32_t h700_shim_crc32(uint32_t crc, const void *data, uint32_t length);

/*
 * Observation hook for the two CRC checks. It is called with the value just
 * computed and the value stored in the header *before* the verdict is applied,
 * so a mismatch is reportable instead of only aborting the load. Weak no-op by
 * default; a board backend overrides it to print markers.
 */
enum {
    H700_SHIM_OBSERVE_HEADER_CRC = 1,
    H700_SHIM_OBSERVE_PAYLOAD_CRC = 2
};
void h700_shim_boot_observe(uint32_t kind, uint32_t computed, uint32_t expected);

/* Nonzero means the platform timer is invalid or the global boot budget elapsed. */
int h700_shim_deadline_expired(void);

/* Stable diagnostic name; returns static storage and never allocates. */
const char *h700_shim_result_name(enum h700_shim_result result);

#endif /* H700_SHIM_PAYLOAD_H */