#include "h700_shim_install_fat.h"

#include "fat_wr.h"

#define PATH_MAX_BYTES 96u

static void slot_path(char *out, const char *name)
{
    static const char prefix[] = "/linkSlot/";
    unsigned index = 0u;
    unsigned cursor = 0u;

    while (prefix[index] != '\0')
        out[cursor++] = prefix[index++];
    while (*name != '\0' && cursor + 1u < PATH_MAX_BYTES)
        out[cursor++] = *name++;
    out[cursor] = '\0';
}

static int write_slot_file(void *context, const char *name,
                           const void *data, uint32_t length)
{
    const struct h700_shim_install_fat *fat =
        (const struct h700_shim_install_fat *)context;

    return fat_wr_put(fat->volume, "/linkSlot", name, data, length) == 0 ? 0 : 1;
}

static int verify_slot_file(void *context, const char *name,
                            const void *expected, uint32_t length)
{
    const struct h700_shim_install_fat *fat =
        (const struct h700_shim_install_fat *)context;
    const uint8_t *want = (const uint8_t *)expected;
    char path[PATH_MAX_BYTES];
    fat_file file;
    uint32_t offset = 0u;
    uint8_t chunk[64];
    unsigned index;

    slot_path(path, name);
    if (fat_open(fat->volume, path, &file) != 0)
        return 1;
    if (file.size != length)
        return 1;

    while (offset < length) {
        uint32_t want_bytes = length - offset;
        uint32_t got;

        if (want_bytes > sizeof(chunk))
            want_bytes = (uint32_t)sizeof(chunk);
        got = fat_read(&file, offset, chunk, want_bytes);
        if (got != want_bytes)
            return 1;
        for (index = 0u; index < want_bytes; ++index) {
            if (chunk[index] != want[offset + index])
                return 1;
        }
        offset += want_bytes;
    }
    return 0;
}

static int delete_in(fat_vol *volume, const char *directory, const char *name)
{
    fat_dir dir;
    fat_dirent entry;

    if (fat_opendir(volume, directory, &dir) != 0)
        return 1;
    while (fat_readdir(&dir, &entry) == 1) {
        if (!entry.is_dir && fat_name_eq(entry.name, name)) {
            return fat_wr_delete(volume, directory, entry.name,
                                 entry.first_clus) == 0 ? 0 : 1;
        }
    }
    return 0;   /* absent: nothing to do */
}

static int delete_slot_file(void *context, const char *name)
{
    const struct h700_shim_install_fat *fat =
        (const struct h700_shim_install_fat *)context;

    return delete_in(fat->volume, "/linkSlot", name);
}

static void append(char *out, unsigned *cursor, const char *text)
{
    while (*text != '\0' && *cursor + 1u < 32u)
        out[(*cursor)++] = *text++;
}

static int write_state(void *context, char slot, uint32_t generation)
{
    const struct h700_shim_install_fat *fat =
        (const struct h700_shim_install_fat *)context;
    char line[32];
    unsigned cursor = 0u;
    char digits[11];
    unsigned count = 0u;
    unsigned index;

    line[0] = '\0';
    append(line, &cursor, "slot=");
    if (cursor + 1u < sizeof(line)) {
        line[cursor++] = slot;
        line[cursor] = '\0';
    }
    append(line, &cursor, " gen=");

    if (generation == 0u) {
        digits[count++] = '0';
    } else {
        while (generation > 0u && count < sizeof(digits)) {
            digits[count++] = (char)('0' + (generation % 10u));
            generation /= 10u;
        }
    }
    for (index = count; index > 0u; --index) {
        if (cursor + 1u < sizeof(line)) {
            line[cursor++] = digits[index - 1u];
            line[cursor] = '\0';
        }
    }
    append(line, &cursor, "\n");

    return fat_wr_put(fat->volume, "/linkSlot", "update.state",
                      line, cursor) == 0 ? 0 : 1;
}

static int delete_package(void *context)
{
    const struct h700_shim_install_fat *fat =
        (const struct h700_shim_install_fat *)context;

    return delete_in(fat->volume, "/", "update.pkg");
}

int h700_shim_install_fat_reject_package(void *context)
{
    return delete_package(context);
}

void h700_shim_install_fat_bind(const struct h700_shim_install_fat *fat,
                                struct h700_shim_install_host *host)
{
    if (fat == 0 || host == 0)
        return;
    host->context = (void *)fat;
    host->write_slot_file = write_slot_file;
    host->verify_slot_file = verify_slot_file;
    host->delete_slot_file = delete_slot_file;
    host->write_state = write_state;
    host->delete_package = delete_package;
    host->should_abort = 0;
}