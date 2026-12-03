/* Host regression for the P2 coherence check.
 *
 * There is no real cache here. The test models a 64-line write-back cache over
 * a 4 KiB DRAM window so the ordering can be proven: a correct clean+invalidate
 * sequence must return the written data from DRAM, while a clean that does
 * nothing must leave DRAM stale and be reported as mismatches. That second case
 * is the point - it shows the check can fail.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "h700_p2_coherence.h"

#define LINES 64u
#define WORDS_PER_LINE 16u
#define WINDOW_BASE 0x7f000000u
#define WINDOW_BYTES (LINES * H700_P2_COHERENCE_LINE)

static uint32_t dram[LINES][WORDS_PER_LINE];
static uint32_t line_data[LINES][WORDS_PER_LINE];
static int line_valid[LINES];
static int line_dirty[LINES];
static int clean_enabled = 1;
static int clean_calls;
static int invalidate_calls;
static int barrier_calls;

static void reset_model(void)
{
    memset(dram, 0, sizeof(dram));
    memset(line_data, 0, sizeof(line_data));
    memset(line_valid, 0, sizeof(line_valid));
    memset(line_dirty, 0, sizeof(line_dirty));
    clean_calls = 0;
    invalidate_calls = 0;
    barrier_calls = 0;
    clean_enabled = 1;
}

static int line_of(uint32_t address)
{
    return (int)((address - WINDOW_BASE) / H700_P2_COHERENCE_LINE);
}

static void model_clean(void *context, uint32_t address)
{
    int line = line_of(address);
    (void)context;
    ++clean_calls;
    if (line < 0 || line >= (int)LINES)
        return;
    if (!clean_enabled)
        return; /* deliberately broken clean: leaves DRAM stale */
    if (line_dirty[line]) {
        memcpy(dram[line], line_data[line], sizeof(dram[line]));
        line_dirty[line] = 0;
    }
}

static void model_invalidate(void *context, uint32_t address)
{
    int line = line_of(address);
    (void)context;
    ++invalidate_calls;
    if (line < 0 || line >= (int)LINES)
        return;
    line_valid[line] = 0;
    line_dirty[line] = 0;
}

static void model_barrier(void *context)
{
    (void)context;
    ++barrier_calls;
}

/* Route the module's plain memory accesses through the cache model by copying
 * the window in and out around the call: the module writes/reads real host
 * memory, and the model mirrors it the way a write-back cache would. */
static void model_begin(uint32_t *shadow)
{
    uint32_t line;
    uint32_t word;
    for (line = 0; line < LINES; ++line) {
        for (word = 0; word < WORDS_PER_LINE; ++word)
            shadow[line * WORDS_PER_LINE + word] =
                line_valid[line] ? line_data[line][word] : dram[line][word];
    }
}

static void model_end(uint32_t *shadow)
{
    uint32_t line;
    uint32_t word;
    for (line = 0; line < LINES; ++line) {
        for (word = 0; word < WORDS_PER_LINE; ++word)
            line_data[line][word] = shadow[line * WORDS_PER_LINE + word];
        line_valid[line] = 1;
        line_dirty[line] = 1;
    }
}

int main(void)
{
    static uint32_t shadow[LINES * WORDS_PER_LINE];
    struct h700_p2_cache_ops ops;
    uint32_t mismatches;
    int failures = 0;

    ops.context = 0;
    ops.clean_line = model_clean;
    ops.invalidate_line = model_invalidate;
    ops.barrier = model_barrier;

    /* 1. Correct sequence: clean pushes the data, invalidate drops the copy,
     *    so the final read has to come from DRAM and must match. */
    reset_model();
    model_begin(shadow);
    mismatches = h700_p2_coherence_check(WINDOW_BASE, WINDOW_BYTES, &ops);
    model_end(shadow);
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

    /* 2. Broken clean: the invalidate drops dirty data, DRAM stays stale, and
     *    the read-back must report mismatches. */
    reset_model();
    clean_enabled = 0;
    model_begin(shadow);
    mismatches = h700_p2_coherence_check(WINDOW_BASE, WINDOW_BYTES, &ops);
    model_end(shadow);
    if (mismatches == 0u) {
        printf("FAIL: a clean that writes nothing must be detected\n");
        ++failures;
    }

    /* 3. Argument validation. */
    if (h700_p2_coherence_check(WINDOW_BASE, WINDOW_BYTES, 0) != 0xffffffffu) {
        printf("FAIL: null ops must be rejected\n");
        ++failures;
    }
    ops.clean_line = 0;
    if (h700_p2_coherence_check(WINDOW_BASE, WINDOW_BYTES, &ops) != 0xffffffffu) {
        printf("FAIL: missing clean callback must be rejected\n");
        ++failures;
    }
    ops.clean_line = model_clean;
    if (h700_p2_coherence_check(WINDOW_BASE, WINDOW_BYTES - 32u, &ops) != 0xffffffffu) {
        printf("FAIL: a partial line window must be rejected\n");
        ++failures;
    }
    if (h700_p2_coherence_check(WINDOW_BASE + 8u, WINDOW_BYTES, &ops) != 0xffffffffu) {
        printf("FAIL: an unaligned window must be rejected\n");
        ++failures;
    }

    /* 4. Pattern must be address-derived, so an untouched window cannot match. */
    if (h700_p2_coherence_pattern(0u) == h700_p2_coherence_pattern(1u)) {
        printf("FAIL: pattern must vary with the index\n");
        ++failures;
    }

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: P2 coherence sequence distinguishes clean-then-invalidate from a stale DRAM\n");
    return 0;
}