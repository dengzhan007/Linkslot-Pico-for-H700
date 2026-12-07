#include "h700_boot_sequence.h"

#define H700_ENTRY_ALIGN 4u
#define H700_VBAR_ALIGN  32u

void h700_boot_seq_init(struct h700_boot_sequence *seq)
{
    if (seq == 0)
        return;
    seq->state = H700_BOOT_IDLE;
    seq->reason = H700_REASON_NONE;
    seq->preload_bytes = 0u;
    seq->watchdog_reloads = 0u;
    seq->resets = 0u;
    seq->entry = 0u;
    seq->vbar = 0u;
}

void h700_boot_seq_reset(struct h700_boot_sequence *seq)
{
    uint32_t resets;

    if (seq == 0)
        return;
    resets = seq->resets + 1u;
    h700_boot_seq_init(seq);
    seq->resets = resets;
}

static int reject(struct h700_boot_sequence *seq, enum h700_boot_reason reason)
{
    if (seq != 0)
        seq->reason = reason;
    return -1;
}

int h700_boot_seq_preload(struct h700_boot_sequence *seq, uint32_t bytes)
{
    if (seq == 0)
        return -1;
    if (seq->state != H700_BOOT_IDLE)
        return reject(seq, H700_REASON_ORDER);
    if (bytes == 0u)
        return reject(seq, H700_REASON_PRELOAD);
    seq->preload_bytes = bytes;
    seq->state = H700_BOOT_PRELOADED;
    seq->reason = H700_REASON_NONE;
    return 0;
}

int h700_boot_seq_verify(struct h700_boot_sequence *seq, int hash_ok, int crc_ok)
{
    if (seq == 0)
        return -1;
    if (seq->state != H700_BOOT_PRELOADED)
        return reject(seq, H700_REASON_ORDER);
    if (!hash_ok) {
        seq->state = H700_BOOT_FALLBACK;
        return reject(seq, H700_REASON_HASH);
    }
    if (!crc_ok) {
        seq->state = H700_BOOT_FALLBACK;
        return reject(seq, H700_REASON_CRC);
    }
    seq->state = H700_BOOT_VERIFIED;
    seq->reason = H700_REASON_NONE;
    return 0;
}

int h700_boot_seq_cache_ready(struct h700_boot_sequence *seq)
{
    if (seq == 0)
        return -1;
    if (seq->state != H700_BOOT_VERIFIED)
        return reject(seq, H700_REASON_ORDER);
    seq->state = H700_BOOT_CACHE_READY;
    seq->reason = H700_REASON_NONE;
    return 0;
}

int h700_boot_seq_handoff_ready(struct h700_boot_sequence *seq,
                                uint32_t entry, uint32_t vbar)
{
    if (seq == 0)
        return -1;
    if (seq->state != H700_BOOT_CACHE_READY)
        return reject(seq, H700_REASON_ORDER);
    if ((entry & (H700_ENTRY_ALIGN - 1u)) != 0u ||
        (vbar & (H700_VBAR_ALIGN - 1u)) != 0u)
        return reject(seq, H700_REASON_ALIGNMENT);
    seq->entry = entry;
    seq->vbar = vbar;
    seq->state = H700_BOOT_HANDOFF_READY;
    seq->reason = H700_REASON_NONE;
    return 0;
}

int h700_boot_seq_watchdog_reload(struct h700_boot_sequence *seq)
{
    if (seq == 0)
        return -1;
    if (seq->state == H700_BOOT_IDLE || seq->state == H700_BOOT_FALLBACK ||
        seq->state == H700_BOOT_HANDED_OFF)
        return reject(seq, H700_REASON_ORDER);
    seq->watchdog_reloads++;
    seq->reason = H700_REASON_NONE;
    return 0;
}

int h700_boot_seq_commit(struct h700_boot_sequence *seq)
{
    if (seq == 0)
        return -1;
    if (seq->state != H700_BOOT_HANDOFF_READY)
        return reject(seq, H700_REASON_ORDER);
    if (seq->watchdog_reloads == 0u)
        return reject(seq, H700_REASON_ORDER);
    seq->state = H700_BOOT_HANDED_OFF;
    seq->reason = H700_REASON_NONE;
    return 0;
}

int h700_boot_seq_fallback(struct h700_boot_sequence *seq,
                           enum h700_boot_reason reason)
{
    if (seq == 0)
        return -1;
    if (seq->state == H700_BOOT_HANDED_OFF)
        return reject(seq, H700_REASON_POST_HANDOFF);
    seq->state = H700_BOOT_FALLBACK;
    seq->reason = reason;
    return 0;
}

int h700_boot_seq_can_jump(const struct h700_boot_sequence *seq)
{
    return seq != 0 && seq->state == H700_BOOT_HANDED_OFF;
}
