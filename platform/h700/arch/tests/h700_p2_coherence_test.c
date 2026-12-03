/* Host regression for the P2 coherence check.
 *
 * The module is given a real 4 KiB buffer (it dereferences the pointer), and the
 * cache model works on that same buffer: `clean` copies a line buffer->dram,
 * `invalidate` copies it dram->buffer, which is what the next read would see.
 *
 * The negative control matters: with the clean disabled, the invalidate replaces
 * the written pattern with stale DRAM and the check must report mismatches.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "h700_p2_coherence.h"

#define LINES 64u
#define LINE_WORDS (H700_P2_COHERENCE_LINE / 4u)
#define WINDOW_BYTES (LINES * H700_P2_COHERENCE_LINE)

static uint8_t raw_storage[WINDOW_BYTES + 64u];
static uint32_t dram[LINES][LINE_WORDS];
static uint32_t base32;
static uint8_t *base_ptr;
static int clean_enabled;
static int clean_calls;
static int invalidate_calls;
static int barrier_calls;

static int line_of(uint32_t address)
{
    uint32_t offset;
    if (address < base32)
        return -1;
    offset = address - base32;
    if (offset >= WINDOW_BYTES)
        return -1;
    return (int)(offset / H700_P2_COHERENCE_LINE);
}

static uint8_t *line_ptr(int line)
{
    return base_ptr + (size_t)line * H700_P2_COHERENCE_LINE;
}

static void reset_model(void)
{
    memset(dram, 0, sizeof(dram));
    memset(raw_storage, 0, sizeof(raw_storage));
    clean_calls = 0;
    invalidate_calls = 0;
    barrier_calls = 0;
    clean_enabled = 1;
}

static void model_clean(void *context, uint32_t address)
{
    int line = line_of(address);
    (void)context;
    ++clean_calls;
    if (line < 0 || !clean_enabled)
        return;
    memcpy(dram[line], line_ptr(line), H700_P2_COHERENCE_LINE);
}

static void model_invalidate(void *context, uint32_t address)
{
    int line = line_of(address);
    (void)context;
    ++invalidate_calls;
    if (line < 0)
        return;
    memcpy(line_ptr(line), dram[line], H700_P2_COHERENCE_LINE);
}

static void model_barrier(void *context)
{
    (void)context;
    ++barrier_calls;
}

int main(void)
{
    uint8_t *buf = (uint8_t *)(((uintptr_t)raw_storage + 63u) & ~(uintptr_t)63u);
    struct h700_p2_cache_ops ops;
    uint32_t mismatches;
    int failures = 0;
    uint32_t line;

    base_ptr = buf;
    base32 = (uint32_t)(uintptr_t)buf;
    ops.context = 0;
    ops.clean_line = model_clean;
    ops.invalidate_line = model_invalidate;
    ops.barrier = model_barrier;

    /* 1. Correct sequence: clean pushes the pattern to DRAM, invalidate drops the
     *    buffer copy, so the re-read must come from DRAM and match. */
    reset_model();
    mismatches = h700_p2_coherence_check(buf, WINDOW_BYTES, &ops);
    if (mismatches != 0u) {
        printf("FAIL: correct clean+invalidate reported %u mismatches\n", mismatches);
        ++failures;
    }
    if (clean_calls != (int)LINES || invalidate_calls != (int)LINES) {
        printf("FAIL: expected one clean and one invalidate per line, got %d/%d\n",
               clean_calls, invalidate_calls);
        ++failures;
    }
    if (barrier_calls != 2) {
        printf("FAIL: expected two barriers, got %d\n", barrier_calls);
        ++failures;
    }
    for (line = 0; line < LINES; ++line) {
        if (dram[line][0] != h700_p2_coherence_pattern(line * LINE_WORDS)) {
            printf("FAIL: DRAM line %u does not hold the pattern after clean\n", line);
            ++failures;
            break;
        }
    }

    /* 2. Broken clean: the invalidate restores stale DRAM over the pattern. */
    reset_model();
    clean_enabled = 0;
    mismatches = h700_p2_coherence_check(buf, WINDOW_BYTES, &ops);
    if (mismatches == 0u) {
        printf("FAIL: a clean that writes nothing must be detected\n");
        ++failures;
    }

    /* 3. Argument validation. */
    if (h700_p2_coherence_check(buf, WINDOW_BYTES, 0) != 0xffffffffu) {
        printf("FAIL: null ops must be rejected\n");
        ++failures;
    }
    ops.clean_line = 0;
    if (h700_p2_coherence_check(buf, WINDOW_BYTES, &ops) != 0xffffffffu) {
        printf("FAIL: missing clean callback must be rejected\n");
        ++failures;
    }
    ops.clean_line = model_clean;
    if (h700_p2_coherence_check(buf, WINDOW_BYTES - 32u, &ops) != 0xffffffffu) {
        printf("FAIL: a partial line window must be rejected\n");
        ++failures;
    }
    if (h700_p2_coherence_check(buf + 8u, WINDOW_BYTES, &ops) != 0xffffffffu) {
        printf("FAIL: an unaligned window must be rejected\n");
        ++failures;
    }

    /* 4. Address-derived pattern. */
    if (h700_p2_coherence_pattern(0u) == h700_p2_coherence_pattern(1u)) {
        printf("FAIL: pattern must vary with the index\n");
        ++failures;
    }

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: P2 coherence sequence distinguishes a real clean from stale DRAM\n");
    return 0;
}