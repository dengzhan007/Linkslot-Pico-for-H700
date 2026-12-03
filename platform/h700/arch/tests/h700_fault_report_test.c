/*
 * Host regression for the data-abort fault classifier.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_fault_report.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 0; } \
} while (0)

/* Rebuild a raw DFSR value from a decoded FS field (bit 10 + bits [3:0]). */
static uint32_t raw_from_fs(uint32_t fs)
{
    return (fs & 0x0Fu) | ((fs & 0x10u) << 6);
}

static int expect_class(uint32_t fs, enum h700_fault_class expected, const char *what)
{
    struct h700_fault_info info;
    uint32_t dfsr = raw_from_fs(fs);

    CHECK(h700_fault_classify_data(dfsr, &info) == 0, "classify returns 0");
    if (info.cls != expected || info.fs != fs) {
        fprintf(stderr, "FAIL: %s fs=0x%x got %s (fs=0x%x)\n", what, fs,
                h700_fault_class_name(info.cls), info.fs);
        return 0;
    }
    return 1;
}

static int test_reviewed_codes(void)
{
    CHECK(expect_class(0x01u, H700_FAULT_ALIGNMENT, "alignment"), "alignment");
    CHECK(expect_class(0x03u, H700_FAULT_ACCESS_FLAG_SECTION, "access flag section"), "afs");
    CHECK(expect_class(0x05u, H700_FAULT_TRANSLATION_SECTION, "translation section"), "ts");
    CHECK(expect_class(0x06u, H700_FAULT_ACCESS_FLAG_PAGE, "access flag page"), "afp");
    CHECK(expect_class(0x07u, H700_FAULT_TRANSLATION_PAGE, "translation page"), "tp");
    CHECK(expect_class(0x08u, H700_FAULT_EXTERNAL_ABORT, "external abort"), "ea");
    CHECK(expect_class(0x09u, H700_FAULT_DOMAIN_SECTION, "domain section"), "ds");
    CHECK(expect_class(0x0Bu, H700_FAULT_DOMAIN_PAGE, "domain page"), "dp");
    CHECK(expect_class(0x0Cu, H700_FAULT_EXTERNAL_ABORT_WALK_L1, "walk L1"), "wl1");
    CHECK(expect_class(0x0Du, H700_FAULT_PERMISSION_SECTION, "permission section"), "ps");
    CHECK(expect_class(0x0Eu, H700_FAULT_EXTERNAL_ABORT_WALK_L2, "walk L2"), "wl2");
    CHECK(expect_class(0x0Fu, H700_FAULT_PERMISSION_PAGE, "permission page"), "pp");
    CHECK(expect_class(0x19u, H700_FAULT_PARITY, "parity"), "parity");
    CHECK(expect_class(0x1Cu, H700_FAULT_PARITY_WALK_L1, "parity walk L1"), "pw1");
    CHECK(expect_class(0x1Eu, H700_FAULT_PARITY_WALK_L2, "parity walk L2"), "pw2");
    return 1;
}

static int test_unreviewed_codes_are_unknown(void)
{
    static const uint32_t codes[] = { 0x00u, 0x02u, 0x04u, 0x0Au, 0x10u, 0x15u, 0x1Fu };
    size_t index;

    for (index = 0; index < sizeof(codes) / sizeof(codes[0]); ++index) {
        struct h700_fault_info info;
        CHECK(h700_fault_classify_data(raw_from_fs(codes[index]), &info) == 0, "classify");
        if (info.cls != H700_FAULT_UNKNOWN) {
            fprintf(stderr, "FAIL: fs=0x%x should be unknown\n", codes[index]);
            return 0;
        }
        CHECK(strcmp(h700_fault_class_name(info.cls), "unknown") == 0, "unknown name");
    }
    return 1;
}

static int test_flags_and_arguments(void)
{
    struct h700_fault_info info;
    uint32_t dfsr = raw_from_fs(0x07u) | H700_FAULT_DFSR_WNR | H700_FAULT_DFSR_LPAE;

    CHECK(h700_fault_classify_data(dfsr, &info) == 0, "classify with flags");
    CHECK(info.cls == H700_FAULT_TRANSLATION_PAGE, "class ignores flags");
    CHECK(info.write == 1, "WnR decoded");
    CHECK(info.lpae == 1, "LPAE decoded");

    CHECK(h700_fault_classify_data(raw_from_fs(0x07u), &info) == 0, "classify clean");
    CHECK(info.write == 0 && info.lpae == 0, "flags clear");

    CHECK(h700_fault_classify_data(0u, 0) == -1, "NULL output rejected");

    CHECK(strcmp(h700_fault_class_name(H700_FAULT_TRANSLATION_PAGE), "translation-page") == 0,
          "name for a known class");
    CHECK(strcmp(h700_fault_class_name((enum h700_fault_class)99), "unknown") == 0,
          "name for an unknown enum");
    return 1;
}

int main(void)
{
    struct {
        const char *name;
        int (*run)(void);
    } tests[] = {
        { "reviewed_codes", test_reviewed_codes },
        { "unreviewed_codes_are_unknown", test_unreviewed_codes_are_unknown },
        { "flags_and_arguments", test_flags_and_arguments },
    };
    size_t index;

    for (index = 0; index < sizeof(tests) / sizeof(tests[0]); ++index) {
        if (!tests[index].run()) {
            fprintf(stderr, "case: %s\n", tests[index].name);
            return 1;
        }
        printf("ok %s\n", tests[index].name);
    }
    printf("PASS: %u fault report cases\n", (unsigned)(sizeof(tests) / sizeof(tests[0])));
    return 0;
}