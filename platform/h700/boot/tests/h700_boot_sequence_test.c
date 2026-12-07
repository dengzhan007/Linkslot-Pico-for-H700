/*
 * Host test for the direct-boot handoff state machine.
 *
 * The point is that no caller can reach a jump without preload, both
 * verifications, cache maintenance and alignment; and that every failure path
 * ends in FALLBACK instead of a partial handoff.
 */
#include <stdio.h>

#include "../h700_boot_sequence.h"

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
    struct h700_boot_sequence seq;

    /* Happy path. */
    h700_boot_seq_init(&seq);
    check(seq.state == H700_BOOT_IDLE, "initial state is idle");
    check(!h700_boot_seq_can_jump(&seq), "idle cannot jump");
    check(h700_boot_seq_preload(&seq, 0x4000u) == 0, "preload succeeds");
    check(!h700_boot_seq_can_jump(&seq), "preloaded cannot jump");
    check(h700_boot_seq_verify(&seq, 1, 1) == 0, "verify succeeds");
    check(!h700_boot_seq_can_jump(&seq), "verified cannot jump yet");
    check(h700_boot_seq_cache_ready(&seq) == 0, "cache maintenance succeeds");
    check(!h700_boot_seq_can_jump(&seq), "cache-ready cannot jump yet");
    check(h700_boot_seq_watchdog_reload(&seq) == 0, "watchdog reload succeeds");
    check(seq.watchdog_reloads == 1u, "watchdog reload is counted");
    check(h700_boot_seq_handoff_ready(&seq, 0x4a001000u, 0x4a002000u) == 0,
          "aligned handoff is accepted");
    check(!h700_boot_seq_can_jump(&seq), "handoff-ready cannot jump before commit");
    check(h700_boot_seq_commit(&seq) == 0, "commit succeeds");
    check(h700_boot_seq_can_jump(&seq), "handed-off may jump");

    /* Post-handoff fallback belongs to the payload, not to this state machine. */
    check(h700_boot_seq_fallback(&seq, H700_REASON_HASH) != 0,
          "fallback after commit is refused");
    check(seq.reason == H700_REASON_POST_HANDOFF,
          "post-handoff refusal records its reason");
    check(seq.state == H700_BOOT_HANDED_OFF, "refused fallback keeps handed-off");
    check(h700_boot_seq_watchdog_reload(&seq) != 0,
          "watchdog reload after handoff is refused");

    /* Commit requires a watchdog reload before ERET. */
    h700_boot_seq_init(&seq);
    check(h700_boot_seq_preload(&seq, 0x4000u) == 0, "preload for no-reload");
    check(h700_boot_seq_verify(&seq, 1, 1) == 0, "verify for no-reload");
    check(h700_boot_seq_cache_ready(&seq) == 0, "cache for no-reload");
    check(h700_boot_seq_handoff_ready(&seq, 0x4a001000u, 0x4a002000u) == 0,
          "handoff for no-reload");
    check(h700_boot_seq_commit(&seq) != 0,
          "commit without watchdog reload is rejected");
    check(seq.state == H700_BOOT_HANDOFF_READY,
          "rejected commit keeps handoff-ready");

    /* Out-of-order calls are rejected without changing state. */
    h700_boot_seq_init(&seq);
    check(h700_boot_seq_verify(&seq, 1, 1) != 0, "verify before preload is rejected");
    check(seq.state == H700_BOOT_IDLE, "rejected verify keeps idle");
    check(h700_boot_seq_cache_ready(&seq) != 0,
          "cache maintenance before verify is rejected");
    check(h700_boot_seq_preload(&seq, 0u) != 0, "empty preload is rejected");
    check(seq.reason == H700_REASON_PRELOAD, "empty preload records its reason");

    /* Verification failures fall back and never jump. */
    h700_boot_seq_init(&seq);
    check(h700_boot_seq_preload(&seq, 0x4000u) == 0, "preload for hash failure");
    check(h700_boot_seq_verify(&seq, 0, 1) != 0, "hash failure is rejected");
    check(seq.state == H700_BOOT_FALLBACK, "hash failure falls back");
    check(seq.reason == H700_REASON_HASH, "hash failure reason");
    check(!h700_boot_seq_can_jump(&seq), "hash failure cannot jump");

    h700_boot_seq_init(&seq);
    check(h700_boot_seq_preload(&seq, 0x4000u) == 0, "preload for CRC failure");
    check(h700_boot_seq_verify(&seq, 1, 0) != 0, "CRC failure is rejected");
    check(seq.state == H700_BOOT_FALLBACK, "CRC failure falls back");
    check(!h700_boot_seq_can_jump(&seq), "CRC failure cannot jump");

    /* Misaligned entry or VBAR is refused and does not advance. */
    h700_boot_seq_init(&seq);
    check(h700_boot_seq_preload(&seq, 0x4000u) == 0, "preload for alignment");
    check(h700_boot_seq_verify(&seq, 1, 1) == 0, "verify for alignment");
    check(h700_boot_seq_cache_ready(&seq) == 0, "cache for alignment");
    check(h700_boot_seq_handoff_ready(&seq, 0x4a001002u, 0x4a002000u) != 0,
          "unaligned entry is rejected");
    check(seq.state == H700_BOOT_CACHE_READY, "rejected entry keeps cache-ready");
    check(h700_boot_seq_handoff_ready(&seq, 0x4a001000u, 0x4a002010u) != 0,
          "unaligned VBAR is rejected");
    check(!h700_boot_seq_can_jump(&seq), "rejected alignment cannot jump");

    /* Explicit fallback before commit is allowed and terminal. */
    check(h700_boot_seq_fallback(&seq, H700_REASON_ARGUMENT) == 0,
          "fallback before commit is accepted");
    check(seq.state == H700_BOOT_FALLBACK, "fallback state");
    check(h700_boot_seq_preload(&seq, 1u) != 0, "fallback rejects further boot");

    /* Reset before commit returns to IDLE and requires a fresh preload. */
    h700_boot_seq_init(&seq);
    check(h700_boot_seq_preload(&seq, 0x4000u) == 0, "preload before reset");
    check(h700_boot_seq_verify(&seq, 1, 1) == 0, "verify before reset");
    check(h700_boot_seq_cache_ready(&seq) == 0, "cache before reset");
    check(h700_boot_seq_handoff_ready(&seq, 0x4a001000u, 0x4a002000u) == 0,
          "handoff-ready before reset");
    h700_boot_seq_reset(&seq);
    check(seq.state == H700_BOOT_IDLE, "reset before commit is idle");
    check(seq.resets == 1u, "reset before commit is counted");
    check(!h700_boot_seq_can_jump(&seq), "reset before commit cannot jump");
    check(h700_boot_seq_preload(&seq, 0x4000u) == 0,
          "preload after reset is accepted");

    /* Reset after commit also returns to IDLE; it never resumes the handoff. */
    h700_boot_seq_init(&seq);
    check(h700_boot_seq_preload(&seq, 0x4000u) == 0, "preload after commit reset");
    check(h700_boot_seq_verify(&seq, 1, 1) == 0, "verify after commit reset");
    check(h700_boot_seq_cache_ready(&seq) == 0, "cache after commit reset");
    check(h700_boot_seq_watchdog_reload(&seq) == 0, "reload after commit reset");
    check(h700_boot_seq_handoff_ready(&seq, 0x4a001000u, 0x4a002000u) == 0,
          "handoff after commit reset");
    check(h700_boot_seq_commit(&seq) == 0, "commit before reset");
    h700_boot_seq_reset(&seq);
    check(seq.state == H700_BOOT_IDLE, "reset after commit is idle");
    check(seq.resets == 1u, "reset after commit is counted");
    check(!h700_boot_seq_can_jump(&seq), "reset after commit cannot jump");
    check(h700_boot_seq_commit(&seq) != 0, "reset after commit cannot commit");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: direct-boot handoff sequence\n");
    return 0;
}
