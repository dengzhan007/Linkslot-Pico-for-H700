/*
 * Host regression for the P3 SD probe glue.
 *
 * The fake register file only proves the sequencing and the fail-closed stage
 * reporting; it knows nothing about SDC0 semantics and cannot stand in for a
 * card. Not one identification command is modelled here.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_p3_sd_probe.h"

#define REG_WORDS 0x10000u

static uint32_t registers[REG_WORDS];
static uint64_t fake_ms;
static unsigned int emits;
static unsigned int puts_calls;

static uint32_t fake_read(void *context, uint32_t address)
{
    (void)context;
    return registers[(address >> 2) & (REG_WORDS - 1u)];
}

static void fake_write(void *context, uint32_t address, uint32_t value)
{
    (void)context;
    registers[(address >> 2) & (REG_WORDS - 1u)] = value;
}

static uint64_t fake_time(void *context)
{
    (void)context;
    return ++fake_ms;
}

static void fake_delay(void *context, uint32_t microseconds)
{
    (void)context;
    fake_ms += (microseconds + 999u) / 1000u;
}

static void fake_barrier(void *context)
{
    (void)context;
}

#define MAX_EMIT_TAGS 32u
#define MAX_TAG_LEN 24u

static char emit_tags[MAX_EMIT_TAGS][MAX_TAG_LEN];
static unsigned int emit_tag_count;

static void fake_emit(void *context, const char *tag, uint32_t value)
{
    (void)context;
    (void)value;
    /*
     * Record every tag. The failure contract is about card identity data, not
     * about diagnostic values, so the assertion has to look at each emission.
     */
    if (tag != 0 && emit_tag_count < MAX_EMIT_TAGS) {
        size_t i = 0;
        while (i + 1 < MAX_TAG_LEN && tag[i] != '\0') {
            emit_tags[emit_tag_count][i] = tag[i];
            ++i;
        }
        emit_tags[emit_tag_count][i] = '\0';
        ++emit_tag_count;
    }
    ++emits;
}

static void fake_puts(void *context, const char *text)
{
    (void)context;
    (void)text;
    ++puts_calls;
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
    struct h700_p3_sd_probe probe;

    memset(&probe, 0, sizeof(probe));
    check(h700_p3_sd_probe_run(&probe) == H700_P3_SD_INVALID_ARGUMENT,
          "missing callbacks must fail closed");
    check(strcmp(h700_p3_sd_stage_name(H700_P3_SD_IDENTIFY), "identify") == 0,
          "identify stage name");
    check(strcmp(h700_p3_sd_stage_name((enum h700_p3_sd_stage)99), "unknown") == 0,
          "unknown stage name");

    memset(registers, 0, sizeof(registers));
    fake_ms = 0;
    emits = 0;
    emit_tag_count = 0;
    puts_calls = 0;

    probe.io.context = 0;
    probe.io.read32 = fake_read;
    probe.io.write32 = fake_write;
    probe.io.time_ms = fake_time;
    probe.io.delay_us = fake_delay;
    probe.io.read_barrier = fake_barrier;
    probe.io.abort_requested = NULL;
    probe.io.emit = fake_emit;
    probe.io.puts = fake_puts;
    probe.mmc_base = H700_P3_SDC0_BASE;
    probe.ccu_base = H700_P3_CCU_BASE;
    probe.pio_base = H700_P3_PIO_BASE;

    /*
     * A register file that echoes writes never clears the controller reset bit,
     * so identification must stop at its own stage, not wander into a command
     * sequence. No CID word may be printed in that case.
     */
    check(h700_p3_sd_probe_run(&probe) == H700_P3_SD_IDENTIFY,
          "an unresponsive controller must stop at the identify stage");
    /*
     * Contract, stated precisely: a failed identification must not leak card
     * identity data. Diagnostic tags (command index, init code, controller and
     * clock registers) are allowed; identity words are not.
     */
    {
        unsigned int tag_index;

        for (tag_index = 0u; tag_index < emit_tag_count; ++tag_index) {
            const char *tag = emit_tags[tag_index];
            check(strncmp(tag, "CID", 3) != 0 && strncmp(tag, "CSD", 3) != 0 &&
                  strncmp(tag, "SD_CID", 6) != 0 && strncmp(tag, "SD_CSD", 6) != 0 &&
                  strncmp(tag, "SD_SECTORS", 10) != 0 && strncmp(tag, "SD_RCA", 6) != 0 &&
                  strncmp(tag, "SD_OCR", 6) != 0,
                  "no card identity word may be emitted on failure");
        }
    }
    check(puts_calls > 0, "stages must be announced before they run");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: P3 SD probe sequencing\n");
    return 0;
}