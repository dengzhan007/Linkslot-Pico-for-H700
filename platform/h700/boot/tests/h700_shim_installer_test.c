/* Host regression for the payload-side installer and its power-loss points. */
#include <stdio.h>
#include <string.h>

#include "../h700_shim_installer.h"

#define CAP 256u

struct fake_host {
    unsigned char tmp[CAP];
    unsigned tmp_len;
    int tmp_present;
    unsigned char final_file[CAP];
    unsigned final_len;
    int final_present;
    char state_slot;
    unsigned state_gen;
    int state_written;
    int package_present;
    unsigned abort_step;
    int fail_write;
    int fail_verify;
    int fail_state;
};

static int is_tmp(const char *name)
{
    return strstr(name, ".tmp") != 0;
}

static int fake_write(void *context, const char *name, const void *data, unsigned length)
{
    struct fake_host *fake = (struct fake_host *)context;

    if (fake->fail_write)
        return 1;
    if (length > CAP)
        return 1;
    if (is_tmp(name)) {
        memcpy(fake->tmp, data, length);
        fake->tmp_len = length;
        fake->tmp_present = 1;
    } else {
        memcpy(fake->final_file, data, length);
        fake->final_len = length;
        fake->final_present = 1;
    }
    return 0;
}

static int fake_verify(void *context, const char *name, const void *expected, unsigned length)
{
    struct fake_host *fake = (struct fake_host *)context;

    if (fake->fail_verify)
        return 1;
    if (is_tmp(name)) {
        if (!fake->tmp_present || fake->tmp_len != length)
            return 1;
        return memcmp(fake->tmp, expected, length) == 0 ? 0 : 1;
    }
    if (!fake->final_present || fake->final_len != length)
        return 1;
    return memcmp(fake->final_file, expected, length) == 0 ? 0 : 1;
}

static int fake_delete_file(void *context, const char *name)
{
    struct fake_host *fake = (struct fake_host *)context;

    if (is_tmp(name))
        fake->tmp_present = 0;
    return 0;
}

static int fake_write_state(void *context, char slot, unsigned generation)
{
    struct fake_host *fake = (struct fake_host *)context;

    if (fake->fail_state)
        return 1;
    fake->state_slot = slot;
    fake->state_gen = generation;
    fake->state_written = 1;
    return 0;
}

static int fake_delete_package(void *context)
{
    struct fake_host *fake = (struct fake_host *)context;

    fake->package_present = 0;
    return 0;
}

static int fake_abort(void *context, unsigned step)
{
    struct fake_host *fake = (struct fake_host *)context;

    return fake->abort_step != 0u && fake->abort_step == step;
}

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

static void reset(struct fake_host *fake, struct h700_shim_ab_state *state,
                  struct h700_shim_install_host *host)
{
    memset(fake, 0, sizeof(*fake));
    fake->package_present = 1;
    state->slot = 'a';
    state->generation = 3u;
    fake->state_slot = state->slot;
    fake->state_gen = state->generation;

    host->context = fake;
    host->write_slot_file = fake_write;
    host->verify_slot_file = fake_verify;
    host->delete_slot_file = fake_delete_file;
    host->write_state = fake_write_state;
    host->delete_package = fake_delete_package;
    host->should_abort = fake_abort;
}

int main(void)
{
    static const unsigned char payload[64] = { 1u, 2u, 3u };
    struct fake_host fake;
    struct h700_shim_ab_state state;
    struct h700_shim_install_host host;

    reset(&fake, &state, &host);
    check(h700_shim_install(&state, payload, sizeof(payload), &host) == H700_SHIM_INSTALL_OK,
          "a clean install succeeds");
    check(fake.final_present && memcmp(fake.final_file, payload, sizeof(payload)) == 0,
          "the inactive slot holds the payload");
    check(!fake.tmp_present, "the temporary file is gone");
    check(fake.state_slot == 'b' && fake.state_gen == 4u, "state commits the other slot, gen+1");
    check(!fake.package_present, "the package is deleted");

    for (unsigned step = 3u; step <= 7u; ++step) {
        char message[48];
        reset(&fake, &state, &host);
        fake.abort_step = step;
        sprintf(message, "power loss at step %u aborts", step);
        check(h700_shim_install(&state, payload, sizeof(payload), &host) ==
                  H700_SHIM_INSTALL_ABORTED,
              message);
        if (step < 6u) {
            check(fake.state_slot == 'a' && fake.state_gen == 3u,
                  "state is untouched before the commit point");
        }
        if (step < 5u)
            check(!fake.final_present, "no published slot before step 5");
        if (step == 6u)
            check(fake.final_present && fake.state_slot == 'a',
                  "step 6 leaves a complete slot but the old state");
        if (step == 7u)
            check(fake.state_slot == 'b' && fake.package_present,
                  "step 7 commits first, then only the delete is lost");
    }

    reset(&fake, &state, &host);
    fake.fail_write = 1;
    check(h700_shim_install(&state, payload, sizeof(payload), &host) ==
              H700_SHIM_INSTALL_WRITE_FAILED,
          "a write failure is reported");
    check(fake.state_slot == 'a' && fake.state_gen == 3u, "write failure keeps the state");

    reset(&fake, &state, &host);
    fake.fail_verify = 1;
    check(h700_shim_install(&state, payload, sizeof(payload), &host) ==
              H700_SHIM_INSTALL_VERIFY_FAILED,
          "a read-back mismatch is reported");
    check(fake.state_slot == 'a' && fake.state_gen == 3u, "verify failure keeps the state");

    reset(&fake, &state, &host);
    fake.fail_state = 1;
    check(h700_shim_install(&state, payload, sizeof(payload), &host) ==
              H700_SHIM_INSTALL_STATE_FAILED,
          "a state write failure is reported");

    reset(&fake, &state, &host);
    check(h700_shim_install(&state, 0, 64u, &host) == H700_SHIM_INSTALL_INVALID_ARGUMENT,
          "a missing payload is rejected");
    check(h700_shim_install(&state, payload, 0u, &host) == H700_SHIM_INSTALL_INVALID_ARGUMENT,
          "an empty payload is rejected");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: shim installer sequence and power-loss points\n");
    return 0;
}
