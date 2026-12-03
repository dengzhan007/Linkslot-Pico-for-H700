/*
 * P4 shim footprint audit.
 *
 * This is not a runnable shim: it exists so the linker keeps the code the P4
 * shim actually needs (payload contract + read-only FAT stack) and so the
 * resulting image can be measured against the 32 KiB BL33 slot. Every call
 * here targets a stub, so linking never pulls in a device driver or MMIO.
 */
#include "h700_shim_payload.h"
#include "h700_shim_boot.h"
#include "fat_ro.h"

static unsigned char g_block[512];
static unsigned char g_window[256];

static unsigned audit_read(void *context, uint32_t lba, uint32_t count, void *buffer)
{
    unsigned index;
    (void)context;
    (void)lba;
    (void)count;
    for (index = 0u; index < sizeof(g_block); ++index)
        ((unsigned char *)buffer)[index] = g_block[index];
    return count;
}

static uint32_t audit_size(void *context)
{
    (void)context;
    return 0u;
}

static int audit_read_at(void *context, uint32_t offset, void *destination, uint32_t length)
{
    unsigned index;
    (void)context;
    (void)offset;
    for (index = 0u; index < length; ++index)
        ((unsigned char *)destination)[index] = g_block[index];
    return 0;
}

static void audit_jump(void *context, uint32_t entry)
{
    (void)context;
    (void)entry;
}

/*
 * Size audit only: LK supplies this helper from libgcc. A weak fallback keeps
 * the -nostdlib audit image linkable, while a real libgcc/compiler-rt
 * definition still wins whenever one is linked.
 */
typedef struct {
    unsigned long long quotient;
    unsigned long long remainder;
} h700_udivmod_result;

__attribute__((weak)) h700_udivmod_result
__aeabi_uldivmod(unsigned long long numerator, unsigned long long denominator)
{
    h700_udivmod_result result;
    (void)numerator;
    (void)denominator;
    result.quotient = 0ull;
    result.remainder = 0ull;
    return result;
}

int h700_shim_size_audit(void)
{
    fat_vol volume;
    fat_file file;
    struct h700_shim_source source;
    struct h700_shim_window window;
    struct h700_shim_target target;
    uint32_t total = 0u;

    if (fat_mount(&volume, audit_read, 0) == 0) {
        if (fat_open(&volume, "PAYLOAD.BIN", &file) == 0)
            total += fat_read(&file, 0u, g_block, 16u);
    }

    source.context = 0;
    source.size = audit_size;
    source.read_at = audit_read_at;
    window.base = 0x50000000u;
    window.size = (uint32_t)sizeof(g_window);
    window.destination = g_window;
    target.context = 0;
    target.jump = audit_jump;
    total += (uint32_t)h700_shim_boot(&target, &window, &source, 0, 0);
    return (int)total;
}