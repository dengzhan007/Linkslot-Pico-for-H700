/*
 * Direct-boot handoff state machine (host-side contract).
 *
 * The SPL path replaces the vendor monitor, so the sequence
 *   preload -> verify -> cache maintenance -> EL3->A32 handoff -> payload
 * has to be explicit and testable. This module is pure C: it performs no
 * MMIO, no cache instruction, and no jump. The caller performs those effects
 * only when the corresponding transition succeeds.
 *
 * Every out-of-order call is rejected and leaves the state unchanged. A failed
 * verification moves to FALLBACK; after the commit to the payload, fallback is
 * refused because the payload owns the core.
 */
#ifndef H700_BOOT_SEQUENCE_H
#define H700_BOOT_SEQUENCE_H

#include <stdint.h>

enum h700_boot_state {
    H700_BOOT_IDLE = 0,
    H700_BOOT_PRELOADED,
    H700_BOOT_VERIFIED,
    H700_BOOT_CACHE_READY,
    H700_BOOT_HANDOFF_READY,
    H700_BOOT_HANDED_OFF,
    H700_BOOT_FALLBACK
};

enum h700_boot_reason {
    H700_REASON_NONE = 0,
    H700_REASON_ORDER,
    H700_REASON_PRELOAD,
    H700_REASON_HASH,
    H700_REASON_CRC,
    H700_REASON_ALIGNMENT,
    H700_REASON_POST_HANDOFF,
    H700_REASON_ARGUMENT
};

struct h700_boot_sequence {
    enum h700_boot_state state;
    enum h700_boot_reason reason;
    uint32_t preload_bytes;
    uint32_t watchdog_reloads;
    uint32_t resets;
    uint32_t entry;
    uint32_t vbar;
};

void h700_boot_seq_init(struct h700_boot_sequence *seq);

/* Models a power-on reset: always returns to IDLE, never resumes a handoff. */
void h700_boot_seq_reset(struct h700_boot_sequence *seq);

/* bytes must be non-zero and the sequence idle. */
int h700_boot_seq_preload(struct h700_boot_sequence *seq, uint32_t bytes);

/* Both checks are required; either failure moves to FALLBACK. */
int h700_boot_seq_verify(struct h700_boot_sequence *seq, int hash_ok, int crc_ok);

int h700_boot_seq_cache_ready(struct h700_boot_sequence *seq);

/* Must happen at least once before commit; forbidden after handoff. */
int h700_boot_seq_watchdog_reload(struct h700_boot_sequence *seq);

/* Validates the AArch32 contract: entry 4-byte, vector base 32-byte aligned. */
int h700_boot_seq_handoff_ready(struct h700_boot_sequence *seq,
                                uint32_t entry, uint32_t vbar);

/* The only transition that permits the caller to jump. */
int h700_boot_seq_commit(struct h700_boot_sequence *seq);

/* Refused after commit; moves any earlier state to FALLBACK. */
int h700_boot_seq_fallback(struct h700_boot_sequence *seq,
                           enum h700_boot_reason reason);

int h700_boot_seq_can_jump(const struct h700_boot_sequence *seq);

#endif /* H700_BOOT_SEQUENCE_H */
