/* Host regression for the P2 coherence check.
 *
 * No real cache exists here. The model is deliberately minimal: `shadow` is the
 * memory the module actually reads and writes (the "cached view"), `dram` is the
 * backing store. clean copies a line shadow->dram; invalidate copies it back
 * dram->shadow, which is exactly what an invalidate does to the next read.
 *
 * With that model the sequence is discriminating: if the clean is a no-op, the
 * invalidate overwrites the written pattern with stale DRAM, and the final
 * read-back must report mismatches.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "h700_p2_coherence.h"

#define LINES 64u
#define WORDS_PER_LINE 16u
#define LINE_WORDS (H700_P2_COHERENCE_LINE / 4u)
#define WINDOW_BASE 0x7f000000u
#define WINDOW_BYTES (LINES * H700_P2_COHERENCE_LINE)

static uint32_t dram[LINES][WORDS_PER_LINE];
static uint32_t shadow[LINES][WORDS_PER_LINE];
static int clean_enabled;
static int clean_calls;
static int invalidate_calls;
static int barrier_calls;

static int line_of(uint32_t address)
{
    if (address < WINDOW_BASE)
        return -1;
    if (address >= WINDOW_BASE + WINDOW_BYTES)
        return -1;
    return (int)((address - WINDOW_BASE) / H700_P2_COHERENCE_LINE);
}

static void reset_model(void)
{
    memset(dram, 0, sizeof(dram));
    memset(shadow, 0, sizeof(shadow));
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
    memcpy(dram[line], shadow[line], H700_P2_COHERENCE_LINE);
}

static void model_invalidate(void *context, uint32_t address)
{
    int line = line_of(address);
    (void)context;
    ++invalidate_calls;
    if (line < 0)
        return;
    /* The cached copy is dropped; the next read sees DRAM. */
    memcpy(shadow[line], dram[line], H700_P2_COHERENCE_LINE);
}

static void model_barrier(void *context)
{
    (void)context;
    ++barrier_calls;
}

int main(void)
{
    struct h700_p2_cache_ops ops;
    uint32_t mismatches;
    int failures = 0;
    uint32_t line;

    ops.context = 0;
    ops.clean_line = model_clean;
    ops.invalidate_line = model_invalidate;
    ops.barrier = model_barrier;

    /* 1. Correct sequence: clean pushes the pattern to DRAM, invalidate drops the
     *    cached copy, so the re-read must come from DRAM and match. */
    reset_model();
    mismatches = h700_p2_coherence_check(WINDOW_BASE, WINDOW_BYTES, &ops);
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

    /* 2. Broken clean: invalidate then overwrites the pattern with stale DRAM and
     *    the check must report mismatches. */
    reset_model();
    clean_enabled = 0;
    mismatches = h700_p2_coherence_check(WINDOW_BASE, WINDOW_BYTES, &ops);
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