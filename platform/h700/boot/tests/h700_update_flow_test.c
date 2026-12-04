/* Host regression for the payload-side update flow. */
#include <stdio.h>
#include <string.h>

#include "../h700_update_flow.h"

#define PAYLOAD 64u
#define TOTAL (H700_UPDATE_PKG_HEADER_BYTES + PAYLOAD)

static unsigned char package[TOTAL];
static unsigned char slot_copy[TOTAL];
static char report_line[32];
static unsigned report_count;
static unsigned reboot_count;
static unsigned install_calls;
static unsigned reject_calls;
static int install_fail;
static int no_package;

static void put32(unsigned char *p, uint32_t v)
{
    p[0] = (unsigned char)v;
    p[1] = (unsigned char)(v >> 8);
    p[2] = (unsigned char)(v >> 16);
    p[3] = (unsigned char)(v >> 24);
}

static void build_package(unsigned corrupt)
{
    unsigned index;
    uint8_t digest[H700_SHA256_DIGEST_BYTES];

    memset(package, 0, sizeof(package));
    put32(package + 0u, H700_UPDATE_PKG_MAGIC);
    put32(package + 4u, H700_UPDATE_PKG_HEADER_BYTES);
    put32(package + 8u, H700_UPDATE_PKG_FORMAT);
    put32(package + 12u, H700_UPDATE_PKG_HEADER_BYTES);
    put32(package + 16u, PAYLOAD);
    for (index = 0u; index < PAYLOAD; ++index)
        package[H700_UPDATE_PKG_HEADER_BYTES + index] = (unsigned char)((index * 17u + 3u) & 0xffu);
    h700_sha256(package + H700_UPDATE_PKG_HEADER_BYTES, PAYLOAD, digest);
    for (index = 0u; index < H700_SHA256_DIGEST_BYTES; ++index)
        package[20u + index] = digest[index];
    if (corrupt)
        package[H700_UPDATE_PKG_HEADER_BYTES + 5u] ^= 0x80u;
}

static int read_package(void *context, const void **data, uint32_t *length)
{
    (void)context;
    if (no_package)
        return 1;
    *data = package;
    *length = sizeof(package);
    return 0;
}

static void reject(void *context)
{
    (void)context;
    ++reject_calls;
}

static void reboot(void *context)
{
    (void)context;
    ++reboot_count;
}

static void report(void *context, const char *message)
{
    (void)context;
    if (report_count < 1u) {
        strncpy(report_line, message, sizeof(report_line) - 1u);
        report_line[sizeof(report_line) - 1u] = '\0';
    }
    ++report_count;
}

static int write_slot(void *context, const char *name, const void *data, unsigned length)
{
    (void)context;
    (void)name;
    ++install_calls;
    if (install_fail || length > sizeof(slot_copy))
        return 1;
    memcpy(slot_copy, data, length);
    return 0;
}

static int verify_slot(void *context, const char *name, const void *expected, unsigned length)
{
    (void)context;
    (void)name;
    if (install_fail)
        return 1;
    return memcmp(slot_copy, expected, length) == 0 ? 0 : 1;
}

static int delete_slot(void *context, const char *name)
{
    (void)context;
    (void)name;
    return 0;
}

static int write_state(void *context, char slot, unsigned generation)
{
    (void)context;
    (void)slot;
    (void)generation;
    return 0;
}

static int delete_package(void *context)
{
    (void)context;
    return 0;
}

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

int main(void)
{
    struct h700_shim_ab_state state;
    struct h700_shim_install_host install;
    struct h700_update_flow_host flow;
    enum h700_update_flow_result result;

    memset(&install, 0, sizeof(install));
    install.write_slot_file = write_slot;
    install.verify_slot_file = verify_slot;
    install.delete_slot_file = delete_slot;
    install.write_state = write_state;
    install.delete_package = delete_package;

    state.slot = 'a';
    state.generation = 2u;

    flow.context = 0;
    flow.read_package = read_package;
    flow.reboot = reboot;
    flow.report = report;
    flow.reject_package = reject;
    flow.install = &install;

    build_package(0u);
    report_count = 0u;
    reboot_count = 0u;
    install_calls = 0u;
    reject_calls = 0u;
    no_package = 1;
    result = h700_update_flow_run(&state, &flow);
    check(result == H700_UPDATE_FLOW_NO_PACKAGE, "no package means nothing to do");
    check(reboot_count == 0u && install_calls == 0u, "no package performs no work");

    no_package = 0;
    result = h700_update_flow_run(&state, &flow);
    check(result == H700_UPDATE_FLOW_INSTALLED, "a valid package installs");
    check(install_calls == 2u, "the installer wrote the temporary and final slot files");
    check(reboot_count == 1u, "the flow reboots after a successful install");
    check(report_count == 0u, "no report on success");
    check(memcmp(slot_copy, package + H700_UPDATE_PKG_HEADER_BYTES, PAYLOAD) == 0,
          "the installed bytes are the container");

    build_package(1u);
    report_count = 0u;
    reboot_count = 0u;
    install_calls = 0u;
    reject_calls = 0u;
    result = h700_update_flow_run(&state, &flow);
    check(result == H700_UPDATE_FLOW_INVALID_PACKAGE, "a corrupt package is rejected");
    check(install_calls == 0u, "a corrupt package never reaches the installer");
    check(reboot_count == 0u, "a corrupt package does not reboot");
    check(strcmp(report_line, "hash-mismatch") == 0, "the reason is reported");
    check(reject_calls == 1u, "a corrupt package is discarded so it is not retried");

    build_package(0u);
    install_fail = 1;
    report_count = 0u;
    reboot_count = 0u;
    install_calls = 0u;
    reject_calls = 0u;
    result = h700_update_flow_run(&state, &flow);
    check(result == H700_UPDATE_FLOW_INSTALL_FAILED, "an install failure is returned");
    check(reboot_count == 0u, "an install failure does not reboot");
    check(strcmp(report_line, "write-failed") == 0, "the install reason is reported");
    check(reject_calls == 1u, "a failed install also discards the package");
    install_fail = 0;

    check(h700_update_flow_run(0, &flow) == H700_UPDATE_FLOW_INVALID_ARGUMENT,
          "a missing state fails closed");
    check(h700_update_flow_run(&state, 0) == H700_UPDATE_FLOW_INVALID_ARGUMENT,
          "a missing host fails closed");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: payload update flow\n");
    return 0;
}
